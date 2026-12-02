# studyroom

대학가 스터디룸 예약 서비스의 백엔드입니다. 이용자는 로그인한 뒤 방을 고르고 1시간 단위 시간대로 예약하며, 예약 취소 시 이용료 일부를 돌려받습니다.

## 구조

- `app/main.py` — FastAPI 앱, 라우터 등록, 로그인(`POST /login` → `session` 쿠키)
- `app/api/` — HTTP 엔드포인트 (`rooms`, `availability`, `bookings`)
- `app/core/` — 설정, 인증 세션, 공용 캐시 헬퍼
- `app/services/` — 도메인 계산 로직 (환불 금액 등)
- `app/models.py` — 데이터 모델과 DB 연결
- `migrations/` — SQL 마이그레이션. 파일 이름은 `NNNN_<동사>_<대상>.sql` 형식이며 번호 순서대로 적용합니다.
- `tests/` — pytest 테스트

## 데이터

- `rooms`: 방 정보 (`id`, `name`, `capacity`, `hourly_price`, `is_active`)
- `bookings`: 예약 (`id`, `room_id`, `user_id`, `start_at`, `end_at`, `status`, `price`, `created_at`, `checked_in_at`)
  - `status`는 `confirmed` 또는 `cancelled`
