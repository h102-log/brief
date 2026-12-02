Here's the prompt to hand to the agent. It's based on reading the repo (read-only) and your answers from both rounds.

````text
[목표 및 핵심 지표(Metric)]
- 목표: 시험 기간 저녁 피크에 "예약 가능 시간" 화면(`GET /availability?day=...`)이 늦게 뜨는 문제를 해결한다. 이때 방금 생기거나 취소된 예약은 다른 이용자 화면에도 바로 보여야 한다. 이 조건은 협상할 수 없다.
- 핵심 지표:
  1) 응답 시간: 변경 전에 기준선을 먼저 측정한다. 피크 상황에 가깝게 방·예약 데이터를 넣고, 같은 날짜를 반복 조회하면서 p50/p95 응답 시간과 요청당 SQL 실행 횟수를 잰다. 변경 후 같은 조건으로 다시 측정해 비교한다. 목표 수치는 따로 정해지지 않았으니 지어내지 말고 측정값을 그대로 보고한다.
  2) 신선도: 예약을 생성하거나 취소한 직후 같은 날짜를 조회하면 그 변경이 반영돼 있어야 한다. 테스트로 검증한다.
- "캐시를 붙였다"는 사실보다 위 두 지표를 실제로 달성했는지가 중요하다. 캐시는 필요하다고 측정으로 확인될 때만 쓰는 수단이다.

[도메인 및 시스템 맥락]
아래는 코드에서 확인한 내용이다.
- `app/api/availability.py`의 `get_availability`는 활성 방 목록을 조회한 뒤 방마다 `bookings`를 따로 조회한다(N+1 쿼리). 조건이 `date(start_at) = ?`라서 `migrations/0002_create_bookings.sql`의 `idx_bookings_room_start (room_id, start_at)` 인덱스로 범위 탐색을 하기 어렵다. 실제로 그런지는 `EXPLAIN QUERY PLAN`으로 확인한다.
- DB는 SQLite이고 `app/models.py`의 `get_conn()`이 `PARSE_DECLTYPES`로 연결한다. 범위 조건으로 바꾸기 전에 `start_at`이 어떤 문자열 형식으로 저장되는지(공백 구분인지 `T` 구분인지) 확인하고, 그 형식에 맞는 비교를 쓴다.
- 운영 시간과 슬롯은 `app/core/settings.py`의 `OPEN_HOUR=8`, `CLOSE_HOUR=24`, `SLOT_MINUTES=60`에서 정한다.
- 공용 캐시 헬퍼 `app/core/cache.py`가 있다(`ttl_cache(seconds)`, `invalidate(prefix)`). 프로세스 메모리 캐시이고, 키 형식은 `모듈.함수이름:인자repr`이다. 사용 예는 `app/api/rooms.py`의 `_active_rooms`다. 날짜 단위로 무효화하려면 prefix에 인자 repr(예: `datetime.date(...)`)까지 맞아야 한다. 키 형식을 확인한 뒤 설계한다.
- 예약 생성·취소는 `app/api/bookings.py`의 `create_booking`과 `cancel_booking`에서 한다.
- 테스트는 `tests/test_refund.py` 하나뿐이고, availability 테스트는 없다. 명령은 `CLAUDE.md`에 있다(`pytest -q`, `python -m app.models migrate`).
- 운영 서버가 몇 개의 프로세스(워커·인스턴스)로 뜨는지는 모른다. 저장소에서 배포 설정(Dockerfile, gunicorn/uvicorn 실행 옵션, Procfile 등)을 찾아 확인한다. 프로세스 메모리 캐시는 다른 프로세스로 무효화가 전파되지 않으므로, 단일 프로세스라고 확인되기 전에는 신선도 지표를 만족한다고 볼 수 없다.

[전략적 실행 및 검증 요청]
1. 수행 순서:
   a) 기준선 측정(응답 시간, 요청당 쿼리 수, 쿼리 플랜).
   b) 쿼리 개선: 방별 반복 조회를 한 번의 조회(예: 해당 날짜 범위의 confirmed 예약을 `start_at` 범위 조건으로 한꺼번에 가져와 방별로 묶기)로 바꾼다. 응답 형식(`room_id`, `name`, `free_slots`)과 결과는 그대로 유지한다.
   c) 같은 조건으로 다시 측정한다.
   d) 그래도 부족할 때만 캐시를 검토한다. 기존 `ttl_cache`를 쓰고, `create_booking`·`cancel_booking`에서 해당 날짜 캐시를 `invalidate()`로 즉시 지운다. 단 배포가 단일 프로세스라고 확인된 경우에만 적용한다. 여러 워커이거나 확인할 수 없으면 캐시를 적용하지 말고 2번에 따로 적는다.
2. 막히는 항목:
   - 배포 프로세스 수를 확인할 수 없거나 여러 개라서 메모리 캐시로 즉시 반영을 보장할 수 없는 경우: 무엇을 확인했는지, 무엇이 있으면 풀리는지 적는다.
   - `create_booking`에 시간 겹침 검사가 없다(코드에서 확인함). 이번 변경에서는 고치지 않는다. 중복 예약 위험과 수정안(겹침 검사 쿼리, 동시성 처리, 테스트)을 보고서에 따로 적는다. 별도 PR 후보다.
3. 역제안: 근거가 있으면 공유 캐시(Redis 등), 인덱스 추가나 변경, 응답 구조 변경 같은 더 나은 대안을 제안한다. 새 인프라 의존성, 스키마·마이그레이션 변경, API 응답 형식 변경처럼 범위나 방향을 바꾸는 일은 실행하기 전에 확인을 받는다. 확인받을 수 없으면 실행하지 말고 제안으로만 남긴다.
4. 검증·보고:
   - availability 테스트를 추가한다. 최소한 (1) 변경 전후 결과가 같음, (2) 예약을 생성한 직후 해당 슬롯이 빠짐, (3) 취소 직후 슬롯이 다시 나타남을 확인하고, `pytest -q` 전체가 통과해야 한다.
   - 보고는 수행 내용 / 검증 방법과 결과(측정 조건, 변경 전후 p50·p95·쿼리 수, 쿼리 플랜, 테스트 결과) / 별도 표기 항목(배포 프로세스 수 확인 결과, 겹침 검사 부재) / 역제안으로 나눈다. 측정하거나 검증하지 못한 것은 못 했다고 적는다.
````

**What I added to your original "add a cache" request:**
- **Goals and metrics:** Fast enough during evening exam-period peaks, and new or cancelled bookings visible to other users right away. No target times are made up: the agent measures before and after and reports p50/p95 and query count.
- **Context:** The prompt names the N+1 query and the `date()` condition that likely stops the index from being used, the existing `ttl_cache`/`invalidate` helper, and the fact that this cache can't clear other workers. It also has the agent find out how many workers production runs.
- **Permissions:** The agent fixes the query first and adds a cache only if measurements still show it's needed, and only if production is a single process. The missing double-booking check in `create_booking` gets flagged separately as a candidate for its own PR. Changes to infrastructure, the database schema, or the API response format need your approval first.
