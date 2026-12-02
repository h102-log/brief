Let me explore the repo.

저장소를 읽기 전용으로 확인한 결과입니다.
- `create_booking`(`app/api/bookings.py`)은 방이 있는지만 확인합니다. 겹침 검사 없이 `status='confirmed'`로 바로 INSERT합니다.
- `bookings`에는 `idx_bookings_room_start (room_id, start_at)` 인덱스만 있고 겹침을 막는 제약은 없습니다. DB는 SQLite(`app/models.py`)입니다.
- `app/api/availability.py`는 이미 `b["start_at"] <= s < b["end_at"]`처럼 시작은 포함하고 종료는 빼는 구간으로 판정합니다. 이 판정 방식은 그대로 쓸 수 있습니다.
- `tests/`에는 `test_refund.py`만 있고 `conftest.py`는 비어 있습니다. 그래서 API를 테스트하려면 DB와 로그인 준비를 새로 만들어야 합니다.

요청에 목표, 완료 기준, 맥락, 제약이 모두 있어서, 목표가 지켜지지 않을 수 있는 가장 큰 위험 한 가지만 여쭤봅니다. 질문은 `out/ask_round1.json`에 저장했습니다.
