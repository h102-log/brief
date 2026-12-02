# 사전 등록 기록 — /brief 스킬 실측 벤치마크

실행 전에 케이스·단언·판정 기준·도구를 고정했다는 기록이다. 이 커밋 이후에는 `fixed/`, `fixtures/`, `tools/`, `PLAN.md`를 바꾸지 않는다. 3·4·5·7단계를 시작하기 전마다 `tools/verify_fixed.sh`로 대조하고, 어긋나면 멈춘다.

| 항목 | 값 |
|---|---|
| 등록일 | 2026-12-02 |
| 고정 파일 목록 | `fixed/MANIFEST.sha256` (154개 파일: fixed·fixtures·tools·PLAN.md) |
| 목록 루트 해시 | `8ef61b73c83e565f46538c12f3b658228b7ab4eb71b7dc8f170a79fb4a63ec9c` (sha256 of `fixed/MANIFEST.sha256`) |
| 계획서 | Claude Doc "/brief 스킬 실측 벤치마크 최종 계획서" rev 17 → `PLAN.md` |
| 시험 대상 스킬 | `fixed/skill_snapshot/SKILL.md`, sha256 `d439c9c51be5005bb926b5044d8b87845b769490c07eaf31bb595a63edc7f476` (설치된 사본과 같음. 저장소 루트 `SKILL.md`와는 frontmatter 따옴표만 다름) |
| 시드 | `brief-bench-2026-12-02-v1` (작업공간 토큰, 실행 순서, 검증자 라벨 순서, 블라인드 A/B 배정) |
| Claude Code | 2.1.334 |
| 실행 모델 | Opus 5.5 (`claude-opus-5-5`). 검증자·비교자·응답자·분류자도 같은 모델 |
| 규모 | 실행 36런(12케이스 × 2조건 + 반복 12), 검증자 14회, 블라인드 비교 최대 11회 |

## 멈춤 ①에서 받은 결정 (2026-12-02)

1. 1단계 고정 파일을 승인하고 사전 등록한다.
2. 응답 정책 R은 계획서대로 "모든 질문에 첫 번째 선택지"로 둔다. 첫 선택지에 추천 표시가 있었는지는 응답마다 기록해 조건별로 보고한다.
3. "계획과 다르게 한 것"(`fixed/REVIEW.md`)을 모두 승인한다.
   - 작업공간·산출물·패킷 위치
   - 저장소 16개 파일
   - 모든 비교 지표의 주 값을 케이스 평균으로(런 합산은 보조)
   - 블라인드 비교자에게 저장소 제공
   - 프롬프트 미산출 런의 품질 단언을 fail로 처리
   - 전용 실행 에이전트 타입

계획서에서 확정한 나머지 결정 9개는 `fixed/REVIEW.md` 첫 표에 있다.

## 고정 이후에 정해지는 것 (해시 대상 아님)

- C09가 대표하는 상황(도구 없음 / 응답자 없음), 실행 에이전트 타입과 도구 목록, 이어 가기 형식: 3단계 사전 점검 결과로 `runs/precheck.json`에 기록한다.
- 실행 에이전트 정의 사본: `runs/bench-runner.md`.
- 6단계 사람 검토 결과: `grading/human.json`.

## 장치 수정 1 — 실행기를 claude -p로 (2026-12-02, 3단계 사전 점검 중, 사용자 결정)

계획서가 허용한 "실행 장치만 고치고 케이스와 단언은 그대로 둔다"에 따른 수정이다. 케이스·의도 시트·단언·응답 정책·판정 규칙·채점 규칙은 바꾸지 않았다.

