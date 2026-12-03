# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""chat 协议一致性：把「实现没照规范做」的四处逐条钉成断言。

每一条都对应一次实测（2026-12-04，本机 Relay 真实链路）：

* 工具结果里的图片被序列化成 base64 文本 → 一张 355KB PNG 从 1.2K token
  涨到 324,723（四家 chat 渠道同值，说明是本层所致）；
* 工具结果的文本数组被包成 JSON 字符串 → 模型看到外壳；
* 旧式单数 delta.function_call 不被解析 → 工具调用静默降级成纯文本；
* finish_reason=length 被译成 completed → 半截残句被当完整答复交付；
* 同一 namespace 出现在顶层与 additional_tools 两处 → 上游 400
  「Tool names must be unique」。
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
    dedupe_tool_declarations,
    prepare_request,
)

PNG_DATA_URL = "data:image/png;base64,AAAA"


def _profile(**overrides):
    base = {"model": "m", "protocol": "chat", "output_tokens": 8192,
            "base_url": "https://api.example.com/v1/chat/completions",
            "tool_calls": True, "image_input": True,
            "thinking": False, "reasoning_effort": "高"}
    base.update(overrides)
    return base


def _body(tool_output, *, tools=None):
    return {
        "model": "m",
        "tools": tools or [{"type": "function", "name": "t",
                            "parameters": {"type": "object"}}],
        "input": [
            {"type": "message", "role": "user", "content": "go"},
            {"type": "function_call", "name": "t", "call_id": "c1", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c1", "output": tool_output},
        ],
    }


class ToolResultImageTests(unittest.TestCase):
    """规范：tool 消息的 content 只支持 text 分片，图片必须走 user 消息。"""

    def _messages(self, tool_output):
        _, payload, _, _ = prepare_request(_body(tool_output), _profile())
        return payload["messages"]

    def test_image_moves_to_following_user_message(self):
        messages = self._messages([{"type": "input_image", "image_url": PNG_DATA_URL}])
        tool = [m for m in messages if m.get("role") == "tool"]
        self.assertEqual(len(tool), 1)
        # tool content 必须是纯文本，且不含 base64
        self.assertIsInstance(tool[0]["content"], str)
        self.assertNotIn("base64", tool[0]["content"])
        # 紧随其后必须有一条带图的 user 消息
        index = messages.index(tool[0])
        self.assertLess(index + 1, len(messages))
        follower = messages[index + 1]
        self.assertEqual(follower["role"], "user")
        parts = follower["content"]
        self.assertEqual(parts[0]["type"], "image_url")
        self.assertEqual(parts[0]["image_url"]["url"], PNG_DATA_URL)

    def test_text_and_image_split_without_losing_text(self):
        messages = self._messages([
            {"type": "input_text", "text": "命令输出：ok"},
            {"type": "input_image", "image_url": PNG_DATA_URL},
        ])
        tool = [m for m in messages if m.get("role") == "tool"][0]
        self.assertIn("命令输出：ok", tool["content"])
        self.assertNotIn("[image]", tool["content"])
        follower = messages[messages.index(tool) + 1]
        self.assertEqual(follower["content"][0]["type"], "image_url")

    def test_plain_string_output_unchanged(self):
        messages = self._messages("file1\nfile2")
        tool = [m for m in messages if m.get("role") == "tool"][0]
        self.assertEqual(tool["content"], "file1\nfile2")
        self.assertEqual([m for m in messages if m.get("role") == "user"], [
            m for m in messages if m.get("role") == "user" and m.get("content") == "go"
        ])


class ToolResultTextTests(unittest.TestCase):
    """规范：tool content 可以是 string 或 text 分片数组；不能是 JSON 字符串。"""

    def test_text_array_is_flattened_not_json(self):
        _, payload, _, _ = prepare_request(
            _body([{"type": "input_text", "text": "第一行"},
                   {"type": "input_text", "text": "第二行"}]),
            _profile())
        tool = [m for m in payload["messages"] if m.get("role") == "tool"][0]
        content = tool["content"]
        self.assertIsInstance(content, str)
        self.assertIn("第一行", content)
        self.assertIn("第二行", content)
        # 不能残留 JSON 外壳
        self.assertNotIn('"input_text"', content)
        self.assertNotIn("[{", content)


class LegacyFunctionCallTests(unittest.TestCase):
    """规范把 function_call 列为合法（deprecated）的 finish_reason 与 delta 形态。"""

    def test_legacy_delta_function_call_is_parsed(self):
        events = []
        builder = ResponseBuilder("m", ToolNames([{"type": "function", "name": "t",
                                                   "parameters": {"type": "object"}}]),
                                  events.append)
        builder.start()
        builder.feed_chat({"choices": [{
            "delta": {"content": "好",
                      "function_call": {"name": "t", "arguments": "{\"a\":1}"}},
            "finish_reason": "function_call",
        }]})
        result = builder.finish()
        calls = [i for i in result["output"] if i["type"] == "function_call"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["name"], "t")
        self.assertEqual(json.loads(calls[0]["arguments"]), {"a": 1})

    def test_modern_tool_calls_still_work(self):
        events = []
        builder = ResponseBuilder("m", ToolNames([{"type": "function", "name": "t",
                                                   "parameters": {"type": "object"}}]),
                                  events.append)
        builder.start()
        builder.feed_chat({"choices": [{
            "delta": {"tool_calls": [{"index": 0, "id": "c1",
                                      "function": {"name": "t", "arguments": "{}"}}]},
            "finish_reason": "tool_calls",
        }]})
        result = builder.finish()
        self.assertEqual(len([i for i in result["output"] if i["type"] == "function_call"]), 1)


class TruncationTests(unittest.TestCase):
    """规范：finish_reason=length 表示被 max_tokens 截断，终态应为 incomplete。"""

    def _finish(self, reason):
        events = []
        builder = ResponseBuilder("m", ToolNames([]), events.append)
        builder.start()
        builder.feed_chat({"choices": [{"delta": {"content": "说到一半"},
                                        "finish_reason": reason}]})
        return builder.finish(), events

    def test_length_reports_incomplete(self):
        result, events = self._finish("length")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["incomplete_details"]["reason"], "max_output_tokens")
        self.assertEqual(events[-1]["type"], "response.incomplete")
        self.assertEqual(events[-1]["response"]["status"], "incomplete")

    def test_stop_reports_completed(self):
        result, events = self._finish("stop")
        self.assertEqual(result["status"], "completed")
        self.assertNotIn("incomplete_details", result)
        self.assertEqual(events[-1]["type"], "response.completed")

    def test_tool_calls_reports_completed(self):
        events = []
        builder = ResponseBuilder("m", ToolNames([{"type": "function", "name": "t",
                                                   "parameters": {"type": "object"}}]),
                                  events.append)
        builder.start()
        builder.feed_chat({"choices": [{"delta": {"tool_calls": [
            {"index": 0, "id": "c1", "function": {"name": "t", "arguments": "{}"}}]},
            "finish_reason": "tool_calls"}]})
        result = builder.finish()
        self.assertEqual(result["status"], "completed")


