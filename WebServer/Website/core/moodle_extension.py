from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from nicegui import app
from pydantic import BaseModel, ConfigDict, Field

MOODLE_HOST = "courses.ctda.hcmus.edu.vn"
PORTAL_HOST = "portal.ctdb.hcmus.edu.vn"
PORTAL_COOKIE_DOMAINS = {
    PORTAL_HOST,
    f".{PORTAL_HOST}",
    "ctdb.hcmus.edu.vn",
    ".ctdb.hcmus.edu.vn",
}


class SessionCookie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=4096)
    domain: str = Field(min_length=1, max_length=255)
    path: str = Field(min_length=1, max_length=1024)
    expires: float = -1
    httpOnly: bool
    secure: bool
    sameSite: Literal["Strict", "Lax", "None"] | None = None


MoodleSessionCookie = SessionCookie


class SessionTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairing_code: str = Field(min_length=30, max_length=128)
    portal_cookies: list[SessionCookie] = Field(default_factory=list, max_length=20)
    moodle_cookies: list[SessionCookie] = Field(default_factory=list, max_length=4)


class MoodleSessionTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairing_code: str = Field(min_length=30, max_length=128)
    cookies: list[SessionCookie] = Field(min_length=1, max_length=4)


def build_storage_state(
    cookies: list[SessionCookie],
    service: Literal["Portal", "Moodle"],
) -> dict[str, Any]:
    host = PORTAL_HOST if service == "Portal" else MOODLE_HOST
    storage_cookies = []
    for cookie in cookies:
        if service == "Moodle" and cookie.name != "MoodleSession":
            raise ValueError("Only the Moodle session cookie can be transferred")
        allowed_domains = (
            PORTAL_COOKIE_DOMAINS
            if service == "Portal"
            else {host, f".{host}"}
        )
        if cookie.domain.lower() not in allowed_domains:
            raise ValueError(f"Cookie must belong to the official {service} host")
        if not cookie.path.startswith("/"):
            raise ValueError("Cookie path is invalid")
        if service == "Moodle" and not cookie.secure:
            raise ValueError("Moodle session cookie must be secure")
        if not math.isfinite(cookie.expires):
            raise ValueError("Cookie expiry is invalid")

        storage_cookies.append(
            cookie.model_dump(by_alias=True, exclude_none=True)
        )

    if not storage_cookies:
        raise ValueError(f"No {service} session cookies were provided")
    return {"cookies": storage_cookies, "origins": []}


def build_moodle_storage_state(
    cookies: list[SessionCookie],
) -> dict[str, Any]:
    return build_storage_state(cookies, "Moodle")


def build_portal_storage_state(
    cookies: list[SessionCookie],
) -> dict[str, Any]:
    return build_storage_state(cookies, "Portal")


async def _receive_session(payload: SessionTransfer) -> dict[str, bool]:
    backend = getattr(app.state, "moodle_session_backend", None)
    if backend is None:
        raise HTTPException(status_code=503, detail="Session pairing is unavailable")
    if not payload.portal_cookies and not payload.moodle_cookies:
        raise HTTPException(status_code=422, detail="No service sessions were provided")

    try:
        portal_state = (
            build_portal_storage_state(payload.portal_cookies)
            if payload.portal_cookies
            else None
        )
        moodle_state = (
            build_moodle_storage_state(payload.moodle_cookies)
            if payload.moodle_cookies
            else None
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None

    result = await backend.accept_session_pairing(
        payload.pairing_code,
        portal_storage_state=portal_state,
        moodle_storage_state=moodle_state,
    )
    if not result.ok:
        raise HTTPException(status_code=401, detail=result.message)
    return {"ok": True}


async def _receive_moodle_session(
    payload: MoodleSessionTransfer,
) -> dict[str, bool]:
    return await _receive_session(
        SessionTransfer(
            pairing_code=payload.pairing_code,
            moodle_cookies=payload.cookies,
        )
    )


def _download_session_extension() -> StreamingResponse:
    extension_dir = (
        Path(__file__).resolve().parents[2]
        / "browser-extension"
        / "moodle-session"
    )
    if not extension_dir.is_dir():
        raise HTTPException(status_code=503, detail="Session extension is unavailable")

    archive = io.BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as zip_file:
        files = sorted(path for path in extension_dir.iterdir() if path.is_file())
        if not files:
            raise HTTPException(status_code=503, detail="Session extension is unavailable")
        for path in files:
            zip_file.write(path, arcname=path.name)

    return StreamingResponse(
        iter([archive.getvalue()]),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="smart-calendar-session-extension.zip"'
        },
    )


def register_moodle_session_api(backend: Any) -> None:
    app.state.moodle_session_backend = backend
    routes = {getattr(route, "path", None) for route in app.routes}
    if "/api/session" not in routes:
        app.add_api_route(
            "/api/session",
            _receive_session,
            methods=["POST"],
            name="receive_service_sessions",
        )
    if "/api/moodle/session" not in routes:
        app.add_api_route(
            "/api/moodle/session",
            _receive_moodle_session,
            methods=["POST"],
            name="receive_moodle_session",
        )
    if "/downloads/session-extension.zip" not in routes:
        app.add_api_route(
            "/downloads/session-extension.zip",
            _download_session_extension,
            methods=["GET"],
            name="download_session_extension",
        )
