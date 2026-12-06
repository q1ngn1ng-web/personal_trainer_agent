# 2026-11-29 · 「我的」页环境配置：LLM/MinerU 运行时接入（runtime-model-config）

> 类型：feat ｜ 对应 change：`runtime-model-config`（已实施）｜ 四项拍板 + 权限死局一项追加拍板

## 背景与拍板

用户诉求：前端没有填 MinerU key 的位置；希望接入更多模型/第三方 API（key、地址、
协议格式）。拍板：**DB 覆盖 > env 兜底**（调用时现读热生效，空配置行为逐字节不变）、
**OpenAI 兼容+厂商预设下拉**（真多协议后置）、**MinerU 凭据+模型+显式开关+真实测活**
（1 页探针 PDF 走完整链路 60s）、**同会话实施**。

## 实施

- `src/services/runtime_config_service.py`：键白名单/校验（base_url ^https?://、
  model_version∈{vlm,pipeline}、enabled true/false）/解析（db>env）/打码视图/
  空串清除覆盖。
- `src/llm/client.py`：模块常量保留为 env 快照，`_call_api`/`model_for`/审计载荷
  改走 `resolved_llm()`（懒加载防 services 初始化环）；`answer_service` 判分缓存键
  改用 `default_model()`（DB 未覆盖时键不变，覆盖换模型自动失效重判=grading_cache
  既有语义）。
- `src/services/mineru_client.py`：`is_enabled()`/凭据走运行时配置；
  `probe_connection()`（程序化构造 1 页最小合法 PDF 含 xref，poll 60s）。
- 端点：`GET/PUT /api/runtime-config`、`POST /api/runtime-config/mineru/test`；
  `_require_config_manager` 门禁。
- 前端 MeView「环境配置」卡：预设（DeepSeek/Kimi/GLM/百炼/OpenAI/OpenRouter/自定义）、
  key 打码（留空=不修改）、来源徽章（db/env）、MinerU 开关+测活；**可见性以 GET
  成败为准**（前端不复刻角色推断）。

## 权限死局与追加拍板（重要）

首版门禁「个人模式或管理员」把 **q1ng 挡在 403**：org 1 是个人时代默认组织，
org_admin/admin 位被 2026-09-21 的**演示种子账号**（admin@company.com 等）占用，
q1ng 是 member，产品内升级机制需要 org_admin——死局。两步解：

1. **引导期规则**（design D3）：组织内无任何 active 管理员时 member 放行；
   一旦有管理员即收回。
2. **数据修正迁移**（用户拍板）：`migrate:memberships:seed_role_fix`——`@company.com`
   演示账号降 member、q1ng 升 org_admin。幂等键控在「演示账号占位」异常本身
   （全新库 `migrate()==[]` 不破，test_plan/mastery 幂等套件过）；种子邮箱仅存在
   于线上库（tests/src/scripts 无引用）。已在线上库执行：演示账号全部 member、
   q1ng=org_admin（成员管理/环境配置/邀请全部解锁）。

## 验证

- `tests/test_runtime_config.py` 15 用例：env 兜底逐字段一致、DB 覆盖热生效
  （default_model/model_for）、清空回落、校验四拒、MinerU 开关三态、打码（明文不
  在视图 repr）、端点 roundtrip/400/401、member 403+引导期放行、探针失败原因、
  探针 PDF 合法；
- 全量 **464 passed**（唯一失败=基线内 renderer 项）；build 3.70s；服务重启 health ok；
  q1ng GET /api/runtime-config 200（打码视图：env key hint=3b36，MinerU 未配置）；
- 浏览器实测（playwright）：卡片渲染完整、q1ng 徽章=组织管理员、kimi 预设回填
  `https://api.moonshot.cn/v1`+`moonshot-v1-8k`、console 零错误。

## 纪律备注

- 后台全量两次在改代码途中启动（结果作废）——教训：**后台全量必须在最后一批代码
  改动 commit 前启动**，中途改码即停掉重跑；
- 联动申报：判分缓存键的模型名来源变化（grading_cache 语义保持）；迁移是数据策略
  变更（演示账号降级）已单独拍板并在此申报。
