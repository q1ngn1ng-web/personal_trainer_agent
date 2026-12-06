# 2026-11-23 · 资料批量上传 + 「文档怎么变成题目」全链路梳理

> 类型：feat + 调研 ｜ 用户需求：①批量上传文件；②"上传上去的文档怎么转成题目
> 是个大问题，值得再搞清楚"——为 MinerU（mineru-ingest）立项做前置调查

## 批量上传（feat）

- 文件输入 `multiple`；选中文件列表预览（数量 + 名称）；
- 逐个上传解析（后端单文件同步端点不变，循环在前端——便于**逐个报结果**），
  上传中显示「i/N：当前文件名」；
- 结果：成功 toast 汇总；失败逐个列出「文件名：原因」（不支持的格式 / 解析失败
  不再静默吞掉）；
- 线上验证：两份 md 一次会话 2/2 成功、切片正常生成。

## 「文档怎么变成题目」全链路（代码级核实）

```
文件上传 POST /api/wizard/{tid}/sources/file        ← app.py wizard_upload_source
  └─ source_service.create_source_from_file          ← doc_parser.parse_file
       parse_pdf（pymupdf 字号启发式）/ parse_docx / parse_xlsx（表头语义→题目） / parse_text
       → snapshot_text（带 ## 标记的 md）
  └─ parse_source → split_markdown                   ← src/core/source.py
       标题层级栈切片（同级标题是兄弟不是父子）；超长递归切、保留标题前缀
       → source_chunks（ordinal / heading_path / text / char_count）

理解探测（向导第 3 步）POST /probe                   ← edge_service
  └─ 每个知识点一道探测题 → 判定 mastered / edge / unreached → 状态进 path 骨架

路径生成 generate_path → generate_plan
  └─ path_service._edge_context：enabled 资料 source_chunks 的
     heading_path 叶子 + 全路径 → 「知识点 → 切片ID」映射（同一知识点两个键都登记）
  └─ _attach_sources：训练项.source_chunk_ids = 该知识点切片[:5]（找不到留空，不编造）

出题 answer_service.ensure_question
  └─ _task_context：plan_item + training_items.source_chunk_ids
  └─ _sample_text：取切片原文（ORDER BY ordinal LIMIT 2）截断 SAMPLE_CHARS=600 字
  └─ LLM 出题助手：只依据片段出题 → 题目落 plan_items.question
```

## 搞清楚的三个薄弱点（这是用户直觉"这里有大问题"的实处）

1. **切片锚定靠"知识点名 = 标题叶子"字面匹配**（`_edge_context` 的 mapping）——
   标题写法与知识点名稍有出入就映射不到切片 → `source_chunk_ids` 空 → 出题时
   **没有资料片段**，模型凭知识点名裸出题（资料接地失效）。MinerU 的高质量标题
   会改善命中，但匹配算法本身值得升级（模糊/语义匹配）；
2. **出题片段只有 600 字、且只取 2 个切片**（`LIMIT 2` + SAMPLE_CHARS）——长章节
   的后半部分永远进不了题目视野；切片超长时递归硬切 600 字也可能把上下文切断；
3. **PDF 解析质量是源头上限**：字号启发式对扫描件/表格/双栏无能为力（扫描件直接
   failed）——MinerU 方向（已拍板：只接管 PDF、失败回落本地、默认关、docx 对比
   调研）正是治这个的源头升级。

## 后续

- mineru-ingest change：等本批落地后的空档实施（四项拍板已在案）；
- 薄弱点 1/2（锚定匹配升级、片段窗口扩大）登记 backlog——与 MinerU 改善标题质量
  形成配合，但不阻塞。
