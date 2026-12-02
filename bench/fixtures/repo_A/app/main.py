from fastapi import FastAPI

from app.api import availability, bookings, rooms
from app.core.settings import settings

app = FastAPI(title="studyroom")

app.include_router(rooms.router, prefix="/rooms")
app.include_router(availability.router, prefix="/availability")
app.include_router(bookings.router, prefix="/bookings")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "env": settings.ENV}
