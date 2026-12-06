# ingest-progress-gate · 上传资料读取进度反馈与探测出题门禁

> **状态：已拍板待实施（2026-11-29 三项拍板）**。依赖：`mineru-ingest`（已归档，异步解析与 pending 状态既有）。

## Why

新建训练向导「资料来源 → 理解探测」两步之间存在两个缺口：

1. **门禁太松**：前端 `sourcesReady` 口径是「至少一份启用 + ok + 有切片」——上传多份
   文件时，只要一份解析完就可以进探测，仍在 MinerU 云端解析的资料被**静默跳过**，
   出的题漏掉没读完的内容；服务端 `/probe` 端点更没有任何 pending 校验（只有
   「全无切片才 400」），前端门禁可被旧状态/并发绕过（wiring-gap 教训）。
2. **反馈靠手动**：异步解析（轮询 2s / 上限 180s）期间前端只有一个「↻ 刷新」按钮，
   用户不知道 AI 读取到哪里了、还差几份。

用户原始诉求（2026-11-29）：「上传完资料之后，必须等 AI 读取完、抽取完知识点，才能
开始探测出题；出题基于已上传的文件；后台给出及时反馈，让前端知道 AI 读取到哪里了。」

## What Changes（用户拍板）

* **门禁口径收紧**：探测出题前，训练下**全部资料必须到达终态**（不存在
  `parse_status='pending'` 的启用资料）；**失败/不支持的资料不阻塞**——显式提示
  「该资料不参与出题」，用户可删除重传或继续；仍要求至少一份就绪（ok + 有切片）。
* **服务端硬门禁**：`POST /api/wizard/{id}/probe` 在存在 pending 启用资料时返回
  **409** + 未就绪资料清单（与 share-gate 409 带清单先例一致）。
* **专用进度端点**：`GET /api/wizard/{id}/ingest-progress` 返回逐份资料状态 +
  聚合（总数 / 完成 / 待读 / 失败 / 是否全部终态 / 能否探测）；前端 **3s 轮询**，
  全部到终态自动停止（与详情页预生成轮询同款机制）。
* **探测前知识点清单可见**：`GET /api/wizard/{id}/knowledge-points` 返回去重后的
  知识点清单（标题路径 + 来源资料归属 + 抽样依据）；向导第 3 步出题前展示，
  并诚实告知「共 N 个知识点，本次探测覆盖前 8 个」（truncated 显性化）。
* **AI 抽取知识点与质量把关**（合并去重、过滤噪声、资料内容纠错）另立 backlog
  change：`knowledge-point-extraction`，本次不动探测数据源（切片=知识点口径不变）。

## 非目标（Non-goals）

* 不做 MinerU 内部阶段级进度（上传中/解析中/下载中）——文件级粒度已满足「读到哪了」；
* 不改切片逻辑与探测出题的数据源（`build_knowledge_points` 逻辑不动，只加只读清单端点）；
* 不做 SSE/WebSocket 推送（理由见 design D3 与 ADR-0026）；
* 不新增 `parse_status` 枚举值（避免 sources 表 CHECK 约束重建，迁移三件套风险区）；
* 不动训练详情页资料 tab 的轮询（仅共享徽章文案联动，见 Impact）；
* 不处理既有 openspec 存量漂移（training-plan-and-daily-view 的 delta 漂移，用户拍板不动）。

## Impact

* `src/api/app.py`：新增 2 个端点 + probe 端点收紧；
* `src/services/edge_service.py`：新增知识点清单只读函数（归属来源）；
* `web/src/views/WizardView.vue`、`web/src/lib/sourceStatus.ts`、`web/src/api_wizard.ts`：
  轮询 + 进度文案 + 门禁收紧 + 知识点清单卡；sourceStatus 徽章文案「N 切片 →
  N 个知识点」与训练详情页资料 tab 共享（**联动申报**：同一组件，文案口径统一）；
* 测试：新增 `tests/test_ingest_gate.py`（端点级回归钉子）；
* 规格：新增 capability `ingest-progress-gate`；MODIFIED `mineru-ingest`「异步解析与
  状态可见」（门禁句更新 + 自动轮询场景）。

## 验收标准（可执行）

1. `POST /api/wizard/{id}/probe` 在训练存在 pending 启用资料时返回 409 且
   detail 列出资料名；全部终态后恢复 200（端点级测试钉死）。
2. `GET /api/wizard/{id}/ingest-progress` 对 pending/ok/failed 混合资料返回的
   聚合计数与逐份状态一致（端点级测试钉死）。
3. `GET /api/wizard/{id}/knowledge-points` 返回去重标题路径 + 来源归属 +
   total/cap，与 `edge_service.build_knowledge_points` 同口径。
4. 前端在第 2 步存在待读资料时每 3s 自动拉进度，全部终态后停止轮询；
   第 3 步出题前展示知识点清单与截断告知。
5. `cd web && npm run build` 通过；全量 pytest 通过（基线 428 passed 口径）。
