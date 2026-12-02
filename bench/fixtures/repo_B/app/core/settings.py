import os


class Settings:
    ENV = os.getenv("STUDYROOM_ENV", "local")
    DB_PATH = os.getenv("STUDYROOM_DB", "studyroom.db")

    # 로그인 세션 유지 시간(분). 마지막 요청 시각 기준으로 연장된다.
    SESSION_TTL_MINUTES = 120

    # 예약 단위(분)와 운영 시간
    SLOT_MINUTES = 60
    OPEN_HOUR = 8
    CLOSE_HOUR = 24


settings = Settings()
