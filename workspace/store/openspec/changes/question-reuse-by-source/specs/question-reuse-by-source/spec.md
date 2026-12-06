# question-reuse-by-source Specification

## Purpose

题目随文档沉淀：同一 checksum 文档导入新训练时可复用已生成题库，出题成本不随
训练数线性增长；练习进度仍按训练隔离。

## ADDED Requirements

### Requirement: 同源文档题库复用

向导或详情页为训练添加与既有题库同 checksum 的文档时，系统 SHALL 提示可复用该
文档已生成的题目，并提供「复用 / 重新出题」选择（默认值实施前拍板）。复用的题目
MUST 按训练隔离练习进度（计数/冷却/状态）。

#### Scenario: 复用已生成题目

- **WHEN** 训练 B 导入与训练 A checksum 相同的文档，A 名下该文档已生成 10 题
- **THEN** 用户可选择复用 10 题进入 B 的题库，无需重新出题

#### Scenario: 进度层隔离

- **WHEN** 用户在训练 B 练习一道复用题
- **THEN** 仅 B 的练习计数与冷却更新，A 的记录不变

### Requirement: 题目来源标注

复用进来的题目 SHALL 标注来源（复用自哪个训练/哪次生成），与本文档自生成题目
在题库总览中可区分。

#### Scenario: 来源标注

- **WHEN** 题库总览展示复用题
- **THEN** 该题行标注「复用自训练 X」，自生成题无此标注
