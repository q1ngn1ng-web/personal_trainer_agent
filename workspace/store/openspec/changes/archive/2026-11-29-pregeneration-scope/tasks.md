# tasks · pregeneration-scope

## 1. 后端

- [x] 1.1 `pregenerate_questions` scope 三档 + 属主守卫。验收：单测（due/round/all 捕获范围 + env 无 key 属主配 key 仍执行）
- [x] 1.2 端点收 body（默认 all 兼容）+ /api/today 走 due。验收：并行会话 TestPregenerateEndpoint 不破（全量回归）
- [x] 1.3 `resolved_for` 守卫改造（per-user-model-config 联动修复）。验收：1.1 的 env 钉子

## 2. 前端

- [x] 2.1 详情按钮「生成本场题目」（scope=round, round=当前场次）。验收：build+浏览器实测（50 号第 1 轮补 2 题）

## 3. 收尾

- [x] 3.1 全量 pytest + build + record + 归档。验收：validate --all 不新增失败
