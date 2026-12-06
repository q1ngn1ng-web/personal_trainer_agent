# pregeneration-scope Specification

## Purpose

题目预生成按范围收紧：日常链路只生成当前窗口（今天及逾期）或当前场次的题目，
后续场次等滚动重组定型后再出——省 token 且让错题回炉真正进入后续题面。

## ADDED Requirements

### Requirement: 预生成范围三档

预生成 SHALL 支持三档范围：`all`（全部未生成轮次）/ `due`（今天及逾期）/
`round`（指定场次）。`POST /questions/pregenerate` 端点默认 MUST 保持 `all`
（既有契约）；`/api/today` 的后台早早生成 MUST 走 `due`；详情页手动按钮 SHALL
走 `round`（当前选中场次）。预生成 MUST 幂等（只补空题项）。

#### Scenario: 早早生成只补当前窗口

- **WHEN** 训练有 4 场未出题（第 1 场今天到期，第 2-4 场在未来）
- **THEN** /api/today 触发后仅第 1 场的题目被生成

#### Scenario: 手动按场次生成

- **WHEN** 用户在详情页对第 2 场点「生成本场题目」
- **THEN** 仅第 2 场的空题项被生成

#### Scenario: 显式全量保持可用

- **WHEN** 端点以默认参数调用
- **THEN** 行为与既有全量口径一致（未生成轮次全部计入）

### Requirement: 预生成守卫按属主配置解析

预生成的模型可用性守卫 SHALL 按训练属主的三层配置解析（user > instance > env），
与实际调用的 key 同源；MUST NOT 仅凭 env 常量判定模型不可用。

#### Scenario: UI 配 key 的用户可预生成

- **WHEN** env 无 DEEPSEEK_API_KEY 但属主 user_settings 配置了 llm.api_key
- **THEN** 预生成正常执行（不返回 llm_unavailable）
