# tasks · runtime-model-config

## 1. 后端

- [x] 1.1 `runtime_config_service`：键白名单/校验/解析（llm_settings/mineru_settings/mineru_enabled）/打码视图/写入。验收：单测优先级+兜底不变+清空回落（test_runtime_config 15 用例）
- [x] 1.2 `llm/client.py` 热生效改造：`_call_api`/`model_for`/审计载荷走解析；`answer_service` 判分缓存键用解析模型。验收：单测（DB 覆盖 model → default_model/model_for 断言）
- [x] 1.3 `mineru_client`：is_enabled/凭据走运行时配置 + `probe_connection()`（探针 PDF、60s 上限）。验收：单测开关语义三态 + 探针 PDF 合法性
- [x] 1.4 三端点 `GET/PUT /api/runtime-config`、`POST .../mineru/test` + `_require_config_manager`。验收：端点级测试（打码/校验 400/member 403/引导期放行/探针 mock）
- [x] 1.5 **数据修正迁移**（2026-11-29 用户拍板）：`@company.com` 演示种子账号降 member、q1ng 升 org_admin（`migrate:memberships:seed_role_fix`，幂等，只盯演示账号占位异常）。验收：init-db 后角色断言 + 幂等套件 `migrate()==[]` 不破

## 2. 前端

- [x] 2.1 MeView「环境配置」卡：预设下拉+三字段（来源徽章）+MinerU 四栏+开关+测活按钮；可见性以 GET 成败为准。验收：build+浏览器实测（卡片渲染/预设回填 moonshot 端点/来源徽章「来自 .env」）

## 3. 收尾

- [x] 3.1 全量 pytest（464 passed 基线内）+ build + restart + record `20261129_feat_runtime-model-config.md` + 归档。验收：validate --all 不新增失败；q1ng GET /api/runtime-config 200（打码视图）
