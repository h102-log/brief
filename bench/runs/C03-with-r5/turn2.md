저장소 코드를 직접 읽어 확인한 내용과 고르신 답 세 개를 모두 반영했습니다. 아래 프롬프트를 그대로 붙여 넣으면 됩니다.

````text
[목표 및 핵심 지표(Metric)]
- 목표: 같은 방에서 시간이 겹치는 예약이 새로 생기지 않게 한다. 요청이 동시에 들어와도 겹치는 예약이 둘 다 저장되면 안 된다.
- 완료 기준: 겹치는 시간대로 예약을 만들려고 하면 409 응답을 돌려준다. 이 경우를 검증하는 테스트를 `tests/`에 추가하고 `pytest -q`가 통과해야 한다.
- 경계 조건: 앞 예약의 종료 시각과 다음 예약의 시작 시각이 같으면 겹침이 아니므로 허용한다.
- 제약: 이번 작업에서는 스키마를 바꾸지 않고 마이그레이션도 추가하지 않는다. 예약 생성 API의 기존 응답 형식은 바꾸지 않는다. 성공 시 `{"id": ..., "price": ...}` 형식을 유지한다.
- 테스트를 통과시키는 것보다 실제 운영에서 이중 예약이 생기지 않는 것이 우선이다.

[도메인 및 시스템 맥락]
- 예약은 `bookings` 테이블에 `room_id`, `start_at`, `end_at`, `status`로 저장된다(`migrations/0002_create_bookings.sql`). `status`가 `cancelled`인 예약은 겹침 판정에서 뺀다. `status`의 CHECK 제약은 `confirmed`와 `cancelled`만 허용한다(스키마에서 확인함). `(room_id, start_at)` 인덱스가 이미 있다.
- `app/api/bookings.py`의 `create_booking`은 방이 있는지만 확인하고 곧바로 `INSERT`한다. 겹침 검사가 없다(코드에서 확인함).
- DB는 SQLite다. `app/models.py`의 `get_conn()`은 `sqlite3.connect(settings.DB_PATH, detect_types=PARSE_DECLTYPES)`를 쓰고, 호출하는 쪽은 `with get_conn() as conn:`으로 커밋한다(코드에서 확인함).
- `app/api/availability.py`는 `status = 'confirmed'`인 예약만 점유된 시간으로 보고, 구간을 반열린 구간 `start_at <= s < end_at`으로 판정한다(코드에서 확인함). 새 겹침 판정도 이 의미와 어긋나지 않게 한다.
- 테스트 현황: `tests/test_refund.py`의 순수 함수 단위 테스트만 있다. API 호출 테스트나 임시 DB 픽스처는 없고, `conftest.py`는 비어 있다. 실행 명령은 `CLAUDE.md`를 따른다(`pytest -q`, `python -m app.models migrate`).
- 작업 전에 확인할 것:
  - `app/main.py`의 라우터 prefix와 `POST /login` 세션 발급 방식. 예약 API는 `session` 쿠키가 있어야 한다.
  - `app/core/auth.py`
  - `settings.DB_PATH`는 import 시점에 환경 변수 `STUDYROOM_DB`에서 읽는다. `migrate()`는 상대 경로 `migrations/`를 쓴다.
  - FastAPI `TestClient`에 필요한 `httpx`가 설치돼 있는지. `CLAUDE.md`의 설치 목록에는 없다.
- 실행 에이전트가 확인할 점(일반 지식 기반이라 이 저장소에서 확인되지 않음):
  - Python `sqlite3`의 기본 트랜잭션 동작에서 `BEGIN IMMEDIATE`로 쓰기 잠금을 먼저 잡으려면 `isolation_level` 처리가 필요할 수 있다.
  - `start_at`과 `end_at`이 문자열로 저장된 경우 비교가 올바른지 확인한다. 특히 타임존이 있는 입력과 없는 입력이 섞이는 경우를 본다.

[전략적 실행 및 검증 요청]
1. 수행:
   - `create_booking`에서 같은 `room_id`이고 `status != 'cancelled'`이며 `기존.start_at < 새.end_at AND 새.start_at < 기존.end_at`인 예약이 있으면 `HTTPException(409, ...)`을 던진다.
   - 겹침 조회와 `INSERT`는 쓰기 잠금 트랜잭션 하나로 묶는다(SQLite `BEGIN IMMEDIATE` 등). 그래야 동시에 들어온 요청이 둘 다 통과하지 못한다.
   - 에러를 던지는 방식은 기존 `HTTPException(code, "message")` 관례를 따른다.
2. 테스트: `tests/`에 API 수준 테스트를 추가한다.
   - 픽스처: 임시 SQLite 파일로 `settings.DB_PATH`를 바꾸고 `migrate()`를 실행한다. 방 데이터를 넣고, 로그인 세션 쿠키를 준비한다.
   - 다음 케이스를 `TestClient`로 POST해 검증한다.
     - 부분 겹침 → 409
     - 기존 예약이 새 예약을 포함하거나 새 예약이 기존 예약을 포함 → 409
     - 같은 구간 → 409
     - 종료 시각 = 다음 예약 시작 시각 → 성공
     - `cancelled` 예약과 겹침 → 성공
     - 다른 방의 같은 시간대 → 성공
   - 성공 응답이 기존 형식(`id`, `price`)을 유지하는지도 확인한다.
   - 동시 요청 방어도 테스트할 수 있으면 추가한다(예: 연결 두 개나 스레드). 테스트가 들쭉날쭉하게 실패하면 넣지 말고, 왜 원자적인지 근거만 보고에 적는다.
3. 막히는 항목: 스키마를 바꾸거나 마이그레이션을 추가해야만 풀리는 문제는 손대지 않는다. 별도로 표기하고, 무엇이 막는지와 무엇이 있으면 풀리는지 적는다. 예: 동시 요청 방어에 DB 제약이 꼭 필요하다고 판단되는 경우. 나머지 작업은 계속한다.
4. 역제안:
   - 작업 중 발견한 인접 결함은 이번에 고치지 않는다. 근거와 함께 별도 작업으로 제안만 한다. 예: `start_at >= end_at`인 요청이 거부되지 않고 가격이 0 이하로 계산되는 문제, 운영 시간이나 1시간 단위를 검증하지 않는 문제, `availability.py`가 날짜를 넘기는 예약을 놓치는 문제.
   - DB 수준의 재발 방지책이 더 낫다고 보면 제안만 한다.
5. 검증·보고:
   - `pytest -q` 전체 결과를 첨부한다.
   - 보고는 수행 내용 / 검증 방법과 결과 / 별도 표기 항목 / 역제안으로 나눈다.
   - 동시 요청 방어를 테스트로 검증하지 못했으면 못 했다고 적는다.
````

**원래 지시에서 보강한 점**
- **완료 기준:** 테스트를 API를 직접 호출하는 방식으로 정하고, 경계 케이스 목록과 응답 형식 유지 확인을 넣었습니다.
- **맥락:** 확인한 겹침 검사 누락, SQLite 연결 방식, `availability.py`의 판정 방식, 테스트 픽스처가 없다는 점을 적었습니다. 동시 요청은 스키마를 바꾸지 않고 확인과 저장을 한 트랜잭션으로 묶어 막게 했습니다.
- **권한:** `start_at >= end_at` 같은 인접 결함과 DB 제약 도입은 고치지 않고 제안만 하게 범위를 정했습니다.
