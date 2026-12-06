# mineru-ingest · PDF/Word 经 MinerU 云解析为 Markdown（默认关、失败回落本地）

> **状态：已拍板待实施（2026-11-23 四项拍板）**。依赖：PythonProject16 已验证的
> MinerU v4 云接口姿势（申请链接→上传→轮询→ZIP/full.md，2026-11-28 连通性通过）。

## Why

现有 PDF 解析是 pymupdf 字号启发式：扫描件直接 failed、表格/双栏/公式无能为力——
这是「文档 → 切片 → 题目」链路的**源头上限**。MinerU（vlm）的 full.md 产出
（版式感知 + OCR）正好补这个源头，且产出是 md——与现有 md 原生切片链路无缝对接，
**转换是纯函数（文件→md），下游一行不用动**。

## What Changes（用户拍板）

* **只接管 PDF 与 docx**（xlsx 的表头语义→结构化题目必须留本地，MinerU 会丢结构）；
* **默认关**：env 无 `MINERU_API_TOKEN` 时自动走本地解析；配置 `MINERU_BASE_URL`/
  `MINERU_API_TOKEN`（照 PythonProject16 姿势，不硬编码——开源用户可自部署或跳过）；
* **失败回落本地**：MinerU 失败 → 自动回落现有解析器，parse_error 记「MinerU 失败，
  已回落本地」；两者都失败 → failed + 原因；
* **异步**：解析在后台任务执行（轮询 12s+ 不能阻塞上传请求）——上传立即返回
  `parse_status='pending'`，完成后 ok/failed；
* **docx 对比调研**：docx 同批路由到 MinerU，供质量对比（不满意可改回）。

## 非目标

不做公共转换队列/重试中心；不改切片与出题逻辑；xlsx 本地解析不动；判分区零接触。

## Impact

* 新增 `src/services/mineru_client.py`（httpx，trust_env=False）；`source_service`
  增 pending 创建与后台摄取函数；`app.py` 上传端点路由；前端 pending 徽章 + 刷新；
* 零 schema 变更（parse_status='pending' 既有枚举）。
