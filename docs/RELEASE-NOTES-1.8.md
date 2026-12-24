# MicroGlow Relay 1.8 — 发布说明

日期：2026-12-24

## 本版修复

1.7 引入的「同名模型跨供应商同名渠道组」存在一处密钥丢失缺陷：

- `_group_profile()` 用 `settings.profiles()`（public 视图，`secret` /
  `channel_secrets` 已被剥掉）组装同名模型的其它供应商渠道；
- 这些 peer 渠道没有 `api_key`，请求发出去时连 `Authorization` 头都不带；
- 上游返回 401（例如 `API key is required in Authorization header` /
  `API 密钥无效`），Codex 侧表现为 `unexpected status 401 Unauthorized`。

1.8 改为按同模型条件用 `settings.profile(id, include_key=True)` 载入 peers，
与旧 `microglow-relay` 路由分支的取法一致。现在每个 peer 各自带上自己的 key。

## 影响范围

- 仅当 Relay 里存在**同名模型的多家供应商配置**时才会走到（如 `glm-5.3`、
  `deepseek-v4.1-flash-1214`、`glm-5.3-flash` 等组）。
- 单一供应商、同名唯一的配置不受影响。

## 验证

- 新增 `tests/test_failover_replay.py::SameModelKeyTests`：
  两把不同的 key、同名模型，强制把请求路由到 peer，断言 peer 收到的是
  它自己的 `Bearer` key。
- 既有 `test_failover_replay` 5 条全部通过。
- Windows EXE + Setup、Linux x64 单文件 + deb 重新构建，带冒烟。

## 附件

- `MicroGlow-Relay-1.8.exe`（Windows 单文件）
- `MicroGlow-Relay-1.8-Setup.exe`（Windows 安装包）
- `MicroGlow-Relay-1.8-linux-x64`（Linux 单文件）
- `microglow-relay_1.8_amd64.deb`（Debian/Ubuntu 包）
- `update.json` / `SHA256SUMS.txt`
