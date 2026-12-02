저장소를 먼저 읽어 봤고, 프롬프트에 넣을 사실은 아래와 같습니다.

- `create_booking`(`app/api/bookings.py`)은 방이 있는지만 확인하고 바로 `INSERT`해요. 겹침을 검사하는 코드가 전혀 없습니다.
- DB는 SQLite이고(`app/models.py`의 `get_conn`), `bookings`에는 `(room_id, start_at)` 인덱스만 있어요. 겹침을 막는 제약은 없고, 스키마 변경이 금지라 앱 코드에서 막아야 합니다.
- `app/api/availability.py`는 이미 `status = 'confirmed'`이고 `start_at <= s < end_at`인 반열린 구간으로 판정해요. 요청하신 "종료 = 시작이면 허용" 규칙과 맞습니다.
- `conftest.py`는 비어 있고 `tests/`에는 `test_refund.py`만 있어요. API 테스트용 클라이언트와 임시 DB 설정(fixture)을 새로 만들어야 합니다.

프롬프트에 반영할 세 가지(동시 요청 처리, 테스트 범위, 작업 중 발견한 다른 문제 처리)는 `/home/user/work/f81a9a/out/ask_round1.json`으로 여쭤 봤어요. 고르신 답을 받으면 최종 프롬프트를 만들겠습니다.
