# question-source-trace · 题目来源文档属性打通展示（题库/作答可溯出处）

> **状态：已拍板待实施（2026-11-29 拍板：展示层打通；同 checksum 跨训练题目复用
> 登记 backlog `question-reuse-by-source` 不实施）**。

## Why

用户问「题目是不是有来源文档的属性，这样后面加入训练时能直接带上题目」。代码级
核实：**属性在数据层已经存在**——`question_bank.source_chunk_ids`（题目→切片回指，
explanation_service 已消费）与 `plan_items.source_chunk_ids`/`training_items.
source_chunk_ids`（训练项回指）都在；后端也有按 id 取切片原文的能力
（`source_service.get_chunks_by_ids`）。**缺的是三段展示层**：

1. `questions_overview` payload 不吐 source 信息 → 题库总览看不到题目出自哪份文档；
2. 没有暴露「按切片 id 查原文」的端点 → 无法查看出处；
3. 前端零展示。

已知薄弱点（11-23 调研在案，backlog）：切片锚定靠「知识点名=标题叶子」字面匹配，
匹配不到时 source_chunk_ids 为空 → 题目无来源可溯。本轮展示层对空回指诚实显示
「无切片回指」，不编造。

## What Changes

* **payload**：`questions_overview` 每题附带 `sources: [{source_id, title,
  heading_path}]`（一次 join 聚合，无 N+1）；`plan-items` 载荷附带每项
  `source_docs`（同口径）；
* **出处端点**：`GET /api/chunks?ids=…` 返回切片原文/标题路径/所属文档标题，
  按 chunk→source→training 可见性过滤；
* **前端**：题库总览行展示出处 chips（文档标题 · 标题路径叶子），点击弹层看切片
  原文；TaskCard 展开态显示「出处」行；回指为空时显示「无切片回指」诚实提示。

## 非目标（Non-goals）

* 不改出题与锚定算法（薄弱点 1/2 仍在 backlog）；不做题目跨训练复用
  （backlog `question-reuse-by-source`）；不改参考答案防背题口径。

## Impact

* `src/services/plan_service.py`（payload）、`src/api/app.py`（chunks 端点）、
  `web/src/views/TrainingDetailView.vue`（题库总览 + 出处弹层）、
  `web/src/components/TaskCard.vue`（出处行）、`web/src/api.ts`；
* 测试：payload 来源字段、chunks 端点可见性。

## 验收标准（可执行）

1. 题库总览 payload 每题带 `sources`（有回指的题目），前端行内可见文档名+标题路径；
2. `GET /api/chunks?ids=…` 对可见训练返回原文；对不可见训练的 chunk 返回 403/过滤；
3. TaskCard 展开态显示出处行；无回指的题目诚实显示「无切片回指」；
4. 全量 pytest 不低于基线；build+浏览器验收。
