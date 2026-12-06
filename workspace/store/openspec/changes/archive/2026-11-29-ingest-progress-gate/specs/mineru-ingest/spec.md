# mineru-ingest Specification

## MODIFIED Requirements

### Requirement: 异步解析与状态可见

MinerU 解析 SHALL 在后台任务执行：上传请求立即返回 pending 状态；完成后状态转为
ok 或 failed；界面 SHALL 自动轮询展示「解析中」与读取进度，全部资料到终态后停止
轮询（手动刷新保留）。探测出题的门禁由 capability `ingest-progress-gate` 承载：
全部资料到终态且至少一份就绪方可探测（取代本 capability 早期
「解析成功且有切片」的单份口径）。

#### Scenario: 上传立即返回解析中

- **WHEN** 配置了 MinerU 的用户上传 PDF
- **THEN** 响应立即返回 parse_status=pending，随后后台完成解析并生成切片

#### Scenario: 解析期间前端自动反馈

- **WHEN** 上传返回 pending 后用户停留在向导资料来源步
- **THEN** 前端每 3 秒拉取读取进度，展示「已完成 X/N 份」，无需手动刷新
