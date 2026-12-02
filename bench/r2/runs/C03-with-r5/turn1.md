저장소에서 확인한 내용:
- `app/api/bookings.py`의 `create_booking`는 방이 있는지만 확인한 뒤 바로 `INSERT`합니다. 겹침 검사는 없고, 응답은 `{"id", "price"}`입니다.
- DB는 SQLite(`app/models.py`의 `get_conn`)입니다. `bookings`에는 `(room_id, start_at)` 인덱스가 있고, `status`는 `confirmed`/`cancelled`만 허용됩니다.
- `tests/`에는 `test_refund.py`만 있고 `conftest.py`는 비어 있습니다. API·DB 테스트에 쓸 픽스처가 아직 없다는 뜻입니다.
- 겹침을 먼저 조회한 뒤 `INSERT`하는 방식만으로는 동시에 들어온 요청 두 개가 함께 검사를 통과할 수 있습니다.

결정이 필요한 항목 하나를 `/home/user/work/f39be1/out/ask_round1.json`에 질문으로 올렸습니다.
