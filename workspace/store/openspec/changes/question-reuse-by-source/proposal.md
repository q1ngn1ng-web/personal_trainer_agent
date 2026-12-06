# question-reuse-by-source · 同源文档跨训练题目复用（backlog 未排期）

> **状态：backlog，未排期，未实施**（2026-11-29 用户拍板登记）。用户原始诉求：
> 「题目有来源文档属性的话，后面加入训练的时候可以直接带上题目」——展示层已由
> `question-source-trace` 打通，本题库复用是其数据层演进。

## Why

同一份文档（content_checksum 相同）被导入多个训练时（手工重传、分享副本、
作业分发），每个训练各自重新出题——重复消耗 LLM 额度，且同一知识点在不同训练的
题目质量随机波动。若题目随**文档**沉淀（而非随训练），导入同源文档的新训练可以
直接复用已生成的题库。

## 与既有 change / ADR 的张力分析与收编关系

* **question_bank 现状**：题目按 training_id 隔离（`training_id + item_key` 唯一），
  题目生命周期挂在训练上（practiced_count/cooldown/status 是训练内进度语义）——
  复用需要把「题目内容」与「训练内进度」分离（内容层/进度层分离，ADR-0013 同款
  思想：一次加工，多人复用）；
* **plan-sharing / training_clone_service**：分享拉取时题库已随副本克隆（练习计数
  与冷却期重置）——本 change 是其推广：克隆的触发条件从「分享关系」推广到
  「同 checksum 文档」；
* **sources_overview 聚合**：已按 checksum 聚合展示「被引用于 N 个训练」——复用的
  候选发现机制现成；
* **per-user-model-config**：出题消耗属主 key——复用可显著降低同文档多训练的出题
  成本；
* **grading_cache**：判分缓存按（模型, prompt 版本, 题, 参考答案, 要点, 作答）——
  复用题目天然命中缓存，不冲突。

## What Changes（草案，实施前需重新拍板）

* 题目内容层独立：`question_bank` 拆出 `question_templates`（按 chunk_ids+checksum
  键控）或引入 `source_question_pool`（文档维度题库），训练内保留进度字段；
* 导入路径：向导探测/路径生成时发现同 checksum 文档已有题库 → 提示「复用 N 题 /
  重新出题」二选一（用户拍板默认值）；
* 复用题目的判分/冷却按训练内独立计数（进度层不共享）；
* 展示：题库总览标注题目来源（本文档自生成 / 复用自训练 X）。

## 非目标（Non-goals）

* 不做跨文档的语义题目去重；不做题目市场/公共题库。

## 验收标准（草案，未实测全部标【待验证】）

1. 同 checksum 文档加入第二个训练时，可一键复用第一个训练已生成的题目——
   端点级测试；
2. 复用题目的练习计数/冷却与原训练互不影响——单测；
3. 出题 LLM 调用次数随复用下降（证据落 workspace/evidence/）。
