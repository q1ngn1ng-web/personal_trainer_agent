# 2026-11-29 · 模型接入按用户自定义（per-user-model-config）+「我的」页排版美化

> 类型：feat ｜ 对应 change：`per-user-model-config`（已实施）｜ 用户拍板：理解修正——
> 所有用户都应能定义自己的模型和接口；同时「我的」页排版美化。

## 背景

上一轮 runtime-model-config 做成实例级全局（管理员-only），q2ng 这类成员被挡——
用户指出产品语义应为 **BYO-key**：每人自带模型/接口配置。本轮改为三层解析 +
按训练属主解析（ADR-0027），实例级降级为管理员兜底。

## 实施

- **存储**：新表 `user_settings`（PK user_id+key，键名与实例层一致）；新表零重建
  风险（IF NOT EXISTS，migrate 幂等断言不破）；
- **解析链**：逐字段独立 `user > instance > env`；`llm_settings(user_id)` /
  `mineru_settings(user_id)` / `mineru_enabled(user_id)`；
- **属主解析（ADR-0027）**：`complete()` 按 training_id 取
  `trainings.owner_user_id` 的用户配置，一次解析贯通 model_for/_call_api/审计；
  `answer_service` 判分缓存键取属主解析模型（同属主同键、换配置自动失效重判）；
  无 training_id 调用回落实例层/env；
- **MinerU 按上传者**：上传端点 `is_enabled(viewer.user_id)` +
  `ingest_via_mineru(..., user_id=...)` 后台摄取沿用上传者配置；
- **端点**：`GET/PUT /api/my/runtime-config` + `POST /api/my/runtime-config/mineru/test`
  （**登录即可**）；既有实例层端点语义收敛为「实例默认」，门禁不变；
- **前端 MeView**：个人「模型接入」卡（人人可见）+「实例默认（管理员）」卡（可见性
  以 GET 成败为准）；配置作用域工厂化（makeConfigScope）；**整页排版**——label 左置
  网格（150px+1fr）、输入 max-width 420px、来源徽章（我的配置/实例默认/来自 .env/
  未配置）、分区标题、保存按钮右对齐。

## 验证

- `tests/test_runtime_config.py` 25 用例（+11）：三层优先级、清空回落、用户 false
  压凭据、属主解析（含 complete mock _call_api 捕获贯通）、my 端点 roundtrip/
  打码(source=user)/隔离（A/B 用户互不可见）/非法值 401、**上传按上传者路由**
  （A 关开关→本地同步；B env 凭据→pending）；
- 全量 **474 passed**（基线内唯一失败=renderer 既有项）；修 2 个 mineru 测试桩
  （`**_` 兼容 user_id kwarg）；
- 浏览器双角色：q1ng（org_admin）双卡齐全+来源徽章；**q3ng（member）仅个人卡**、
  保存自己的模型成功（source=user 回显）、实例层 403、验收数据已清理。

## 纪律备注

- 实例层打码 source 枚举 `db`→`instance`（联动申报：test_runtime_config 既有断言
  同步改）； MinerU 桩签名 `**_` 兼容（test_mineru_ingest 2 桩）；
- 局限申报：无 training_id 的 LLM 调用吃不到用户配置（主链未发现此类调用，出现时
  显式传 user_id，见 ADR-0027 后果节）。
