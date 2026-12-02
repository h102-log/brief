Let me explore the repo.

저장소를 읽기만 하면서 확인한 내용입니다:
- `app/api/availability.py`의 `get_availability`는 방마다 `bookings`를 따로 조회합니다(N+1). 조건도 `date(start_at) = ?`처럼 컬럼에 함수를 씌우고 있어서, `idx_bookings_room_start` 인덱스를 못 쓸 가능성이 큽니다. 실제로 그런지는 측정해 봐야 합니다.
- 캐시 헬퍼는 `app/core/cache.py`에 이미 있습니다. 프로세스 메모리 기반이고 `ttl_cache`·`invalidate(prefix)`를 제공하며, `rooms.py`에서 쓰고 있습니다.
- `bookings.py`의 `create_booking`에는 시간 겹침 검사가 없고, 예약 생성·취소 때 캐시를 지우는 코드도 없습니다.
- 예약 가능 시간 조회에 대한 테스트는 아직 없습니다.

프롬프트에 넣을 방향을 정하기 위해 질문 3개를 `out/ask_round1.json`에 올렸습니다. 고르시면 이어서 최종 프롬프트를 작성하겠습니다.
