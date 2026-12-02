Now explore the repo.

저장소를 살펴보니 프롬프트를 쓰기 전에 정하셔야 할 게 세 가지 있어 질문을 준비했습니다. 코드에서 확인한 내용은 이렇습니다.

- **느린 원인 후보:** `app/api/availability.py`의 `get_availability`는 활성 방마다 `bookings`를 따로 조회합니다(N+1). 조회 조건 `date(start_at) = ?`처럼 컬럼에 함수를 씌우면 `idx_bookings_room_start (room_id, start_at)` 인덱스를 못 쓸 가능성이 큽니다.
- **재사용할 수 있는 캐시:** `app/core/cache.py`에 프로세스 메모리 기반 `ttl_cache`와 `invalidate(prefix)`가 있고, `app/api/rooms.py`가 이미 쓰고 있습니다. 다만 프로세스끼리는 공유되지 않습니다.
- **캐시를 붙일 때의 위험:** `app/api/bookings.py`에서 예약 생성·취소 시 지우는 캐시가 없습니다. 캐시만 붙이면 이미 예약된 시간이 한동안 빈 시간으로 보일 수 있습니다.
- **이번 작업과 별개인 문제:** `create_booking`에 시간 중복 검사가 없습니다. 고치지 않고 보고에만 남기도록 하겠습니다.

질문은 세 가지입니다. 캐시 대신 느린 원인부터 고쳐도 되는지, 예약·취소가 조회 결과에 얼마나 늦게 반영돼도 되는지, 운영 서버를 프로세스 하나로 띄우는지입니다. 선택지와 함께 `/home/user/work/c9e6cd/out/ask_round1.json`에 저장했습니다. 답을 주시면 반영해서 최종 프롬프트를 드리겠습니다.
