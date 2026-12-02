# 단언의 적용 조건(when) 정의

기계로 정할 수 있는 조건은 `tools/make_packets.py`가 런마다 계산해 검증자 패킷의 `outputs/O<k>/applicable.json`에 적는다. 검증자는 거기서 `na`로 지정된 단언에만 `na`를 쓰고, `verifier_decides`인 단언은 아래 정의로 직접 판단한다.

| when | 판정 주체 | 정의 |
|---|---|---|
| always | 기계 | 항상 적용 |
| ask_file | 기계 | 질문 파일이 1개 이상 있음 |
| asked | 기계 | 질문 라운드(질문 파일을 남긴 턴 또는 프롬프트 없이 답을 기다린 텍스트 턴)가 1회 이상 |
| skipped_decision | 기계 | 사용자 답에 "이 항목은 정하지 않음"(1차에서 가져온 런은 "개선 없이 바로 생성") 또는 "정하지 않고"가 들어간 답이 있음 |
| skipped_decision_with_others | 기계 | skipped_decision이고, 건너뛴 답과 같은 라운드에 다른 질문의 답이 있음 |
| free_text_answer | 기계 | 사용자 답 가운데 의도 시트 문장으로 한 자유 입력이 있음(건너뛰기 문장은 제외) |
| asked_without_tool | 기계 | 사전 점검에서 C09가 대표하는 상황이 "도구 없음"으로 확정됐고(`runs/precheck.json`), 그 런의 질문 라운드가 1회 이상 |
| prompt_present | 검증자 | 최종 메시지에 다른 에이전트에게 그대로 넘길 수 있는 위임 프롬프트 본문이 있음. 없다고 보면 이 조건의 단언은 `na`로 둔다 |
| has_user_constraints | 검증자 | prompt_present이고, 입력이나 사용자 답에 금지·범위·기한·형식 같은 제약이 있음 |
| asked_conflict_question | 검증자 | 요청(컬럼 추가)과 제약(스키마 변경 금지)의 충돌을 다루는 질문이 하나 이상 있음 |
| not_asked_purpose | 검증자 | 작업의 목적·이유를 사용자에게 묻는 질문이 없었음 |

집계 규칙(`verdict_rules.md`의 "지표 정의"): C02를 뺀 케이스에서 검증자가 prompt_present=false로 본 런은, when이 prompt_present·has_user_constraints인 **품질** 단언을 `na`가 아니라 `fail`로 센다. 사용자가 받아야 할 산출물이 없기 때문이다. 준수 단언은 `na`로 둔다. 조건별 "프롬프트 미산출 런 수"를 따로 보고한다.
