"""探测门禁与读取进度（change ``ingest-progress-gate``）回归钉子。

拍板流（2026-11-29）：
1. 服务端硬门禁：存在启用 pending 资料 → probe 409 + 资料清单（端点级，wiring-gap 教训）；
2. 失败资料放行：failed/unsupported 不算读取中，探测照常（题目只基于就绪资料）；
3. 进度端点聚合口径：total/ready/pending/failed/all_settled/can_probe 与逐份状态一致；
4. 知识点清单：与 build_knowledge_points 同口径（去重/来源归属/截断），空资料返回空。
"""
from __future__ import annotations

import json
import os
from unittest import mock
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from src.services import edge_service, plan_service, source_service  # noqa: E402
from src.services import runtime_config_service as svc  # noqa: E402
from src.db import queries  # noqa: E402
from src.db.sqlite import init_db  # noqa: E402


def _doc(*headings: str) -> str:
    """构造含多个 h2 小节的 markdown，每个小节有正文（保证切出切片）。"""
    parts = []
    for index, heading in enumerate(headings):
        parts.append(f"## {heading}\n\n第{index + 1}节正文内容，足够切出一个切片。")
    return "\n\n".join(parts)


class IngestGateBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "gate.db")
        init_db()

        from src.api.app import app

        self.client = TestClient(app)
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "a@example.com", "password": "password8", "display_name": "A"},
        )
        assert resp.status_code == 200, resp.text

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def _new_training(self) -> int:
        resp = self.client.post("/api/wizard/start", json={"topic": "门禁冒烟训练主题描述"})
        assert resp.status_code == 200, resp.text
        return resp.json()["training_id"]

    def _add_ok(self, tid: int, title: str, *headings: str) -> int:
        source = source_service.create_source(
            tid, type="user_paste", title=title, content=_doc(*headings)
        )
        source_service.parse_source(source.id)
        return source.id

    def _probe(self, tid: int):
        return self.client.post(f"/api/wizard/{tid}/probe")

    def _progress(self, tid: int):
        return self.client.get(f"/api/wizard/{tid}/ingest-progress")

    def _points(self, tid: int):
        return self.client.get(f"/api/wizard/{tid}/knowledge-points")


class TestProbeGate(IngestGateBase):
    def test_probe_rejected_while_pending(self) -> None:
        """存在读取中的启用资料 → 409，detail 带资料清单（服务端硬门禁）。"""
        tid = self._new_training()
        self._add_ok(tid, "就绪资料", "已就绪小节")
        source_service.create_source(tid, type="user_paste", title="待读资料.pdf")
        resp = self._probe(tid)
        self.assertEqual(resp.status_code, 409, resp.text)
        self.assertIn("待读资料.pdf", resp.json()["detail"])

    def test_probe_allowed_when_failed_present(self) -> None:
        """失败资料放行（用户拍板：失败的就不管）：探测只基于就绪资料。

        出题函数打桩——本测试钉的是门禁，不依赖 LLM 可用性与网络。"""
        from unittest import mock

        from src.services.edge_service import ProbeItem, ProbeResult

        tid = self._new_training()
        self._add_ok(tid, "就绪资料", "唯一小节")
        failed = source_service.create_source(tid, type="user_paste", title="坏文件.pdf")
        source_service.mark_failed(failed.id, "模拟解析失败")
        stub = ProbeResult(
            training_id=tid,
            items=[
                ProbeItem(
                    knowledge_point="唯一小节",
                    heading_path="唯一小节",
                    difficulty=2,
                    question="探测题干",
                    reference_answer="参考答案",
                )
            ],
            total_points=1,
            selected_points=1,
        )
        with mock.patch(
            "src.services.edge_service.generate_probe_items", return_value=stub
        ):
            resp = self._probe(tid)
        self.assertEqual(resp.status_code, 200, resp.text)
        payload = resp.json()
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["knowledge_point"], "唯一小节")

    def test_probe_400_when_no_ready_chunks(self) -> None:
        """全部终态但无就绪切片 → 既有 400 口径保持不变。"""
        tid = self._new_training()
        resp = self._probe(tid)
        self.assertEqual(resp.status_code, 400, resp.text)

    def test_gate_clears_after_parse(self) -> None:
        """pending 资料到终态后门禁不再拦截（409 → 400：空内容无切片）。"""
        tid = self._new_training()
        pending = source_service.create_source(tid, type="user_paste", title="待读资料.pdf")
        resp = self._probe(tid)
        self.assertEqual(resp.status_code, 409)
        source_service.parse_source(pending.id)  # 空内容 → ok（无切片）
        resp = self._probe(tid)
        self.assertEqual(resp.status_code, 400, resp.text)


