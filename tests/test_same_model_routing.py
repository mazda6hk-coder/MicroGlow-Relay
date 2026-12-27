# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""同名模型路由边界：本配置健康优先，同名备选仅在无健康渠道或故障接续时启用。"""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
for item in (str(ROOT / "src"), str(ROOT / "tests")):
    if item not in sys.path:
        sys.path.insert(0, item)

from channels import ChannelRouter, same_model_group  # noqa: E402
from server import Gateway  # noqa: E402
from storage import ROUTER_MODEL, Settings  # noqa: E402
from test_router import MockSupplier, profile  # noqa: E402


def last_choice(population, weights=None, **_kwargs):
    """确定性随机桩：永远取候选池最后一个（若混入别家，测试立刻暴露）。"""
    return [population[-1]]


class SameModelRoutingBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.a0 = MockSupplier()
        self.a1 = MockSupplier()
        self.b = MockSupplier()
        for supplier in (self.a0, self.a1, self.b):
            self.addCleanup(supplier.close)
        self.settings = Settings(Path(self.temp.name))
        self.pa = self.settings.upsert(profile(
            base_url=self.a0.url + "/chat/completions",
            provider_name="A供应商", model="demo-model",
            channels=[
                {"label": "A主", "base_url": self.a0.url + "/chat/completions",
                 "weight": 1, "enabled": True},
                {"label": "A次", "base_url": self.a1.url + "/chat/completions",
                 "weight": 3, "enabled": True},
            ]), "key-a-main", channel_keys=["key-a0", "key-a1"])
        self.pb = self.settings.upsert(profile(
            base_url=self.b.url + "/chat/completions",
            provider_name="B供应商", model="demo-model"), "key-b")
        self.settings.select(self.pa["id"])
        self.gateway = Gateway(self.settings, with_telemetry=False,
                               load_activity=False, record_activity=True)
        self.gateway.start(0)
        self.addCleanup(self.gateway.stop)
        self.url = f"http://127.0.0.1:{self.gateway.port}/v1/responses"
        self.headers = {"Authorization": "Bearer " + self.settings.local_token()}

    def post(self, model=ROUTER_MODEL, stream=False):
        return httpx.post(self.url, headers=self.headers, timeout=20, trust_env=False,
                          json={"model": model, "input": "ping", "stream": stream})

    def a_total(self):
        return self.a0.connection_count + self.a1.connection_count

    def test_default_route_healthy_only_draws_own_channels_by_weight(self):
        """默认模型入口：健康 A 只在自己的两个渠道间按权重抽，B 不进候选池。"""
        seen_populations = []

        def recording_choices(population, weights=None):
            seen_populations.append(([item[0]["id"] for item in population], list(weights)))
            return [population[-1]]  # 永远偏向 A 的第二渠道，但绝不能跨到 B

        with patch("channels.random.choices", side_effect=recording_choices):
            for _ in range(12):
                response = self.post(ROUTER_MODEL)
                self.assertEqual(response.status_code, 200, response.text)

        self.assertEqual(len(seen_populations), 12)
        for ids, weights in seen_populations:
            self.assertEqual(ids, [self.pa["id"], self.pa["id"]])
            self.assertEqual(weights, [1, 3])
        self.assertEqual(self.b.connection_count, 0)
        self.assertEqual(self.a1.connection_count, 12)
        self.assertEqual(self.a0.connection_count, 0)
        # A 的两渠道各自携带自己的渠道密钥，B 全程未收到请求。

    def test_explicit_id_and_slug_and_selected_change_stay_on_target_supplier(self):
        """明确 profile ID、友好 slug、默认选中切换：健康时均不跨供应商。"""
        slug_a = self.settings.profile(self.pa["id"])["slug"]
        slug_b = self.settings.profile(self.pb["id"])["slug"]
        self.assertNotEqual(slug_a, slug_b, "同名 profile 的 slug 应带尾缀区分")

        with patch("channels.random.choices", side_effect=last_choice):
            for model in (self.pa["id"], slug_a):
                for _ in range(5):
                    response = self.post(model)
                    self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(self.b.connection_count, 0)

            # Relay 默认选中 B 时，默认入口只去 B；显式 A 的 ID/slug 仍只去 A。
            self.settings.select(self.pb["id"])
            for _ in range(4):
                self.assertEqual(self.post(ROUTER_MODEL).status_code, 200)
            self.assertEqual(self.b.connection_count, 4)
            self.assertEqual(self.a_total(), 10)

            for _ in range(3):
                self.assertEqual(self.post(self.pa["id"]).status_code, 200)
            self.assertEqual(self.a_total(), 13)
            self.assertEqual(self.b.connection_count, 4)

            for _ in range(2):
                self.assertEqual(self.post(slug_b).status_code, 200)
            self.assertEqual(self.b.connection_count, 6)

    def test_own_other_healthy_channel_used_before_peer_and_when_cooled_uses_peer(self):
        """本供应商有其它健康渠道先用它们；本供应商全部冷却后才去同名备选。"""
        router = self.gateway.channel_router
        router.mark_failure(0, self.pa["id"])  # A 的渠道 0 冷却，渠道 1 仍健康
        completed = threading.Event()
        self.gateway.subscribe(lambda event: completed.set() if "request_result" in event else None)
        with patch("channels.random.choices", side_effect=last_choice):
            for _ in range(3):
                completed.clear()
                self.assertEqual(self.post(self.pa["id"]).status_code, 200)
                self.assertTrue(completed.wait(5), "渠道成功状态应在设置下一轮冷却前写回")
        self.assertEqual(self.a1.connection_count, 3)
        self.assertEqual(self.a0.connection_count, 0)
        self.assertEqual(self.b.connection_count, 0, "A 还有健康渠道时不能去 B")

        # A 的渠道 1 也冷却 → A 已无可用健康渠道，后续请求走 B。
        router.mark_failure(1, self.pa["id"])
        before_a = self.a_total()
        response = self.post(ROUTER_MODEL)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.a_total(), before_a)
        self.assertEqual(self.b.connection_count, 1)
        self.assertEqual(self.b.requests[0]["model"], "demo-model")

    def test_disabled_channel_never_selected_and_peer_used_only_when_none_enabled(self):
        """禁用渠道不参与抽签；A 全禁用而 B 启用时才用 B，A 全禁用无同名备选则报错。"""
        disabled_a = self.settings.upsert(dict(self.pa, channels=[
            {"label": "A0", "base_url": self.a0.url + "/chat/completions", "weight": 5, "enabled": False},
            {"label": "A1", "base_url": self.a1.url + "/chat/completions", "weight": 5, "enabled": True},
        ]), "key-a-main", channel_keys=["key-a0", "key-a1"])
        self.assertEqual(disabled_a["id"], self.pa["id"])
        with patch("channels.random.choices", side_effect=last_choice):
            self.assertEqual(self.post(self.pa["id"]).status_code, 200)
        self.assertEqual(self.a0.connection_count, 0)
        self.assertEqual(self.a1.connection_count, 1)
        self.assertEqual(self.b.connection_count, 0)

        self.settings.upsert(dict(self.pa, channels=[
            {"label": "A0", "base_url": self.a0.url + "/chat/completions", "weight": 5, "enabled": False},
            {"label": "A1", "base_url": self.a1.url + "/chat/completions", "weight": 5, "enabled": False},
        ]), "key-a-main", channel_keys=["key-a0", "key-a1"])
        self.assertEqual(self.post(self.pa["id"]).status_code, 200)
        self.assertEqual(self.b.connection_count, 1)
        self.assertEqual(self.a_total(), 1)

    def test_inflight_failure_prefers_other_own_channel_and_preserves_logs(self):
        """本轮故障时：先用本供应商另一健康渠道，不跨到 B；日志与冷却口径保持原样。"""
        self.a0.status = 429
        self.a0.retry_after = "120"
        self.enterContext(patch.object(self.gateway, "recover_channels"))
        calls = []

        def own_first(population, weights=None):
            calls.append([item[0]["id"] for item in population])
            return [population[0]]

        with patch("channels.random.choices", side_effect=own_first):
            response = self.post(self.pa["id"])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.a0.connection_count, 1)
        self.assertEqual(self.a1.connection_count, 1)
        self.assertEqual(self.b.connection_count, 0, "A 还有健康渠道 1，本轮接续必须先于 B")
        self.assertIn((self.pa["id"], 0), self.gateway.channel_router.cooling())
        messages = [e["message"] for e in self.gateway.recent_events()]
        self.assertIn("A供应商的渠道 1 异常，已切换至渠道 2 接续任务。", messages)
        # 首轮抽签候选只有 A 的两个渠道。
        self.assertEqual(calls[0], [self.pa["id"], self.pa["id"]])

    def test_cross_provider_failover_replays_and_probe_prefer_never_steals_other_profile(self):
        """真实跨供应商故障接续 + 真实本机探活：A 探活成功只给 A 首选，显式选 B 仍打 B。"""
        # A 把上面多通道配置改成单通道，方便断言供应商归属。
        self.settings.upsert(profile(
            base_url=self.a0.url + "/chat/completions", id=self.pa["id"],
            provider_name="A供应商", model="demo-model"), "key-a-main")
        self.a0.status_sequence = [429]
        self.a0.retry_after = "120"
        before_b = self.b.connection_count

        response = self.post(ROUTER_MODEL)  # 默认入口：A 429 → B 整轮接续 → 后台真实探活 A
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.b.connection_count, before_b + 1)

        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if not self.gateway.channel_router.cooling() and self.gateway.channel_router._preferred:
                break
            time.sleep(0.05)
        self.assertFalse(self.gateway.channel_router.cooling(), "A 已恢复，真实探活应解除冷却")
        self.assertEqual(self.gateway.channel_router._preferred, {self.pa["id"]: 0})
        self.assertEqual(self.a0.connection_count, 2, "A 应收到本轮请求和一次探活")

        # A 的探活已结束。现在显式请求 B（ID 与 slug）以及默认入口选中 B，都不得被 A 的首选抢走。
        a_after_probe, b_after_probe = self.a_total(), self.b.connection_count
        self.a0.retry_after = ""
        for _ in range(3):
            self.assertEqual(self.post(self.pb["id"]).status_code, 200)
        self.assertEqual(self.b.connection_count - b_after_probe, 3)
        self.assertEqual(self.a_total() - a_after_probe, 0, "A 的探活首选不得覆盖显式请求 B")

        # 再把默认模型切到 B，默认入口也只去 B。
        self.settings.select(self.pb["id"])
        a_after_probe, b_after_probe = self.a_total(), self.b.connection_count
        for _ in range(3):
            self.assertEqual(self.post(ROUTER_MODEL).status_code, 200)
        self.assertEqual(self.b.connection_count - b_after_probe, 3)
        self.assertEqual(self.a_total() - a_after_probe, 0)

        # 反向同样成立：手动把 B 设为探活首选，显式请求 A 仍 100% 命中 A。
        self.gateway.channel_router.prefer(self.settings.profile(self.pb["id"]), 0)
        a_before, b_before = self.a_total(), self.b.connection_count
        for _ in range(4):
            self.assertEqual(self.post(self.pa["id"]).status_code, 200)
        self.assertEqual(self.a_total() - a_before, 4)
        self.assertEqual(self.b.connection_count - b_before, 0)

    def test_non_recoverable_400_does_not_fall_back_to_peer(self):
        self.a0.status = 400
        self.a1.status = 400
        response = self.post(self.pa["id"])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.b.connection_count, 0)

    def test_native_slug_entry_uses_target_third_party_first_then_same_model_fallback(self):
        """Codex 原生 slug 入口：命中第一个同名第三方配置，健康不去另一家，故障才互备。"""
        n1, n2 = MockSupplier(), MockSupplier()
        self.addCleanup(n1.close)
        self.addCleanup(n2.close)
        p1 = self.settings.upsert(profile(
            base_url=n1.url + "/chat/completions", provider_name="原生中转甲",
            model="gpt-6-astra"), "kn1")
        self.settings.upsert(profile(
            base_url=n2.url + "/chat/completions", provider_name="原生中转乙",
            model="gpt-6-astra"), "kn2")
        with patch("channels.random.choices", side_effect=last_choice):
            for _ in range(5):
                response = self.post("gpt-6-astra")
                self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(n1.connection_count, 5)
        self.assertEqual(n2.connection_count, 0, "原生 slug 命中甲后，健康时不得去同名乙")

        n1.status = 429
        n1.retry_after = "120"
        self.enterContext(patch.object(self.gateway, "recover_channels"))
        with patch("channels.random.choices", side_effect=last_choice):
            response = self.post("gpt-6-astra")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(n1.connection_count, 6)
        self.assertEqual(n2.connection_count, 1)
        self.assertEqual(p1["id"] and self.settings.selected()["id"], self.pa["id"])


class ScopedPreferenceUnitTests(unittest.TestCase):
    def test_prefer_is_keyed_by_profile_id_and_cooling_keys_scoped(self):
        router = ChannelRouter()
        first = dict(id="model-a", model="same", provider_name="A",
                     base_url="http://a.invalid/v1/chat/completions")
        second = dict(id="model-b", model="same", provider_name="B",
                      base_url="http://b.invalid/v1/chat/completions")
        group_a = same_model_group(first, [first, second])
        group_b = same_model_group(second, [first, second])

        # A 探活成功设为首选：路由 B 时不生效；路由 A 时生效且优先于随机。
        router.prefer(first, 0)
        self.assertEqual(router.select(group_b)[0]["id"], "model-b")
        self.assertEqual(router.select(group_a)[0]["id"], "model-a")

        # B 冷却不影响 A 的冷却快照归属；A 的渠道 0 冷却时即便 A 是首选也让位给同组其它健康候选。
        router.mark_failure(0, "model-a")
        self.assertIn(("model-a", 0), router.cooling())
        self.assertNotIn(("model-b", 0), router.cooling())
        self.assertEqual(router.select(group_a)[0]["id"], "model-b")


if __name__ == "__main__":
    unittest.main()