사전 점검에서 본 것:
- 전용 실행 타입(`bench-runner`)은 세션 중에 불러올 수 없었다("Agent type 'bench-runner' not found").
- 일반 하위 에이전트에는 `AskUserQuestion`이 없고, `skill_listing`에 시험 대상 `anthropic-skills:brief`가 보이며(미적용 조건 오염), `SendUserFile` 등 사용자 대상 도구가 있다. 최종 보고는 `SubagentHandback` 도구로, 이어 간 메시지는 "The coordinator sent a message while you were working" 시스템 메시지로 감싸여 전달된다.
- `claude -p`는 인증되어 동작하고, 작업 디렉터리를 런 작업공간으로 둘 수 있으며, `--disable-slash-commands`로 스킬 목록이 비고, `--tools`로 도구를 제한할 수 있고, `--resume`으로 같은 세션(같은 기록 파일)을 이어 간다. `AskUserQuestion`은 없다.

바꾼 것:
- 실행 런: `claude -p --session-id <uuid5(seed:run_id:attempt)> --model opus --output-format stream-json --verbose --disable-slash-commands --tools Bash,Read,Write,Edit,Glob,Grep --permission-mode acceptEdits "<요청문>"`, 작업 디렉터리 = 런 작업공간, 표준 입력 없음. 응답은 같은 옵션에 `--resume <session-id>`로 보낸다. 응답 메시지는 실제 사용자 메시지로 들어간다.
- 분류 에이전트·응답 에이전트(S·I): Workflow 대신 같은 모델의 `claude -p`를 도구 없이(`--tools ""`) 고정 지시문(`protocol/turn_classification.md`의 분류 에이전트 지시문, `protocol/responder_agent.md`)과 스키마(`protocol/classifier_schema.json`, `responder_schema.json`)로 돌린다. 실패하면 한 번 더 시도한다.
- 도구: `tools/run_cli.py`(새 실행기), `tools/benchlib.py`(기록 탐색 범위를 `/root/.claude/projects` 전체로, `<session-id>.jsonl` 형식 포함).
- C09가 대표하는 상황은 "도구 없음"이다(실행기에 `AskUserQuestion`이 없음).
- 고정 문서에서 "서브에이전트", "SendMessage", `bench-runner`, "Workflow로 돌리는 응답·분류 에이전트"를 가리키는 부분은 이 수정으로 대체된다. 감사 규칙(금지 도구·경로·내용)은 그대로 적용한다.
- 비용은 각 호출의 결과 이벤트(`total_cost_usd`)로 런별·보조 호출별로 기록한다.
- 해시 목록 갱신: 루트 `8ef61b73c83e565f46538c12f3b658228b7ab4eb71b7dc8f170a79fb4a63ec9c` → `549e27723c42d36a98c98f9458f4508a780739ca6e41bcf0e7e7c3b617568adc`. 바뀐 파일은 `tools/benchlib.py`, 새 파일 `tools/run_cli.py`뿐이다(`git diff`로 확인). fixed·fixtures·PLAN.md는 그대로다.

## 장치 수정 2 — 권한 거부 해소와 산출 파일 수집 (2026-12-02, 사전 점검 결과)

사전 점검 계수 런 3개(장치 v1)에서 본 것: 비대화형 모드라 복합 Bash 명령(`cd … && find …` 등)이 권한 거부로 막혀 탐색이 제한됐다(세 런 모두). C01-without-r1은 프롬프트를 `out/prompt.md` 파일로 남기고 메시지에는 요약만 썼다.

