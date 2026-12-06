# 2026-11-29 · 上传资料读取进度反馈与探测出题门禁（ingest-progress-gate）

> 类型：feat ｜ 对应 change：`ingest-progress-gate`（已实施）｜ 用户三项拍板 + 两项追问拍板全部落地
> 关联 backlog：`knowledge-point-extraction`（AI 抽取知识点与质量把关，未排期）

## 背景与拍板

用户原始诉求：新建训练节点，上传资料后必须等 AI 读取完、抽取完知识点才能探测出题；
出题基于已上传文件；后台及时反馈让前端知道 AI 读取到哪里了。

排查确认两个缺口：①前端门禁只要求「至少一份就绪」，多份上传时未读完的资料被静默
跳过，服务端 `/probe` 零门禁；②MinerU 异步解析期间前端只有手动「↻ 刷新」按钮。

拍板（AskUserQuestion 两轮）：门禁=全部资料到终态+失败放行显式提示；进度反馈=专用
端点+3s 轮询；知识点口径=切片即知识点、探测前展示清单；AI 抽取与质量把关立 backlog
`knowledge-point-extraction`（B 树/B+树资料实例：粒度跟结构走、资料内容不准无法把关）；
openspec 存量漂移（training-plan-and-daily-view delta）不动。ADR-0026 落盘。

## 实施

- **后端**：`edge_service.list_knowledge_points`（与 `build_knowledge_points` 同口径
  的只读清单：去重标题路径+来源归属+total/cap）；`GET /api/wizard/{id}/ingest-progress`
  （逐份状态+服务端聚合 total/ready/pending/failed/all_settled/can_probe）；`GET
  /api/wizard/{id}/knowledge-points`；`POST /probe` 收紧——存在启用 pending 资料 →
  **409** 带资料清单（服务端硬门禁放端点层，edge_service 保持纯业务语义）。
- **前端**：`sourceStatus.ts` 门禁语义升级（`sourcesReady`=全部终态+至少一份就绪；
  `readinessHint` 区分「还在读取 N 份」/「没有就绪资料」；徽章「N 切片」→
  「N 个知识点」、pending 徽章「AI 读取中」）；`WizardView.vue` 3s 自动轮询
  （pending 启动、`all_settled` 自停、卸载清理、恢复向导续挂）+「AI 读取进度：
  已完成 X/N 份」+ 第 3 步探测前知识点清单卡（含截断诚实告知）。
- **不新增 parse_status 枚举**（sources 表 CHECK 重建是高风险区）；不变更探测数据源。

## 联动申报与偏差

- **联动**：`sourceStatusView` 徽章文案与训练详情页资料 tab 共享，「N 个知识点/
  AI 读取中」两处同步生效（文案口径统一，无行为变化）。
- **偏差**：tasks 2.3 验收原文「pending 期间自动刷新浏览器实测」——本机未配 MinerU
  凭据（.env 无 MINERU_*），pending 可视路径改由端点级测试钉住，已在 tasks 2.3
  原文处加偏差申报注记。
- 验收冒烟产生的草稿训练 156（B 树/B+树资料）已 DELETE 清理。

## 验证

- `tests/test_ingest_gate.py` 10 用例：409 门禁（清单进 detail）、失败放行、
  无切片 400 既有口径、终态放行、聚合口径（2 ok+1 pending+1 failed 与 spec 场景
  逐字段断言）、越权 403、知识点去重/归属/与 count 同口径/截断/空清单；
- 全量 **443 passed, 30 subtests**（唯一失败=`test_units.py::TestRendererEmpty`，
  并行会话 renderer 在飞的既有失败，基线口径内）；基线 428 → 443（+15 含并行会话
  新增）；build 3.68s 通过；服务已重启 health ok；
- 浏览器实测（playwright，草稿 156）：恢复向导→第 2 步门禁文案+徽章→第 3 步知识点
  清单卡（含来源归属）→真实 LLM 探测出题→Q1 渲染，console 零错误；
- openspec CLI **1.6.0 → 2.2.0**（用户要求先更新；store 兼容，两个新 change validate 通过）。

## 纪律备注

- 工作区并行会话未提交改动（`tests/test_plan_path_views.py`、
  `workspace/record/share-gate-confirmations.md`、遗留 record 20261123）未收进本次提交；
- openspec 存量漂移两处未动（用户拍板）：training-plan-and-daily-view 的
  daily-execution delta 漂移（validate --all 1 failed，基线口径内）、ADR 索引缺
  0022-0025 行（本次只补 0026 行）。
