최종 프롬프트입니다. 아래 코드 블록을 그대로 복사해 에이전트에게 붙여 넣으시면 됩니다.

````text
[목표 및 핵심 지표(Metric)]
- 목표: 같은 방에서 시간이 겹치는 예약이 새로 생기지 않게 한다. 대상은 `app/api/bookings.py`의 예약 생성 API(`create_booking`, `POST /bookings`)다.
- 완료 기준: 겹치는 시간대로 예약을 만들려고 하면 409 응답을 돌려주고, 이 경우를 검증하는 테스트를 `tests/`에 추가해 `pytest -q`가 통과한다.
- 경계 조건: 앞 예약의 종료 시각과 다음 예약의 시작 시각이 같은 경우는 겹침이 아니므로 허용한다. 겹침 조건은 `기존.start_at < 새.end_at AND 새.start_at < 기존.end_at`이다.
- 겹침 판정 대상: `status`가 `cancelled`인 예약은 겹침 판정에서 뺀다.
- 동시성: 동시에 들어온 두 요청이 모두 겹침 검사를 통과해 둘 다 저장되는 일도 막는다. 순서대로 들어온 요청만 막는 걸로는 완료가 아니다.
- 제약: 이번 작업에서는 스키마 변경과 마이그레이션 추가를 하지 않는다. 예약 생성 API의 기존 응답 형식은 바꾸지 않는다. 성공 응답은 지금처럼 `{"id": ..., "price": ...}`이고, 에러는 기존 코드처럼 `HTTPException(status, "메시지")`로 낸다.
- 테스트를 통과시키는 것보다 실제로 겹친 예약이 저장되지 않는 것을 우선한다.

[도메인 및 시스템 맥락]
- 원인(코드에서 확인함): `create_booking`은 `rooms`에서 방이 있는지만 확인한 뒤 바로 `INSERT INTO bookings`를 실행한다. 겹침 검사는 없다.
- 스키마(`migrations/0002_create_bookings.sql`에서 확인함): `bookings`는 `room_id`, `start_at`, `end_at`, `status`(`confirmed`/`cancelled` CHECK 제약) 등으로 저장된다. 겹침을 막는 DB 제약은 없고 `idx_bookings_room_start (room_id, start_at)` 인덱스만 있다. `0003`에서 `checked_in_at`이 추가됐다.
- DB 연결(`app/models.py`에서 확인함): SQLite이고 `get_conn()`은 `sqlite3.connect(settings.DB_PATH, detect_types=PARSE_DECLTYPES)`로 연결한다. API는 `with get_conn() as conn:`으로 쓴다. 이 컨텍스트 매니저는 commit/rollback만 하고 연결을 닫지 않는다. 또 Python sqlite3의 기본 트랜잭션은 SELECT 전에 쓰기 잠금을 잡지 않는다. 그래서 겹침 SELECT와 INSERT 사이에 다른 요청이 끼어들 수 있다. 이 동작은 사용 중인 Python 버전에서 확인한다.
- 참고 구현(코드에서 확인함): `app/api/availability.py`도 `status = 'confirmed'` 예약만 보고, `start_at <= s < end_at`인 반열린 구간으로 판정한다. 새 판정을 이 기준과 맞춘다.
- 시각 비교 주의(확인할 항목): `start_at`과 `end_at`은 SQLite에 문자열로 저장된다. SQL에서 비교할 때 저장된 형식과 파라미터로 넘긴 `datetime` 형식이 맞는지 확인한다. 타임존이 붙은 입력이 들어오면 문자열 비교가 틀어질 수 있다.
- 테스트 환경(코드에서 확인함): `conftest.py`는 비어 있고 `tests/`에는 `test_refund.py`만 있다. API 테스트를 하려면 fixture를 새로 만들어야 한다. 필요한 것은 FastAPI `TestClient`, 임시 SQLite DB, `migrate()` 적용, `rooms` 시드 데이터, `POST /login?user_id=...`로 받은 `session` 쿠키다.
  - DB 경로는 `settings.DB_PATH`이고 환경변수 `STUDYROOM_DB`로 바꿀 수 있다.
  - `migrate()`는 상대 경로 `migrations/`를 읽는다.
- 개발 명령(`CLAUDE.md`에서 확인함):
  - 테스트: `pytest -q`
  - 의존성 설치: `pip install fastapi uvicorn pytest`
  - `TestClient`에 `httpx`가 필요하면 설치하고, 설치했다고 보고한다.

[전략적 실행 및 검증 요청]
1. 수행:
   - `create_booking`에서 겹침 조회와 INSERT를 한 트랜잭션으로 묶고, 조회 전에 쓰기 잠금을 잡는다(예: `BEGIN IMMEDIATE`). 이렇게 해서 동시 요청을 직렬화한다.
   - 겹치는 예약이 있으면 `HTTPException(409, ...)`을 낸다.
   - 기존 조회 스타일(`conn.execute` + `?` 파라미터)을 따른다.
   - 다음 테스트를 `tests/`에 추가한다.
     - (a) 겹치는 예약을 만들면 409를 받는다.
     - (b) 종료 시각 = 시작 시각인 인접 예약은 성공한다.
     - (c) `cancelled` 예약과 겹치는 예약은 성공한다.
     - (d) 같은 시간대라도 다른 방이면 성공한다.
     - (e) 성공 응답 형식 `{id, price}`가 유지된다.
     - 가능하면 동시 요청 두 건 중 하나만 성공하는지도 검증한다.
2. 막히는 항목: 다음 경우에는 억지로 우회하지 않는다. 무엇이 막는지와 무엇이 있으면 풀리는지를 적고, 나머지 작업은 계속한다.
   - 스키마를 바꾸지 않고는 직렬화를 보장할 수 없는 경우
   - 동시성 테스트가 불안정해서(flaky) 믿기 어려운 경우
3. 역제안: 작업 중 발견한 인접 문제는 이번 변경에서 고치지 않는다. 근거와 함께 보고만 한다.
   - 예: `start_at >= end_at` 입력을 검증하지 않음, DB에 이미 저장된 겹침 예약, 예약 생성에 타임존 처리가 없음
   - 범위나 방향을 바꾸는 대안도 제안만 한다. 예를 들어 스키마 변경이 필요한 DB 수준 제약(트리거 등)이 낫다고 판단되면 근거와 함께 제안하되 실행하지 않는다.
4. 검증·보고:
   - `pytest -q` 전체 결과를 그대로 첨부한다. 기존 `test_refund.py` 테스트도 통과해야 한다.
   - 보고는 수행 내용 / 검증 방법과 결과 / 별도 표기 항목 / 역제안으로 나눈다.
   - 동시성 방지를 테스트로 검증하지 못했다면 못 했다고 적고 이유를 남긴다.
````

**처음 요청에서 보강한 점**
- 목표·지표: 완료 기준에 동시 요청 경합 방지를 넣었고, 테스트 범위를 409·인접 예약·취소된 예약·다른 방·응답 형식 유지까지 넓혔습니다.
- 맥락: 코드에서 확인한 내용을 담았습니다. 원인(겹침 검사 없이 바로 INSERT), SQLite 트랜잭션 동작, `availability.py`의 판정 기준, 비어 있는 `conftest.py`와 테스트 준비 방법입니다.
- 권한: 작업 중 발견한 다른 문제와 스키마 변경 대안은 고치지 말고 보고만 하게 했습니다. 검증하지 못한 항목은 못 했다고 적게 했습니다.
