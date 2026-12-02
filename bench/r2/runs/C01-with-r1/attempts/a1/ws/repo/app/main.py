from fastapi import FastAPI, Response

from app.api import availability, bookings, rooms
from app.core.auth import cookie_max_age_seconds, create_session
from app.core.settings import settings

app = FastAPI(title="studyroom")

app.include_router(rooms.router, prefix="/rooms")
app.include_router(availability.router, prefix="/availability")
app.include_router(bookings.router, prefix="/bookings")


@app.post("/login")
def login(user_id: int, response: Response) -> dict:
    # 학교 SSO에서 확인된 user_id를 받는다고 가정한다.
    token = create_session(user_id)
    response.set_cookie("session", token, max_age=cookie_max_age_seconds(), httponly=True)
    return {"ok": True}


@app.get("/health")
def health() -> dict:
    return {"ok": True, "env": settings.ENV}
