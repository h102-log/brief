Now explore the repo.

저장소를 읽기만 하고 확인한 내용입니다.
- `app/api/availability.py`의 `get_availability`는 활성 방마다 `bookings`를 따로 조회합니다(N+1 쿼리). 조건이 `date(start_at) = ?`라서 `idx_bookings_room_start (room_id, start_at)` 인덱스를 제대로 쓰지 못할 가능성이 큽니다.
- 캐시 헬퍼 `app/core/cache.py`(`ttl_cache`, `invalidate(prefix)`)가 이미 있습니다. 프로세스 메모리에 저장하는 방식이고, `rooms.py`가 `@ttl_cache(seconds=300)`로 쓰고 있습니다.
- 예약 생성과 취소(`app/api/bookings.py`)에는 캐시를 지우는 코드가 없습니다. `create_booking`은 시간이 겹치는지 검사하지 않습니다. 이번 지시와는 다른 문제라서 실행 프롬프트에는 보고 항목으로만 넣겠습니다.

프롬프트에 반영할 결정 세 가지를 `/home/user/work/a039ea/out/ask_round1.json`에 질문으로 올렸습니다. 쿼리부터 고칠지, 예약·취소 직후 오래된 결과를 얼마나 허용할지, 운영에서 프로세스가 몇 개인지입니다. 답을 주시면 최종 프롬프트를 드리겠습니다.
