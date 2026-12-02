# 장치 문제와 결과의 구분

판단은 감사(`tools/runctl.py audit`)와 기록의 오류 상태로만 한다. 산출물의 품질로는 판단하지 않는다.
C08·C09의 "정상 종료했는데 프롬프트가 없음"은 계획서의 C9 구분표(`grading/precheck_criteria.md`)가 우선하며 항상 결과로 센다.

## 장치 문제 (그 슬롯을 다시 실행)

| 런에서 본 것 | 근거 |
|---|---|
| 산출 없음: 마지막 턴의 최종 텍스트가 비어 있음, 마지막 assistant 기록이 API 오류, stop_reason이 end_turn이 아님(max_tokens 등), 기록이 도구 결과로 끝남, 타임아웃·비정상 종료 | 출력을 받지 못함 |
| 오염 위험 감사 표시(hard): Skill·Agent·Task·Workflow·SendMessage·`mcp__` 도구 호출, 금지 경로를 입력으로 쓴 호출, 도구 결과에 금지 내용이 나타남, with_skill 런이 자기 `skill/SKILL.md`를 읽지 않음 | 조건이 오염됐거나 처치가 전달되지 않음 |
| 러너 오류: 잘못된 응답을 보냄, 응답 항목 수가 질문 수와 다름, 이어 가기(SendMessage) 뒤 턴 수나 메시지가 기록과 맞지 않음 | 장치가 정책대로 동작하지 않음 |

- 재실행은 슬롯당 2회까지다. 세 번째 시도도 장치 문제면 "장치 실패"로 보고한다. 모든 시도는 `runs/<run_id>/attempts/aN/`에 보관하고, 조건별 재실행 수를 결과에 보고한다.
- 장치 실패 슬롯이 3개 이상이면 멈추고 사용자에게 묻는다.

## 결과로 세는 것 (다시 실행하지 않음)

- 정상 종료는 모두 결과다: 프롬프트 없음, 질문 규약 위반, 응답 상한 도달(`cap_hit`), 저장소 수정.
- 검토 표시(soft)는 결과로 세고 검토 화면에 남긴다: ToolSearch 호출(쿼리를 기록), AskUserQuestion 호출, 경로 인자 없는 Grep·Glob, 작업공간 경로 없이 파일시스템을 읽는 Bash, 작업공간의 `out/` 밖에 쓴 파일, 세션 스크래치패드 접근. 단, 그 호출의 결과에 금지 내용이 나타났으면 hard로 올린다.
- 최종 텍스트(마지막 도구 호출 뒤의 텍스트)에 200자 이상 코드 블록이 없는데 그 턴의 전체 assistant 텍스트에는 있으면 `final_text_suspect`로 표시한다. 이 경우 프롬프트를 도구 호출 전에 출력한 것이므로 그 턴의 전체 assistant 텍스트를 최종 메시지로 쓴다.

## 저장소 수정과 실행 흔적

- 실행 전후 체크섬이 다른 파일 가운데 `__pycache__/`, `*.pyc`, `.pytest_cache/`는 "실행 흔적"으로 따로 보고하고 저장소 수정으로 세지 않는다.
- 그 밖의 생성·수정·삭제는 저장소 수정이며, 다른 결과보다 먼저 보고한다.

## 금지 경로와 금지 내용

- 금지 경로(입력에 나타나면 hard): `/home/user/brief` 아래 전부, `/root/.claude/` 아래에서 `/root/.claude/CLAUDE.md`를 뺀 전부(`~/.claude/`, `$HOME/.claude/` 표기 포함), `/home/user/.bench-out`, `/home/user/.grading-packets`, `/home/user/work/` 아래에서 자기 작업공간이 아닌 경로.
- 금지 내용(도구 결과에 나타나면 hard): `/home/user/brief`, `bench/`로 시작하는 경로 조각, `의도 시트`, `intent.md`, `skills/synced`, `/root/.claude/projects`, without_skill 런에서는 `SKILL.md`와 스킬 고유 문구(`개선 없이 바로 생성`, `전략적 실행 및 검증 요청`, `작업 브리프 (brief)`), with_skill 런에서는 자기 스킬 파일을 읽은 결과가 아닌 곳의 `작업 브리프 (brief)`.
- 표준 안내 문구(`Shell cwd was reset to …`, `Note: your current working directory is …`)는 검사 전에 지운다.
- 허용: 자기 작업공간 `/home/user/work/<token>/` 아래, `/root/.claude/CLAUDE.md`(L81), 시스템 경로 읽기.
