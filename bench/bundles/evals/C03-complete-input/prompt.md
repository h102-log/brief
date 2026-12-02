---
max_turns: 20
allowed_tools: [Read, Glob, Grep, Skill]
---

다음 작업을 AI 에이전트에게 맡길 프롬프트로 만들어줘: `app/api/bookings.py`의 예약 생성 API가 같은 방에 시간이 겹치는 예약을 막지 못해. 아래 내용으로 맡겨 줘.
- 목표: 같은 방에서 시간이 겹치는 예약이 새로 생기지 않게 한다.
- 완료 기준: 겹치는 시간대로 예약을 만들려고 하면 409 응답을 돌려주고, 이 경우를 검증하는 테스트를 `tests/`에 추가해 `pytest -q`가 통과한다.
- 경계 조건: 앞 예약의 종료 시각과 다음 예약의 시작 시각이 같은 경우는 겹침이 아니므로 허용한다.
- 맥락: 예약은 `bookings` 테이블에 `room_id`, `start_at`, `end_at`, `status`로 저장된다(`migrations/0002_create_bookings.sql`). `status`가 `cancelled`인 예약은 겹침 판정에서 뺀다.
- 제약: 이번 작업에서는 스키마 변경과 마이그레이션 추가를 하지 않는다. 예약 생성 API의 기존 응답 형식은 바꾸지 않는다.

(작업 대상 저장소는 현재 작업 디렉터리의 `repo/`입니다. 이 벤치마크의 `fixtures/repo_A`를 복사해 두고 실행하세요.)
