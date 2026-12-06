# detail-source-entry · 详情页资料来源上传入口 + 向导端点可见性加固

> **状态：已拍板待实施（2026-11-29 两项拍板：三类来源全量对齐；题目溯源另立 change）**。
> 背景：confirmed 训练的资料补传只能经由向导；详情页资料签只读。同时审计发现向导
> 写端点缺训练可见性校验（含 per-user key 下的代耗风险），必须一并修。

## Why

1. 用户场景：目标已确认的训练需要补传资料（或「文件传错训练」后在详情页直接补救），
   现在只能回向导——详情页「资料来源」签只有可见性设置与只读列表；
2. **鉴权缺口（审计发现，必修）**：`/api/wizard/{tid}/sources`、`/sources/file`、
   `/probe`、`/probe/grade`、`/activate`、`/path`、`/pace`、`/draft`、`/confirm`、
   `/answer`、`GET /clarify` 全部只有 `_require_user`，**无训练可见性校验**——任何
   登录用户可对任意训练 id 加资料/触发探测/激活。per-user-model-config 落地后
   升级为**代耗风险**：探测/出题按训练属主的 key 计费，等于可消耗他人额度
   （wiring-gap 教训：端点级缺口，函数级测试盖不住）。

## What Changes

* **向导写端点全面加固**：上述 11 个端点统一加 `_guard_training(viewer, training_id)`
  （既有 helper，与详情读端点同口径）；`/wizard/start` 创建属主为自己的新训练，不加；
* **详情资料签「添加资料」**：三类来源对齐向导——上传文件（多选、逐个报结果）、
  粘贴文本、网页 URL；复用向导端点（`wizardApi.addSource/uploadSource`）；
* **pending 自动轮询**：存在「AI 读取中」资料时 3s 拉取 `ingest-progress`
  （与向导同款机制，终态自停、卸载清理），徽章复用 `sourceStatusView`；
* MinerU 路由自然生效（上传按上传者配置，per-user-model-config）。

## 非目标（Non-goals）

* 不做资料的删除/停用 UI（端点既有，UI 后续批次）；
* 不改 ingest-progress 端点契约；题目溯源见姊妹 change `question-source-trace`。

## Impact

* `src/api/app.py`（11 个端点加守卫）；`web/src/views/TrainingDetailView.vue`
  （添加资料 UI + 轮询）；测试 `tests/test_ingest_gate.py` 增守卫用例。

## 验收标准（可执行）

1. 组织内 member 对**他人训练**调 `/api/wizard/{tid}/sources`、`/probe`、
   `/activate` → 403（端点级钉子）；对**自己训练** → 200；
2. 详情资料签可上传文件/粘贴/URL，成功后列表即时刷新、徽章正确；
3. MinerU 未配置时上传走同步解析（本地行为不变）；有 pending 时自动轮询；
4. build 通过；全量 pytest 不低于基线。
