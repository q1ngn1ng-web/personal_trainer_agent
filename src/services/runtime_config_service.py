"""运行时模型接入配置（change ``runtime-model-config``）。

LLM（OpenAI 兼容端点）与 MinerU 的接入参数：DB（app_settings）覆盖优先、env 兜底、
每次调用现读（热生效）。key/token 明文只在写入与调用侧出现，读视图一律打码。

键白名单与值规则：
- ``llm.api_key`` / ``llm.base_url`` / ``llm.model``
- ``mineru.api_token`` / ``mineru.base_url`` / ``mineru.model_version``（vlm|pipeline）
- ``mineru.enabled``（'true'/'false'；未设置=既有「双凭据齐备即启用」口径）

空串=清除该覆盖（回落 env）。
"""
from __future__ import annotations

import logging
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from src.db.sqlite import get_connection

logger = logging.getLogger("src.services.runtime_config_service")

#: 键白名单 → 值校验器
LLM_API_KEY_KEY = "llm.api_key"
LLM_BASE_URL_KEY = "llm.base_url"
LLM_MODEL_KEY = "llm.model"
MINERU_TOKEN_KEY = "mineru.api_token"
MINERU_BASE_KEY = "mineru.base_url"
MINERU_MODEL_KEY = "mineru.model_version"
MINERU_ENABLED_KEY = "mineru.enabled"

SECRET_KEYS: frozenset[str] = frozenset({LLM_API_KEY_KEY, MINERU_TOKEN_KEY})
MINERU_MODEL_VERSIONS: tuple[str, ...] = ("vlm", "pipeline")
_BASE_URL_RE = re.compile(r"^https?://\S+$")

#: 允许写入的全部键（写入口按此过滤，多一个键都拒绝）
ALLOWED_KEYS: frozenset[str] = frozenset(
    {LLM_API_KEY_KEY, LLM_BASE_URL_KEY, LLM_MODEL_KEY,
     MINERU_TOKEN_KEY, MINERU_BASE_KEY, MINERU_MODEL_KEY, MINERU_ENABLED_KEY}
)