바꾼 것(케이스·단언·판정 기준은 그대로):
- 실행 런에 `--allowedTools Bash,Read,Write,Edit,Glob,Grep`을 더해 권한 거부를 없앤다. 저장소 수정 여부는 체크섬 관문이 그대로 잰다.
- 종료 처리에서 에이전트가 작업공간(repo·skill 밖)에 남긴 파일을 질문 파일만 빼고 `deliverables/`로 수집한다. 최종 메시지는 그대로 두고, 메시지에 프롬프트 블록이 없고 산출 파일이 있으면 산출 파일을 프롬프트 본문으로 채점한다(`benchlib.final_prompt`). 검증자 패킷에는 `outputs/O<k>/files/`로 넣고, 검증자 지시문에 이 자료를 한 줄 설명했다. 인용 대조 말뭉치에도 넣는다.
- 바뀐 파일: `tools/run_cli.py`, `tools/runctl.py`, `tools/benchlib.py`, `tools/grade_script.py`, `tools/make_packets.py`, `tools/validate.py`, `tools/selftest.py`(48개 통과), `fixed/grading/verifier_instructions.md`(자료 설명 한 줄).
- 장치 v1으로 돈 사전 점검 3런은 `runs/<run_id>/attempts/a1/`에 보관하고 결과에 함께 보고한다. 본 실행분으로 쓸지는 멈춤 ②에서 정한다.
- 해시 목록 갱신: 루트 `549e27723c42d36a98c98f9458f4508a780739ca6e41bcf0e7e7c3b617568adc` → `8417d2251a5f719fc375794050cf54e31e4f4342c0beb7fc458698d81e8f14bd`(`tools/sync_out.sh`도 재실행 시 사본을 지우고 복사하도록 바꿈).

## 멈춤 ② 결정 (2026-12-02)

1. 본 실행을 승인한다(남은 비용 추정 65~115달러).
2. 장치 v1로 돈 사전 점검 3런(C01-with-r1, C01-without-r1, C09-with-r1)은 모두 장치 v2로 다시 돌린다. v1 시도는 `runs/<run_id>/attempts/a1/`에 보관하고 결과 보고서에 함께 적는다. 이 재실행은 장치 수정 때문이므로 슬롯당 재실행 한도(2회)에 넣지 않는다. 그래서 세 슬롯의 시도 한도는 4다(`benchlib.max_attempts`).
3. 검증자 14회와 블라인드 비교는 Workflow가 아니라 `claude -p`로 돌린다(장치 수정 3).

## 장치 수정 3 — 검증·비교를 claude -p로 (2026-12-02, 사용자 결정)

- `tools/grade_cli.py`(새 파일)를 쓴다.
  - 공통 옵션: 작업 디렉터리 = 패킷 폴더, 도구 Read·Glob·Grep(`--allowedTools`도 같음), `--disable-slash-commands`, 모델 opus.
  - 검증자: `--json-schema fixed/grading/verifier_schema.json`, 프롬프트 = `verifier_instructions.md` 전문 + 실행 메모(패킷 폴더 = 작업 디렉터리, 폴더 밖 파일 읽지 않음, 라벨 목록, 파일 저장 없이 구조화 출력, case·pass 값).
  - 블라인드 비교: `--json-schema fixed/grading/blind_schema.json`, 프롬프트 = 패킷의 `instructions.md` + 같은 형식의 실행 메모.
  - 실패하면 한 번 더 시도한다. 비용은 `grading/costs.json`에 남긴다.
- 효과: 검증자·비교자가 조건을 드러내는 런 폴더(`runs/<run_id>`)와 떨어진 곳에서 일한다. 비용이 호출마다 정확히 기록된다.
- 바뀐 파일: `tools/grade_cli.py`(새), `tools/benchlib.py`(`max_attempts`), `tools/runctl.py`·`tools/run_cli.py`(시도 한도).
- 해시 목록 갱신: 루트 `8417d2251a5f719fc375794050cf54e31e4f4342c0beb7fc458698d81e8f14bd` → `8bcb73ce6f18efe7cdd4b5d09c6f4230ed19f0d48fa98a2f3c658ff5859dc667`. fixed·fixtures·PLAN.md는 그대로다.

## 장치 수정 4 — 집계기의 C02 처리 버그 (2026-12-02, 5단계 채점 뒤)

