from fastapi import APIRouter

from app.core.cache import ttl_cache
from app.models import get_conn

router = APIRouter()


@ttl_cache(seconds=300)
def _active_rooms() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, capacity, hourly_price FROM rooms WHERE is_active = 1 ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("")
def list_rooms() -> list[dict]:
    return _active_rooms()