class ConfigError(ValueError):
    """值校验失败（端点层转 400）。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(conn: sqlite3.Connection | None = None) -> sqlite3.Connection:
    return conn if conn is not None else get_connection()


def _raw_get(key: str, *, conn: sqlite3.Connection | None = None) -> str | None:
    """读实例层覆盖值；None=未覆盖。"""
    active = _connect(conn)
    own = conn is None
    try:
        row = active.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        ).fetchone()
    finally:
        if own:
            active.close()
    if row is None:
        return None
    return str(row["value"] if row["value"] is not None else "")


def _user_get(user_id: int | None, key: str, *, conn: sqlite3.Connection | None = None) -> str | None:
    """读用户层覆盖值（per-user-model-config）；None=未覆盖。"""
    if user_id is None:
        return None
    active = _connect(conn)
    own = conn is None
    try:
        row = active.execute(
            "SELECT value FROM user_settings WHERE user_id = ? AND key = ?",
            (int(user_id), key),
        ).fetchone()
    finally:
        if own:
            active.close()
    if row is None:
        return None
    return str(row["value"] if row["value"] is not None else "")


def validate_value(key: str, value: str) -> str:
    """白名单键的值校验；返回清洗后的值（空串=清除覆盖）。"""
    if key not in ALLOWED_KEYS:
        raise ConfigError(f"不支持的配置键：{key}")
    text = str(value or "").strip()
    if not text:
        return ""  # 清除覆盖
    if key in (LLM_BASE_URL_KEY, MINERU_BASE_KEY) and not _BASE_URL_RE.match(text):
        raise ConfigError(f"{key} 必须是 http(s):// 开头的完整地址")
    if key == MINERU_MODEL_KEY and text not in MINERU_MODEL_VERSIONS:
        raise ConfigError(f"{key} 只支持 {'/'.join(MINERU_MODEL_VERSIONS)}")
    if key == MINERU_ENABLED_KEY and text.lower() not in ("true", "false"):
        raise ConfigError(f"{key} 只支持 true/false")
    return text.lower() if key == MINERU_ENABLED_KEY else text


def set_settings(values: dict[str, Any], *, conn: sqlite3.Connection | None = None) -> None:
    """按白名单批量写入/清除实例层覆盖。值经 :func:`validate_value` 校验。"""
    active = _connect(conn)
    own = conn is None
    try:
        for key, raw in dict(values or {}).items():
            cleaned = validate_value(key, str(raw if raw is not None else ""))
            if cleaned:
                active.execute(
                    "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                    "updated_at = excluded.updated_at",
                    (key, cleaned, _now()),
                )
            else:
                active.execute("DELETE FROM app_settings WHERE key = ?", (key,))
        if own:
            active.commit()
    finally:
        if own:
            active.close()


def set_user_settings(
    user_id: int, values: dict[str, Any], *, conn: sqlite3.Connection | None = None
) -> None:
    """按白名单批量写入/清除用户层覆盖（per-user-model-config）。"""
    active = _connect(conn)
    own = conn is None
    try:
        for key, raw in dict(values or {}).items():
            cleaned = validate_value(key, str(raw if raw is not None else ""))
            if cleaned:
                active.execute(
                    "INSERT INTO user_settings (user_id, key, value, updated_at) "
                    "VALUES (?, ?, ?, ?) ON CONFLICT(user_id, key) DO UPDATE SET "
                    "value = excluded.value, updated_at = excluded.updated_at",
                    (int(user_id), key, cleaned, _now()),
                )
            else:
                active.execute(
                    "DELETE FROM user_settings WHERE user_id = ? AND key = ?",
                    (int(user_id), key),
                )
        if own:
            active.commit()
    finally:
        if own:
            active.close()


def _resolve(key: str, env_value: str, user_id: int | None = None) -> tuple[str, str]:
    """返回 (生效值, 来源)：user 覆盖 > instance 覆盖 > env。空串覆盖视为未覆盖。"""
    raw = _user_get(user_id, key)
    if raw:
        return raw, "user"
    raw = _raw_get(key)
    if raw:
        return raw, "instance"
    return env_value, ("env" if env_value else "none")


def llm_settings(user_id: int | None = None) -> dict[str, str]:
    """LLM 生效配置（OpenAI 兼容三件套），逐字段 user > instance > env。"""
    import os

    api_key, key_source = _resolve(
        LLM_API_KEY_KEY, os.environ.get("DEEPSEEK_API_KEY", ""), user_id
    )
    base_url, _ = _resolve(
        LLM_BASE_URL_KEY,
        os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        user_id,
    )
    model, _ = _resolve(
        LLM_MODEL_KEY, os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash"), user_id
    )
    return {
        "api_key": api_key.strip(),
        "base_url": base_url.strip().rstrip("/"),
        "model": model.strip(),
        "_api_key_source": key_source,
    }


def llm_settings_for_training(training_id: int | None) -> dict[str, str]:
    """训练内 LLM 调用的解析入口（ADR-0027）：按训练属主的用户配置解析。"""
    if training_id is None:
        return llm_settings()
    from src.db import queries

    training = queries.get_training(int(training_id))
    owner = getattr(training, "owner_user_id", None) if training is not None else None
    return llm_settings(int(owner) if owner else None)


def mineru_settings(user_id: int | None = None) -> dict[str, str]:
    """MinerU 生效配置（凭据 + 模型版本），逐字段 user > instance > env。"""
    import os

    token, token_source = _resolve(
        MINERU_TOKEN_KEY, os.environ.get("MINERU_API_TOKEN", ""), user_id
    )
    base_url, _ = _resolve(
        MINERU_BASE_KEY, os.environ.get("MINERU_BASE_URL", ""), user_id
    )
    model_version, _ = _resolve(
        MINERU_MODEL_KEY, os.environ.get("MINERU_MODEL_VERSION", "vlm"), user_id
    )
    return {
        "token": token.strip(),
        "base_url": base_url.strip().rstrip("/"),
        "model_version": model_version.strip() or "vlm",
        "_token_source": token_source,
    }


def mineru_enabled(user_id: int | None = None) -> bool:
    """启用判定：凭据齐备且各层均未显式关闭（'false'）。

    任何一层显式 false 即关闭（用户层 false 压过实例层/env 的凭据）；未设置时
    维持「双凭据齐备即启用」口径；显式 'true' 不豁免凭据完整性。
    """
    raw = _user_get(user_id, MINERU_ENABLED_KEY) or _raw_get(MINERU_ENABLED_KEY)
    if raw is not None and raw.strip().lower() == "false":
        return False
    settings = mineru_settings(user_id)
    return bool(settings["token"]) and bool(settings["base_url"])


def _mask(key: str, env_value: str, user_id: int | None = None) -> dict[str, Any]:
    value, source = _resolve(key, env_value, user_id)
    configured = bool(value)
    hint = value[-4:] if configured else ""
    return {"configured": configured, "hint": hint, "source": source}


def view_settings(user_id: int | None = None) -> dict[str, Any]:
    """读视图：逐字段当前生效值 + 来源（user/instance/env）；key/token 打码，明文不回传。

    ``user_id`` 给出时展示该用户的解析结果（个人卡）；None 时展示实例层口径
    （管理员卡）。"""
    import os

    llm = llm_settings(user_id)
    mineru = mineru_settings(user_id)
    enabled_raw = _user_get(user_id, MINERU_ENABLED_KEY) or _raw_get(MINERU_ENABLED_KEY)
    return {
        "llm": {
            "api_key": _mask(LLM_API_KEY_KEY, os.environ.get("DEEPSEEK_API_KEY", ""), user_id),
            "base_url": {"value": llm["base_url"], "source": _resolve(LLM_BASE_URL_KEY, os.environ.get("DEEPSEEK_BASE_URL", ""), user_id)[1]},
            "model": {"value": llm["model"], "source": _resolve(LLM_MODEL_KEY, os.environ.get("DEEPSEEK_MODEL", ""), user_id)[1]},
        },
        "mineru": {
            "api_token": _mask(MINERU_TOKEN_KEY, os.environ.get("MINERU_API_TOKEN", ""), user_id),
            "base_url": {"value": mineru["base_url"], "source": _resolve(MINERU_BASE_KEY, os.environ.get("MINERU_BASE_URL", ""), user_id)[1]},
            "model_version": {"value": mineru["model_version"], "source": _resolve(MINERU_MODEL_KEY, os.environ.get("MINERU_MODEL_VERSION", "vlm"), user_id)[1]},
            "enabled": {"value": mineru_enabled(user_id), "source": "default" if enabled_raw is None else ("user" if _user_get(user_id, MINERU_ENABLED_KEY) is not None else "instance")},
        },
    }


__all__ = [
    "ALLOWED_KEYS",
    "ConfigError",
    "MINERU_MODEL_VERSIONS",
    "llm_settings",
    "llm_settings_for_training",
    "mineru_enabled",
    "mineru_settings",
    "set_settings",
    "set_user_settings",
    "validate_value",
    "view_settings",
]
