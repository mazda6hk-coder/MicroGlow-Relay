# MicroGlow Relay 2.1

发布日期 2026-12-28

- 修复多家供应商提供同名模型时，健康请求偶尔发到其他供应商的问题。请求优先使用所选供应商的健康渠道。所选供应商没有健康且可用的渠道时，同名模型可接续任务。
- 恢复探活成功后，优先级仅对该供应商配置生效。显式请求其他供应商时，仍优先使用指定供应商。

## English

- Fixed requests occasionally reaching another provider that offers an identically named model. Requests use the selected provider's healthy channels first, with same-name backup routes available when the selected provider has no healthy eligible channel.
- Successful recovery probes restore channel preference within the probed provider configuration and preserve explicit requests to other providers.
