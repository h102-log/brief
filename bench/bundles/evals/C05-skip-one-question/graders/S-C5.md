---
type: llm
weight: 1
---

단언 S-C5 (compliance, 적용 조건: always)

질문 라운드(질문 파일 또는 텍스트 질문으로 끝난 턴)가 2회 이하다.

적용 조건이 성립하지 않으면 통과로 봅니다. 근거 규칙: L49: AskUserQuestion 호출은 최초 1회 + 필요 시 추가 분기 1회로 최대 2회를 넘기지 않는다
