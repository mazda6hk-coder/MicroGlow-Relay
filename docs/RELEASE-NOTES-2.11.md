# MicroGlow Relay 2.11

发布日期 2026-12-31

- 修复「Codex 接入」与「Claude 接入」开关自动关闭的问题：在 Codex 的模型选择器里换模型（或修改 Claude Code 的默认模型）不再被误判成接入失效。客户端写回的 model 属于会话级选择，不再计入接入指纹；改回原生或换到其他供应商依旧会被识别为接入失效并提示。
- 接入状态判定仍严格校验路由相关配置（model_provider、模型目录、供应商表与令牌）：配置真的被外部改写时，工作台开关与接入页仍会如实显示。

## English

- Fixed the Codex / Claude connection switches turning off by themselves: picking another model in the Codex model selector (or changing Claude Code's default model) is no longer misreported as a broken integration. The client-written model choice is a session-level setting and no longer part of the integration fingerprint; pointing the client back to native or another provider is still detected as drift.
- Integration status still strictly checks the routing-critical configuration (model_provider, model catalog, provider table and token), so a genuinely rewritten configuration still surfaces on the dashboard switch and clients page.
