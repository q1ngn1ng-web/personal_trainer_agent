# runtime-model-config · 「我的」页环境配置：LLM 与 MinerU 运行时接入（DB 优先、env 兜底）

> **状态：已拍板待实施（2026-11-29 四项拍板）**。用户诉求：前端没有填 MinerU key 的
> 位置；希望能接入更多模型/第三方 API（key、地址、协议格式）。

## Why

LLM（`DEEPSEEK_API_KEY/BASE_URL/MODEL`）与 MinerU（`MINERU_API_TOKEN/BASE_URL/
MODEL_VERSION`）全部从 `.env` 在进程启动时读取：改配置要登服务器改文件+重启，
非技术用户无法自助；多模型/第三方切换（OpenAI 兼容端点）没有入口。

## What Changes（用户拍板）

* **存储**：`app_settings` 键值表（已有，memory_service/session_summary 在用）承载
  运行时覆盖：`llm.api_key` / `llm.base_url` / `llm.model`、`mineru.api_token` /
  `mineru.base_url` / `mineru.model_version` / `mineru.enabled`；
* **优先级**：DB 覆盖 > env 兜底——UI 留空/清空时行为与此前逐字节一致（测试钉住）；
  每次调用现读（**热生效，无需重启**）；
* **LLM 范围**：协议保持 OpenAI Chat Completions 兼容（DeepSeek/MiniMax/DashScope
  兼容端点/Kimi/GLM/OpenAI/OpenRouter 全覆盖），UI 提供厂商预设下拉（前端糖，
  自动填地址+模型名建议，可改可自定义）；真多协议（Anthropic Messages 原生）后置；
* **MinerU 范围**：token + base_url + 模型版本（vlm/pipeline）+ **显式开关**
  （缺省=既有口径「凭据齐备即启用」，显式 false 强制关闭）+「连接测试」按钮
  （真实提交 1 页探针 PDF 走完整链路，60s 上限，返回 ok/失败原因）；
* **入口**：「我的」页新增「环境配置」卡片；key 类字段打码显示（只回传末 4 位 +
  来源 db/env，明文永不回传）；权限=登录且（个人模式或 admin/org_admin）。

## 非目标（Non-goals）

* 不做多协议适配层（Anthropic/Gemini 原生协议）、不接入 embedding 配置
  （主链未消费）、不做分组织/分用户配置（app_settings 是实例级全局）；
* 不做配置历史/审计；`LLM_LIGHT_MODEL` 仍走 env（轻模型路由属成本治理，未暴露 UI）；
* 不动 grading_cache 键口径——判分缓存键里的模型名改为**运行时解析值**（DB 未覆盖时
  与原 env 常量一致，键不变；覆盖后换模型自动失效重判，语义与既有设计一致）。

## Impact

* 新增 `src/services/runtime_config_service.py`（键白名单、校验、解析、打码视图）；
* `src/llm/client.py`：模块常量保留为 env 兜底快照，`_call_api`/`model_for`/审计
  记录改走运行时解析；`answer_service` 判分缓存键改用解析模型名；
* `src/services/mineru_client.py`：`is_enabled()` 与凭据读取改走运行时配置；
  新增 `probe_connection()`（探针 PDF + 可缩短的轮询上限）；
* `src/api/app.py`：`GET/PUT /api/runtime-config`、`POST /api/runtime-config/mineru/test`；
* `web/src/views/MeView.vue`：环境配置卡（预设下拉、key/地址/模型、MinerU 开关与测活）；
* 测试：`tests/test_runtime_config.py`（解析优先级/兜底不变/开关语义/打码/校验/权限/探针）。

## 备选方案与放弃理由

| 方案 | 结论 |
|---|---|
| 仅 env 展示不可改 | 否——改配置仍要登服务器，不解决诉求 |
| DB 独占（忽略 env） | 否——UI 没配全时主链直接瘫；env 兜底保证空配置=现状 |
| 配置进独立 JSON 文件 | 否——app_settings 表已在且有使用先例，免新存储与并发问题 |
| **DB 覆盖+env 兜底+调用时现读（采纳）** | 热生效、空配置零行为漂移、单用户本地明文可接受 |

## 验收标准（可执行）

1. DB 未配置时 `resolved_llm()` 与 env 常量逐字段一致（测试钉住「行为不变」）；
2. DB 配置 `llm.model=X` 后 `_call_api` 请求体 model=X（测试钉住热生效）；
3. `mineru.enabled=false` 时即使凭据齐备 `is_enabled()`=False；无显式开关时维持
   「凭据齐备即启用」；
4. GET 返回的 key 字段只有 `{configured, hint(末4位), source}`，无明文；
5. PUT 校验：非法 base_url / model_version → 400；member（组织内）→ 403；
6. 测活端点对假凭据返回 ok=false + 原因（mock）；全量 pytest/build/restart 照常。
