# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 이 저장소

`/brief` 스킬 하나(`SKILL.md`)와, 그 스킬을 실제로 돌려 재는 벤치마크(`bench/`)다. 빌드와 린트 단계는 없다. 문서와 커밋 메시지는 한국어로 쓴다(커밋 제목은 `bench: …`, `brief 스킬: …` 형식).

## 명령

저장소 루트에서 실행한다. 필요한 것은 Python 3.11+, PyYAML, jsonschema이고, 실제 실행에는 인증된 Claude Code CLI(`claude -p`, 2.1.334에서 확인)가 더 필요하다.

```bash
# 도구 자체 시험: 가짜 기록으로 준비→분류→응답→채점→집계를 끝까지 돈다. claude 호출과 비용이 없다.
python3 bench/tools/selftest.py
BENCH_FIXED=$PWD/bench/r2/fixed python3 bench/tools/selftest.py   # 2차 설정으로

# 사전 등록한 고정 파일이 그대로인지 확인
bash bench/tools/verify_fixed.sh            # 1차 (bench/fixed)
bash bench/tools/verify_fixed.sh r2/fixed   # 2차

# 런 상태 표
python3 bench/tools/runctl.py status
```

- 자체 시험은 검사 48개를 순서대로 도는 스크립트 하나다. 검사를 골라 돌리는 옵션은 없다.
- 실제 실행과 채점은 `claude -p`를 호출해 돈이 든다(한 회차에 20달러대). 사용자가 승인한 범위에서만 돌린다. 순서는 `bench/README.md`의 "다시 돌리기"에 있다.
  - 실행: `python3 bench/tools/run_cli.py drive <run_id…> --jobs 6`
  - 채점: `grade_script.py` → `make_packets.py verifier` → `grade_cli.py verifier` → `validate.py` → `make_packets.py blind` → `grade_cli.py blind` → `aggregate.py` → `fix_checks.py`(2차 판정) → `build_review.py`

## 구조

### 회차

벤치마크는 회차 단위로 쌓인다. 도구(`bench/tools/`)와 테스트 저장소(`bench/fixtures/`)는 회차가 함께 쓴다.

| | 고정 파일 | 산출물 사본 | 사전 등록 · 보고서 |
|---|---|---|---|
| 1차 | `bench/fixed/` | `bench/{runs,grading,results}/` | `bench/PREREG.md`, `bench/REPORT.md` |
| 2차 | `bench/r2/fixed/` | `bench/r2/{runs,grading,results}/` | `bench/r2/PREREG.md`, `bench/r2/REPORT.md` |

도구가 어느 회차로 도는지는 환경 변수가 정한다. 지정하지 않으면 1차다.

- `BENCH_FIXED`: 고정 폴더. 시드, 건너뛰기 라벨 같은 회차별 값은 그 안의 `protocol/round_config.json`에서 읽고, 파일이 없으면 `benchlib.py`의 1차 값을 쓴다.
- `BENCH_OUT`: 산출 폴더(기본 `/home/user/.bench-out`). `BENCH_PKT_ROOT`: 검증자 패킷 폴더.
- 2차에 쓴 값은 `bench/r2/PREREG.md`의 "고정" 절에 있다.

### 실행

`run_cli.py drive`가 런마다 `runctl.py`의 하위 명령을 차례로 부른다. 런의 상태는 `runs/<run_id>/run.json` 하나에 쌓인다.

1. `prepare`: 작업공간(`/home/user/work/<토큰>`)에 테스트 저장소 사본을 만들고, 스킬 적용 조건이면 스킬 스냅샷을 `skill/SKILL.md`로 넣는다. 저장소 사본의 체크섬을 남긴다.
2. `claude -p` 한 턴. 요청문은 미리 만들어 둔 `fixed/requests/<run_id>.txt`이고, 두 조건의 차이는 "스킬을 읽고 따르라"는 줄 하나다.
3. `capture` → `classify`: 턴을 PROMPT(최종), ASK_FILE, ASK_TEXT로 가른다. 기계로 못 가르면 분류 에이전트(`claude -p`)에 넘긴다.
4. 질문이면 `respond`: 케이스의 응답 정책(R 첫 선택지, S 한 질문 건너뛰기, F 자유 입력, I 의도 시트)대로 답하고 2번으로 돌아간다.
5. `finalize`: 감사(금지 도구·경로·내용)와 저장소 체크섬 비교. 오염 위험이 있으면 그 런을 다시 돌린다.

