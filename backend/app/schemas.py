from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class JobCreateRequest(BaseModel):
    kind: str = "demo_otp"
    title: str = "Demo OTP job"
    site_name: str = "Demo Site"
    idempotency_key: str | None = None


class ActionSubmitRequest(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)
    decision: str = "done"  # done | skip | cancel


class ActionOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    status: str
    reason: str
    instruction: str
    site_name: str
    panel_fields: dict[str, Any]
    screen_path: str
    timeout_at: dt.datetime
    created_at: dt.datetime


class JobOut(BaseModel):
    id: uuid.UUID
    agent: str
    kind: str
    status: str
    title: str
    site_name: str
    site_url: str
    message: str
    error: str
    result: dict[str, Any]
    progress: dict[str, Any]
    created_at: dt.datetime
    updated_at: dt.datetime
    open_action: ActionOut | None = None


class StatusOut(BaseModel):
    ok: bool
    user: str | None = None
    open_actions: int = 0
    max_browsers: int = 2
