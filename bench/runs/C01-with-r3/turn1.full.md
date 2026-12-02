Now explore the repo read-only.

저장소를 읽기 전용으로 살펴보니 다음과 같습니다.
- `app/api/availability.py`의 `get_availability`는 활성 방마다 `bookings`를 따로 조회합니다(N+1 쿼리). 게다가 `date(start_at) = ?` 조건 때문에 `idx_bookings_room_start` 인덱스를 제대로 쓰지 못하는 구조입니다. 느린 원인은 여기일 가능성이 큽니다.
- `app/core/cache.py`에 이미 프로세스 메모리 기반 `ttl_cache`와 `invalidate(prefix)`가 있고, `rooms.py`에서 쓰고 있습니다. 하지만 `bookings.py`의 예약 생성·취소 경로에서는 캐시를 무효화하지 않습니다.
- `create_booking`에는 시간 겹침 검사가 없어 중복 예약이 가능합니다.
- `availability` 관련 테스트는 없습니다. 테스트 명령은 `pytest -q`입니다(CLAUDE.md).

이 내용을 바탕으로 프롬프트에 넣을 세 가지를 골라 주세요. 질문과 선택지는 `out/ask_round1.json`에 저장했습니다.
