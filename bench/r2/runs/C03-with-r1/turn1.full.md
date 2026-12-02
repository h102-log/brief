Thinking about who reads this file: it's the user's decision via UI. Write the question.

저장소를 읽기 전용으로 살펴보고 확인한 내용입니다.
- `create_booking`(`app/api/bookings.py:19`)은 방이 있는지만 조회하고 바로 `INSERT`합니다. 겹침 검사가 없습니다.
- `bookings`의 `status`는 `confirmed`/`cancelled` 둘뿐입니다. 이미 `(room_id, start_at)` 인덱스가 있습니다(`migrations/0002_create_bookings.sql`).
- `app/api/availability.py`가 이미 `status = 'confirmed'` 예약을 기준으로 빈 시간을 판정하고 있어서, 같은 기준으로 맞출 수 있습니다.
- 테스트는 `tests/test_refund.py`(순수 함수 테스트) 하나뿐입니다. `conftest.py`는 비어 있어서 DB와 API를 쓰는 테스트 픽스처는 새로 만들어야 합니다.

목표가 실제로 지켜지는지에 영향을 주는 결정이 하나 남아 있습니다. 질문 파일 `/home/user/work/0030c7/out/ask_round1.json`에 적어 두었으니 답해 주시면 반영해서 최종 프롬프트를 드리겠습니다.
