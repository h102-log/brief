Now explore the repo.

저장소에서 확인한 내용입니다(읽기만 했습니다):
- `app/api/availability.py`의 `get_availability`는 활성화된 방마다 `bookings`를 따로 조회합니다(N+1 쿼리). 조회 조건도 `date(start_at) = ?`라서 `idx_bookings_room_start (room_id, start_at)` 인덱스를 제대로 쓰지 못할 가능성이 큽니다.
- `app/core/cache.py`에 프로세스 메모리 TTL 캐시인 `ttl_cache`와 `invalidate(prefix)`가 이미 있고, `rooms.py`에서 쓰고 있습니다. 하지만 `bookings.py`의 예약 생성·취소에는 캐시를 지우는 코드가 없습니다.
- `create_booking`은 시간이 겹치는지 검사하지 않습니다. availability 관련 테스트도 없습니다.

질문 세 개를 `/home/user/work/71c2dd/out/ask_round1.json`에 저장했습니다. 고르시면 바로 다음 단계로 넘어가겠습니다.
