# per-user-model-config · 模型接入改为按用户自定义（人人可配自己的模型与接口）

> **状态：已拍板待实施（2026-11-29 用户拍板）**。背景：runtime-model-config 把配置
> 做成了实例级全局（管理员-only），用户指出理解偏差——**所有用户都应该能定义自己的
> 模型和接口**；同时「我的」页排版需要美化。

## Why

上一轮 `runtime-model-config` 的实例级设计把 q2ng 这类普通成员挡在配置之外。用户
产品意图：每个用户自带自己的 LLM key/端点（BYO-key），互不影响；MinerU 同理
（各自用各自的云解析额度）。实例级配置降级为「管理员设置的默认兜底」。

## What Changes

* **新增 `user_settings` 表**（user_id × key 唯一），承载每用户的接入覆盖；新表
  零重建风险（IF NOT EXISTS，不触发迁移三件套）；
* **解析链升级为三层（逐字段独立）**：`用户覆盖 > 实例默认（app_settings，管理员）
  > env`；空配置行为与此前逐字节一致（钉住）；
* **LLM 调用按训练属主解析**：`complete()` 已携带 training_id——取
  `trainings.owner_user_id` 的用户配置；无 training_id 的调用回落实例默认/env。
  训练属主口径天然覆盖：个人训练=本人、分享拉取副本=拉取者、作业接受=接受者、
  后台预生成任务无 viewer 也正确（背景任务无需上下文传递）；
* **MinerU 按上传者解析**：上传端点把 viewer.user_id 传入 `is_enabled/`
  `ingest_via_mineru`，后台摄取沿用上传者配置；
* **端点分层**：`GET/PUT /api/my/runtime-config` + `POST /api/my/runtime-config/
  mineru/test`——**任何登录用户**可读写自己的配置（打码规则同既有）；
  既有 `/api/runtime-config` 收敛为「实例默认」，仍限管理员；
* **「我的」页**：新增「模型接入」个人卡（人人可见）；原环境配置卡更名为
  「实例默认（管理员）」并明确其兜底定位；**整页排版美化**（label 左置网格、
  输入宽度约束、分区标题、间距统一）。

## 非目标（Non-goals）

* 不做调用级 contextvar 传递（属主口径已覆盖全部训练内调用，见 design D2）；
* 不做 per-user LLM 连接测试（MinerU 测活已有，LLM 测活后置）；
* 不改偏好（preferences）的存储口径（它们是呈现层开关，与接入配置无关）；
* 不做按组织维度的配置层（user > instance > env 三层已够）。

## Impact

* `src/db/tables.sql`（+user_settings）、`src/services/runtime_config_service.py`
  （user 读写/三层解析/打码 source=user|instance|env）、`src/llm/client.py`
  （complete 按 training_id 解析属主配置并贯通 _call_api/审计）、
  `answer_service`（判分缓存键取属主解析模型）、`mineru_client`（user_id 参数）、
  `src/api/app.py`（/api/my/* 三端点 + 上传端点传 user_id）、
  `web/src/views/MeView.vue` + `web/src/api.ts`；
* 测试：`tests/test_runtime_config.py` 扩展（三层解析/属主解析/端点权限/上传路由）。

## 备选方案与放弃理由

| 方案 | 结论 |
|---|---|
| 仅实例级（现状） | 否——用户明确要求人人可配 |
| **user > instance > env 三层 + 训练属主解析（采纳）** | BYO-key 语义完整；背景任务零上下文传递；管理员保留默认兜底能力 |
| contextvar 请求级传递 acting user | 否——BackgroundTasks/线程池下上下文可见性脆弱；属主口径更稳且语义正确 |
| 砍掉实例层只留 user+env | 否——组织部署时管理员无法给成员设统一默认 |

## 验收标准（可执行）

1. q2ng 式普通成员（组织内有管理员）`GET/PUT /api/my/runtime-config` 返回 200，
   保存后**其名下训练**的 LLM 调用使用其模型（端点+complete 单测钉住）；
2. 未自定义的用户训练调用回落实例默认/env（逐字节一致钉住）；
3. 判分缓存键取属主解析模型名（同属主同键、换配置自动失效）；
4. 个人卡 key 打码（source=user），实例默认卡仍管理员-only（403 语义不变）；
5. 上传 PDF 时按上传者的 mineru 配置判定启用与凭据（单测钉住）；
6. 「我的」页排版：label 左置网格、个人卡人人可见、实例默认卡管理员可见；
   build+截图验收；全量 pytest 不低于 464 passed 基线。
