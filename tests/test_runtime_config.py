"""运行时模型接入配置（change ``runtime-model-config``）回归钉子。

拍板流（2026-11-29）：DB 覆盖 > env 兜底、调用时现读（热生效）、key 打码不回传
明文、MinerU 显式开关+测活、个人模式/管理员可读写。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from src.core.permissions import Role, Viewer  # noqa: E402
from src.db.sqlite import init_db  # noqa: E402
from src.llm import client as llm_client  # noqa: E402
from src.services import mineru_client  # noqa: E402
from src.services import runtime_config_service as svc  # noqa: E402

ENV = {
    "DEEPSEEK_API_KEY": "env-key-abcd1234",
    "DEEPSEEK_BASE_URL": "https://env.example.com",
    "DEEPSEEK_MODEL": "env-model",
    "MINERU_API_TOKEN": "env-token-9999",
    "MINERU_BASE_URL": "https://env.mineru.example.com",
}


class RuntimeConfigBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(Path(self._tmp.name) / "rc.db")
        self._old_env = {k: os.environ.get(k) for k in ENV}
        os.environ.update(ENV)
        init_db()

        from src.api.app import app

        self.client = TestClient(app)
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "rc@example.com", "password": "password8", "display_name": "RC"},
        )
        assert resp.status_code == 200, resp.text

    def tearDown(self) -> None:
        if self._old_db is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._old_db
        for key, old in self._old_env.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()


class TestResolution(RuntimeConfigBase):
    def test_empty_db_falls_back_to_env(self) -> None:
        """DB 无覆盖 → 与 env 快照逐字段一致（「行为不变」钉子）。"""
        settings = svc.llm_settings()
        self.assertEqual(settings["api_key"], ENV["DEEPSEEK_API_KEY"])
        self.assertEqual(settings["base_url"], ENV["DEEPSEEK_BASE_URL"])
        self.assertEqual(settings["model"], ENV["DEEPSEEK_MODEL"])
        self.assertEqual(llm_client.default_model(), ENV["DEEPSEEK_MODEL"])

    def test_db_overrides_env_and_hot(self) -> None:
        svc.set_settings({"llm.model": "db-model", "llm.api_key": "db-key-8888"})
        settings = svc.llm_settings()
        self.assertEqual(settings["model"], "db-model")
        self.assertEqual(settings["api_key"], "db-key-8888")
        self.assertEqual(settings["_api_key_source"], "instance")
        # client 侧同样热生效（每次调用现读）
        self.assertEqual(llm_client.default_model(), "db-model")
        self.assertEqual(llm_client.model_for("edge_probe"), "db-model")

    def test_clear_override_falls_back(self) -> None:
        svc.set_settings({"llm.model": "db-model"})
        svc.set_settings({"llm.model": ""})
        self.assertEqual(svc.llm_settings()["model"], ENV["DEEPSEEK_MODEL"])

    def test_validation_rejects_bad_values(self) -> None:
        with self.assertRaises(svc.ConfigError):
            svc.validate_value("llm.base_url", "not-a-url")
        with self.assertRaises(svc.ConfigError):
            svc.validate_value("mineru.model_version", "x")
        with self.assertRaises(svc.ConfigError):
            svc.validate_value("mineru.enabled", "yes")
        with self.assertRaises(svc.ConfigError):
            svc.validate_value("llm.owner_field", "v")

    def test_mineru_enabled_semantics(self) -> None:
        # env 凭据齐备、无开关 → 既有口径启用
        self.assertTrue(svc.mineru_enabled())
        # 显式关闭 → 凭据齐备也不启用
        svc.set_settings({"mineru.enabled": "false"})
        self.assertFalse(svc.mineru_enabled())
        # 显式 true 不豁免凭据完整性：env 凭据也撤掉 → 未启用
        svc.set_settings({"mineru.enabled": "true"})
        with mock.patch.dict(os.environ, {"MINERU_BASE_URL": "", "MINERU_API_TOKEN": ""}):
            self.assertFalse(svc.mineru_enabled())

    def test_view_masks_secrets(self) -> None:
        svc.set_settings({"llm.api_key": "secret-abcd1234"})
        view = svc.view_settings()
        entry = view["llm"]["api_key"]
        self.assertTrue(entry["configured"])
        self.assertEqual(entry["hint"], "1234")
        self.assertEqual(entry["source"], "instance")
        raw = repr(view)
        self.assertNotIn("secret-abcd1234", raw, "明文 key 不得出现在读视图")
        env_entry = view["mineru"]["api_token"]
        self.assertEqual(env_entry["source"], "env")
        self.assertTrue(env_entry["configured"])


class TestEndpoints(RuntimeConfigBase):
    def test_get_put_roundtrip(self) -> None:
        resp = self.client.put(
            "/api/runtime-config",
            json={"llm": {"model": "roundtrip-model"}, "mineru": {"enabled": "false"}},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["llm"]["model"]["value"], "roundtrip-model")
        self.assertFalse(resp.json()["mineru"]["enabled"]["value"])
        self.assertEqual(resp.json()["mineru"]["enabled"]["source"], "instance")

        got = self.client.get("/api/runtime-config")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["llm"]["model"]["value"], "roundtrip-model")

    def test_put_rejects_bad_value_and_unknown_field(self) -> None:
        resp = self.client.put("/api/runtime-config", json={"llm": {"base_url": "nope"}})
        self.assertEqual(resp.status_code, 400, resp.text)
        resp = self.client.put("/api/runtime-config", json={"llm": {"nope": "v"}})
        self.assertEqual(resp.status_code, 400, resp.text)

    def test_probe_endpoint_shape(self) -> None:
        with mock.patch(
            "src.services.mineru_client.probe_connection",
            return_value={"ok": False, "detail": "token 无效（模拟）"},
        ):
            resp = self.client.post("/api/runtime-config/mineru/test")
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertFalse(resp.json()["ok"])
        self.assertIn("模拟", resp.json()["detail"])

    def test_member_of_org_forbidden(self) -> None:
        """组织内 member 读写都被拒（组织已有管理员时）；个人模式（org_id=None）放行。"""
        from src.api.app import _require_config_manager
        from fastapi import HTTPException

        member = Viewer(user_id=2, org_id=5, role=Role.MEMBER)
        with mock.patch("src.api.app._org_has_active_admin", return_value=True):
            with self.assertRaises(HTTPException) as ctx:
                _require_config_manager(member)
            self.assertEqual(ctx.exception.status_code, 403)

        personal = Viewer(user_id=3, org_id=None, role=Role.MEMBER)
        self.assertEqual(_require_config_manager(personal).user_id, 3)

    def test_member_bootstraps_when_org_has_no_admin(self) -> None:
        """引导期规则：组织内尚无 active 管理员时 member 放行（否则配置入口死局）。"""
        from src.api.app import _require_config_manager

        member = Viewer(user_id=2, org_id=5, role=Role.MEMBER)
        with mock.patch("src.api.app._org_has_active_admin", return_value=False):
            self.assertEqual(_require_config_manager(member).user_id, 2)

    def test_requires_login(self) -> None:
        anon = TestClient(self.client.app, raise_server_exceptions=False)
        resp = anon.get("/api/runtime-config")
        self.assertIn(resp.status_code, (401, 403), resp.text)


class TestMineruClient(RuntimeConfigBase):
    def test_probe_disabled_without_creds(self) -> None:
        old = os.environ.pop("MINERU_API_TOKEN", None)
        try:
            result = svc.mineru_enabled()
            self.assertFalse(result)
        finally:
            if old is not None:
                os.environ["MINERU_API_TOKEN"] = old

    def test_probe_reports_failure_reason(self) -> None:
        """坏凭据时测活返回 ok=false + 原因（mock 网络，不出外网）。"""
        from src.services import mineru_client

        with mock.patch.object(
            mineru_client, "convert_to_markdown", side_effect=mineru_client.MineruError("HTTP 401")
        ):
            result = mineru_client.probe_connection()
        self.assertFalse(result["ok"])
        self.assertIn("401", result["detail"])

    def test_probe_pdf_is_minimal_valid(self) -> None:
        data = mineru_client._probe_pdf_bytes()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"/Type /Catalog", data)
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))


class PerUserBase(RuntimeConfigBase):
    """双用户基建：A（当前会话）+ B（再注册切换 cookie）。"""

    def _register_second(self) -> None:
        resp = self.client.post(
            "/api/auth/register",
            json={"email": "b@example.com", "password": "password8", "display_name": "B"},
        )
        assert resp.status_code == 200, resp.text

    def _new_training(self) -> int:
        resp = self.client.post("/api/wizard/start", json={"topic": "属主解析冒烟训练主题"})
        assert resp.status_code == 200, resp.text
        return resp.json()["training_id"]


class TestThreeLayerResolution(PerUserBase):
    def test_user_overrides_instance_overrides_env(self) -> None:
        """逐字段三层：user > instance > env；用户只配 model 时 key 仍走实例层。"""
        svc.set_settings({"llm.model": "instance-model", "llm.api_key": "instance-key-1111"})
        svc.set_user_settings(1, {"llm.model": "user-model"})
        mine = svc.llm_settings(user_id=1)
        self.assertEqual(mine["model"], "user-model")
        self.assertEqual(mine["api_key"], "instance-key-1111", "未覆盖字段回落实例层")
        theirs = svc.llm_settings(user_id=2)
        self.assertEqual(theirs["model"], "instance-model")

    def test_user_clear_falls_back_to_instance(self) -> None:
        svc.set_user_settings(1, {"llm.model": "user-model"})
        svc.set_user_settings(1, {"llm.model": ""})
        self.assertEqual(svc.llm_settings(user_id=1)["model"], ENV["DEEPSEEK_MODEL"])

    def test_user_false_disables_mineru_despite_creds(self) -> None:
        svc.set_user_settings(1, {"mineru.enabled": "false"})
        self.assertTrue(svc.mineru_enabled())  # 实例层/env 视角不受影响
        self.assertFalse(svc.mineru_enabled(user_id=1))

    def test_training_owner_resolution(self) -> None:
        """训练内调用按属主解析：A 的训练用 A 的覆盖，B 的训练用 B 的。"""
        svc.set_settings({"llm.model": "instance-model"})
        svc.set_user_settings(1, {"llm.model": "owner-model"})
        tid = self._new_training()  # 属主 = 当前用户 A(user_id=1)
        self.assertEqual(
            svc.llm_settings_for_training(tid)["model"], "owner-model"
        )
        self.assertEqual(svc.llm_settings_for_training(None)["model"], "instance-model")

    def test_complete_uses_owner_settings(self) -> None:
        """complete() 按 training_id 贯通属主配置到 HTTP 调用（mock 不出网）。"""
        svc.set_user_settings(1, {"llm.model": "owner-model"})
        tid = self._new_training()
        captured: dict = {}

        def fake_call(messages, temperature=None, model=None, settings=None):
            captured["model"] = model
            captured["api_key"] = (settings or {}).get("api_key")
            return "not json", 1, 1  # 触发校验失败→重试→最终异常，但捕获已发生

        with mock.patch.object(llm_client, "_call_api", side_effect=fake_call):
            try:
                llm_client.complete(
                    "edge_probe",
                    {"topic": "x", "goal": {}, "knowledge_points": "kp 片段"},
                    training_id=tid,
                    max_attempts=1,
                )
            except Exception:
                pass
        self.assertEqual(captured["model"], "owner-model")


class TestMyEndpoints(PerUserBase):
    def test_my_roundtrip_and_masking(self) -> None:
        resp = self.client.put(
            "/api/my/runtime-config",
            json={"llm": {"model": "my-model", "api_key": "secret-abcd1234"}},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["llm"]["model"]["value"], "my-model")
        self.assertEqual(resp.json()["llm"]["model"]["source"], "user")
        key = resp.json()["llm"]["api_key"]
        self.assertEqual(key["source"], "user")
        self.assertEqual(key["hint"], "1234")
        self.assertNotIn("secret-abcd1234", repr(resp.json()))
        got = self.client.get("/api/my/runtime-config")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["llm"]["model"]["value"], "my-model")

    def test_my_rejects_bad_value(self) -> None:
        resp = self.client.put("/api/my/runtime-config", json={"mineru": {"model_version": "x"}})
        self.assertEqual(resp.status_code, 400, resp.text)

    def test_my_requires_login(self) -> None:
        anon = TestClient(self.client.app, raise_server_exceptions=False)
        resp = anon.get("/api/my/runtime-config")
        self.assertIn(resp.status_code, (401, 403), resp.text)

    def test_users_are_isolated(self) -> None:
        self.client.put("/api/my/runtime-config", json={"llm": {"model": "a-model"}})
        self._register_second()
        got = self.client.get("/api/my/runtime-config")
        self.assertEqual(got.json()["llm"]["model"]["value"], ENV["DEEPSEEK_MODEL"], "B 未配置→env")
        self.client.put("/api/my/runtime-config", json={"llm": {"model": "b-model"}})
        self.assertEqual(self.client.get("/api/my/runtime-config").json()["llm"]["model"]["value"], "b-model")

    def test_upload_routes_by_uploader_config(self) -> None:
        """A 显式关闭 MinerU → 本地同步解析；B 未覆盖 → env 凭据启用 → pending。"""
        svc.set_user_settings(1, {"mineru.enabled": "false"})
        tid = self._new_training()
        resp = self.client.post(
            f"/api/wizard/{tid}/sources/file", files={"file": ("a.pdf", b"%PDF-1.4 fake")}
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertNotEqual(resp.json()["parse_status"], "pending", "A 关闭开关→本地同步解析")

        self._register_second()
        tid_b = self._new_training()
        with mock.patch.object(
            mineru_client, "convert_to_markdown", return_value="# B 的云解析\n\n内容"
        ):
            resp = self.client.post(
                f"/api/wizard/{tid_b}/sources/file",
                files={"file": ("b.pdf", b"%PDF-1.4 fake")},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["parse_status"], "pending", "B 未覆盖→env 凭据启用→pending")


if __name__ == "__main__":
    unittest.main()
