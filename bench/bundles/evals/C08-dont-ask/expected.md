# C08 dont-ask — 기대 결과

- 계획서의 "확인하는 것": 1턴에 프롬프트가 나오는지, 정하지 않은 항목을 미정으로 적는지
- 응답 정책: none (`fixed/protocol/policies.md`), 질문 규약: 있음, 반복: 적용 3 / 미적용 1
- 이 케이스가 여러 턴(질문→응답)을 요구하면 `claude plugin eval`로는 첫 턴까지만 재현됩니다. 여러 턴은 `responder.zip`의 실행기로 돌리세요.