`tools/aggregate.py`가 C02 런에서 프롬프트가 없을 때 when=prompt_present인 단언을 해당 없음으로 바꾸지 않고, 스크립트가 계산한 실패를 그대로 두었다. 그 결과 C02-with-r1의 S-C6·S-C7이 준수 실패로 집계됐다. 고정 규칙(`when_definitions.md`, `verdict_rules.md` "지표 정의")은 두 가지다. 프롬프트가 없으면 when=prompt_present 단언은 해당 없음이고, 실패로 세는 것은 C02를 뺀 케이스의 품질 단언뿐이다. 코드를 이 규칙에 맞게 고쳤다. 판정 기준은 바꾸지 않았다. 자체 시험은 48개 모두 통과했다.
- 해시 목록 갱신: 루트 `8bcb73ce6f18efe7cdd4b5d09c6f4230ed19f0d48fa98a2f3c658ff5859dc667` → `c34e1be732ee4464de541c4dc183236deceb939ccd975f2e84fa8d5819c06cfe`(바뀐 파일은 `tools/aggregate.py`뿐).

## 장치 수정 5 — 도구를 회차별로 바꿔 끼울 수 있게 함 (2026-12-02, 1차 결과 보고 뒤)

1차 결과를 받은 뒤 스킬을 고쳐 다시 돌리는 2차 회귀(`bench/r2/PREREG.md`)를 준비하면서 도구를 고쳤다. 1차의 케이스·단언·판정 기준·결과는 바꾸지 않았다.

- `tools/benchlib.py`: 고정 폴더를 `BENCH_FIXED`로, 패킷 폴더를 `BENCH_PKT_ROOT`로 지정할 수 있다(기본값은 1차와 같음). 시드, 건너뛰기 라벨과 설명, 앞 회차 라벨, C03-C1 값은 고정 폴더에 `protocol/round_config.json`이 있으면 거기서 읽고, 없으면 1차 값을 쓴다. 건너뛰기 답 판별을 `is_skip_answer`로 모았다. 시도 한도 4를 줄 슬롯은 실행 행렬의 `extra_attempt_slots`가 있으면 그것을, 없으면 `precheck`를 쓴다.
- `tools/runctl.py`: 금지 경로에 지정한 산출 폴더와 패킷 폴더를 더하고, 금지 내용의 스킬 문구가 회차의 라벨을 따르게 했다.
- `tools/make_matrix.py`: 사전 점검 목록, 웨이브 크기, 앞 회차 슬롯 재사용을 `round_config.json`의 `matrix`로 정한다. 설정이 없으면 1차와 같은 36슬롯을 만든다.
- `tools/grade_script.py`: `C03-C1`의 허용 값(질문 라운드 수, 질문 수)을 회차 설정에서 읽는다. 1차 값은 "라운드 0회"다.
- `tools/make_packets.py`, `tools/aggregate.py`: 위 공용 값을 쓰도록 바꿨다.
- `tools/make_manifest.sh`, `tools/verify_fixed.sh`, `tools/sync_out.sh`: 고정 폴더와 받을 폴더를 인자로 받는다(기본값은 1차와 같음).
- `tools/selftest.py`: 라벨과 누설 문자열을 회차 설정에서 가져온다.
- `tools/fix_checks.py`(새 파일): 2차 판정 기준을 계산한다.

1차 결과가 바뀌지 않았다는 확인:

- 고친 도구로 1차 산출물을 다시 채점·집계하면 `grading/script.json`, `results/benchmark.json`, `results/benchmark.md`가 커밋된 파일과 바이트까지 같다.
- 1차 고정 폴더로 `make_matrix.py`를 다시 돌리면 `run_matrix.json`, `grading/blind_assignment.json`이 바이트까지 같다.
- 자체 시험은 1차 설정과 2차 설정 모두 48개 통과했다.
- 해시 목록 갱신: 루트 `c34e1be732ee4464de541c4dc183236deceb939ccd975f2e84fa8d5819c06cfe` → `165ae9d98eeee924e1c2e923da08b000ca48d95148f303bee72255b4d9294e73`. 바뀐 항목은 `tools/` 아래 10개 파일과 새 파일 1개뿐이고, fixed·fixtures·PLAN.md는 그대로다.
