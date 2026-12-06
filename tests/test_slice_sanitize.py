"""切片期内联样式标签清洗（change ``slice-noise-sanitize``）回归钉子。

语雀/Word 导出 md 的 `<font style="...">` / `<span ...>` 噪音必须在切片层确定性
剥离：标题路径干净、正文文本保留、代码围栏内容一字不动、清洗幂等、快照原文不动。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.source import split_markdown  # noqa: E402
from src.services import source_service  # noqa: E402
from src.db import queries  # noqa: E402
from src.db.sqlite import init_db  # noqa: E402

FONT = lambda s: f'<font style="color:rgba(0, 0, 0, 0.82);">{s}</font>'


class TestSliceSanitize(unittest.TestCase):
    def test_heading_path_is_clean(self) -> None:
        md = f"# 总览\n\n正文。\n\n## {FONT('1.')}{FONT(' ')}{FONT('COUNT(1)')}\n\n{FONT('说明文字')}"
        chunks = split_markdown(md)
        paths = [c.heading_path for c in chunks]
        self.assertTrue(all("<" not in p and "font" not in p for p in paths), paths)
        self.assertIn("总览 > 1. COUNT(1)", paths)

    def test_body_tags_unwrapped_text_kept(self) -> None:
        md = f"# 标题\n\n{FONT('1.')}{FONT(' ')}要点内容"
        chunks = split_markdown(md)
        body = chunks[0].text
        self.assertNotIn("<font", body)
        self.assertNotIn("style=", body)
        self.assertIn("1. 要点内容", body)

    def test_code_fence_untouched(self) -> None:
        code_line = '<font style="x">html in code</font>'
        md = f"# 标题\n\n```\n{code_line}\n```\n\n{FONT('围栏外')}"
        chunks = split_markdown(md)
        joined = "\n\n".join(c.text for c in chunks)
        self.assertIn(code_line, joined, "围栏内 HTML 必须原样保留")
        self.assertIn("围栏外", joined)
        self.assertNotIn(">围栏外<", joined, "围栏外正文必须被清洗（标签剥掉）")

    def test_idempotent(self) -> None:
        """对噪音输入切片 == 对手工清洗后的同内容切片（清洗即一次性收敛）。"""
        md = f"# {FONT('标题')}\n\n{FONT('1.')} 正文行\n\n## {FONT('A')}\n\n内容"
        clean = "# 标题\n\n1. 正文行\n\n## A\n\n内容"
        self.assertEqual(
            [(c.heading_path, c.text) for c in split_markdown(md)],
            [(c.heading_path, c.text) for c in split_markdown(clean)],
        )

    def test_empty_heading_after_strip_falls_to_body(self) -> None:
        md = "# 标题\n\n## <font></font>\n\n正文在空标题后"
        chunks = split_markdown(md)
        self.assertTrue(all(c.heading_path == "标题" for c in chunks), [c.heading_path for c in chunks])
        self.assertIn("正文在空标题后", "\n".join(c.text for c in chunks))

    def test_snapshot_stays_raw(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(tmp.name) / "s.db")
        try:
            init_db()
            training = queries.create_training(topic="清洗钉子训练", status="confirmed")
            raw = f"# {FONT('标题')}\n\n{FONT('1.')} 正文"
            source = source_service.create_source(
                int(training.id), type="user_paste", title="T", content=raw
            )
            source_service.parse_source(source.id)
            refreshed = source_service.get_source(source.id)
            self.assertEqual(refreshed.snapshot_text, raw, "快照必须保留原文")
            self.assertFalse(any("<font" in c.text for c in source_service.list_chunks(source.id)))
        finally:
            if old_db is None:
                os.environ.pop("DB_PATH", None)
            else:
                os.environ["DB_PATH"] = old_db
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
