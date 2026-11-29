from __future__ import annotations

import math
from typing import Any, Literal

from fastapi import HTTPException
from nicegui import app
from pydantic import BaseModel, ConfigDict, Field

MOODLE_HOST = "courses.ctda.hcmus.edu.vn"


class MoodleSessionCookie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=4096)
    domain: str = Field(min_length=1, max_length=255)
    path: str = Field(min_length=1, max_length=1024)
    expires: float = -1
    httpOnly: bool
    secure: bool
    sameSite: Literal["Strict", "Lax", "None"] | None = None


class MoodleSessionTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairing_code: str = Field(min_length=30, max_length=128)
    cookies: list[MoodleSessionCookie] = Field(min_length=1, max_length=4)


def build_moodle_storage_state(
    cookies: list[MoodleSessionCookie],
) -> dict[str, Any]:
    storage_cookies = []
    for cookie in cookies:
        if cookie.name != "MoodleSession":
            raise ValueError("Only the Moodle session cookie can be transferred")
        if cookie.domain.lower() not in {MOODLE_HOST, f".{MOODLE_HOST}"}:
            raise ValueError("Cookie must belong to the official Moodle host")
        if not cookie.path.startswith("/"):
            raise ValueError("Cookie path is invalid")
        if not cookie.secure:
            raise ValueError("Moodle session cookie must be secure")
        if not math.isfinite(cookie.expires):
            raise ValueError("Cookie expiry is invalid")

        storage_cookies.append(
            cookie.model_dump(by_alias=True, exclude_none=True)
        )

    return {"cookies": storage_cookies, "origins": []}


async def _receive_moodle_session(payload: MoodleSessionTransfer) -> dict[str, bool]:
    backend = getattr(app.state, "moodle_session_backend", None)
    if backend is None:
        raise HTTPException(status_code=503, detail="Moodle session pairing is unavailable")

    try:
        storage_state = build_moodle_storage_state(payload.cookies)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None

    result = await backend.accept_moodle_session_pairing(
        payload.pairing_code,
        storage_state,
    )
    if not result.ok:
        raise HTTPException(status_code=401, detail=result.message)
    return {"ok": True}


def register_moodle_session_api(backend: Any) -> None:
    app.state.moodle_session_backend = backend
    if any(
        getattr(route, "path", None) == "/api/moodle/session"
        for route in app.routes
    ):
        return
    app.add_api_route(
        "/api/moodle/session",
        _receive_moodle_session,
        methods=["POST"],
        name="receive_moodle_session",
    )