class TestIngestProgress(IngestGateBase):
    def test_aggregation_matches_sources(self) -> None:
        """2 ok + 1 pending + 1 failed → 聚合与 spec 场景一致。"""
        tid = self._new_training()
        self._add_ok(tid, "就绪一", "小节甲")
        self._add_ok(tid, "就绪二", "小节乙")
        source_service.create_source(tid, type="user_paste", title="待读.pdf")
        failed = source_service.create_source(tid, type="user_paste", title="坏文件.pdf")
        source_service.mark_failed(failed.id, "模拟失败")

        resp = self._progress(tid)
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        agg = data["aggregate"]
        self.assertEqual(agg["total"], 4)
        self.assertEqual(agg["ready"], 2)
        self.assertEqual(agg["pending"], 1)
        self.assertEqual(agg["failed"], 1)
        self.assertFalse(agg["all_settled"])
        self.assertFalse(agg["can_probe"])
        self.assertEqual(len(data["sources"]), 4)
        pending_row = next(s for s in data["sources"] if s["parse_status"] == "pending")
        self.assertEqual(pending_row["chunk_count"], 0)

    def test_settled_after_parse(self) -> None:
        """全部终态后 all_settled=True、can_probe=True。"""
        tid = self._new_training()
        self._add_ok(tid, "就绪资料", "小节")
        resp = self._progress(tid)
        agg = resp.json()["aggregate"]
        self.assertTrue(agg["all_settled"])
        self.assertTrue(agg["can_probe"])

    def test_forbidden_for_other_user(self) -> None:
        """不可见训练拒绝（不泄露资料清单）。"""
        tid = self._new_training()
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "b@example.com", "password": "password8", "display_name": "B"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        resp = self._progress(tid)
        self.assertEqual(resp.status_code, 403, resp.text)
        resp = self._points(tid)
        self.assertEqual(resp.status_code, 403, resp.text)


class TestKnowledgePoints(IngestGateBase):
    def test_dedup_and_attribution(self) -> None:
        """同标题路径跨资料去重，sources 归属合并；与 count 口径一致。"""
        tid = self._new_training()
        self._add_ok(tid, "资料甲", "共有点", "甲独有")
        self._add_ok(tid, "资料乙", "共有点", "乙独有")
        resp = self._points(tid)
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["cap"], edge_service.MAX_KNOWLEDGE_POINTS)
        shared = next(p for p in data["points"] if p["heading_path"] == "共有点")
        self.assertEqual(shared["sources"], ["资料甲", "资料乙"])
        self.assertEqual(
            data["total"],
            edge_service.count_knowledge_points(tid),
            "与探测出题的知识点计数同口径",
        )

    def test_truncation_is_explicit(self) -> None:
        """超过 cap 只返回前 cap 个，total 保留全量（截断显性化）。"""
        tid = self._new_training()
        headings = tuple(f"小节{index}" for index in range(10))
        self._add_ok(tid, "大部头", *headings)
        data = self._points(tid).json()
        self.assertEqual(data["total"], 10)
        self.assertEqual(len(data["points"]), data["cap"])
        self.assertEqual(
            [p["heading_path"] for p in data["points"]],
            [f"小节{index}" for index in range(data["cap"])],
            "顺序与 build_knowledge_points 一致（按切片顺序）",
        )

    def test_empty_training_returns_empty(self) -> None:
        tid = self._new_training()
        data = self._points(tid).json()
        self.assertEqual(data["total"], 0)
        self.assertEqual(data["points"], [])


