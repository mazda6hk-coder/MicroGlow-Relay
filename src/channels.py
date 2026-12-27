# Copyright (c) 2026 Zhengzhou Weiguang Intelligent Technology Center
# SPDX-License-Identifier: Apache-2.0
"""Multi-channel routing with weighted selection and cooldowns.

一个逻辑模型配置（profile）可以挂多个上游渠道（base_url + key 组合）。
网关优先按权重在**该配置自身**的健康启用渠道间随机选择；同名模型的其它供应商
配置只是备选，只有本配置无可用健康渠道（冷却/禁用/本轮已排除）时才参与选择。
某渠道失败时进入冷却，冷却期内不参与选择，到期自动恢复。全部候选都在冷却时，
选冷却最早结束的那家——总得有人接电话。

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
    """把同名模型的独立配置接成**备用**候选（自身在前，同名备选在后）。

    每个 profile 内部的 channels 语义保持不变；这里只补跨供应商这一层。
    Relay 会在切换后用新 profile 重新 prepare_request，因此允许 chat /
    responses 同名配置互为备用，不要求上游协议或密钥相同。
    同名备选只在自身无可用健康渠道或本轮发生可接续故障时启用，
    不参与本配置健康渠道的首轮加权抽签。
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
        self._cooldown_until: dict = {}  # (profile_id, channel index) -> monotonic deadline
        # 仅探活成功才设置的显式首选，按 profile id 隔离；只在路由该配置自身时生效，
        # 故障冷却时自动让位，绝不跨供应商抢占另一家同名配置。
        self._preferred: dict[str, int] = {}

    # ------------------------------------------------------------- selection
    @staticmethod
    def _member_channels(member: dict) -> list[dict]:
        channels = member.get("channels")
        if not isinstance(channels, list) or not channels:
            return [{
                "base_url": member.get("base_url", ""),
                "api_key": member.get("api_key", ""),
                "weight": 1,
                "enabled": True,
                "label": "",
            }]
        return channels

    @classmethod
    def channels_of(cls, profile: dict) -> list[dict]:
        """路由快照里的全部渠道（自身在前、同名备选在后）；无 channels 折算单渠道。"""
        members = profile.get("_group_members")
        if members:
            return [dict(channel, _owner=member, _owner_index=index)
                    for member in members
                    for index, channel in enumerate(cls._member_channels(member))]
        return cls._member_channels(profile)

    @staticmethod
    def _result(owner: dict, channel: dict, owner_index: int) -> tuple[dict, int]:
        return (dict(owner, base_url=channel.get("base_url") or owner.get("base_url", ""),
                     api_key=channel.get("api_key", "")), owner_index)

    def select(self, profile: dict, *, exclude: set[tuple[str, int]] | None = None) -> tuple[dict, int]:
        """按权重挑健康渠道，自身配置严格优先于同名备选配置。

        顺序：本配置健康启用渠道（含本配置的探活首选）→ 同名备选的健康启用渠道
        → 全部候选均在冷却时，选冷却最早结束且未被 exclude 的启用渠道。
        exclude 仅限当前请求；即使所有渠道都在冷却，也不回选本轮已失败的渠道。
        调用方拿到的是副本，改 base_url/api_key 不会污染配置存储。
        """
        members = profile.get("_group_members") or [profile]
        own_eligible: list[tuple[dict, dict, int]] = []
        peer_eligible: list[tuple[dict, dict, int]] = []
        cooling: list[tuple[float, int, dict, dict, int]] = []
        now = time.monotonic()
        with self._lock:
            flat_index = 0
            for member_pos, member in enumerate(members):
                is_own = member_pos == 0
                owner = profile if is_own else member
                owner_id = str(owner.get("id") or "")
                for owner_index, channel in enumerate(self._member_channels(member)):
                    current_flat = flat_index
                    flat_index += 1
                    if not channel.get("enabled", True):
                        continue
                    if exclude and (owner_id, owner_index) in exclude:
                        continue
                    deadline = self._cooldown_until.get(
                        (owner_id, owner_index), self._cooldown_until.get(current_flat, 0.0))
                    if deadline <= now:
                        if is_own and self._preferred.get(owner_id) == owner_index:
                            return self._result(owner, channel, owner_index)
                        (own_eligible if is_own else peer_eligible).append(
                            (owner, channel, owner_index))
                    else:
                        cooling.append((deadline, current_flat, owner, channel, owner_index))
        pool = own_eligible or peer_eligible
        if pool:
            owner, channel, owner_index = random.choices(
                pool, weights=[max(1, min(MAX_WEIGHT, int(item[1].get("weight") or 1)))
                               for item in pool])[0]
            return self._result(owner, channel, owner_index)
        if cooling:
            cooling.sort(key=lambda item: (item[0], item[1]))
            _deadline, _flat, owner, channel, owner_index = cooling[0]
            return self._result(owner, channel, owner_index)
        raise ValueError("没有启用的渠道。")

    # -------------------------------------------------------------- feedback
    def mark_failure(self, index: int, profile_id: str = "") -> float:
        """渠道失败：进入冷却。返回冷却剩余秒数（用于日志）。"""
        with self._lock:
            self._cooldown_until[(profile_id, index) if profile_id else index] = time.monotonic() + COOLDOWN_SECONDS
        return COOLDOWN_SECONDS

    def prefer(self, profile: dict, index: int) -> None:
        """探活成功后把该配置的原渠道置为首选；只影响该 profile 自身的路由。"""
        profile_id = str(profile.get("id") or "")
        if profile_id:
            with self._lock:
                self._preferred[profile_id] = index

    def mark_success(self, index: int, profile_id: str = "") -> None:
        """渠道成功：清除冷却（若在）。"""
        with self._lock:
            self._cooldown_until.pop((profile_id, index) if profile_id else index, None)

    def cooling(self) -> dict:
        """只读快照：仍在冷却中的渠道（UI/测试用）。"""
        now = time.monotonic()
        with self._lock:
            return {index: deadline for index, deadline in self._cooldown_until.items()
                    if deadline > now}
