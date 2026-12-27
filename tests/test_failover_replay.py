# -*- coding: utf-8 -*-
# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""同名跨供应商故障整轮重算与探活切回的端到端验收。"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
for item in (str(ROOT), str(ROOT / "src"), str(ROOT / "tests")):
    if item not in sys.path:
        sys.path.insert(0, item)

from channels import same_model_group
from test_router import MockSupplier
from server import Gateway
from storage import Settings, unprotect


def profile(url, model="demo-model", **details):
    return {
        "provider_name": details.pop("provider_name", "测试供应商"),
        "provider": "自定义 / 中转服务", "base_url": url, "protocol": "responses",
        "model": model, "input_tokens": 128000, "output_tokens": 8192,
        "tool_calls": True, "image_input": True, "thinking": False, **details,
    }


class FakeResponses:
    def __init__(self, mode):
        self.mode = mode
        self.status = 200
        self.requests = []
        self.auth_headers = []
        outer = self

        class Endpoint(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *_args):
                pass
            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                outer.requests.append(json.loads(self.rfile.read(size)))
                outer.auth_headers.append(self.headers.get("Authorization"))
                if outer.status != 200:
                    body = json.dumps({"error": {"message": "synthetic status"}}).encode()
                    self.send_response(outer.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Retry-After", "120")
                    self.end_headers()
                    self.wfile.write(body)
                    self.close_connection = True
                    return
                if outer.mode == "created-only":
                    events = [{"type": "response.created", "response": {
                        "id": "failed-primary", "status": "in_progress"}}]
                elif outer.mode == "partial-text":
                    events = [
                        {"type": "response.created", "response": {
                            "id": "partial-primary", "status": "in_progress"}},
                        {"type": "response.output_text.delta", "output_index": 0,
                         "item_id": "primary-item", "content_index": 0, "delta": "不要拼接"},
                    ]
                else:
                    events = [
                        {"type": "response.created", "response": {
                            "id": "backup-ok", "status": "in_progress"}},
                        {"type": "response.output_item.added", "output_index": 0,
                         "item": {"id": "backup-item", "type": "message", "role": "assistant",
                                  "status": "in_progress", "content": []}},
                        {"type": "response.output_text.delta", "output_index": 0,
                         "item_id": "backup-item", "content_index": 0, "delta": "备用已完整重算"},
                        {"type": "response.completed", "response": {
                            "id": "backup-ok", "object": "response", "status": "completed",
                            "output": [{"id": "backup-item", "type": "message", "status": "completed",
                                        "role": "assistant", "content": [{"type": "output_text", "text": "备用已完整重算"}]}],
                            "usage": {"input_tokens": 10, "output_tokens": 8}}},
                    ]
                body = "".join("data: " + json.dumps(event) + "\n\n" for event in events).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
                self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/responses"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def first(population, weights=None, **_kwargs):
    return [population[0]]


class SameModelFailoverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mg-replay-")
        self.primary = FakeResponses("created-only")
        self.backup = FakeResponses("ok")
        self.settings = Settings(Path(self.temp.name))
        self.first_id = self.settings.upsert(profile(self.primary.url), "")["id"]
        self.backup_id = self.settings.upsert(profile(self.backup.url, provider_name="备用云"), "")["id"]
        self.gateway = Gateway(self.settings, with_telemetry=False, load_activity=False)
        self.gateway.start(0)
        self.auth = {"Authorization": "Bearer " + self.settings.local_token()}
        self.url = f"http://127.0.0.1:{self.gateway.port}/v1/responses"

    def tearDown(self):
        self.gateway.stop()
        self.primary.close()
        self.backup.close()
        self.temp.cleanup()

    def post(self, stream=True, **options):
        history = [{"role": "user", "content": [{"type": "input_text", "text": "完整旧上下文与工具结果必须保留"}]},
                   {"role": "user", "content": [{"type": "input_text", "text": "继续"}]}]
        return httpx.post(self.url, headers=self.auth, timeout=30, trust_env=False,
                          json={"model": self.first_id, "input": history, "stream": stream, **options})

    def test_direct_slug_replays_whole_turn_then_probes_primary(self):
        with patch("channels.random.choices", side_effect=first), patch(
                "server.probe_profile", return_value="连接成功 · OK") as probe:
            response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("response.created", response.text)
        self.assertIn("备用已完整重算", response.text)
        self.assertNotIn("response.failed", response.text)
        self.assertEqual(self.primary.requests[0]["input"], self.backup.requests[0]["input"],
                         "备用必须拿到与前一家一模一样的完整上下文")
        self.assertNotIn("partial", response.text)
        for _ in range(50):
            if not self.gateway.channel_router.cooling():
                break
            time.sleep(0.02)
        self.assertFalse(self.gateway.channel_router.cooling(), "探活成功必须解除原渠道冷却")
        restored, index = self.gateway.channel_router.select(same_model_group(
            self.settings.profile(self.first_id, include_key=True), self.settings.profiles()))
        self.assertEqual(restored["id"], self.first_id)
        self.assertEqual(index, 0, "探活成功必须把原渠道置为首选，而非仅解除随机资格")
        solo = probe.call_args.args[1]
        self.assertEqual(solo["id"], self.first_id)
        self.assertTrue(solo["_probe_single"])
        self.assertEqual(solo["channels"], [])
        self.assertTrue(probe.call_args.kwargs["automatic"])
        messages = [e["message"] for e in self.gateway.recent_events()]
        self.assertEqual(
            [message for message in messages if "接续任务" in message],
            ["测试供应商异常，已切换至备用云供应商的同名模型接续任务。"],
        )
        self.assertTrue(any("原渠道探活成功" in message for message in messages))
        for _ in range(50):
            rows = self.gateway.activity.recent(1)
            if rows:
                break
            time.sleep(0.02)
        self.assertEqual(rows[0]["failed_provider"], "测试供应商")
        self.assertEqual(rows[0]["provider"], "备用云")

    def test_primary_probe_failure_keeps_backup_selected(self):
        with patch("channels.random.choices", side_effect=first), patch(
                "server.probe_profile", side_effect=RuntimeError("still broken")):
            response = self.post()
        self.assertEqual(response.status_code, 200)
        for _ in range(50):
            if any("原渠道探活未通过" in e["message"] for e in self.gateway.recent_events()):
                break
            time.sleep(0.02)
        self.assertIn((self.first_id, 0), self.gateway.channel_router.cooling())
        with patch("channels.random.choices", side_effect=first):
            response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.backup.requests), 2)
        self.assertEqual(len(self.primary.requests), 1, "未解禁的原渠道不能再接真实业务")

    def test_delivered_text_is_never_replaced_by_another_model(self):
        self.primary.mode = "partial-text"
        with patch("channels.random.choices", side_effect=first):
            response = self.post()
        self.assertEqual(response.status_code, 200, "已有的流必须用 response.failed 正常收口")
        self.assertIn("不要拼接", response.text)
        self.assertIn("response.failed", response.text)
        self.assertNotIn("备用已完整重算", response.text)
        self.assertEqual(self.backup.requests, [])

    def test_responses_failure_replays_on_chat_backup(self):
        self.backup.mode = "created-only"
        chat = MockSupplier()
        self.addCleanup(chat.close)
        self.settings.upsert(profile(chat.url + "/chat/completions", protocol="chat",
                                     provider_name="chat 备用云"), "")
        self.settings.record_shape_lesson("chat 备用云", "demo-model", ["strip_response_format"])
        with patch("channels.random.choices", side_effect=first), patch(
                "server.probe_profile", return_value="连接成功 · OK"):
            response = self.post(text={"format": {"type": "json_object"}})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("OK", response.text)
        self.assertIn("response.created", response.text)
        self.assertNotIn("response.failed", response.text)
        self.assertEqual(len(chat.requests), 1)
        self.assertEqual(self.primary.requests[0]["text"]["format"]["type"], "json_object")
        self.assertNotIn("response_format", chat.requests[0])
        contents = [message.get("content") for message in chat.requests[0]["messages"]]
        self.assertIn("完整旧上下文与工具结果必须保留", str(contents))
        self.assertIn("继续", str(contents))

    def test_only_same_model_is_grouped(self):
        same = [profile("http://a/v1/responses", id="a"), profile("http://b/v1/responses", id="b")]
        result = same_model_group(same[0], same[1:])
        self.assertEqual(len(result["_group_members"]), 2)
        other = profile("http://c/v1/responses", model="different")
        result = same_model_group(same[0], [other])
        self.assertNotIn("_group_members", result)