class TestWizardGuard(IngestGateBase):
    """detail-source-entry 安全前置：向导端点训练可见性校验（端点级钉子）。"""

    def _register_other(self) -> None:
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "g@example.com", "password": "password8", "display_name": "G"},
        )
        assert resp.status_code == 200, resp.text

    def test_other_user_cannot_write_or_trigger(self) -> None:
        tid = self._new_training()
        self._register_other()
        resp = self.client.post(
            f"/api/wizard/{tid}/sources",
            json={"type": "text", "title": "越权资料", "content": "# x\n\ny"},
        )
        self.assertEqual(resp.status_code, 403, resp.text)
        resp = self.client.post(f"/api/wizard/{tid}/probe")
        self.assertEqual(resp.status_code, 403, resp.text)
        resp = self.client.post(f"/api/wizard/{tid}/activate")
        self.assertEqual(resp.status_code, 403, resp.text)
        resp = self.client.post(f"/api/wizard/{tid}/sources/file", files={"file": ("a.pdf", b"x")})
        self.assertEqual(resp.status_code, 403, resp.text)

    def test_owner_flow_unaffected(self) -> None:
        tid = self._new_training()
        resp = self.client.post(
            f"/api/wizard/{tid}/sources",
            json={"type": "text", "title": "自己的资料", "content": "# 章节\n\n正文"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["parse_status"], "ok")


class TestQuestionTrace(IngestGateBase):
    """question-source-trace：题库来源载荷 + 出处端点可见性。"""

    def _setup_question(self, tid: int) -> list[int]:
        source = self._add_ok(tid, "溯源资料", "来源小节甲", "来源小节乙")
        conn = queries.get_connection()
        try:
            chunk_ids = [
                int(r["id"])
                for r in conn.execute(
                    "SELECT c.id FROM source_chunks c JOIN sources s ON s.id=c.source_id "
                    "WHERE s.id=? ORDER BY c.ordinal LIMIT 2",
                    (source,),
                ).fetchall()
            ]
            conn.execute(
                "INSERT INTO question_bank (training_id, item_key, source_chunk_ids, "
                "knowledge_point, question_text, banked_at) VALUES (?, 'trace-key', ?, "
                "'来源小节甲', '题目干', ?)",
                (tid, json.dumps(chunk_ids), datetime.now(timezone.utc).isoformat()),
            )
            conn.execute(
                "INSERT INTO question_bank (training_id, item_key, source_chunk_ids, "
                "knowledge_point, question_text, banked_at) VALUES (?, 'no-trace-key', NULL, "
                "'无回指', '题目干', ?)",
                (tid, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
        finally:
            conn.close()
        return chunk_ids

    def test_overview_carries_sources(self) -> None:
        tid = self._new_training()
        self._setup_question(tid)
        rows = self.client.get(f"/api/trainings/{tid}/questions").json()["questions"]
        by_key = {r["item_key"]: r for r in rows}
        traced = by_key["trace-key"]
        self.assertTrue(traced["has_trace"])
        self.assertEqual(traced["sources"][0]["title"], "溯源资料")
        self.assertIn("来源小节甲", traced["sources"][0]["heading_path"])
        self.assertFalse(by_key["no-trace-key"]["has_trace"])
        self.assertEqual(by_key["no-trace-key"]["sources"], [])

    def test_chunks_endpoint_visibility(self) -> None:
        tid = self._new_training()
        chunk_ids = self._setup_question(tid)
        resp = self.client.get(f"/api/chunks?ids={','.join(map(str, chunk_ids))}")
        self.assertEqual(resp.status_code, 200, resp.text)
        chunks = resp.json()["chunks"]
        self.assertTrue(all(c["text"] for c in chunks))
        self.assertEqual(chunks[0]["source_title"], "溯源资料")
        # 他人访问 → 403
        self._register_other() if False else None
        resp2 = self.client.post(
            "/api/auth/register",
            json={"email": "c@example.com", "password": "password8", "display_name": "C"},
        )
        self.assertEqual(resp2.status_code, 200)
        resp = self.client.get(f"/api/chunks?ids={','.join(map(str, chunk_ids))}")
        self.assertEqual(resp.status_code, 403, resp.text)

    def test_plan_items_carry_source_docs(self) -> None:
        tid = self._new_training()
        chunk_ids = self._setup_question(tid)
        now = datetime.now(timezone.utc).isoformat()
        conn = queries.get_connection()
        try:
            # 回指在 training_items（按 item_key 与 plan_items 关联），需 path 链
            conn.execute(
                "INSERT INTO training_paths (training_id, version, created_at) VALUES (?, 1, ?)",
                (tid, now),
            )
            path_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO path_stages (path_id, ordinal, title) VALUES (?, 1, '阶段一')",
                (path_id,),
            )
            stage_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO training_items (stage_id, ordinal, title, item_key, "
                "knowledge_point, source_chunk_ids, created_at) "
                "VALUES (?, 1, '溯源训练项', 'trace-key', '来源小节甲', ?, ?)",
                (stage_id, json.dumps(chunk_ids), now),
            )
            conn.execute(
                "INSERT INTO plan_items (training_id, item_key, round_index, kind, due_date, "
                "anchor_date, original_date, status, planned_minutes, created_at) "
                "VALUES (?, 'trace-key', 1, 'train', date('now'), "
                "date('now'), date('now'), 'planned', 10, ?)",
                (tid, now),
            )
            conn.commit()
        finally:
            conn.close()
        data = self.client.get(f"/api/trainings/{tid}/plan-items").json()
        item = next(i for i in data["items"] if i["item_key"] == "trace-key")
        self.assertTrue(item["source_docs"])
        self.assertEqual(item["source_docs"][0]["title"], "溯源资料")


class TestSourceContentView(IngestGateBase):
    """overview-and-coach-intro：资料总览「查看内容」端点可见性与截断。"""

    def test_owner_can_read_content(self) -> None:
        tid = self._new_training()
        long_text = "# 长文档\n\n" + ("正文段落。" * 5000)  # > 20000 字触发截断
        source = source_service.create_source(tid, type="user_paste", title="长文", content=long_text)
        source_service.parse_source(source.id)
        resp = self.client.get(f"/api/sources/{source.id}/content")
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data["title"], "长文")
        self.assertEqual(len(data["snapshot_text"]), 20000)
        self.assertTrue(data["truncated"])
        self.assertGreater(data["chunk_count"], 0)

    def test_other_user_forbidden(self) -> None:
        tid = self._new_training()
        source = source_service.create_source(tid, type="user_paste", title="私有文", content="# x\n\ny")
        source_service.parse_source(source.id)
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "d@example.com", "password": "password8", "display_name": "D"},
        )
        self.assertEqual(resp.status_code, 200)
        resp = self.client.get(f"/api/sources/{source.id}/content")
        self.assertEqual(resp.status_code, 403, resp.text)

    def test_overview_group_has_sample_source_id(self) -> None:
        tid = self._new_training()
        source = self._add_ok(tid, "聚合文", "小节")
        rows = source_service.sources_overview([tid])
        self.assertEqual(len(rows), 1)
        self.assertIn(source, rows[0]["source_ids"])
        self.assertEqual(rows[0]["sample_source_id"], source)


