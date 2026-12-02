"""로그인 세션. 세션은 메모리에 두고, 마지막 요청 시각 기준으로 만료를 판단한다."""
import secrets
from datetime import datetime, timedelta

from app.core.settings import settings

_sessions: dict[str, dict] = {}


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = {"user_id": user_id, "last_seen": datetime.utcnow()}
    return token


def get_user_id(token: str) -> int | None:
    s = _sessions.get(token)
    if s is None:
        return None
    if datetime.utcnow() - s["last_seen"] > timedelta(minutes=settings.SESSION_TTL_MINUTES):
        _sessions.pop(token, None)
        return None
    s["last_seen"] = datetime.utcnow()
    return s["user_id"]


def cookie_max_age_seconds() -> int:
    return settings.SESSION_TTL_MINUTES * 60
