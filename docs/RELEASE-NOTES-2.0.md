# MicroGlow Relay 2.0

发布日期 2026-12-28

- 日志页新增「波动化解」。点击工作台的化解次数查看当天明细，点击用量日志的次数查看所选日期范围内的明细。
- 精简同名模型的跨供应商切换提示，直接显示异常供应商和接续供应商。
- 重排用量统计和实时日志。最近请求显示实际供应商，客户端接入开关同步显示接入状态。
- 改进上游重试、请求统计和退出流程。修复 Linux 启动、用户数据目录和桌面自启动。

## English

- Open the resolved disruption count to see recovery history for the selected dates, with the model, failure category, providers and duration.
- Channel-switch messages identify the failed and receiving providers.
- The updated Logs page and recent requests list make usage, providers and request statuses easier to scan.
- This release improves retries, request accounting and shutdown, and restores Linux startup, user data paths and desktop autostart.
