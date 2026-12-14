# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""Multi-channel routing with weighted selection and cooldowns.

一个逻辑模型配置（profile）可以挂多个上游渠道（base_url + key 组合）。
网关按权重在健康渠道间做加权随机选择；某渠道失败时进入冷却，冷却期内
不参与选择，到期自动恢复。全部渠道都在冷却时，选冷却最早结束的那家——
总得有人接电话。

无 channels 字段的旧 profile 视为单渠道：行为与历史版本逐字节一致，
所以这个模块对旧配置是零侵入的。
"""
from __future__ import annotations

import random
import threading
import time


# 渠道失败后的冷却秒数。60 秒是同类实现的常见量级：足够跨过一次上游抖动，
# 又不至于让一次 429 把渠道雪藏太久。
COOLDOWN_SECONDS = 60.0
# 渠道权重上限：防手滑写 99999 让加权随机退化成「永远第一家」。
MAX_WEIGHT = 100


def same_model_group(profile: dict, profiles) -> dict:
    """把同名模型的独立配置接成可整轮重放的渠道组。

    每个 profile 内部的 channels 语义保持不变；这里只补跨供应商这一层。
    Relay 会在切换后用新 profile 重新 prepare_request，因此允许 chat /
    responses 同名配置互为备用，不要求上游协议或密钥相同。
    官方原生直通是另一条身份路径，不参与第三方同名组。
    """
    if not isinstance(profile, dict) or profile.get("_native_passthrough"):
        return profile
    model = profile.get("model")
    if not isinstance(model, str) or not model:
        return profile
    members = [profile]
    for candidate in profiles or ():
        if (isinstance(candidate, dict) and candidate.get("id") != profile.get("id")
                and candidate.get("model") == model
                and not candidate.get("_native_passthrough")):
            members.append(candidate)
    if len(members) == 1:
        return profile
    grouped = dict(profile)
    grouped["_group_members"] = members
    return grouped


class ChannelRouter:
    """一个 profile 的渠道选择器；实例挂在 Gateway 上，随网关同生命周期。

    冷却状态只活在内存里：重启即视为全部健康。跨进程持久化冷却没有意义
    ——渠道的好坏的半衰期远短于一次重启间隔。
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._cooldown_until: dict[int, float] = {}  # channel index -> monotonic deadline
        # 仅探活成功才设置的显式首选，按模型隔离；故障冷却时自动让位。
        self._preferred: dict[str, tuple[str, int]] = {}

    # ------------------------------------------------------------- selection
    @staticmethod
    def channels_of(profile: dict) -> list[dict]:
        """profile 的渠道列表；无 channels 的旧 profile 折算成单渠道。"""
        members = profile.get("_group_members")
        if members:
            return [dict(channel, _owner=member, _owner_index=index)
                    for member in members
                    for index, channel in enumerate(ChannelRouter.channels_of(member))]
        channels = profile.get("channels")
        if not isinstance(channels, list) or not channels:
            return [{
                "base_url": profile.get("base_url", ""),
                "api_key": profile.get("api_key", ""),
                "weight": 1,
                "enabled": True,
                "label": "",
            }]
        return channels

    def select(self, profile: dict, *, exclude: set[tuple[str, int]] | None = None) -> tuple[dict, int]:
        """按权重挑一个健康渠道，返回（注入了该渠道连接信息的 profile 副本, 渠道序号）。

        全部健康渠道都在冷却时，选冷却最早结束的——宁可等，也不能没有上游。
        exclude 仅限当前请求；即使所有渠道都在冷却，也不回选本轮已失败的渠道。
        调用方拿到的是副本，改 base_url/api_key 不会污染配置存储。
        """
        channels = self.channels_of(profile)
        eligible: list[tuple[int, dict, int]] = []
        cooling: list[tuple[float, int, dict]] = []
        now = time.monotonic()
        with self._lock:
            for index, channel in enumerate(channels):
                if not channel.get("enabled", True):
                    continue
                owner = channel.get("_owner", profile)
                owner_index = channel.get("_owner_index", index)
                if exclude and (owner.get("id", ""), owner_index) in exclude:
                    continue
                deadline = self._cooldown_until.get((owner["id"], owner_index), self._cooldown_until.get(index, 0.0)) if owner.get("id") else self._cooldown_until.get(index, 0.0)
                if deadline <= now:
                    preferred = self._preferred.get(str(profile.get("model") or ""))
                    if channel.get("enabled", True) and preferred == (owner.get("id", ""), owner_index):
                        return (dict(owner, base_url=channel.get("base_url") or owner.get("base_url", ""),
                                     api_key=channel.get("api_key", "")),
                                channel.get("_owner_index", index))
                    eligible.append((index, channel, max(1, min(MAX_WEIGHT, int(channel.get("weight") or 1)))))
                else:
                    cooling.append((deadline, index, channel))
        if eligible:
            index, channel, weight = random.choices(
                [(i, c, w) for i, c, w in eligible], weights=[w for _i, _c, w in eligible])[0]
        elif cooling:
            cooling.sort()
            _deadline, index, channel = cooling[0]
        else:
            raise ValueError("没有启用的渠道。")
        owner = channel.get("_owner", profile)
        return dict(owner, base_url=channel.get("base_url") or owner.get("base_url", ""),
                    api_key=channel.get("api_key", "")), channel.get("_owner_index", index)

    # -------------------------------------------------------------- feedback
    def mark_failure(self, index: int, profile_id: str = "") -> float:
        """渠道失败：进入冷却。返回冷却剩余秒数（用于日志）。"""
        with self._lock:
            self._cooldown_until[(profile_id, index) if profile_id else index] = time.monotonic() + COOLDOWN_SECONDS
        return COOLDOWN_SECONDS

    def prefer(self, profile: dict, index: int) -> None:
        """探活成功后把原渠道置为首选，而不是仅加入随机候选。"""
        model = str(profile.get("model") or "")
        if model:
            with self._lock:
                self._preferred[model] = (profile.get("id", ""), index)

    def mark_success(self, index: int, profile_id: str = "") -> None:
        """渠道成功：清除冷却（若在）。"""
        with self._lock:
            self._cooldown_until.pop((profile_id, index) if profile_id else index, None)

    def cooling(self) -> dict[int, float]:
        """只读快照：仍在冷却中的渠道（UI/测试用）。"""
        now = time.monotonic()
        with self._lock:
            return {index: deadline for index, deadline in self._cooldown_until.items()
                    if deadline > now}
