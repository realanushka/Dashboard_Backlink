"""Persist Agent 2 account/content profiles under data/user_profiles.json."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.crypto_box import decrypt_secret, encrypt_secret

PROFILE_KEYS = (
    "label",
    "full_name",
    "email",
    "product_name",
    "target_url",
    "anchor",
    "keywords",
    "business_name",
    "phone",
    "category",
    "website",
    "address",
    "area",
    "city",
    "state",
    "country",
    "pin",
    "description",
    "hours",
)


def _path(root: Path) -> Path:
    return root / "data" / "user_profiles.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load(root: Path) -> list[dict[str, Any]]:
    path = _path(root)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = data.get("profiles") if isinstance(data, dict) else data
    return list(rows) if isinstance(rows, list) else []


def _save(root: Path, profiles: list[dict[str, Any]]) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"profiles": profiles}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _public(row: dict[str, Any], *, include_password: bool = False) -> dict[str, Any]:
    out = {k: str(row.get(k) or "") for k in PROFILE_KEYS}
    out["id"] = str(row.get("id") or "")
    out["created_at"] = row.get("created_at")
    out["updated_at"] = row.get("updated_at")
    out["has_password"] = bool(row.get("password_enc"))
    if include_password and row.get("password_enc"):
        try:
            creds = decrypt_secret(str(row["password_enc"]))
            out["password"] = str(creds.get("password") or "")
        except ValueError:
            out["password"] = ""
    else:
        out["password"] = ""
    return out


def list_profiles(root: Path) -> list[dict[str, Any]]:
    rows = _load(root)
    rows.sort(key=lambda r: str(r.get("updated_at") or r.get("created_at") or ""), reverse=True)
    return [_public(r) for r in rows]


def get_profile(root: Path, profile_id: str, *, include_password: bool = True) -> dict[str, Any] | None:
    for row in _load(root):
        if str(row.get("id")) == str(profile_id):
            return _public(row, include_password=include_password)
    return None


def find_by_email(root: Path, email: str) -> dict[str, Any] | None:
    needle = (email or "").strip().lower()
    if not needle:
        return None
    for row in _load(root):
        if str(row.get("email") or "").strip().lower() == needle:
            return row
    return None


def upsert_profile(
    root: Path,
    *,
    profile_id: str | None,
    payload: dict[str, Any],
    password: str | None,
    match_email: bool = False,
) -> dict[str, Any]:
    rows = _load(root)
    label = (payload.get("label") or payload.get("full_name") or payload.get("email") or "Profile").strip()
    now = _now()
    existing: dict[str, Any] | None = None
    if profile_id:
        for row in rows:
            if str(row.get("id")) == str(profile_id):
                existing = row
                break
        if existing is None:
            raise KeyError("Profile not found")
    elif match_email:
        existing = find_by_email(root, str(payload.get("email") or ""))

    row = existing or {
        "id": str(uuid.uuid4()),
        "created_at": now,
        "password_enc": "",
    }
    for key in PROFILE_KEYS:
        if key == "label":
            row["label"] = label[:120]
            continue
        row[key] = str(payload.get(key) or "").strip()
    row["label"] = label[:120]
    if password and len(password) >= 8:
        row["password_enc"] = encrypt_secret(
            {"email": row.get("email") or "", "password": password}
        )
    elif not row.get("password_enc"):
        # New profile without password — still allow save; start will require password
        row["password_enc"] = row.get("password_enc") or ""
    row["updated_at"] = now

    if existing is None:
        rows.append(row)
    else:
        for i, old in enumerate(rows):
            if str(old.get("id")) == str(row["id"]):
                rows[i] = row
                break
    _save(root, rows)
    return _public(row, include_password=False)


def delete_profile(root: Path, profile_id: str) -> bool:
    rows = _load(root)
    next_rows = [r for r in rows if str(r.get("id")) != str(profile_id)]
    if len(next_rows) == len(rows):
        return False
    _save(root, next_rows)
    return True
