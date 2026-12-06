"""仪表盘与周复盘端点测试（第一版 Streamlit → Vue 迁移的回归钉子）。"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import queries  # noqa: E402
from src.db.sqlite import init_db  # noqa: E402
from src.services import path_service, plan_service  # noqa: E402


def _skeleton(training_id: int) -> path_service.PathSkeleton:
    return path_service.PathSkeleton(
        training_id=training_id,
        horizon_weeks=2,
        weekly_frequency=3,
        daily_budget_minutes=30,
        stages=[
            path_service.PlannedStage(
                title="阶段一",
                goal="打底",
                items=[
                    path_service.PlannedItem(
                        title="持久化机制",
                        item_type="memory",
                        difficulty=2,
                        knowledge_point="RDB",
                        minutes=10,
                    )
                ],
            )
        ],
    )


class TestDashboardAndReview(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "dash.db")
        init_db()

        # 周复盘的 LLM 走启发式兜底（不联网）
        from src.llm import client as client_module

        self._client = client_module
        self._orig_call_api = client_module._call_api

        def _no_key(messages, *args, **kwargs):  # noqa: ANN001, ANN003
            raise client_module.LLMError("no key in test")

        client_module._call_api = _no_key

        training = queries.create_training(topic="Redis 持久化", status="active")
        queries.update_training(
            training.id,
            created_at=f"{(date.today() - timedelta(days=3)).isoformat()}T10:00:00+08:00",
        )
        path_service.save_skeleton(_skeleton(training.id))
        plan_service.generate_plan(training.id)
        self.training = training

        from fastapi.testclient import TestClient

        from src.api.app import app

        self.client = TestClient(app)
        reg = self.client.post(
            "/api/auth/register",
            json={"email": "o@example.com", "password": "password8", "display_name": "O"},
        )
        self.assertEqual(reg.status_code, 200)
        # member-invite：注册不再自动进组——显式入默认组织（本测试依赖组织可见性口径）
        from src.services.org_service import add_membership

        add_membership(reg.json()["viewer"]["user_id"], 1, role="member")

    def tearDown(self) -> None:
        self._client._call_api = self._orig_call_api
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_dashboard_endpoint(self) -> None:
        resp = self.client.get("/api/dashboard")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertGreaterEqual(body["total_all"], 1)
        match = [t for t in body["trainings"] if t["training_id"] == self.training.id]
        self.assertTrue(match, "仪表盘应包含本次训练")
        row = match[0]
        # 知识点覆盖（2026-11-22 用户需求）：payload 必须携带，前端 chips 才有数据
        self.assertIn("knowledge_points_total", row)
        self.assertIn("knowledge_points_covered", row)
        self.assertIn("item_count", row)
        self.assertGreaterEqual(row["item_count"], 1, "有路径的训练必须有题量")
        self.assertGreaterEqual(row["knowledge_points_total"], 1, "必须能看到知识点")
        self.assertIn("consecutive_days", match[0])
        self.assertIn("today_completion", match[0])
        self.assertEqual(match[0]["status"], "active")

    def test_review_prepare_uses_heuristic_fallback(self) -> None:
        resp = self.client.get(f"/api/trainings/{self.training.id}/review/weekly")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("week_start", body["metrics"])
        self.assertIn("next_week_focus", body["suggestion"])
        self.assertTrue(body["suggestion"]["fallback_used"], "断路环境下应使用启发式兜底")
        self.assertFalse(body["applied"])

    def test_review_apply_persists_and_archives(self) -> None:
        prep = self.client.get(f"/api/trainings/{self.training.id}/review/weekly").json()
        apply_resp = self.client.post(
            f"/api/trainings/{self.training.id}/review/apply",
            json={"suggestion": prep["suggestion"]},
        )
        self.assertEqual(apply_resp.status_code, 200)
        self.assertTrue(apply_resp.json()["applied"])

        conn = queries.get_connection()
        try:
            archives = conn.execute(
                "SELECT user_action FROM review_archives WHERE training_id = ?", (self.training.id,)
            ).fetchall()
            baseline = conn.execute(
                "SELECT COUNT(*) FROM baseline_history WHERE training_id = ?", (self.training.id,)
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual([a["user_action"] for a in archives], ["confirmed"])
        self.assertGreaterEqual(baseline, 1, "应用建议必须写基线历史")

    def test_review_skip_archives_without_changes(self) -> None:
        skip_resp = self.client.post(f"/api/trainings/{self.training.id}/review/skip")
        self.assertEqual(skip_resp.status_code, 200)
        self.assertFalse(skip_resp.json()["applied"])

        conn = queries.get_connection()
        try:
            archives = conn.execute(
                "SELECT user_action FROM review_archives WHERE training_id = ?", (self.training.id,)
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual([a["user_action"] for a in archives], ["skipped"])



class TestDailyActivityGranularity(unittest.TestCase):
    """热力悬停粒度（用户拍板 2026-11-29）：逐日 训练数/知识点数/题数。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "heat.db")
        init_db()
        self.training = queries.create_training(topic="热力粒度训练", status="active")
        conn = queries.get_connection()
        try:
            # 两条尝试（同训练不同 item），题库回指两个知识点
            conn.execute(
                "INSERT INTO practice_attempts (training_id, item_key, result, created_at) "
                "VALUES (?, 'k1', 'pass', datetime('now'))",
                (self.training.id,),
            )
            conn.execute(
                "INSERT INTO practice_attempts (training_id, item_key, result, created_at) "
                "VALUES (?, 'k2', 'fail', datetime('now'))",
                (self.training.id,),
            )
            for key, kp in (("k1", "知识点甲"), ("k2", "知识点乙")):
                conn.execute(
                    "INSERT INTO question_bank (training_id, item_key, knowledge_point, banked_at) "
                    "VALUES (?, ?, ?, datetime('now'))",
                    (self.training.id, key, kp),
                )
            conn.commit()
        finally:
            conn.close()

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_daily_activity_carries_trainings_and_knowledge_points(self) -> None:
        from src.services.progress_service import daily_activity

        rows = daily_activity(7)
        today = rows[-1]
        self.assertEqual(today["count"], 2)
        self.assertEqual(today["trainings"], 1, "同训练两条尝试 → 去重 1 个训练")
        self.assertEqual(today["knowledge_points"], 2, "两个不同知识点")
        self.assertEqual(rows[0]["count"], 0, "零天补 0")

    def test_visibility_filter_empty_set_yields_all_zero(self) -> None:
        from src.services.progress_service import daily_activity

        rows = daily_activity(7, training_ids=set())
        self.assertTrue(all(r["count"] == 0 for r in rows))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
