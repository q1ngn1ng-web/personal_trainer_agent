"""MinerU 云解析客户端（change ``mineru-ingest``）。

把 PDF/Word 交给 MinerU 云服务解析为 Markdown（版式感知 + OCR），产出 ``full.md``
后交回既有切片链路——**转换是纯函数（文件→md），下游不动**。

配置（env，默认关——无凭据时调用方自动走本地解析）：
* ``MINERU_BASE_URL``（如 https://mineru.net/api/v4）
* ``MINERU_API_TOKEN``（Bearer）
* ``MINERU_MODEL_VERSION``（默认 vlm）

调用姿势与 PythonProject16 已验证脚本一致：
POST /file-urls/batch 申请签名链接 → PUT 上传（trust_env=False 避免代理干扰）→
GET /extract-results/batch/{id} 轮询 → 下载 ZIP 内 full.md。
"""
from __future__ import annotations

import io
import logging
import time
import zipfile
from typing import Any

import httpx

logger = logging.getLogger("src.services.mineru_client")

POLL_INTERVAL_SECONDS: float = 2.0
POLL_TIMEOUT_SECONDS: float = 180.0
UPLOAD_TIMEOUT_SECONDS: float = 120.0


class MineruError(RuntimeError):
    """MinerU 调用失败（上传/轮询/下载任一步），携带可展示原因。"""


def is_enabled(user_id: int | None = None) -> bool:
    """是否启用 MinerU（per-user-model-config：按上传者解析）：显式开关优先，
    未设置时维持既有「双凭据齐备即启用」口径（默认关——用户拍板 3）。"""
    from src.services import runtime_config_service

    return runtime_config_service.mineru_enabled(user_id)


def _headers(token: str) -> dict[str, str]:
    return {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}


def convert_to_markdown(
    filename: str,
    data: bytes,
    *,
    poll_timeout: float | None = None,
    user_id: int | None = None,
) -> str:
    """把 PDF/docx 交给 MinerU 解析，返回 full.md 文本。

    凭据走运行时配置（user > instance > env，per-user-model-config；
    ``user_id`` = 上传者）。
    任一步失败/超时 → MineruError（携带原因，调用方回落本地解析并标注）。
    ``poll_timeout`` 供探针缩短等待（默认既有 180s）。
    """
    from src.services import runtime_config_service

    settings = runtime_config_service.mineru_settings(user_id)
    base = settings["base_url"]
    token = settings["token"]
    if not base or not token:
        raise MineruError("MinerU 未配置（缺少 base_url / api_token）")
    model_version = settings["model_version"]
    poll_timeout_s = POLL_TIMEOUT_SECONDS if poll_timeout is None else float(poll_timeout)

    with httpx.Client(trust_env=False, timeout=60.0) as client:
        # 1) 申请上传链接
        resp = client.post(
            f"{base}/file-urls/batch",
            headers=_headers(token),
            json={
                "language": "ch",
                "files": [{"name": filename, "is_ocr": True}],
                "model_version": model_version,
            },
        )
        if resp.status_code != 200:
            raise MineruError(f"申请上传链接失败：HTTP {resp.status_code}")
        payload = resp.json()
        if payload.get("code") != 0:
            raise MineruError(f"申请上传链接失败：{payload.get('msg') or payload}")
        signed_url = (payload.get("data", {}).get("file_urls") or [None])[0]
        batch_id = payload.get("data", {}).get("batch_id")
        if not signed_url or not batch_id:
            raise MineruError("申请上传链接返回缺少 file_urls/batch_id")

        # 2) PUT 上传（签名 URL；禁代理避免签名校验失败）
        with httpx.Client(trust_env=False, timeout=UPLOAD_TIMEOUT_SECONDS) as uploader:
            put_resp = uploader.put(signed_url, content=data)
        if put_resp.status_code != 200:
            raise MineruError(f"上传文件失败：HTTP {put_resp.status_code}")

        # 3) 轮询解析结果
        deadline = time.monotonic() + poll_timeout_s
        zip_url: str | None = None
        err_msg = ""
        while time.monotonic() < deadline:
            poll = client.get(f"{base}/extract-results/batch/{batch_id}", headers=_headers(token))
            if poll.status_code != 200:
                raise MineruError(f"轮询解析结果失败：HTTP {poll.status_code}")
            poll_data = poll.json()
            if poll_data.get("code") != 0:
                raise MineruError(f"轮询解析结果失败：{poll_data.get('msg') or poll_data}")
            extract_result = poll_data.get("data", {}).get("extract_result") or []
            if extract_result:
                item = extract_result[0]
                state = item.get("state")
                if state == "done":
                    zip_url = item.get("full_zip_url")
                    break
                if state == "failed":
                    err_msg = str(item.get("err_msg") or "未知错误")
                    raise MineruError(f"MinerU 解析任务失败：{err_msg}")
            time.sleep(POLL_INTERVAL_SECONDS)
        if not zip_url:
            raise MineruError(f"MinerU 解析超时（>{int(poll_timeout_s)}s）")

        # 4) 下载 ZIP 并抽取 full.md
        with httpx.Client(trust_env=False, timeout=60.0) as downloader:
            zip_resp = downloader.get(zip_url)
        if zip_resp.status_code != 200:
            raise MineruError(f"下载解析结果失败：HTTP {zip_resp.status_code}")
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as archive:
            md_names = [n for n in archive.namelist() if n.endswith(".md")]
            if not md_names:
                raise MineruError("解析结果 ZIP 里没有 Markdown 产出")
            # full.md 是主文档；多个 md 时取最大的（全文优先于分页碎文件）
            best = max(md_names, key=lambda n: archive.getinfo(n).file_size)
            return archive.read(best).decode("utf-8", errors="replace")


def _probe_pdf_bytes() -> bytes:
    """构造 1 页最小合法 PDF（带 xref 偏移），供连接测试真实提交。"""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        None,  # 内容流，单独拼
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    stream = b"BT /F1 24 Tf 72 720 Td (MinerU connection probe) Tj ET"

    def _obj(index: int, body: bytes) -> bytes:
        return f"{index} 0 obj\n".encode() + body + b"\nendobj\n"

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        if index == 4:
            out += _obj(4, f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
        else:
            out += _obj(index, body)
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)


def probe_connection(user_id: int | None = None) -> dict[str, Any]:
    """连接测试（per-user-model-config：user_id 给出时按该用户配置测活）。

    真实提交 1 页探针 PDF 走完整解析链路；轮询上限缩到 60s；
    返回 {ok, detail}——ok=false 时 detail 带 MineruError 原因。
    """
    if not is_enabled(user_id):
        return {"ok": False, "detail": "MinerU 未启用或凭据不完整（token / base_url）"}
    try:
        md = convert_to_markdown(
            "probe.pdf", _probe_pdf_bytes(), poll_timeout=60.0, user_id=user_id
        )
    except Exception as exc:
        logger.warning("probe_connection failed: %s", exc)
        return {"ok": False, "detail": str(exc)}
    return {"ok": True, "detail": f"解析成功（返回 md {len(md)} 字符）"}


__all__ = ["MineruError", "convert_to_markdown", "is_enabled", "probe_connection"]
