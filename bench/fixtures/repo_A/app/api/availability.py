"""날짜별 예약 가능 시간 조회."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter

from app.core.settings import settings
from app.models import get_conn

router = APIRouter()


def _slots(day: date) -> list[datetime]:
    start = datetime(day.year, day.month, day.day, settings.OPEN_HOUR)
    n = (settings.CLOSE_HOUR - settings.OPEN_HOUR) * 60 // settings.SLOT_MINUTES
    return [start + timedelta(minutes=settings.SLOT_MINUTES * i) for i in range(n)]


@router.get("")
def get_availability(day: date) -> list[dict]:
    result = []
    with get_conn() as conn:
        rooms = conn.execute("SELECT id, name FROM rooms WHERE is_active = 1 ORDER BY id").fetchall()
        for room in rooms:
            booked = conn.execute(
                "SELECT start_at, end_at FROM bookings "
                "WHERE room_id = ? AND status = 'confirmed' AND date(start_at) = ?",
                (room["id"], day.isoformat()),
            ).fetchall()
            free = [
                s.isoformat()
                for s in _slots(day)
                if not any(b["start_at"] <= s < b["end_at"] for b in booked)
            ]
            result.append({"room_id": room["id"], "name": room["name"], "free_slots": free})
    return result
