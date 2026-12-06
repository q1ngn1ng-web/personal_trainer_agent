# 2026-11-29 · MinerU 云解析摄取（mineru-ingest）

> 类型：feat ｜ 对应 change：`mineru-ingest`（tasks 全勾）｜ 用户四项拍板全部落地
> 前置调研：PythonProject16 已验证的调用姿势 + 本会话真凭据连通复验

## 实施

- **mineru_client.py**（httpx，trust_env=False——签名 URL 直连必须禁代理，PythonProject16
  验证结论）：POST /file-urls/batch（vlm, is_ocr, language=ch）→ PUT 上传 →
  GET /extract-results/batch/{id} 轮询（2s 间隔 / 180s 上限）→ 下载 ZIP 取 full.md。
  env 双凭据齐备才启用（**默认关**，用户拍板 3）；任一步失败 → MineruError 带原因。
- **上传端点路由**（design D1）：后缀 ∈ {.pdf, .docx} 且启用 → 创建 pending source +
  BackgroundTasks 后台摄取；其余后缀/未启用 → 既有同步路径原样。其他
  create_source_from_file 调用方零变化。
- **ingest_via_mineru**（design D3）：MinerU → snapshot=md → parse_source 切片 → ok；
  失败 → 自动回落本地 parse_file → ok + **parse_error 标注回落原因**（标注必须在
  parse_source **之后**写——它会清 parse_error，首轮测试抓出）；双失败 → failed
  记录两者原因。无部分生效。
- **前端**：pending 徽章「解析中（MinerU）」+ 资料列表「↻ 刷新」按钮
  （云端解析在后台进行）；探测门禁沿用「解析成功且有切片」口径。

## 拍板与口径

- 只接管 PDF/docx（xlsx 表头语义→结构化题目必须留本地——MinerU 会丢结构，spec 硬
  规则 + 测试钉死 convert 不被调用）；
- 失败回落本地且**显式标注**（parse_error），非静默替换；
- 默认关：env 无凭据行为与本 change 之前逐字节一致（测试钉死）。

## 真凭据连通验证（不写库）

PythonProject16/.env 的真实凭据灌入 → 构造 PDF → convert_to_markdown → 返回
full.md 内容完整（68 字验证文本原样回来）。

## 验证

- `test_mineru_ingest.py` 6 用例：启用流（pending→ok+切片）、docx 路由、回落流
  （标注 + 双失败 failed）、未配置流、xlsx 不经 MinerU；
- 全量 **428 passed**（唯一失败=并行基线 renderer 项）；build 通过、服务已重启。
- 实施坑：parse_source 成功路径清 parse_error——回落标注必须后置写（测试抓出）。
