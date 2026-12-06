# design · pregeneration-scope

## D1 范围语义放调用方，端点默认保持 "all"

并行会话的 `TestPregenerateEndpoint`（未提交在飞）锁定了端点默认口径（+7 天的项
计入 total）——端点默认 `scope="all"` 不动，语义收紧发生在**调用方**：
`/api/today` 后台传 `scope="due"`，详情页按钮传 `scope="round"`。这样语义即改、
契约零破坏，也不触碰并行会话的文件。

## D2 三档范围的 SQL 口径

同一 WHERE 骨架（`kind='train' AND status='planned' AND question 空`）追加：

* due：`AND due_date <= :today`（today 默认 local_today()——与今日页「到期 ≤ 今天」
  完全同口径，逾期补齐 + 当天场次）；
* round：`AND round_index = :round_index`（详情页选中场次）；
* all：无追加。

排序仍按 `due_date, round_index, id`；逐条提交（不持长写事务）不变。

## D3 守卫改属主解析

`llm_client.DEEPSEEK_API_KEY` 常量 → `llm_client.resolved_for(training_id)
["api_key"]`——UI 配 key 的用户不再被误判跳过；这也是 per-user-model-config 的
应有之义（守卫与实际调用的 key 同源）。测试钉法：pop env key + 属主 user_settings
配 key → 预生成仍执行。

## D4 与错题回炉的配合（为什么这样才对）

会话 N 练完 → complete_tasks 钩子滚动重组（五星排序：错题 5★ > 回归 3★ > 不稳定
2★ > 稳定 1★）→ 后续场次清单定型 → 此刻才为该场次出题。预生成提前到重组之前，
出的题赶不上重组（错题进不了后续题面），这正是用户「层层递进像窗口」的直觉。
