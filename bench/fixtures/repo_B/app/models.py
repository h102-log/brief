"""데이터 모델과 SQLite 연결."""
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.settings import settings


@dataclass
class Room:
    id: int
    name: str
    capacity: int
    hourly_price: int
    is_active: bool


@dataclass
class Booking:
    id: int
    room_id: int
    user_id: int
    start_at: datetime
    end_at: datetime
    status: str  # "confirmed" | "cancelled"
    price: int
    created_at: datetime
    checked_in_at: datetime | None = None


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    return conn


def migrate() -> None:
    conn = get_conn()
    for path in sorted(Path("migrations").glob("*.sql")):
        conn.executescript(path.read_text())
    conn.commit()


if __name__ == "__main__" and sys.argv[1:] == ["migrate"]:
    migrate()
