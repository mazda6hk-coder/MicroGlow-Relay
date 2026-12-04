# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""chat 协议逐条合规：A1-A6 / B1-B5 / C1-C5 全部钉成断言。

对照的是 OpenAI Chat Completions 规范（2026-12 版）：

* A 组 —— 会被 Relay 改写语义的地方；
* B 组 —— 上游异常被静默吞掉的地方；
* C 组 —— 规范能力没有透传的地方。

每一条都对应一次实盘观察（2026-12-04，本机 Relay 1.5 真链路）。
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adapters import (  # noqa: E402
    ResponseBuilder,
    ToolNames,
    apply_lessons,
    prepare_request,
    repair_request_from_error,
)

TOOL = {"type": "function", "name": "t", "parameters": {"type": "object"}}


def _profile(**overrides):
    base = {"model": "m", "protocol": "chat", "output_tokens": 8192,
            "base_url": "https://api.example.com/v1/chat/completions",
            "tool_calls": True, "image_input": True,
            "thinking": False, "reasoning_effort": "中"}
    base.update(overrides)
    return base


def _payload(body, profile=None, cache=None):
    _, payload, names, _ = prepare_request(body, profile or _profile(), cache)
    return payload, names


class _Cache:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value):
        self.data[key] = value


class SchemaPassthroughTests(unittest.TestCase):
    """A1/A2：parameters 与 strict 是调用方的 JSON Schema，服务端不得改写。"""

    def test_union_schema_is_not_collapsed(self):
        schema = {
            "type": "object",
            "oneOf": [
                {"properties": {"a": {"type": "string"}}, "required": ["a"]},
                {"properties": {"b": {"type": "integer"}}, "required": ["b"]},
            ],
        }
        payload, _ = _payload({
            "model": "m",
            "tools": [{"type": "function", "name": "t", "parameters": schema}],
            "input": [{"type": "message", "role": "user", "content": "go"}],
        })
        sent = payload["tools"][0]["function"]["parameters"]
        self.assertEqual(sent, schema, "oneOf 分支被合并，互斥语义丢失")

    def test_strict_flag_survives(self):
        payload, _ = _payload({
            "model": "m",
            "tools": [{"type": "function", "name": "t", "strict": True,
                       "parameters": {"type": "object"}}],
            "input": [{"type": "message", "role": "user", "content": "go"}],
        })
        self.assertIs(payload["tools"][0]["function"].get("strict"), True)


class DeveloperRoleTests(unittest.TestCase):
    """A3：developer 是 chat 规范里的独立角色，不能降级成 system。"""

    def test_developer_role_preserved_and_not_hoisted(self):
        payload, _ = _payload({
            "model": "m", "tools": [],
            "instructions": "你是主控",
            "input": [
                {"type": "message", "role": "user", "content": "第一句"},
                {"type": "message", "role": "developer", "content": "补充约束"},
            ],
        })
        roles = [m["role"] for m in payload["messages"]]
        self.assertEqual(roles, ["system", "user", "developer"])
        self.assertEqual(payload["messages"][-1]["content"], "补充约束")


class ReasoningEchoTests(unittest.TestCase):
    """A4：reasoning_content 是扩展字段，没有真实推理时不得伪造。"""

    def _messages(self, cache):
        payload, _ = _payload({
            "model": "m", "tools": [TOOL],
            "input": [
                {"type": "message", "role": "user", "content": "go"},
                {"type": "function_call", "name": "t", "call_id": "c1",
                 "arguments": "{}"},
                {"type": "function_call_output", "call_id": "c1", "output": "ok"},
            ],
        }, _profile(thinking=True), cache)
        assistant = [m for m in payload["messages"] if m["role"] == "assistant"]
        self.assertTrue(assistant)
        return assistant[0]

    def test_no_cached_reasoning_means_no_field(self):
        message = self._messages(_Cache())
        self.assertNotIn("reasoning_content", message)
        self.assertNotIn("Continue with the recorded tool result.",
                         json.dumps(message, ensure_ascii=False))

    def test_cached_reasoning_is_replayed(self):
        message = self._messages(_Cache({"c1": "先看目录"}))
        self.assertEqual(message["reasoning_content"], "先看目录")