class NamespaceDedupeTests(unittest.TestCase):
    """同一 namespace 出现在两处 → 展平后重名 → 上游 400。"""

    def _namespace(self):
        return {"type": "namespace", "name": "mcp__codex_app",
                "tools": [{"type": "function", "name": "list_projects",
                           "parameters": {"type": "object"}}]}

    def test_duplicate_namespace_collapsed(self):
        tools = [self._namespace(), self._namespace()]
        self.assertEqual(len(dedupe_tool_declarations(tools)), 1)

    def test_function_dedupe_unchanged(self):
        tools = [{"type": "function", "name": "a", "parameters": {}},
                 {"type": "function", "name": "a", "parameters": {"x": 1}}]
        kept = dedupe_tool_declarations(tools)
        self.assertEqual(len(kept), 1)
        # 保留最后一份（载体里的更新覆盖顶层陈旧定义）
        self.assertEqual(kept[0]["parameters"], {"x": 1})

    def test_top_level_plus_carrier_yields_unique_names(self):
        ns = self._namespace()
        body = {
            "model": "m",
            "tools": [ns],
            "input": [
                {"type": "message", "role": "user", "content": "go"},
                {"type": "additional_tools", "role": "developer", "tools": [ns]},
            ],
        }
        _, payload, names, _ = prepare_request(body, _profile())
        declared = [schema["function"]["name"] for schema in payload["tools"]]
        self.assertEqual(len(declared), len(set(declared)),
                         "展平后的工具名必须唯一：%r" % (declared,))


class AnthropicImageTests(unittest.TestCase):
    """_chat_messages 同时供 anthropic 通道复用：图片必须折成 image 块。

    回归背景：改前 anthropic 通道遇到 image_url 形态直接 ProtocolFailure；
    工具结果带图更是从「能跑但贵」变成「硬失败」。两条都必须通。
    """

    def _profile(self):
        return _profile(protocol="anthropic",
                        base_url="https://api.example.com/v1/messages")

    def test_user_image_becomes_image_block(self):
        body = {"model": "m", "tools": [], "input": [
            {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "看图"},
                {"type": "input_image", "image_url": PNG_DATA_URL}]}]}
        _, payload, _, _ = prepare_request(body, self._profile())
        blocks = payload["messages"][0]["content"]
        self.assertEqual([b["type"] for b in blocks], ["text", "image"])
        self.assertEqual(blocks[1]["source"]["type"], "base64")

    def test_tool_output_image_merges_into_tool_result(self):
        body = _body([{"type": "input_image", "image_url": PNG_DATA_URL}])
        _, payload, _, _ = prepare_request(body, self._profile())
        kinds = [(m["role"], [b["type"] for b in m["content"]])
                 for m in payload["messages"]]
        self.assertEqual(kinds[-1], ("user", ["tool_result", "image"]))

    def test_tool_output_text_unchanged(self):
        body = _body([{"type": "input_text", "text": "ok"}])
        _, payload, _, _ = prepare_request(body, self._profile())
        block = payload["messages"][-1]["content"][0]
        self.assertEqual(block["type"], "tool_result")
        self.assertEqual(block["content"], "ok")


if __name__ == "__main__":
    unittest.main()