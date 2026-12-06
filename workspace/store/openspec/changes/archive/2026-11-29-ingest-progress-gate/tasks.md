# tasks · ingest-progress-gate

## 0. 拍板与前置

- [x] 0.1 门禁口径拍板：全部资料到终态才可探测；失败放行显式提示（2026-11-29 用户拍板）
- [x] 0.2 进度反馈机制拍板：专用端点 + 前端 3s 轮询（2026-11-29 用户拍板）
- [x] 0.3 知识点口径拍板：切片=知识点，探测前展示清单；AI 抽取另立 backlog `knowledge-point-extraction`（2026-11-29 用户拍板）
- [x] 0.4 ADR-0026 落盘（轮询 vs 推送、门禁双层、失败放行）——选型先于代码

## 1. 后端

- [x] 1.1 `edge_service.list_knowledge_points(training_id)`：去重标题路径 + 来源资料归属 + total/cap，与 `build_knowledge_points` 同口径。验收：单测断言去重、归属、截断字段与既有函数一致（test_ingest_gate 3 用例）
- [x] 1.2 `GET /api/wizard/{id}/ingest-progress`：逐份状态 + 聚合（total/pending/failed/all_settled/can_probe），可见性走 `_load_training_for`。验收：端点级测试断言混合状态聚合正确、越权 403
- [x] 1.3 `GET /api/wizard/{id}/knowledge-points` 端点。验收：端点级测试断言清单结构、空资料返回空清单
- [x] 1.4 `POST /api/wizard/{id}/probe` 收紧：存在启用 pending 资料 → 409 + 资料标题清单；终态后行为不变。验收：端点级测试（回归钉子：409 状态码 + detail 内容 + 放行 200/400 两分支）

## 2. 前端

- [x] 2.1 `sourceStatus.ts`：`sourcesReady` 升级为「全部终态 + 至少一份就绪」；`readinessHint` 区分「还在读取」/「没有就绪资料」；徽章文案「N 切片」→「N 个知识点」（联动申报：与训练详情页共享）。验收：`npm run build` 通过 + 向导/详情两处渲染人工核验
- [x] 2.2 `api_wizard.ts`：`ingestProgress` / `knowledgePoints` 两个调用与类型。验收：build 通过、类型齐全
- [x] 2.3 `WizardView.vue` 第 2 步：3s 自动轮询（pending 存在时启动、终态自停、卸载清理、恢复向导续挂）+「AI 读取进度：已完成 X/N 份」文案。验收：浏览器实测（无 pending 路径 + 恢复续挂走查通过）；**偏差申报：本机未配 MinerU 凭据，真实 pending→轮询→终态停止的可视路径由端点级测试钉住，留待启用 MinerU 的环境实测**
- [x] 2.4 `WizardView.vue` 第 3 步：探测前知识点清单卡（标题路径 + 来源 + 截断告知）+ 门禁收紧提示。验收：浏览器实测（清单与来源归属、门禁文案、无截断场景按 total≤cap 隐藏提示）

## 3. 收尾

- [x] 3.1 全量测试：`.venv/bin/python -m pytest tests/ -q -p no:cacheprovider`。验收：新增 10 用例全过、全量 443 passed（唯一失败=并行会话 renderer 既有失败，基线口径内）
- [x] 3.2 `cd web && npm run build` + `sudo -n systemctl restart trainer-api` + `/api/health` 验活。验收：build 3.68s 通过、health ok、端点 curl+浏览器冒烟（草稿训练端到端走通后删除）
- [x] 3.3 提交（feat 后端 + feat 前端 + docs 规格可拆）+ record `20261129_feat_ingest-progress-gate.md` + 归档 change 回填 Purpose。验收：`openspec validate --all --store store` 不新增失败、git log 分笔可读