class AssistantTurnShapeTests(unittest.TestCase):
    """A6：正文与 tool_calls 属于同一个 assistant 回合，不能拆成两条消息。"""

    def test_text_and_call_share_one_message(self):
        payload, _ = _payload({
            "model": "m", "tools": [TOOL],
            "input": [
                {"type": "message", "role": "user", "content": "go"},
                {"type": "message", "role": "assistant", "content": "我来调用"},
                {"type": "function_call", "name": "t", "call_id": "c1",
                 "arguments": "{}"},
            ],
        })
        assistant = [m for m in payload["messages"] if m["role"] == "assistant"]
        self.assertEqual(len(assistant), 1)
        self.assertEqual(assistant[0]["content"], "我来调用")
        self.assertEqual(assistant[0]["tool_calls"][0]["id"], "c1")


class ChoiceSelectionTests(unittest.TestCase):
    """A5：n>1 时 Responses 只有一条消息，只取 index=0，不得拼接候选。"""

    def test_only_index_zero_is_taken(self):
        events = []
        builder = ResponseBuilder("m", ToolNames([]), events.append)
        builder.start()
        builder.feed_chat({"choices": [
            {"index": 1, "delta": {"content": "候选二"}, "finish_reason": None},
            {"index": 0, "delta": {"content": "候选一"}, "finish_reason": "stop"},
        ]})
        result = builder.finish()
        texts = [c["text"] for i in result["output"] for c in i.get("content", [])
                 if c.get("type") == "output_text"]
        self.assertEqual(texts, ["候选一"])


class FinishReasonTests(unittest.TestCase):
    """B1/B2/B4：终止原因必须忠实翻译，空回合与未知原因不得静默 completed。"""

    def _finish(self, reason, content="内容"):
        notes = []
        builder = ResponseBuilder("m", ToolNames([]), lambda e: None,
                                  note=lambda level, message: notes.append(message))
        builder.start()
        delta = {"content": content} if content is not None else {}
        builder.feed_chat({"choices": [{"delta": delta, "finish_reason": reason}]})
        return builder.finish(), notes

    def test_content_filter_is_incomplete(self):
        result, _ = self._finish("content_filter")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["incomplete_details"]["reason"], "content_filter")

    def test_length_is_incomplete(self):
        result, _ = self._finish("length")
        self.assertEqual(result["incomplete_details"]["reason"], "max_output_tokens")

    def test_empty_stop_is_not_completed(self):
        result, notes = self._finish("stop", content=None)
        self.assertEqual(result["status"], "incomplete")
        # incomplete_details.reason 只有两个合法枚举值，内部原因只进日志
        self.assertNotIn("incomplete_details", result)
        self.assertTrue(any("empty_response" in n for n in notes))

    def test_unknown_finish_reason_is_noted(self):
        result, notes = self._finish("banana")
        self.assertEqual(result["status"], "completed")
        self.assertTrue(any("finish_reason" in n for n in notes))

    def test_missing_finish_reason_is_noted(self):
        _, notes = self._finish(None)
        self.assertTrue(any("finish_reason" in n for n in notes))


class RefusalTests(unittest.TestCase):
    """B3：chat 的 refusal 字段要翻成 Responses 的 refusal 分片。"""

    def test_refusal_becomes_content_part(self):
        events = []
        builder = ResponseBuilder("m", ToolNames([]), events.append)
        builder.start()
        builder.feed_chat({"choices": [{"delta": {"refusal": "我不能协助"},
                                        "finish_reason": "stop"}]})
        result = builder.finish()
        parts = [c for item in result["output"] for c in item.get("content", [])]
        self.assertEqual(parts[0]["type"], "refusal")
        self.assertEqual(parts[0]["refusal"], "我不能协助")
        self.assertIn("response.refusal.delta", [e["type"] for e in events])


class TokenFieldTests(unittest.TestCase):
    """C1：max_completion_tokens 是规范字段；老渠道仍用 max_tokens。"""

    def test_openai_reasoning_model_uses_new_field(self):
        payload, _ = _payload(
            {"model": "m", "tools": [], "input": []},
            _profile(model="gpt-5.1", base_url="https://api.openai.com/v1/chat/completions"))
        self.assertIn("max_completion_tokens", payload)
        self.assertNotIn("max_tokens", payload)

    def test_third_party_uses_legacy_field(self):
        payload, _ = _payload({"model": "m", "tools": [], "input": []})
        self.assertIn("max_tokens", payload)
        self.assertNotIn("max_completion_tokens", payload)

    def test_explicit_override_wins(self):
        payload, _ = _payload({"model": "m", "tools": [], "input": []},
                              _profile(max_tokens_field="max_completion_tokens"))
        self.assertIn("max_completion_tokens", payload)


