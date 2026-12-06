# pregeneration-scope · 题目预生成按范围收紧（当前场次优先，省 token 且尊重滚动重组）

> **状态：已拍板待实施（2026-11-29 用户拍板）**。用户报告：明明只要第一场的题，
> 系统把四场全部预生成了。

## Why

`pregenerate_questions` 现状是「该训练**全部**未生成轮次」一把出（/api/today 后台
+ 详情页按钮都走全量）。与产品语义冲突：

1. **token 成本**：一次性生成全部场次 × 全部题目，成本前置；
2. **滚动重组语义**：会话练完后 complete_tasks 钩子会按五星排序重组后续清单
   （错题 5★ 回炉、递进覆盖）——提前把后面场次出完题，重组后这些题大概率作废
   重出，双倍浪费；
3. 用户期望：**先生成当前场次的题**，后面场次的题等清单定型后再出。

顺带修复：`pregenerate_questions` 的模型可用性守卫读的是 env 常量
`DEEPSEEK_API_KEY`，per-user-model-config 之后 UI 配 key 的用户会被误判
「llm_unavailable」跳过——改按训练属主三层解析。

## What Changes

* `pregenerate_questions` 增加范围参数：
  * `scope="all"`——全部未生成轮次（**端点默认保持此口径**，兼容既有调用方与
    并行会话在飞测试）；
  * `scope="due"`——仅今天及逾期（`/api/today` 早早生成改走此口径：每天只补
    当天窗口的题，后面场次的题等滚动重组定型）；
  * `scope="round"`——仅指定场次（详情页按钮改「生成本场题目」，传 round_index）；
* 模型守卫：`DEEPSEEK_API_KEY` 常量 → `resolved_for(training_id)["api_key"]`
  （属主三层解析）；
* 前端详情按钮：按当前选中场次触发，文案「生成本场题目」。

## 非目标（Non-goals）

* 不改每项一题的出题口径；不改配比控制器与五星排序（错题回炉机制已在）；
* 题量调整（用户觉得偏少）走使用侧：调小次数 / 调大预算重生成路径——每项多题
  变体属题目复用 backlog 邻域，不在本轮。

## Impact

* `src/services/plan_service.py`（scope 参数 + 守卫）、`src/api/app.py`
  （端点 body + /api/today 调用口径）、`web/src/views/TrainingDetailView.vue` +
  `web/src/api.ts`（按钮语义）、测试（scope 三档 + 属主 key 守卫钉子）。

## 验收标准（可执行）

1. scope="due" 只生成 due_date ≤ 今天的未出题项；scope="round" 只生成指定场次；
   scope="all" 行为与现状逐字节一致（端点默认回归钉住）；
2. 守卫：env 无 key 但属主 user_settings 配了 key → 预生成正常执行（wiring 钉子）；
3. 详情按钮只触发生成当前场次；/api/today 后台不再全量；
4. 全量 pytest 基线内（含并行会话的 TestPregenerateEndpoint 不破）。