class SameModelKeyTests(unittest.TestCase):
    """同名供应商各用自己的 API Key，仅解密实际尝试的渠道。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mg-samekey-")
        self.primary = FakeResponses("ok")
        self.backup = FakeResponses("ok")
        self.settings = Settings(Path(self.temp.name))
        self.first_id = self.settings.upsert(profile(self.primary.url), "sk-primary")["id"]
        self.backup_id = self.settings.upsert(profile(
            self.backup.url, provider_name="备用云", channels=[
                {"label": "先选", "base_url": self.primary.url},
                {"label": "后选", "base_url": self.backup.url},
            ]), "sk-backup-profile", channel_keys=["sk-backup-first", "sk-backup"])["id"]
        self.gateway = Gateway(self.settings, with_telemetry=False, load_activity=False)
        self.gateway.start(0)
        self.auth = {"Authorization": "Bearer " + self.settings.local_token()}
        self.url = f"http://127.0.0.1:{self.gateway.port}/v1/responses"

    def tearDown(self):
        self.gateway.stop()
        self.primary.close()
        self.backup.close()
        self.temp.cleanup()

    def test_peer_channel_carries_its_own_api_key(self):
        """健康请求不再随机落到备用渠道；触发 A 故障后才切 B，且 B 用自己的渠道 key。"""
        def second(population, weights=None, **_kwargs):
            return [population[-1]]

        # 1) A 全程健康时，即使随机桩想挑最后一个，首轮也只能在 A 的渠道里挑（A 只有 1 个渠道）。
        with patch("channels.random.choices", side_effect=second):
            healthy = httpx.post(
                self.url, headers=self.auth, timeout=30, trust_env=False,
                json={"model": self.first_id,
                      "input": [{"role": "user", "content": [
                          {"type": "input_text", "text": "ping"}]}],
                      "stream": False})
        self.assertEqual(healthy.status_code, 200, healthy.text)
        self.assertEqual(len(self.primary.auth_headers), 1)
        self.assertEqual(self.primary.auth_headers[0], "Bearer sk-primary")
        self.assertEqual(self.backup.requests, [], "健康首轮不得因为随机抽到备用组就去 B")

        # 2) 真实触发 A 的 429（Retry-After 超过上限 → 渠道内不重试）切到 B，
        #    B 有两个渠道，second 桩选中 B 的渠道 1（backup.url），应带 B 的渠道 1 密钥 sk-backup。
        self.primary.status = 429
        self.enterContext(patch.object(self.gateway, "recover_channels"))
        with patch("channels.random.choices", side_effect=second), patch(
                "storage.unprotect", wraps=unprotect) as decrypt:
            response = httpx.post(
                self.url, headers=self.auth, timeout=30, trust_env=False,
                json={"model": self.first_id,
                      "input": [{"role": "user", "content": [
                          {"type": "input_text", "text": "ping"}]}],
                      "stream": False})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(self.backup.requests), 1, "A 故障且通道内无其它健康渠道后才走同名备用渠道")
        self.assertEqual(self.backup.auth_headers, ["Bearer sk-backup"])
        # primary 收到的两次真实上游请求（A 的健康首请求 + A 的 429 失败请求）都只能用 A 的 key。
        self.assertEqual(self.primary.auth_headers, ["Bearer sk-primary", "Bearer sk-primary"])
        # 只解密实际尝试的渠道：A 的渠道 0 与 B 的渠道 1（B 的渠道 0 未尝试，不解密）。
        self.assertEqual(decrypt.call_count, 2)


if __name__ == "__main__":
    unittest.main()
