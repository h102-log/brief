저장소를 읽기 전용으로 살펴보고 확인한 내용입니다.
- `create_booking`(`app/api/bookings.py`)은 방이 있는지만 확인하고 바로 INSERT합니다. 겹치는 예약이 있는지는 조회하지 않습니다.
- DB는 SQLite입니다(`app/models.py`의 `get_conn`). 지금 코드는 조회한 뒤 삽입하는 구조라서, 겹침 검사만 넣으면 동시에 들어온 두 요청이 둘 다 통과할 수 있습니다.
- `tests/`에는 `test_refund.py`만 있고 `conftest.py`는 비어 있어서, API 테스트용 픽스처가 없습니다. DB 경로는 import 시점에 환경 변수 `STUDYROOM_DB`에서 읽습니다.
- `end_at <= start_at` 입력을 막는 검증도 없습니다.

프롬프트에 반영할 질문 3개(동시 요청 처리, 테스트 범위, 주변 문제를 발견했을 때 처리 방식)를 `/home/user/work/c01523/out/ask_round1.json`에 올렸습니다. 고르시면 그 내용으로 프롬프트를 만들겠습니다.
