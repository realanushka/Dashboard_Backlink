"""Encrypt Agent 2 secrets at rest. Never log decrypted values."""
from __future__ import annotations

import hashlib
from typing import Any

from itsdangerous import BadSignature, URLSafeSerializer

from app.config import get_settings


def _box() -> URLSafeSerializer:
    raw = get_settings().secret_key.encode("utf-8")
    key = hashlib.sha256(raw).hexdigest()
    return URLSafeSerializer(key, salt="dashboard-agent2-v1")


def encrypt_secret(payload: dict[str, Any]) -> str:
    return _box().dumps(payload)


def decrypt_secret(token: str) -> dict[str, Any]:
    try:
        data = _box().loads(token)
    except BadSignature as exc:
        raise ValueError("Could not decrypt Agent 2 credentials") from exc
    if not isinstance(data, dict):
        raise ValueError("Invalid Agent 2 credentials payload")
    return data
