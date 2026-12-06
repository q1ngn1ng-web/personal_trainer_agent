# question-source-trace Specification

## Purpose

把题目已有的切片回指（question_bank/plan_items.source_chunk_ids）打通到展示层：
题库与作答界面可见「题目出自哪份文档的哪个小节」，并可查看切片原文。

## ADDED Requirements

### Requirement: 题库来源可见

题库总览与计划项载荷 SHALL 附带每题/每项的来源归属（文档标题 + 标题路径，来自
既有 source_chunk_ids 回指的聚合查询）；回指为空时 SHALL 标记为无回指，
MUST NOT 编造来源。前端 SHALL 在题库总览行内展示出处标识。

#### Scenario: 有回指的题目显示出处

- **WHEN** 某题的 source_chunk_ids 指向文档 A 的两个切片
- **THEN** 题库总览该题行展示「文档 A · 标题路径」

#### Scenario: 无回指诚实显示

- **WHEN** 某题 source_chunk_ids 为空（锚定未命中）
- **THEN** 该题显示「无切片回指」提示，不显示编造的文档名

### Requirement: 切片原文查看端点

系统 SHALL 提供 `GET /api/chunks?ids=…`：返回切片原文、标题路径与所属文档标题；
MUST 按 chunk→source→training 的可见性过滤，不可见训练的切片 MUST 拒绝
（403）或从结果中剔除。

#### Scenario: 查看出处弹层

- **WHEN** 用户点击题库总览某题的出处 chip
- **THEN** 弹层展示该题回指切片的原文与所属文档

#### Scenario: 不可见切片拒绝

- **WHEN** 用户请求不属于自己可见训练的切片 id
- **THEN** 返回 403 或该切片被剔除，不泄露原文