class RequestFieldPassthroughTests(unittest.TestCase):
    """C2/C3：usage 选项与规范内请求字段必须下发。"""

    def test_stream_options_include_usage(self):
        payload, _ = _payload({"model": "m", "tools": [], "input": []})
        self.assertEqual(payload["stream_options"], {"include_usage": True})

    def test_sampling_fields_forwarded(self):
        payload, _ = _payload({
            "model": "m", "tools": [], "input": [],
            "temperature": 0.3, "top_p": 0.9, "parallel_tool_calls": False,
            "seed": 7, "stop": ["END"],
        })
        self.assertEqual(payload["temperature"], 0.3)
        self.assertEqual(payload["top_p"], 0.9)
        self.assertIs(payload["parallel_tool_calls"], False)
        self.assertEqual(payload["seed"], 7)
        self.assertEqual(payload["stop"], ["END"])

    def test_reasoning_effort_from_request(self):
        payload, _ = _payload({"model": "m", "tools": [], "input": [],
                               "reasoning": {"effort": "high"}},
                              _profile(thinking=True))
        self.assertEqual(payload["reasoning_effort"], "high")

    def test_text_format_becomes_response_format(self):
        payload, _ = _payload({
            "model": "m", "tools": [], "input": [],
            "text": {"format": {"type": "json_schema", "name": "answer",
                                "schema": {"type": "object"}, "strict": True}},
        })
        fmt = payload["response_format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(fmt["json_schema"]["name"], "answer")
        self.assertEqual(fmt["json_schema"]["schema"], {"type": "object"})
        self.assertIs(fmt["json_schema"]["strict"], True)


class UsageMappingTests(unittest.TestCase):
    """C4/C5：非流式整包与 usage 明细都要被解析。"""

    def test_non_stream_message_shape(self):
        builder = ResponseBuilder("m", ToolNames([]), lambda e: None)
        builder.start()
        builder.feed_chat({
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "整包"},
                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14},
        })
        result = builder.finish()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["usage"]["total_tokens"], 14)
        self.assertEqual(result["usage"]["input_tokens"], 10)
        self.assertEqual([c["text"] for i in result["output"]
                          for c in i.get("content", []) if c.get("type") == "output_text"],
                         ["整包"])

    def test_reasoning_tokens_surface_in_usage(self):
        builder = ResponseBuilder("m", ToolNames([]), lambda e: None)
        builder.start()
        builder.feed_chat({
            "choices": [{"index": 0, "delta": {"content": "hi"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 9, "total_tokens": 12,
                      "completion_tokens_details": {"reasoning_tokens": 5}},
        })
        result = builder.finish()
        self.assertEqual(result["usage"]["output_tokens_details"]["reasoning_tokens"], 5)


class ReactiveRepairTests(unittest.TestCase):
    """规范优先 + 400 定点降级：任何改写都必须由上游报错触发。"""

    def test_max_tokens_swap(self):
        payload = {"max_tokens": 100, "messages": []}
        fixed, changed = repair_request_from_error(
            payload, "Unsupported parameter: 'max_tokens' is not supported with this "
                     "model. Use 'max_completion_tokens' instead.")
        self.assertTrue(changed)
        self.assertEqual(fixed["max_completion_tokens"], 100)
        self.assertNotIn("max_tokens", fixed)

    def test_stream_options_stripped(self):
        payload = {"stream_options": {"include_usage": True}, "messages": []}
        fixed, changed = repair_request_from_error(
            payload, "Unrecognized request argument supplied: stream_options")
        self.assertTrue(changed)
        self.assertNotIn("stream_options", fixed)

    def test_developer_role_downgraded(self):
        payload = {"messages": [{"role": "developer", "content": "x"}]}
        fixed, changed = repair_request_from_error(
            payload, "Invalid value for 'role': 'developer'. Supported values are ...")
        self.assertTrue(changed)
        self.assertEqual(fixed["messages"][0]["role"], "system")

    def test_missing_reasoning_content_repaired(self):
        payload = {"messages": [{"role": "assistant", "content": None,
                                 "tool_calls": [{"id": "c1"}]}]}
        fixed, changed = repair_request_from_error(
            payload, "Missing required parameter: 'messages[0].reasoning_content'")
        self.assertTrue(changed)
        self.assertTrue(fixed["messages"][0]["reasoning_content"])

    def test_lesson_prewash_removes_field_upfront(self):
        payload = {"stream_options": {"include_usage": True}, "messages": []}
        fixed, changed = apply_lessons(payload, ["strip_stream_options"])
        self.assertTrue(changed)
        self.assertNotIn("stream_options", fixed)


if __name__ == "__main__":
    unittest.main()
