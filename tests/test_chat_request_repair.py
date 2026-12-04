# -*- coding: utf-8 -*-
# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""chat 请求级参数的端到端回归：400 定点降级 + 非 [DONE] 收尾 + 内容过滤。

单元测试（test_chat_protocol_spec_full）钉的是纯函数；这里跑的是真实链路：
Codex → Relay（本进程）→ 假上游，验证 server.py 的重放与终态翻译。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (str(ROOT), str(ROOT / "src")):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx  # noqa: E402

from server import Gateway  # noqa: E402
from storage import ROUTER_MODEL, Settings  # noqa: E402

CHUNK = ('data: {"id":"c","choices":[{"index":0,"delta":%s,"finish_reason":%s}]}\n\n')
USAGE = ('data: {"id":"c","choices":[],"usage":{"prompt_tokens":5,"completion_tokens":2,'
         '"total_tokens":7}}\n\n')


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    mode = "ok"
    bodies = []

    def log_message(self, *_args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        Upstream.bodies.append(json.loads(raw.decode("utf-8")))
        if Upstream.mode == "reject_stream_options" and len(Upstream.bodies) == 1:
            payload = json.dumps({"error": {
                "message": "Unsupported parameter: 'stream_options' is not supported "
                           "by this model.", "type": "invalid_request_error"}}).encode()
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        parts = [CHUNK % ('{"content":"ok"}', "null")]
        if Upstream.mode == "content_filter":
            parts = [CHUNK % ('{"content":""}', '"content_filter"')]
        elif Upstream.mode == "no_done":
            parts.append(CHUNK % ("{}", '"stop"'))
        else:
            parts.append(CHUNK % ("{}", '"stop"'))
            parts.append("data: [DONE]\n\n")
        parts.insert(-1, USAGE)
        payload = "".join(parts).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ChatRequestRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def setUp(self):
        Upstream.mode = "ok"
        Upstream.bodies = []
        self.temp = tempfile.TemporaryDirectory(prefix="mg-chat-repair-")
        self.settings = Settings(Path(self.temp.name))
        self.gateway = Gateway(self.settings, with_telemetry=False, load_activity=False)
        self.gateway.selected_override = {
            "provider": "自定义 / 中转服务", "provider_name": "假上游",
            "base_url": f"http://127.0.0.1:{self.upstream.server_port}/v1/chat/completions",
            "protocol": "chat", "model": "fake-chat",
            "input_tokens": 128000, "output_tokens": 8192,
            "tool_calls": True, "image_input": True, "thinking": False,
        }
        self.gateway.start(0)
        self.url = f"http://127.0.0.1:{self.gateway.port}/v1/responses"
        self.auth = {"Authorization": "Bearer " + self.settings.local_token()}

    def tearDown(self):
        self.gateway.stop()
        self.temp.cleanup()

    def _post(self):
        return httpx.post(self.url, headers=self.auth, timeout=30, trust_env=False,
                          json={"model": ROUTER_MODEL, "input": "hi", "stream": True})

    def test_stream_options_400_is_repaired_and_replayed(self):
        Upstream.mode = "reject_stream_options"
        response = self._post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("response.completed", response.text)
        self.assertEqual(len(Upstream.bodies), 2, "必须重放一次")
        self.assertIn("stream_options", Upstream.bodies[0])
        self.assertNotIn("stream_options", Upstream.bodies[1])
        # 教训被记住，下次同供应商×模型直接预洗
        lessons = self.settings.shape_lessons()
        actions = lessons.get("假上游|fake-chat", {}).get("actions", [])
        self.assertIn("strip_stream_options", actions)

    def test_stream_without_done_marker_is_not_truncated(self):
        Upstream.mode = "no_done"
        response = self._post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("response.completed", response.text)
        self.assertNotIn("truncated_stream", response.text)

    def test_content_filter_finish_reason_is_incomplete(self):
        Upstream.mode = "content_filter"
        response = self._post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("response.incomplete", response.text)
        self.assertIn("content_filter", response.text)


if __name__ == "__main__":
    unittest.main()
