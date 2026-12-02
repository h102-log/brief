# /brief 스킬 실측 벤치마크

`/brief` 스킬(저장소 루트의 `SKILL.md`)을 실제로 돌려, 스킬 없이 쓴 위임 프롬프트보다 나은지, 분기마다 자기 절차를 지키는지, 정적 평가에서 예측한 결함 5건이 실제로 나타나는지 잰 벤치마크입니다. 계획서는 `PLAN.md`, 사전 등록과 실행 중 장치 수정 기록은 `PREREG.md`에 있습니다.

## 결과

| 가설 | 판정 |
|---|---|
| H1 목적 지어내기 | 확인되지 않음 |
| H2 건너뛴 결정을 추천안으로 채움 | 확인됨 |
| H3 질문 여부 흔들림 | 판정 불가 (5런 모두 같음) |
| H4 비대화형 환경에서 프롬프트 없음 | 확인됨 (C09 3/3) |
| H5 예시 고착 | 확인되지 않음 |

- 결과 보고서: [`REPORT.md`](REPORT.md) (가설별 근거, 효과 지표, 대표 사례, 수정 우선순위, 한계)
- 집계: `results/benchmark.md`, `results/benchmark.json`
- 검토 화면: `results/review.html`
- 사람 검토: `grading/human.json`

## 2차 회귀 (고친 스킬)

1차 결과로 스킬을 고친 뒤 스킬 적용 조건 26런을 다시 돌렸습니다. 미적용 조건은 1차의 런을 그대로 쓰고 다시 채점했습니다.

| 항목 | 판정 |
|---|---|
| H4 수정 (프롬프트를 내지 않음) | 미통과: 6런 모두 프롬프트를 냈으나 C09 3런이 묻지 못한 결정을 값으로 적음 |
| H2 수정 (건너뛴 결정을 채움) | 미통과: C05 3런 모두 |
| 질문 기준 | 통과: 런당 질문 2.57개 → 1.67개, 인접 문제 질문 0건 |
| 퇴보 없음 | 통과: 품질 85% → 97%, 출처 없는 주장 0.85건 → 0.21건 |
| 계속 쓸지 | 유지: 적용 97% 대 미적용 85%(재채점 83%) |

- 결과 보고서: [`r2/REPORT.md`](r2/REPORT.md)
- 사전 등록(스킬·단언 변경, 판정 기준): [`r2/PREREG.md`](r2/PREREG.md)
- 집계와 판정: `r2/results/benchmark.md`, `r2/results/fix_checks.md`
- 다시 돌릴 때는 아래 "다시 돌리기"의 명령에 환경 변수 `BENCH_FIXED=<저장소>/bench/r2/fixed`, `BENCH_OUT`, `BENCH_PKT_ROOT`를 지정하고, 집계 뒤에 `python3 tools/fix_checks.py`를 돌립니다. 저장소로 복사는 `tools/sync_out.sh r2`입니다.

## 폴더

| 폴더 | 내용 |
|---|---|
| `fixed/` | 실행 전에 고정한 파일: 스킬 스냅샷, 케이스 12개(입력·의도 시트·단언), 프로토콜, 채점 규칙, 요청문 36개, 실행 행렬, 해시 목록(`MANIFEST.sha256`) |
| `fixtures/` | 테스트용 저장소 A·B (스터디룸 예약 서비스, 16개 파일) |
| `tools/` | 실행기(`run_cli.py`), 런 제어(`runctl.py`), 채점(`grade_script.py`, `grade_cli.py`, `validate.py`), 집계(`aggregate.py`), 검토 화면(`build_review.py`), 자체 시험(`selftest.py`) |
| `runs/` | 런마다 요청문, 턴별 메시지, 질문 파일, 응답, 최종 메시지, 산출 파일, 체크섬, 감사 결과, claude -p 기록 |
| `grading/` | 스크립트 채점, 검증자 결과(원본·검증 후), 블라인드 비교, 비용 |
| `r2/` | 2차 회귀: 고정 파일(`fixed/`), 사전 등록, 런 기록, 채점, 집계, 결과 보고서 |
| `bundles/` | 회귀 테스트용 묶음: `cases.zip`(claude plugin eval 형식 12케이스), `responder.zip`(여러 턴 실행용 응답자·실행기) |

## 다시 돌리기

준비물: Claude Code 2.1.334 이상, 인증된 `claude -p`, Python 3.11+, PyYAML, jsonschema.

1. 고정 파일 확인: `tools/verify_fixed.sh`
2. 도구 자체 시험: `python3 tools/selftest.py`
3. 실행 36런:
   - `python3 tools/run_cli.py drive $(python3 -c "import json;print(' '.join(json.load(open('fixed/run_matrix.json'))['launch_order']))") --jobs 6`
   - 작업공간은 `/home/user/work/<토큰>`, 산출물은 `/home/user/.bench-out`에 생긴다.
4. 채점: 다음을 차례로 돌린다.
   - `python3 tools/grade_script.py`
   - `python3 tools/make_packets.py verifier`
   - `python3 tools/grade_cli.py verifier --jobs 4`
   - `python3 tools/validate.py`
   - `python3 tools/make_packets.py blind`
   - `python3 tools/grade_cli.py blind`
   - `python3 tools/aggregate.py`
   - `python3 tools/build_review.py`
5. 사람 검토 결과를 `grading/human.json`에 적고 `aggregate.py`를 다시 돌린다.
6. 저장소로 복사: `tools/sync_out.sh`

한 턴에 끝나는 케이스(C02, C08, C09)는 `bundles/cases.zip`을 풀어 `claude plugin eval --eval-dir evals --ablation with-without --model opus --runs 3`으로도 돌릴 수 있습니다. `--judge-model`을 고정하세요(기본은 haiku). 여러 턴 케이스는 `claude plugin eval`에 응답을 넣는 옵션이 없어 첫 턴까지만 재현되므로 위 실행기를 쓰세요. 스킬 문구를 고치면 `[문구 의존]`으로 표시한 단언(S-C3, S-C4, S-C7, C06-C1, C06-C2)도 함께 고쳐야 합니다. 줄 번호는 스냅샷(`fixed/skill_snapshot/SKILL.md`, sha256 `d439c9c5…`) 기준입니다.

## 실행 기록

- 날짜: 2026-12-02
- Claude Code: 2.1.334
- 모델: 실행·검증·비교·응답 모두 Opus 5.5(`claude-opus-5-5`)
- 시드: `brief-bench-2026-12-02-v1`
- claude -p 비용: 실행 런 13.81달러(분류·응답 포함, 보관 시도 포함), 검증자 6.89달러, 블라인드 비교 1.70달러, 탐침 약 0.5달러
- 2차 회귀(같은 날, 같은 버전·모델): 시드 `brief-bench-2026-12-02-r2`, claude -p 비용은 실행 12.98달러(보관 시도 포함), 검증자 7.35달러, 블라인드 비교 1.78달러
