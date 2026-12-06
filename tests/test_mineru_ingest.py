"""MinerU 云解析摄取（change ``mineru-ingest``）回归钉子。

四条拍板流：
1. 启用流：pdf/docx + 凭据齐 → pending → 后台 MinerU → md → 切片 → ok；
2. 回落流：MinerU 失败 → 本地解析兜底（ok + parse_error 标注回落原因）；
   双失败 → failed（两者原因都记录）；
3. 未配置流：无凭据 → 行为与本 change 之前一致（同步本地解析）；
4. xlsx 永远走本地结构化解析（MUST NOT 经 MinerU）。
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from src.db import queries  # noqa: E402
from src.db.sqlite import init_db  # noqa: E402
from src.services import mineru_client, source_service  # noqa: E402

MINERU_MD = "# 云端解析的章节\n\n这是 MinerU 解析出的正文内容，包含表格与标题结构。"


def _fake_mineru_ok(filename: str, data: bytes, **_: object) -> str:
    # **_ 兼容 per-user-model-config 的 user_id kwarg
    return MINERU_MD


def _fake_mineru_fail(filename: str, data: bytes, **_: object) -> str:
    raise mineru_client.MineruError("解析任务失败：err_msg 模拟")


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "mineru.db")
        init_db()

        from src.api.app import app

        self.client = TestClient(app)
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "m@example.com", "password": "password8", "display_name": "M"},
        )
        assert resp.status_code == 200, resp.text

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        for key in ("MINERU_API_TOKEN", "MINERU_BASE_URL"):
            os.environ.pop(key, None)
        self._tmp.cleanup()

    def _new_training(self) -> int:
        resp = self.client.post("/api/wizard/start", json={"topic": "MinerU 冒烟训练描述"})
        assert resp.status_code == 200, resp.text
        return resp.json()["training_id"]

    def _upload(self, tid: int, filename: str, data: bytes):
        return self.client.post(
            f"/api/wizard/{tid}/sources/file",
            files={"file": (filename, data)},
        )

    def _source(self, source_id: int):
        return source_service.get_source(source_id)

    def _chunks(self, source_id: int) -> int:
        conn = queries.get_connection()
        try:
            return conn.execute(
                "SELECT COUNT(*) AS n FROM source_chunks WHERE source_id = ?", (source_id,)
            ).fetchone()["n"]
        finally:
            conn.close()


class TestEnabledFlow(_Base):
    """启用流：pending → 后台 MinerU → md → 切片 → ok（TestClient 同步执行后台任务）。"""

    def setUp(self) -> None:
        super().setUp()
        os.environ["MINERU_API_TOKEN"] = "sk-test"
        os.environ["MINERU_BASE_URL"] = "https://mineru.example/api/v4"

    def test_pdf_pending_then_ok_with_chunks(self) -> None:
        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=_fake_mineru_ok
        ):
            tid = self._new_training()
            resp = self._upload(tid, "讲义.pdf", b"%PDF-1.4 fake bytes")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["parse_status"], "pending", "立即返回解析中")

            source = self._source(resp.json()["id"])
            self.assertEqual(source.parse_status, "ok", "后台完成后转 ok")
            self.assertIn("云端解析的章节", source.snapshot_text)
            self.assertGreater(self._chunks(source.id), 0, "按 md 标题切片")

    def test_docx_routed_through_mineru(self) -> None:
        """docx 同批走 MinerU（用户拍板 4：对比质量）。"""
        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=_fake_mineru_ok
        ):
            tid = self._new_training()
            resp = self._upload(tid, "讲义.docx", b"fake docx bytes")
            self.assertEqual(resp.json()["parse_status"], "pending")
            source = self._source(resp.json()["id"])
            self.assertIn(MINERU_MD.split("\n")[0], source.snapshot_text or "")


class TestFallbackFlow(_Base):
    """回落流（用户拍板 2）：MinerU 失败 → 本地解析兜底 + 显式标注；双失败 → failed。"""

    def setUp(self) -> None:
        super().setUp()
        os.environ["MINERU_API_TOKEN"] = "sk-test"
        os.environ["MINERU_BASE_URL"] = "https://mineru.example/api/v4"

    def test_fallback_to_local_parser(self) -> None:
        """MinerU 失败 → 本地 pymupdf 解析成功 → ok + parse_error 标注回落。"""
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Fallback local parse content for mineru test")
        pdf_bytes = doc.tobytes()
        doc.close()

        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=_fake_mineru_fail
        ):
            tid = self._new_training()
            resp = self._upload(tid, "讲义.pdf", pdf_bytes)
            self.assertEqual(resp.json()["parse_status"], "pending")

        source = self._source(resp.json()["id"])
        self.assertEqual(source.parse_status, "ok", "回落本地成功")
        self.assertIn("MinerU 失败", source.parse_error or "", "回落必须显式标注")

    def test_double_failure_marks_failed(self) -> None:
        """MinerU 与本地解析都失败 → failed，两个原因都记录。"""
        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=_fake_mineru_fail
        ):
            tid = self._new_training()
            resp = self._upload(tid, "坏文件.pdf", b"%PDF-1.4 broken")
            self.assertEqual(resp.json()["parse_status"], "pending")

        source = self._source(resp.json()["id"])
        self.assertEqual(source.parse_status, "failed")
        self.assertIn("MinerU 失败", source.parse_error or "")
        self.assertIn("本地解析也失败", source.parse_error or "")


class TestDisabledAndXlsx(unittest.TestCase):
    """未配置流（用户拍板 3）+ xlsx 永远本地（spec 硬规则）。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "disabled.db")
        for key in ("MINERU_API_TOKEN", "MINERU_BASE_URL"):
            os.environ.pop(key, None)
        init_db()

        from src.api.app import app

        self.client = TestClient(app)
        self.client.post(
            "/api/auth/register",
            json={"email": "d@example.com", "password": "password8", "display_name": "D"},
        )

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_pdf_without_credentials_uses_local(self) -> None:
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Local parser only content")
        pdf_bytes = doc.tobytes()
        doc.close()

        resp = self.client.post("/api/wizard/start", json={"topic": "未配置凭据训练描述"})
        tid = resp.json()["training_id"]
        resp = self.client.post(
            f"/api/wizard/{tid}/sources/file", files={"file": ("讲义.pdf", b"%PDF-1.4 fake")}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp.json()["parse_status"], "ok", "未配置凭据 → 同步本地解析（非 pending）"
        )

    def test_xlsx_never_routes_through_mineru(self) -> None:
        """即使启用了 MinerU，xlsx 也走本地结构化解析（spec 硬规则）。"""
        import openpyxl

        os.environ["MINERU_API_TOKEN"] = "sk-test"
        os.environ["MINERU_BASE_URL"] = "https://mineru.example/api/v4"
        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=_fake_mineru_ok
        ) as fake_convert:
            resp = self.client.post("/api/wizard/start", json={"topic": "未配置凭据训练描述"})
            tid = resp.json()["training_id"]
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.append(["题干", "选项A", "选项B", "正确答案", "解析"])
            sheet.append(["Redis 的 SET 是什么？", "集合", "列表", "集合", "无序集合"])
            buffer = io.BytesIO()
            workbook.save(buffer)
            resp = self.client.post(
                f"/api/wizard/{tid}/sources/file",
                files={"file": ("题库.xlsx", buffer.getvalue())},
            )
            fake_convert.assert_not_called(), "xlsx MUST NOT 经 MinerU"
        self.assertEqual(resp.status_code, 200)
        self.assertNotEqual(resp.json()["parse_status"], "pending")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
