# 응답자 묶음

여러 턴(질문 → 응답 → 이어 가기)이 필요한 케이스를 이 벤치마크와 같은 조건으로 다시 돌리기 위한 파일입니다.

- 질문 규약: `request_template.md` (질문을 `out/ask_round<N>.json`에 저장하고 턴을 끝냄)
- 응답 정책: `policies.md` (R·S·F·I·없음)
- R·F 응답 스크립트: `runctl.py respond`
- S·I 응답 에이전트 지시문과 스키마: `responder_agent.md`, `responder_schema.json`
- 턴 분류 규칙과 분류 에이전트 스키마: `turn_classification.md`, `classifier_schema.json`
- 실행기: `run_cli.py drive <run_id…>` (claude -p, 작업공간을 작업 디렉터리로, 스킬 끔, 도구 6개, --resume으로 이어 감)
- 검증·비교 실행기: `grade_cli.py`

이 파일들은 `bench/tools/`·`bench/fixed/` 구조를 전제로 합니다. 저장소의 `bench/` 폴더 안에서 쓰세요. 자세한 순서는 `bench/README.md`에 있습니다.
