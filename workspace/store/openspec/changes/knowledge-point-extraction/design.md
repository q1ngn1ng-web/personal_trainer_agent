# design · knowledge-point-extraction（backlog 草案）

> backlog 未排期：实施前需按当时代码现实重新核对（表结构、prompt 注册表、
> 进度端点形态都可能已被其他 change 演进）。本文件是零上下文可续接的草案。

## D1 候选方案与取舍

| 方案 | 优点 | 代价 | 结论 |
|---|---|---|---|
| A. 独立知识点表 + per-source 异步抽取 | 探测数据源干净、可编辑、可标注、进度可并入 ingest-progress；表空回落现状 = 存量零迁移 | 新表 + 新 prompt + 探测数据源切换 + 一次 per-source LLM 成本 | **推荐** |
| B. 出题时动态 LLM 抽取（不落表） | 零 schema 变更 | 每次探测都重新抽取（慢、贵、不可编辑、清单与进度无从谈起） | 否 |
| C. 只增强切片算法（语义切分） | 不动出题链路 | 粒度能改善但解决不了「资料内容不准」的把关诉求；语义切分本身也是 LLM 调用 | 否（可作 A 的子步骤） |

## D2 表结构草案（实施时按迁移三件套核对）

```sql
CREATE TABLE IF NOT EXISTS knowledge_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    training_id INTEGER NOT NULL REFERENCES trainings(id),
    source_id INTEGER NOT NULL REFERENCES sources(id),
    name TEXT NOT NULL,                -- 抽取知识点名（别名归一后）
    heading_path TEXT,                 -- 首要来源切片的标题路径（展示用）
    chunk_ids TEXT,                    -- JSON 数组：回指来源切片（溯源锚点，不降级）
    status TEXT DEFAULT 'pending'      -- pending/ok/failed（CHECK 四态内复用口径）
        CHECK (status IN ('pending', 'ok', 'failed', 'unsupported')),
    flags TEXT,                        -- JSON：质量标注（oversimplified/suspect 等，可选档）
    created_at TEXT NOT NULL
);
```

要点：**不建 (training_id, name) 唯一约束**——跨资料合并用规则层在写入前归一
（同 checksum 别名组），保持写入路径可重试幂等。抽取状态复用 parse_status 四态口径，
进度端点聚合时与解析状态分列（解析 X/N + 抽取 Y/N）。

## D3 抽取与把关的职责分界（ADR-0001）

* LLM 只产：知识点名称/别名组/来源切片引用/置信度/（可选档）质量标注；
* 规则层管：别名归一合并、噪声过滤（可判定规则：页眉模式、链接行、<N 字片段）、
  cap 截断、状态迁移、编辑落库；
* 探测 prompt 消费：知识点名 + 回指切片文本 + 质量标注（标注存在时指令 LLM
  「参考通用共识修正表述，原文仅供参考」）。

## D4 数据源切换与回落

`build_knowledge_points` 改为：知识点表有 ok 记录时优先按表返回（含 flags），
否则回落切片推导现状口径。`list_knowledge_points`（ingest-progress-gate 落地产物）
同步消费表数据。回落是显式的（进度端点标注「抽取未启用/失败，当前按切片口径」），
不做静默混用。

## D5 冲突避让清单（自包含交接用）

* 热区文件：`src/api/app.py`（wizard 端点段）、`src/services/edge_service.py`、
  `src/services/source_service.py`、`web/src/views/WizardView.vue`、
  `web/src/lib/sourceStatus.ts`——实施前先看 git log 与并行会话未提交改动；
* 路由顺序陷阱：`app.py` 尾部有 catch-all `/{full_path:path}`，新端点必须定义在它之前；
* 禁止触碰：判分区（grading/mastery/signal service）、`parse_status` CHECK 枚举、
  `split_markdown` 切片算法；
* 实施前跑全量回归（基线见 record），任务拆分 ≤2h/个。
