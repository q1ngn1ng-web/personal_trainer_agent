# ingest-progress-gate Specification

## Purpose

让新建训练向导在「资料来源 → 理解探测」之间具备读取进度可见性与就绪门禁：
全部资料读取完毕（到终态）才允许探测出题，出题只基于已就绪资料，且探测前
能看到从资料抽取的知识点清单。

## ADDED Requirements

### Requirement: 探测出题前资料必须全部读取完毕

向导的探测出题 SHALL 受双层门禁约束：存在启用且 `parse_status='pending'` 的资料时，
前端 MUST 禁用进入探测的入口，服务端 `POST /api/wizard/{training_id}/probe` MUST
返回 409 并在 detail 中列出仍在读取的资料；全部资料到达终态后门禁放行。
解析失败（failed）或格式不支持（unsupported）的资料 MUST NOT 阻塞探测，
但 SHALL 显式提示该资料不参与出题。门禁放行仍要求至少一份
「启用 + 解析成功 + 有切片」的资料（既有口径）。

#### Scenario: 存在待读资料时探测被拒

- **WHEN** 训练下有一份启用资料的 parse_status 为 pending，用户请求探测出题
- **THEN** 服务端返回 409，detail 含仍在读取的资料标题清单
- **THEN** 前端探测入口为禁用态并提示等待读取完成

#### Scenario: 全部终态后放行（含失败资料）

- **WHEN** 全部资料到达终态（ok / failed / unsupported），其中一份 failed、
  另一份 ok 且有切片
- **THEN** 探测出题放行，题目只基于就绪资料的知识点
- **THEN** 界面提示 failed 资料不参与出题

#### Scenario: 全无就绪资料仍拒绝

- **WHEN** 全部资料终态但没有任何「ok 且有切片」的资料
- **THEN** 探测出题仍返回 400（没有可用的资料切片，无法出题）

### Requirement: 资料读取进度查询端点

系统 SHALL 提供 `GET /api/wizard/{training_id}/ingest-progress`：逐份返回资料的
parse_status、chunk_count（知识点数）、parse_error 与 enabled，并聚合返回
总数、已完成数、待读数、失败数、`all_settled`（是否全部终态）与 `can_probe`
（是否可探测）。聚合口径 MUST 由服务端计算，与逐份状态同源。
不可见训练 MUST 拒绝访问。

#### Scenario: 聚合口径与逐份状态一致

- **WHEN** 训练下有 2 份 ok（有切片）、1 份 pending、1 份 failed
- **THEN** 响应 total=4、待读=1、失败=1、all_settled=false、can_probe=false

#### Scenario: 不可见训练拒绝

- **WHEN** 用户请求不属于自己的训练的读取进度
- **THEN** 返回 403/404，不泄露资料清单

### Requirement: 前端自动轮询读取进度

向导资料来源步存在待读（pending）资料时，前端 SHALL 每 3 秒自动拉取读取进度并
展示「已完成 X/N 份」级别的反馈；全部到终态后 SHALL 自动停止轮询；
离开页面 MUST 清理定时器。手动刷新按钮保留。

#### Scenario: 轮询自动停止

- **WHEN** 最后一份 pending 资料转为终态
- **THEN** 前端停止轮询，逐份徽章与聚合进度更新为最终状态

#### Scenario: 恢复向导后继续轮询

- **WHEN** 用户在解析期间刷新页面并恢复向导进度
- **THEN** 仍有待读资料时轮询自动恢复

### Requirement: 探测前知识点清单可见

进入理解探测步后、出题前，系统 SHALL 提供知识点清单视图
（`GET /api/wizard/{training_id}/knowledge-points`）：去重后的标题路径、
每点的来源资料归属、以及总量与本次探测覆盖数（上限 8）。
覆盖数小于总量时 MUST 显式告知截断。清单 MUST 与探测出题的数据源同口径
（`build_knowledge_points`）。

#### Scenario: 展示清单与截断告知

- **WHEN** 资料共切出 15 个去重知识点，用户进入探测步
- **THEN** 清单展示前 8 个（标题路径 + 来源资料），并告知「共 15 个知识点，本次探测覆盖前 8 个」

#### Scenario: 无就绪资料时清单为空

- **WHEN** 训练下没有任何就绪切片
- **THEN** 清单为空并提示先补资料
