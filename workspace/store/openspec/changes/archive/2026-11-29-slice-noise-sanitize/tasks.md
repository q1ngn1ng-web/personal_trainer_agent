# tasks · slice-noise-sanitize

## 1. 实现

- [x] 1.1 `src/core/source.py`：`_strip_inline_style_tags`（font/span 剥离，围栏感知）+ `split_markdown` 行级接入（标题行先清洗再匹配）。验收：test_slice_sanitize 6 用例全过
- [x] 1.2 幂等与快照钉子：手工清洗版与噪音版切片逐字节一致；parse_source 后 snapshot 与原文一致。验收：测试断言（test_idempotent / test_snapshot_stays_raw）

## 2. 收尾

- [x] 2.1 全量 pytest（464 passed，基线内）+ build/restart + record `20261129_fix_slice-noise-sanitize.md` + 归档。验收：validate --all 不新增失败（33 passed / 1 failed 既有漂移）
