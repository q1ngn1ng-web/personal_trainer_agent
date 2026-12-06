# 2026-11-29 · 题目预生成按范围收紧（pregeneration-scope）+ 题量口径说明

> 类型：feat ｜ 对应 change：`pregeneration-scope`（已实施）｜ 用户报告：只要第一场
> 的题，系统把四场全生了；题量偏少

## 背景

`pregenerate_questions` 现状 =「该训练全部未生成轮次」一把出（/api/today 后台 +
详情页按钮同口径）。用户产品语义：先生成当前场次，后面场次等**滚动重组**定型
（错题 5★ 回炉/递进覆盖进入后续清单）再出——预生成抢在重组之前 = 后面场次的题
大概率作废重出，双倍 token。

## 实施

- **三档 scope**：`all`（端点默认，兼容并行会话 TestPregenerateEndpoint 的既有
  契约）/ `due`（今天及逾期，/api/today 早早生成改走此口径）/ `round`（指定场次，
  详情页按钮走此口径）；
- **守卫联动修复**：模型可用性守卫从 env 常量 `DEEPSEEK_API_KEY` 改为
  `resolved_for(training_id)["api_key"]`（属主三层解析）——UI 配 key 的用户不再被
  误判 llm_unavailable；
- **前端**：详情按钮「生成本场题目」（scope=round, round=当前选中场次）；
- **就绪计数口径修正**：`题目就绪 17/19` 的分母虚高——已练（practice-only 不落题）
  /跳过的项本不需要题目，分母改为 planned 项数（排查 scoped 按钮时被这个假缺口
  误导过一轮）。

## 数据事实（用户侧验证）

- 用户 11:00 自己在 **151（MySQL，q2ng）** 点了 scoped 按钮——llm_calls 四条
  train_question（23s/29s/32s/37s 串行）= 第 1 场的题，正是新语义的真实使用；
- 50 号 round1 的 17/19「缺口」实为 2 个 practiced 项（138/168，practice-only
  不落题）——非题目缺失。

## 验证

- `tests/test_ingest_gate.py` +5：scope=due（round3 +7d 不出）/round（只出指定场）/
  all（不变）/守卫（env 置空+属主配 key 仍执行；两者皆无→显式 llm_unavailable）/
  端点默认 all+round body+缺 round 400；
- 并行会话 TestPregenerateEndpoint 2 用例不破（端点默认 all 契约保持）；
- 浏览器：按钮文案/触发正常；全量 pytest 基线内（486 passed）。

## 纪律备注

- sqlite.get_connection 每次都 load_dotenv 回填 .env 变量（不覆盖已存在）——测试
  模拟「env 无 key」要用**置空串**而不是 pop（pop 会被回填）；
- **题量口径（回答用户「怎么定的、有点少」）**：每训练项 1 题；每场的项数在路径
  生成时由总预算按场次数分摊（总量来自澄清的时长/次数与验收量纲）。觉得少：
  ①调小训练次数（每场分摊更多项）②调大总预算重生成路径 ③详情页「补齐缺失
  轮次」。「每项多题/变体」属题目复用 backlog 邻域，未排期。