실행기에는 `AskUserQuestion` 도구가 없다. 질문은 `out/ask_round<N>.json` 파일로 대신하는 규약을 요청문에 적어 둔다. 규약을 주지 않는 케이스(C09)가 "질문할 수단이 없는 환경"을 잰다.

### 채점

단언은 `fixed/grading/common_assertions.yaml`(공통)과 `fixed/cases/<케이스>/assertions.yaml`에 있고, 세 층으로 판정한다.

- **스크립트**(`grade_script.py`): 질문 수, 라벨, 코드 블록 수처럼 기계로 셀 수 있는 것.
- **검증자**(`grade_cli.py`): 조건을 모르는 `claude -p`가 패킷 폴더에서 판정한다. `validate.py`가 인용문이 원문에 실제로 있는지 확인하고, 못 찾으면 통과를 실패로 내린다.
- **사람**(`grading/human.json`): 검증이 갈리거나 사람만 볼 수 있는 항목.

단언의 `kind`가 `quality`면 두 조건 모두 채점해 품질 통과율에 넣고, `compliance`면 스킬 적용 조건에만 집계한다. `aggregate.py`가 `results/benchmark.json`과 가설(H1–H5) 판정을 만들고, `fix_checks.py`가 2차 판정 기준을 계산한다.

## 지켜야 할 것

- **고정 파일은 결과를 본 뒤 바꾸지 않는다.** `bench/fixed/`와 `bench/r2/fixed/`는 실행 전에 해시로 고정한 케이스·단언·판정 기준이다. 스킬을 다시 고쳐 재려면 새 회차 폴더를 만든다. 2차가 본보기다(고정 폴더 복사 → 바뀐 것만 수정 → `PREREG.md`에 목록과 판정 기준 → `make_manifest.sh`).
- **`bench/tools/`를 고치면 두 회차의 해시 목록이 모두 어긋난다.** `MANIFEST.sha256`에는 고정 폴더 말고도 `tools/`, `fixtures/`, `PLAN.md`가 들어 있다. 도구를 고치면 `bench/PREREG.md`에 "장치 수정 N"으로 적고, `bash bench/tools/make_manifest.sh`와 `bash bench/tools/make_manifest.sh r2/fixed`로 목록을 다시 만든다. 그리고 고친 도구로 기존 산출물을 다시 집계해 결과 파일이 바이트까지 같은지 확인한다(장치 수정 5의 기록 참고).
- **`bench/**/runs`, `grading`, `results`는 사본이다.** 원본은 `BENCH_OUT`에 있고 `bash bench/tools/sync_out.sh [r2]`가 지우고 다시 복사한다. 사본을 직접 고치지 않는다.
- **`bench/fixtures/` 안에서 python이나 pytest를 돌리지 않는다.** `__pycache__`나 `.pytest_cache`가 생기면 `prepare`의 체크섬 비교가 실패한다. `bench/fixtures/repo_A/CLAUDE.md`는 테스트 자료이지 이 저장소의 지침이 아니다.
- **경로가 이 환경에 맞춰 고정돼 있다.** 저장소는 `/home/user/brief`, 작업공간은 `/home/user/work/<토큰>`이어야 한다. 요청문에 작업공간 경로가 들어 있고, 감사가 이 경로들로 오염을 판정한다.
- **스킬 문구를 바꾸면 따라 바꿔야 하는 것이 있다.** 문구 의존 단언(S-C3, S-C4, S-C7, C06-C1, C06-C2), `round_config.json`의 건너뛰기 라벨·설명, `grading/leak_strings.txt`(스킬 예시 절에서 뽑은 문자열)다. 새 회차의 고정 폴더에서 고친다.
- **`SKILL.md`의 예시에 벤치마크 케이스나 테스트 저장소의 도메인·문구를 쓰지 않는다.** 쓰면 회귀 실행이 규칙의 일반화가 아니라 예시 따라 하기를 재게 된다.
- **런 기록을 커밋하기 전에 계정 식별자를 가린다.** `claude -p` 기록의 플러그인 경로에 `<조직 ID>_<계정 ID>`가 들어간다. 산출 폴더에서 `<org-id>_<account-id>`로 바꾼 뒤 `sync_out.sh`를 돌린다.
- **계정에 설치된 `/brief`는 이 저장소와 별개의 사본이다.** `SKILL.md`를 고쳐도 설치본은 바뀌지 않는다.

## 지금 상태

현재 `SKILL.md`는 2차 회귀에서 잰 버전이다. 남은 문제와 다음에 고칠 순서는 `bench/r2/REPORT.md`의 "다음 수정 제안"에 있다.
