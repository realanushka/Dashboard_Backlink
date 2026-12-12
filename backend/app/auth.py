from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import Settings, get_settings


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.secret_key, salt="dashboard-auth")


def create_session_token(username: str, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return _serializer(settings).dumps({"user": username})


def read_session_token(token: str, settings: Settings | None = None) -> str | None:
    settings = settings or get_settings()
    try:
        data = _serializer(settings).loads(token, max_age=settings.session_max_age)
    except (BadSignature, SignatureExpired):
        return None
    user = data.get("user")
    return user if isinstance(user, str) else None


def verify_login(username: str, password: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    return username == settings.dashboard_user and password == settings.dashboard_password


def get_current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    token = request.cookies.get(settings.session_cookie)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    user = read_session_token(token, settings)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return user
