from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.models import get_conn
from app.services.refund import refund_amount

router = APIRouter()


@router.post("")
def create_booking(room_id: int, user_id: int, start_at: datetime, end_at: datetime) -> dict:
    with get_conn() as conn:
        room = conn.execute("SELECT hourly_price FROM rooms WHERE id = ?", (room_id,)).fetchone()
        if room is None:
            raise HTTPException(404, "room not found")
        hours = (end_at - start_at).total_seconds() / 3600
        price = int(room["hourly_price"] * hours)
        cur = conn.execute(
            "INSERT INTO bookings (room_id, user_id, start_at, end_at, status, price, created_at) "
            "VALUES (?, ?, ?, ?, 'confirmed', ?, ?)",
            (room_id, user_id, start_at, end_at, price, datetime.utcnow()),
        )
        return {"id": cur.lastrowid, "price": price}


@router.post("/{booking_id}/cancel")
def cancel_booking(booking_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if row is None or row["status"] != "confirmed":
            raise HTTPException(404, "booking not found")
        amount = refund_amount(row["price"], row["start_at"], datetime.utcnow())
        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        return {"refund": amount}
