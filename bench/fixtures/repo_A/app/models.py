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
    """migrations/의 SQL을 번호 순서대로, 아직 적용하지 않은 것만 적용한다."""
    conn = get_conn()
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
    done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
    for path in sorted(Path("migrations").glob("*.sql")):
        if path.name in done:
            continue
        conn.executescript(path.read_text())
        conn.execute("INSERT INTO schema_migrations (name) VALUES (?)", (path.name,))
    conn.commit()


if __name__ == "__main__" and sys.argv[1:] == ["migrate"]:
    migrate()
