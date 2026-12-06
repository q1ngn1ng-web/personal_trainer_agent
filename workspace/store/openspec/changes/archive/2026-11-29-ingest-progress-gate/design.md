# design · ingest-progress-gate

> 对应 ADR-0026（轮询不用推送、门禁双层、失败放行显式提示）。

## D1 门禁双层：前端 UX 门禁 + 服务端 409 兜底

| 方案 | 优点 | 代价 | 结论 |
|---|---|---|---|
| 仅前端门禁（现状延伸） | 零后端改动 | 状态过期/并发/直接调 API 都能绕过；`gotoProbe` 已有"重拉状态再判定"补丁，说明单层门禁天然不可靠 | 否 |
| **双层（采纳）** | 前端管体验（禁用按钮+提示），服务端管不变量（409 带未就绪清单） | probe 端点多一次查询 | **采纳** |

服务端校验放在端点层而不是 `edge_service`：`edge_service.generate_probe_items` 是纯
业务函数，被非向导调用方复用时不应隐式携带向导语境的校验（保持函数语义单一）。
409 而非 400：门禁拒绝是「资源当前状态冲突」，与 share-gate 的 409 带清单先例一致；
400 保留给「全无切片」的业务性不可出题。

## D2 专用进度端点，不复用 `GET /trainings/{id}/sources`

| 方案 | 优点 | 代价 | 结论 |
|---|---|---|---|
| 复用 sources 端点轮询 | 零后端改动 | 聚合口径（N/M、all_settled、can_probe）落到前端各自计算，多消费方漂移；无端点级回归钉子 | 否 |
| **专用 ingest-progress（采纳）** | 聚合口径服务端统一；契约可测；响应更小（不带 visibility/shares 等向导无关字段） | 多一个端点 | **采纳** |

数据同源：逐份字段与 sources 端点同口径（parse_status / chunk_count / parse_error），
聚合字段由同一查询派生，避免两套真相。可见性走既有 `_load_training_for`。

## D3 轮询 3s，不做 SSE（ADR-0026）

详情页预生成（`pollPregen`）已有 3s setTimeout 轮询先例；后端摄取模型是 FastAPI
BackgroundTasks 单进程内存任务，没有事件总线，SSE 需要为单用户本地应用引入推送
基础设施，不成比例。轮询在 `all_settled=true` 时自动停止；组件卸载清理定时器；
向导恢复（localStorage tid+step）后重新挂载轮询。

## D4 知识点清单：复用 edge_service 推导，不改探测数据源

`build_knowledge_points` / `count_knowledge_points` 已是「切片=知识点」的既有推导
（标题路径去重、cap 8、按切片顺序）。清单端点只读复用该口径，新增
`edge_service.list_knowledge_points(training_id)`：在既有去重逻辑上补来源资料归属
（JOIN sources 取标题）与逐点抽样字符数，**不改变探测出题行为**——这样清单与实际
出题永远同口径，不会出现「清单说有、探测题没有」的漂移。
「AI 抽取知识点」（合并去重/纠错/质量把关）见 backlog change `knowledge-point-extraction`。

## D5 失败资料放行 + 显式提示；不新增 parse_status 枚举

用户拍板：失败的就不管，继续出题探测。实现上：

* `all_settled` = 无任何启用资料处于 pending；`can_probe` = all_settled 且至少一份
  启用 + ok + chunk_count>0；
* 失败/unsupported 资料在进度响应与前端徽章里保持 `parse_error` 透出，前端提示
  「该资料不参与出题」；
* **不**新增 parse_status 值（sources 表 CHECK 约束重建是迁移三件套高风险区，
  mineru-ingest 已验证 pending/ok/failed/unsupported 四态够用）。

## D6 前端门禁与文案落点

* `sourceStatus.ts`：`sourcesReady` 语义升级为「全部终态 + 至少一份就绪」；
  `readinessHint` 区分「还在读取 N 份」（引导等待）与「没有就绪资料」（引导补料）；
  徽章文案「已就绪 · N 切片」→「已就绪 · N 个知识点」（与训练详情页共享，联动申报）。
* `WizardView.vue`：第 2 步挂 3s 轮询（watch sources 未终态自动启停）；进度行
  「AI 读取进度：已完成 X/N 份」；第 3 步顶部知识点清单卡（标题路径 + 来源 +
  截断告知），保留「跳过探测」逃生口不动。
