# source-slice-sanitize Specification

## Purpose

切片期确定性地剥离内联样式标签（font/span），让知识点标题路径、FTS 索引与
LLM 上下文不被导出工具的样式噪音污染；快照原文保留，代码块内容不动。

## ADDED Requirements

### Requirement: 切片期剥离内联样式标签

`split_markdown` SHALL 在切片前剥离代码围栏之外每行中的 `<font…>`、`</font>`、
`<span…>`、`</span>` 内联样式标签（保留内部文本）；标题行 MUST 先清洗再匹配，
使标题路径不含样式标签。围栏内（``` / ~~~ 之间）内容 MUST 一字不动。

#### Scenario: 标题路径干净

- **WHEN** 资料 md 的标题行为 `## <font style="...">COUNT(1)</font>`
- **THEN** 切片 heading_path 为 `… > COUNT(1)`，不含任何标签

#### Scenario: 正文标签被剥离且文本保留

- **WHEN** 正文行为 `<font style="...">1.</font> <font style="...">要点</font>`
- **THEN** 切片文本为 `1. 要点`（标签消失、文本与空白结构保留）

#### Scenario: 代码块内容不动

- **WHEN** 围栏内的代码行包含 `<font>` 标签
- **THEN** 切片文本原样保留该标签

### Requirement: 快照原文保留与清洗幂等

`snapshot_text` MUST 保留原始上传/粘贴内容（清洗只发生在切片产物层）。
清洗 MUST 幂等：对已清洗内容再次切片的结果与首次逐字节一致。
存量已切片来源 MUST NOT 被静默追溯重切。

#### Scenario: 快照与原文一致

- **WHEN** 用户粘贴含样式标签的资料并解析成功
- **THEN** sources.snapshot_text 与原文逐字节一致，切片文本已清洗

#### Scenario: 幂等

- **WHEN** 对已清洗的切片内容再次执行切片
- **THEN** 输出与首次切片逐字节一致
