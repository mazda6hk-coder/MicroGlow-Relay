# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""接入指纹回归：Codex 自己回写的偏好键不得让「Codex 接入」掉线。

现场：在 Codex 的 /model 选择器里换了模型，Codex 把所选 slug 写回
config.toml 的 model。旧逻辑拿 receipt 的 applied 逐键比对，把这次
合法选择判成 STATUS_DRIFTED，工作台开关于是自动变关，但路由仍然正常
（model_provider 与供应商表没动）。
"""
from __future__ import annotations

from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from codex_config import (PROVIDER_ID, STATUS_ACTIVE, STATUS_DRIFTED,
                          codex_view, integrate, integration_conflicts,
                          integration_status)
from storage import Settings


def profile(**changes):
    value = {
        "provider": "自定义 / 中转服务",
        "provider_name": "测试供应商",
        "base_url": "http://127.0.0.1:9/v1/chat/completions",
        "protocol": "chat",
        "model": "demo-model",
        "input_tokens": 128000,
        "output_tokens": 8192,
        "tool_calls": True,
        "image_input": True,
        "thinking": False,
        "reasoning_effort": "中",
    }
    value.update(changes)
    return value


class DriftFingerprintTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.settings = Settings(root / "data")
        self.settings.upsert(profile(), "")
        self.target = root / "codex" / "config.toml"
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text('model = "original"\n', encoding="utf-8")
        integrate(self.settings, self.target)

    def _sub(self, pattern, replacement):
        text = self.target.read_text(encoding="utf-8")
        newer, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
        self.assertEqual(count, 1, pattern)
        self.target.write_text(newer, encoding="utf-8")

    def test_switching_model_in_codex_keeps_integration_active(self):
        self._sub(r'^model\s*=\s*"[^"]*"', 'model = "another-relay-model"')
        self.assertEqual(integration_status(self.settings), STATUS_ACTIVE)
        self.assertEqual(integration_conflicts(self.settings), [])
        self.assertTrue(codex_view(self.settings)["points_to_router"])

    def test_toggling_web_search_keeps_integration_active(self):
        self._sub(r'^web_search\s*=\s*"[^"]*"', 'web_search = "enabled"')
        self.assertEqual(integration_status(self.settings), STATUS_ACTIVE)
        self.assertEqual(integration_conflicts(self.settings), [])

    def test_switching_away_from_relay_stays_drifted(self):
        self._sub(r'^model_provider\s*=\s*"[^"]*"', 'model_provider = "openai"')
        self.assertEqual(integration_status(self.settings), STATUS_DRIFTED)
        self.assertIn("model_provider", integration_conflicts(self.settings))

    def test_changing_provider_table_stays_drifted(self):
        self._sub(r'"http://127\.0\.0\.1:\d+/v1"', '"https://example.invalid/v1"')
        self.assertEqual(integration_status(self.settings), STATUS_DRIFTED)
        self.assertIn(f"model_providers.{PROVIDER_ID}",
                      integration_conflicts(self.settings))


if __name__ == "__main__":
    unittest.main()
