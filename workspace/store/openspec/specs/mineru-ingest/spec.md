# mineru-ingest Specification

## Purpose
TBD - created by archiving change mineru-ingest. Update Purpose after archive.

## Requirements

### Requirement: PDF/Word 经 MinerU 解析且默认关

配置了 MinerU 凭据时，PDF 与 docx 上传 SHALL 经 MinerU 云解析为 Markdown 后走既有
切片链路；未配置时 MUST 自动使用本地解析（行为与本 change 之前一致）。xlsx 与
文本类 MUST NOT 走 MinerU。

#### Scenario: 未配置凭据时行为不变

- **WHEN** 环境未配置 MINERU_API_TOKEN，用户上传 PDF
- **THEN** 使用本地解析器同步解析，结果与此前一致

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

### Requirement: 失败自动回落本地并显式标注

MinerU 解析失败时 SHALL 自动回落本地解析器，parse_error MUST 记录 MinerU 失败
原因；本地解析也失败时 SHALL 标记 failed 并记录两者原因。回落成功的结果 MUST
可被用户识别（非静默替换）。

#### Scenario: MinerU 失败回落本地成功

- **WHEN** MinerU 调用失败而本地解析成功
- **THEN** 资料状态为 ok、切片生成，parse_error 记录回落原因

### Requirement: xlsx 结构化解析不被替换

xlsx 上传 MUST 保持本地表头语义解析（题干/选项/正确答案→结构化题目），
MUST NOT 经 MinerU 转为普通 Markdown 表格。

#### Scenario: xlsx 不经 MinerU

- **WHEN** 配置了 MinerU 的用户上传 xlsx 题库
- **THEN** 走本地表头语义解析为结构化题目
- **THEN** 题目保持题干/选项/答案字段结构，MUST NOT 变成普通 Markdown 表格文本
