# 2026-11-29 · 题目来源文档属性打通展示（question-source-trace）

> 类型：feat ｜ 对应 change：`question-source-trace`（已实施）｜ 用户拍板：
> 展示层打通；同 checksum 跨训练题目复用登记 backlog `question-reuse-by-source`

## 背景

用户问「题目是不是有来源文档属性，后面加入训练时能直接带上题目」。核实结论：
**属性在数据层已存在**——`question_bank.source_chunk_ids`（题目→切片回指，
explanation_service 已消费）+ `training_items.source_chunk_ids`（训练项回指，
经 stage/path 链归属训练）；缺的是 payload 不吐、无出处端点、前端零展示。
用户拍板：本轮打通展示层，「同 checksum 文档加到新训练直接带题」登记 backlog
（需要题目内容层/进度层拆分，见该 change 的张力分析）。

## 实施

- **payload**：`questions_overview` 每题附 `sources: [{source_id, title,
  heading_path, chunk_ids}]` + `has_trace`（一次聚合查询无 N+1；同文档同标题路径
  去重；宽松解析 JSON/逗号分隔——与 explanation_service 同口径）；
  `plan-items` 每项附 `source_docs`（training_items 回指 → chunk→doc 映射）；
- **出处端点**：`GET /api/chunks?ids=…` 返回切片原文/标题路径/文档标题；
  任一切片属不可见训练 → 403（不泄露原文）；>50 id 截断；不存在 id 静默忽略；
- **前端**：题库总览行出处 chips（文档名 · 标题叶子）点击弹层看切片原文；
  TaskCard 展开态顶部出处行；回指为空诚实显示「无切片回指」（不编造）。

## 验证

- `tests/test_ingest_gate.py` +3 钉子：题库 payload 来源聚合/无回指标记、chunks
  端点可见性（属主 200/他人 403）、plan-items source_docs（training_items 完整
  path 链构造——三次撞 NOT NULL 后按真实 schema 修正：training_paths.created_at、
  training_items.created_at、training_items 无 training_id 需 join）；
- 浏览器：50 号训练（7 题全有回指）题库 chips → 出处弹层原文渲染；TaskCard
  展开显示「出处：「Redis 持久化八股文.pdf」写时复制技术」；
- 全量 pytest 基线内；build 通过。

## 纪律备注

- plan_items 表**没有** source_chunk_ids 列——回指在 training_items（item_key 关联），
  第一版按错误假设写 test 被 SQLite 抓住（教训：写测试前先对 schema）；
- 一次瞬时前端报错（`Cannot access 'b' before initialization`）在构建替换瞬间的
  旧资源竞态，两轮复现（登录/匿名）均消失——持续观察，若再现按构建竞态处理
  （强刷可解）。
