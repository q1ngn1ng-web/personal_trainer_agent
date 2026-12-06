# runtime-model-config Specification

## Purpose

在「我的」页提供实例级运行时配置：LLM（OpenAI 兼容端点的 key/地址/模型）与
MinerU（凭据/模型/开关/测活），DB 覆盖优先、env 兜底、热生效。

## Requirements

### Requirement: 运行时配置解析与 env 兜底

LLM 与 MinerU 的接入参数 SHALL 按逐字段独立的三层解析：**用户覆盖（user_settings）
> 实例默认（app_settings）> env**；每次调用现读（改配置立即生效，MUST NOT 要求
重启）。全部层无覆盖时行为 MUST 与 env-only 口径逐字节一致。训练内的 LLM 调用
SHALL 按**训练属主**的用户配置解析（无 training_id 的调用回落实例默认/env）。
判分缓存键中的模型名 SHALL 取属主解析值。

#### Scenario: 空配置行为不变

- **WHEN** user_settings 与 app_settings 均无 llm.* 覆盖且 env 已配置
- **THEN** LLM 调用的 key/地址/模型与 env 常量一致，判分缓存键不变

#### Scenario: 覆盖热生效

- **WHEN** 任一层配置 llm.model=X 后发起 LLM 调用
- **THEN** 请求体 model=X，无需重启

#### Scenario: 用户覆盖优先于实例默认

- **WHEN** 实例默认 llm.model=instance-model，用户 U 自定义 llm.model=user-model，
  U 名下训练发起 LLM 调用
- **THEN** 请求体 model=user-model；未自定义的用户名下训练仍用 instance-model

#### Scenario: 训练调用按属主解析

- **WHEN** 用户 U 的训练触发后台题目预生成（无请求上下文）
- **THEN** 调用使用 U 的用户配置（如未设置则实例默认/env）

### Requirement: 配置读写端点与打码

系统 SHALL 提供配置读写端点：**实例默认层** `GET/PUT /api/runtime-config` 与
`POST /api/runtime-config/mineru/test` 的访问 MUST 限于登录且（个人模式或
admin/org_admin）；组织内 member 在其组织尚无任何 active 管理员时 SHALL 放行
（引导期规则），一旦组织存在管理员即 MUST 被拒（403）。GET 返回逐字段当前生效值
与来源（user/instance/env/none），key/token 类字段 MUST 打码（configured +
末 4 位 hint，MUST NOT 回传明文）；PUT 按白名单与值规则校验（base_url 合法、
model_version ∈ {vlm,pipeline}、enabled 布尔），空串=清除覆盖。

#### Scenario: key 不回传明文

- **WHEN** 已配置 llm.api_key=«secret-abcd1234» 且管理员拉取实例层配置
- **THEN** 响应中该字段只有 configured=true、hint=「1234」、来源为 instance/env

#### Scenario: 成员被拒

- **WHEN** 组织内 role=member 且组织已有 active 管理员的用户请求实例层配置
- **THEN** 返回 403

#### Scenario: 无管理员组织的引导期放行

- **WHEN** 组织内 role=member 且该组织没有任何 active 管理员的用户请求实例层配置
- **THEN** 放行（组织尚无人能管配置）

#### Scenario: 非法值拒绝

- **WHEN** PUT llm.base_url="not-a-url" 或 mineru.model_version="x"
- **THEN** 返回 400 并带原因

### Requirement: MinerU 显式开关与连接测试

`mineru.enabled` SHALL 支持显式开关（用户层与实例层同规则）：该层为 false 时即使
凭据齐备也 MUST NOT 启用；未设置时以更低层配置与「双凭据齐备即启用」口径判定。
上传端点 SHALL 按**上传者**的用户配置判定启用与凭据，后台摄取沿用上传者配置。
系统 SHALL 提供测活端点（实例层与个人层各一）：真实提交 1 页探针 PDF 走完整解析
链路（60s 上限），返回 ok 与失败原因。

#### Scenario: 显式关闭优先于凭据

- **WHEN** 凭据齐备但用户层 mineru.enabled=false，该用户上传 PDF
- **THEN** 走本地同步解析（与 MinerU 未配置时一致）

#### Scenario: 上传按上传者配置解析

- **WHEN** 用户 U 配置了自己的 MinerU 凭据并上传 PDF，用户 V 未配置
- **THEN** U 的上传走 U 的凭据，V 的上传走实例默认/env

#### Scenario: 测活暴露坏凭据

- **WHEN** token 无效时执行测活（实例层或个人层）
- **THEN** 返回 ok=false 且 detail 含 MinerU 返回的失败原因

### Requirement: 个人配置端点（全员可用）

系统 SHALL 提供 `GET/PUT /api/my/runtime-config` 与
`POST /api/my/runtime-config/mineru/test`：任何登录用户（不受组织角色限制）
SHALL 可读写自己的 user_settings 并测活自己的 MinerU 配置。打码与校验规则与
实例层一致，来源标记为 user。

#### Scenario: 普通成员可配自己的模型

- **WHEN** 组织内 role=member 的用户 GET/PUT /api/my/runtime-config
- **THEN** 返回 200，保存后其名下训练的 LLM 调用使用其配置

#### Scenario: 个人 key 不回传明文

- **WHEN** 用户配置自己的 llm.api_key=«secret-abcd1234» 后拉取个人配置
- **THEN** 响应中该字段只有 configured=true、hint=「1234」、source=user

### Requirement: 「我的」页个人接入卡与排版

「我的」页 SHALL 为**每个登录用户**提供「模型接入」个人卡（厂商预设、key/地址/
模型、MinerU 凭据/模型/开关/测活），并以「实例默认（管理员）」卡承载管理员兜底
配置（沿用既有门禁）。表单 SHALL 采用 label 左置网格与受控输入宽度，
来源徽章标明生效层。

#### Scenario: 成员在「我的」页自助配置

- **WHEN** 普通成员打开「我的」页
- **THEN** 可见并可编辑自己的模型接入卡，保存后立即生效于其名下训练

#### Scenario: 管理员看到实例默认卡

- **WHEN** 管理员打开「我的」页
- **THEN** 额外可见「实例默认（管理员）」卡，未自定义用户的兜底来源
