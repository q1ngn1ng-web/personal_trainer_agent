# mineru-ingest · 任务清单（已实施 2026-11-29）

- [x] 1.1 `mineru_client.py`：env 配置 / is_enabled / convert_to_markdown（上传→轮询→full.md，httpx trust_env=False，超时上限）
- [x] 1.2 上传端点路由：pdf/docx + 启用 → pending source + BackgroundTasks 后台摄取；其余原样
- [x] 1.3 `ingest_via_mineru`：MinerU → snapshot+切片 → ok；失败回落本地 parse_file（标注）；双失败 → failed
- [x] 1.4 前端：pending 徽章「解析中（MinerU）」+ 资料列表刷新按钮
- [x] 1.5 测试：启用流（stub MinerU→ok+切片）、回落流（MinerU 失败→本地 ok+标注）、未配置流（行为不变）、xlsx 不经 MinerU；build+重启
- [x] 1.6 record + validate + 归档
