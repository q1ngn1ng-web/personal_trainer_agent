# runtime-model-config Specification

## Purpose

在「我的」页提供实例级运行时配置：LLM（OpenAI 兼容端点的 key/地址/模型）与
MinerU（凭据/模型/开关/测活），DB 覆盖优先、env 兜底、热生效。

## ADDED Requirements

### Requirement: 运行时配置解析与 env 兜底

LLM 与 MinerU 的接入参数 SHALL 以 `app_settings` 覆盖值优先、env 兜底；每次调用
现读（改配置立即生效，MUST NOT 要求重启）。DB 无覆盖时行为 MUST 与既有 env-only
口径逐字节一致。判分缓存键中的模型名 SHALL 取运行时解析值。

#### Scenario: 空配置行为不变

- **WHEN** app_settings 无任何 llm.* 覆盖且 env 已配置
- **THEN** LLM 调用的 key/地址/模型与 env 常量一致，判分缓存键不变

#### Scenario: 覆盖热生效

- **WHEN** DB 配置 llm.model=X 后发起 LLM 调用
- **THEN** 请求体 model=X，无需重启

### Requirement: 配置读写端点与打码

系统 SHALL 提供 `GET/PUT /api/runtime-config`：GET 返回逐字段当前值与来源
（db/env），key/token 类字段 MUST 打码（configured + 末 4 位 hint，MUST NOT 回传
明文）；PUT 按白名单与值规则校验（base_url 合法、model_version ∈ {vlm,pipeline}、
enabled 布尔），空串=清除覆盖。访问 MUST 限于登录且（个人模式或 admin/org_admin）；
组织内 member 在其组织尚无任何 active 管理员时 SHALL 放行（引导期规则，否则配置
入口死局），一旦组织存在管理员即 MUST 被拒（403）。

#### Scenario: key 不回传明文

- **WHEN** DB 已配置 llm.api_key=«secret-abcd1234» 且管理员拉取配置
- **THEN** 响应中该字段只有 configured=true、hint=「1234」、source=db

#### Scenario: 成员被拒

- **WHEN** 组织内 role=member 且组织已有 active 管理员的用户请求读写运行时配置
- **THEN** 返回 403

#### Scenario: 无管理员组织的引导期放行

- **WHEN** 组织内 role=member 且该组织没有任何 active 管理员的用户请求读写
- **THEN** 放行（组织尚无人能管配置）

#### Scenario: 非法值拒绝

- **WHEN** PUT llm.base_url="not-a-url" 或 mineru.model_version="x"
- **THEN** 返回 400 并带原因

### Requirement: MinerU 显式开关与连接测试

`mineru.enabled` SHALL 支持显式开关：false 时即使凭据齐备也 MUST NOT 启用；
未设置时维持既有「双凭据齐备即启用」口径。系统 SHALL 提供测活端点
（`POST /api/runtime-config/mineru/test`）：真实提交 1 页探针 PDF 走完整解析链路
（60s 上限），返回 ok 与失败原因。

#### Scenario: 显式关闭优先于凭据

- **WHEN** 凭据齐备但 mineru.enabled=false，用户上传 PDF
- **THEN** 走本地同步解析（与 MinerU 未配置时一致）

#### Scenario: 测活暴露坏凭据

- **WHEN** token 无效时执行测活
- **THEN** 返回 ok=false 且 detail 含 MinerU 返回的失败原因
