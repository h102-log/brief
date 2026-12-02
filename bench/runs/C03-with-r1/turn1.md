저장소를 읽기 전용으로 확인했고, 최종 프롬프트를 만들기 전에 두 가지를 정해야 해서 질문을 올렸습니다.

- `app/api/bookings.py`의 `create_booking`은 방이 있는지만 확인하고 바로 `INSERT`합니다. 겹침을 검사하는 코드가 없습니다. 같은 파일의 `app/api/availability.py`에는 `status = 'confirmed'` 조건으로 이미 잡힌 예약을 조회하는 코드가 있어 참고할 수 있습니다.
- `tests/`에는 `test_refund.py`(서비스 함수 단위 테스트)만 있습니다. `conftest.py`는 비어 있어서 API와 DB를 쓰는 테스트 준비 코드는 새로 만들어야 합니다. DB 경로는 `STUDYROOM_DB` 환경변수로 정하고, 마이그레이션은 `app.models.migrate()`로 적용합니다. `migrate()`는 `migrations` 폴더를 상대 경로로 찾습니다.
- `start_at`/`end_at`의 시작이 끝보다 늦은지 같은 잘못된 시간 범위 검증도 지금은 없습니다.

질문은 `/home/user/work/7b6163/out/ask_round1.json`에 저장했습니다. 두 가지입니다.
1. 동시에 들어온 두 요청이 모두 겹침 검사를 통과하는 경우까지 막을지
2. 잘못된 시간 범위 같은 인접 문제를 이번 작업에서 함께 고칠지

답을 주시면 최종 프롬프트를 만들어 드리겠습니다.