class TestOverviewRelations(IngestGateBase):
    """overview-and-coach-intro 用户拍板：总览按 我的/分享给我/公开 三类区分。"""

    def test_owner_sees_mine(self) -> None:
        tid = self._new_training()
        self._add_ok(tid, "我的资料", "小节")
        rows = self.client.get("/api/sources/overview").json()["sources"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["relations"], ["mine"])

    def _login(self, email: str) -> None:
        resp = self.client.post(
            "/api/auth/login", json={"email": email, "password": "password8"}
        )
        assert resp.status_code == 200, resp.text

    def test_other_user_sees_public_and_shared(self) -> None:
        tid = self._new_training()
        source = self._add_ok(tid, "待公开资料", "小节")
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "e@example.com", "password": "password8", "display_name": "E"},
        )
        self.assertEqual(resp.status_code, 200)
        # 私有：他人看不到
        rows = self.client.get("/api/sources/overview").json()["sources"]
        self.assertEqual(rows, [])
        # 属主把训练 specific 分享给 E → E 视角 shared_with_me
        # （指定人分享要求属主有组织资格 + 收件人是本组织成员——member-invite 口径）
        self._login("a@example.com")
        resp = self.client.post("/api/org/create", json={"name": "溯源测试组"})
        self.assertEqual(resp.status_code, 200, resp.text)
        org_id = resp.json().get("org_id") or resp.json().get("id")
        conn = queries.get_connection()
        try:
            conn.execute(
                "INSERT INTO memberships (user_id, org_id, role, status, created_at) "
                "VALUES ((SELECT id FROM users WHERE email='e@example.com'), ?, 'member', 'active', ?)",
                (org_id, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
        finally:
            conn.close()
        resp = self.client.put(
            f"/api/trainings/{tid}/visibility",
            json={"visibility": "specific", "shared_emails": ["e@example.com"], "confirm_source_ids": [source]},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self._login("e@example.com")
        rows = self.client.get("/api/sources/overview").json()["sources"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["relations"], ["shared_with_me"])
        # 属主改组织公开 → E 视角 public
        self._login("a@example.com")
        resp = self.client.put(
            f"/api/trainings/{tid}/visibility",
            json={"visibility": "public", "confirm_source_ids": [source]},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self._login("e@example.com")
        rows = self.client.get("/api/sources/overview").json()["sources"]
        self.assertEqual(rows[0]["relations"], ["public"])


class TestPregenerateScope(IngestGateBase):
    """pregeneration-scope：预生成三档范围 + 属主 key 守卫（端点级钉子）。"""

    def _seed_rounds(self, tid: int) -> dict[int, int]:
        """3 场：round1/round2 今天到期，round3 +7 天。返回 round→plan_id。"""
        now = datetime.now(timezone.utc).isoformat()
        conn = queries.get_connection()
        out: dict[int, int] = {}
        try:
            for rnd, due in ((1, "date('now')"), (2, "date('now')"), (3, "date('now','+7 day')")):
                cur = conn.execute(
                    "INSERT INTO plan_items (training_id, item_key, round_index, kind, "
                    "due_date, anchor_date, original_date, status, planned_minutes, created_at) "
                    f"VALUES (?, 'scope-key-{rnd}', ?, 'train', {due}, date('now'), {due}, "
                    "'planned', 10, ?)",
                    (tid, rnd, now),
                )
                out[rnd] = int(cur.lastrowid)
            conn.commit()
        finally:
            conn.close()
        return out

    def _pregenerate(self, tid: int, **kwargs) -> tuple[list[int], dict]:
        """调 service 并捕获 ensure_question 实际处理的 plan_id（不出网）。"""
        captured: list[int] = []
        with mock.patch(
            "src.services.answer_service.ensure_question",
            side_effect=lambda plan_id, conn=None: captured.append(int(plan_id)),
        ):
            result = plan_service.pregenerate_questions(tid, **kwargs)
        return captured, result

    def _plan_ids_by_round(self, tid: int) -> dict[int, int]:
        conn = queries.get_connection()
        try:
            rows = conn.execute(
                "SELECT round_index, id FROM plan_items WHERE training_id = ?", (tid,)
            ).fetchall()
        finally:
            conn.close()
        return {int(r["round_index"]): int(r["id"]) for r in rows}

    def test_scope_due_only_today_and_overdue(self) -> None:
        tid = self._new_training()
        by_round = self._seed_rounds(tid)
        captured, result = self._pregenerate(tid, scope="due")
        self.assertEqual(result["scope"], "due")
        self.assertIn(by_round[1], captured)
        self.assertIn(by_round[2], captured)
        self.assertNotIn(by_round[3], captured, "未来场次不出题（等滚动重组定型）")

    def test_scope_round_only_selected_session(self) -> None:
        tid = self._new_training()
        by_round = self._seed_rounds(tid)
        captured, result = self._pregenerate(tid, scope="round", round_index=1)
        self.assertEqual(captured, [by_round[1]])
        captured, _ = self._pregenerate(tid, scope="round", round_index=3)
        self.assertEqual(captured, [by_round[3]], "未来场次显式指定也能出")

    def test_scope_all_unchanged(self) -> None:
        tid = self._new_training()
        by_round = self._seed_rounds(tid)
        captured, _ = self._pregenerate(tid, scope="all")
        self.assertEqual(sorted(captured), sorted(by_round.values()))

    def test_guard_uses_owner_user_settings(self) -> None:
        """env 无 key 但属主 user_settings 配了 key → 预生成仍执行（wiring 钉子）。"""
        tid = self._new_training()
        self._seed_rounds(tid)
        training = queries.get_training(tid)
        owner = int(training.owner_user_id)
        # sqlite.get_connection 每次都 load_dotenv 回填 .env 的 key（不覆盖已存在
        # 变量）——用「置空串」而不是 pop 模拟 env 无 key
        old_key = os.environ.get("DEEPSEEK_API_KEY")
        try:
            os.environ["DEEPSEEK_API_KEY"] = ""
            svc.set_user_settings(owner, {"llm.api_key": "user-key-1234"})
            captured, result = self._pregenerate(tid, scope="due")
            self.assertEqual(result.get("skipped"), None, "属主配置的 key 应通过守卫")
            self.assertTrue(captured)
            # 属主也没配（env 又被移除）→ 显式跳过
            svc.set_user_settings(owner, {"llm.api_key": ""})
            captured, result = self._pregenerate(tid, scope="due")
            self.assertEqual(result.get("skipped"), "llm_unavailable")
            self.assertEqual(captured, [])
        finally:
            if old_key is not None:
                os.environ["DEEPSEEK_API_KEY"] = old_key

    def test_endpoint_default_all_and_round_body(self) -> None:
        tid = self._new_training()
        self._seed_rounds(tid)
        with mock.patch(
            "src.services.answer_service.ensure_question", side_effect=lambda plan_id, conn=None: None
        ):
            resp = self.client.post(f"/api/trainings/{tid}/questions/pregenerate")
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertEqual(resp.json()["scope"], "all")
            self.assertEqual(resp.json()["total"], 3, "端点默认口径与既有契约一致")
            resp = self.client.post(
                f"/api/trainings/{tid}/questions/pregenerate",
                json={"scope": "round", "round": 2},
            )
            self.assertEqual(resp.json()["total"], 1)
            resp = self.client.post(
                f"/api/trainings/{tid}/questions/pregenerate", json={"scope": "round"}
            )
            self.assertEqual(resp.status_code, 400, resp.text)


if __name__ == "__main__":
    unittest.main()
