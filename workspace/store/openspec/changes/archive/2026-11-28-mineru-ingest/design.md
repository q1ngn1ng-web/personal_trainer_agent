# mineru-ingest · 设计

## D1 接入点收敛在上传端点（其他 create_source_from_file 调用方不受影响）

`POST /api/wizard/{id}/sources/file`：后缀 ∈ {.pdf, .docx} 且 `mineru_client.is_enabled()`
→ 创建 parse_status='pending' 的 source → BackgroundTasks 调
`source_service.ingest_via_mineru(source_id, filename, data)`；其余后缀/未启用 →
现同步路径原样。其他 create_source_from_file 调用方零变化。

## D2 MinerU 客户端（httpx，trust_env=False）

```
is_enabled() = MINERU_API_TOKEN 且 MINERU_BASE_URL 均配置
convert_to_markdown(filename, data) -> str
  1. POST {base}/file-urls/batch  {language:"ch", files:[{name, is_ocr:true}], model_version:"vlm"}
     → batch_id + 每文件签名 PUT url
  2. PUT 上传原始字节（Session trust_env=False，避免代理干扰——PythonProject16 验证结论）
  3. GET {base}/extract-results/batch/{batch_id} 轮询（间隔 2s，上限 180s）
  4. 完成后下载 state=done 的 full.md（ZIP 内），返回文本
任一步失败/超时 → MineruError（携带原因）
```

## D3 后台摄取与回落（source_service.ingest_via_mineru）

```
try: md = mineru_client.convert_to_markdown(...)
     → UPDATE sources SET snapshot_text=md → parse_source(id) → ok
except MineruError:
     → 回落本地 parse_file(filename, data)
        成功 → snapshot+parse_source → ok，parse_error 记「MinerU 失败，已回落本地解析：原因」
        失败 → mark_failed（两者原因都记录）
```
回落是**自动且标注**的（用户拍板 2）：不断链、不静默。

## D4 前端最小接入

pending 徽章「解析中（MinerU）」+ 资料列表刷新按钮；探测门禁（probeReady 要求
parse ok）天然拦住未完成的 pending——不需要新状态机。
