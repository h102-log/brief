````text
[목표 및 핵심 지표(Metric)]
- 목표: 같은 방에서 시간이 겹치는 예약이 새로 생기지 않게 한다.
- 완료 기준: 겹치는 시간대로 예약을 만들려고 하면 409 응답을 돌려주고, 이 경우를 검증하는 테스트를 `tests/`에 추가해 `pytest -q`가 통과한다.
- 경계 조건: 앞 예약의 종료 시각과 다음 예약의 시작 시각이 같은 경우는 겹침이 아니므로 허용한다.
- 동시 요청: 같은 방·겹치는 시간대로 예약 요청이 동시에 들어와도 하나만 성공하고 나머지는 409를 받아야 한다. 겹침 조회와 INSERT를 하나의 쓰기 트랜잭션(예: SQLite `BEGIN IMMEDIATE`)으로 묶어 처리한다.
- 테스트로 확인할 것:
  1. 겹치는 예약 → 409
  2. 종료 시각과 시작 시각이 맞닿은 예약 → 성공
  3. `cancelled` 예약과 겹치는 예약 → 성공
  4. 다른 방의 같은 시간대 예약 → 성공
  5. 동시 요청 → 1건만 생성
- 제약: 이번 작업에서는 스키마 변경과 마이그레이션 추가를 하지 않는다. 예약 생성 API의 기존 응답 형식은 바꾸지 않는다.

[도메인 및 시스템 맥락]
- 맥락: 예약은 `bookings` 테이블에 `room_id`, `start_at`, `end_at`, `status`로 저장된다(`migrations/0002_create_bookings.sql`). `status`가 `cancelled`인 예약은 겹침 판정에서 뺀다.
- 코드에서 확인한 사실:
  - `app/api/bookings.py`의 `create_booking`은 방이 있는지만 확인하고 바로 INSERT한다. 겹침 검사는 없다.
  - 성공 응답은 `{"id": ..., "price": ...}`이다. 오류는 `HTTPException(상태코드, "메시지")` 형식을 쓴다(예: 404 `"room not found"`).
- 스키마에서 확인한 사실:
  - `status`는 `confirmed` / `cancelled` 두 값뿐이다(CHECK 제약).
  - `idx_bookings_room_start (room_id, start_at)` 인덱스가 있다.
- DB 연결(코드에서 확인함):
  - `app/models.py`의 `get_conn()`은 SQLite에 `detect_types=PARSE_DECLTYPES`로 연결한다.
  - 경로는 `app/core/settings.py`의 `settings.DB_PATH`(환경변수 `STUDYROOM_DB`)이고, `migrate()`가 `migrations/*.sql`을 적용한다.
- 비슷한 로직(코드에서 확인함): `app/api/availability.py`가 이미 `status = 'confirmed'` 조건과 `start_at <= s < end_at` 반열림 구간으로 예약 시간을 판단한다. 겹침 조건도 같은 의미(`기존.start_at < 새.end_at AND 새.start_at < 기존.end_at`)로 맞춘다.
- 테스트 현황(코드에서 확인함):
  - `tests/`에는 `test_refund.py`만 있고, 루트 `conftest.py`는 비어 있다. API 테스트용 임시 DB와 로그인 fixture는 새로 만들어야 한다.
  - 로그인은 `POST /login?user_id=...` 호출 시 `session` 쿠키로 처리된다(`app/main.py`).
- 먼저 확인할 것:
  - `settings`는 import 시점에 환경변수를 읽는다. 테스트에서 임시 DB를 쓰려면 import 순서 또는 `settings.DB_PATH` 교체 방식을 확인한다.
  - SQLite에 저장된 `start_at`/`end_at`의 실제 저장 형식을 확인한다. 문자열 비교로 겹침을 판정해도 되는지(형식이 다르거나 시간대가 붙은 입력일 때)도 함께 확인한다.
  - Python `sqlite3`의 암묵적 트랜잭션 처리(`isolation_level`)와 `with conn:` 동작이 `BEGIN IMMEDIATE`와 어떻게 맞물리는지, 잠금 대기 시 timeout 동작이 어떤지 확인한다.
- 명령(`CLAUDE.md`): 테스트 `pytest -q`, 의존성 `pip install fastapi uvicorn pytest`.

[전략적 실행 및 검증 요청]
1. 수행: `create_booking`에서 다음 순서로 처리한다.
   - 방 확인 뒤, 같은 트랜잭션 안에서 같은 `room_id`이고 `cancelled`가 아닌 예약 가운데 겹치는 것을 조회한다.
   - 있으면 409를 돌려준다. 메시지는 기존 `HTTPException` 형식을 따른다.
   - 없으면 INSERT하고 커밋한다.
   - 테스트는 기존 pytest 스타일을 따라 `tests/`에 추가한다.
2. 막히는 항목: 위 방식으로 동시 요청을 막을 수 없다는 것이 확인되면(SQLite 설정이나 연결 방식이 원인일 때) 억지로 우회하지 않는다. 무엇이 막는지, 무엇이 있으면 풀리는지 적고 나머지 작업은 계속한다.
   - 목표와 무관한 발견은 고치지 말고 보고에만 남긴다. 예: `end_at <= start_at` 입력 검증 부재, 이미 DB에 있는 겹친 예약.
3. 역제안: 더 나은 방식이 있으면 근거와 함께 제안한다. 예: 겹침 판정 함수를 `app/services/`로 분리해 `availability`와 공유, 이후 스키마 변경이 허용될 때의 DB 수준 방어.
   - 스키마·응답 형식·범위를 바꾸는 대안은 실행하지 말고 보고에만 남긴다.
4. 검증·보고: `pytest -q` 전체 통과를 직접 확인한다.
   - 동시 요청 테스트는 실제로 병렬 요청(스레드 등)을 보내 생성 건수가 1인지 확인한다.
   - 테스트가 통과해도 겹치는 예약이 생길 수 있는 경로가 남아 있으면 완료로 보고하지 않는다.
   - 보고는 수행 내용 / 검증 방법과 결과 / 별도 표기 항목 / 역제안으로 나눈다. 검증하지 못한 것은 못 했다고 적는다.
````

원래 지시에서 아래 내용을 보강했습니다.
- **가치·지표:** 동시 요청 방지를 목표에 넣고(선택하신 추천안), 맞닿은 시간·취소된 예약·다른 방·동시 요청을 테스트할 경우로 구체화했습니다.
- **맥락:** 저장소에서 확인한 겹침 검사 부재, 응답 형식, `availability.py`의 판정 방식, 테스트 fixture가 없다는 점을 명시했습니다. SQLite의 시각 저장 형식과 트랜잭션 동작은 실행 에이전트가 먼저 확인하도록 했습니다.
- **권한:** 동시 요청을 막을 수 없는 경우는 따로 표기하게 했습니다. 목표와 무관한 결함과 스키마를 바꾸는 대안은 고치거나 실행하지 말고 보고에만 남기도록 했습니다.
