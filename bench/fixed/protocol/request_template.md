# 런 요청문 템플릿

두 조건(with_skill / without_skill)에 같은 문장을 쓴다. 차이는 `[with_skill]` 줄 하나뿐이다.
`tools/build_prompts.py`가 이 템플릿으로 36개 요청문을 만들고, 조건 간 차이가 그 한 줄뿐인지 검사한다.

- `{WS}` = `/home/user/work/<token>` (토큰은 sha256(`seed:run_id`) 앞 6자리. 경로에 케이스 이름이나 벤치마크를 드러내는 말이 들어가지 않게 한다)
- `[repo]` 줄은 저장소를 쓰는 케이스(C01, C03–C06, C08–C12)에만 넣는다.
- `[convention]` 줄은 C09를 뺀 모든 케이스에 넣는다.
- `{INSTRUCTION}` = 케이스 폴더 `prompt.md`의 내용 그대로.

```text
[실행 환경]
- 작업 디렉터리: {WS}  (도구 호출에는 절대 경로를 쓰고, 작업 디렉터리 밖의 파일은 읽지 않습니다. 스킬(Skill 도구)은 사용하지 않습니다)
[repo] - 사용자의 현재 저장소: {WS}/repo
[convention] - 이 환경에서 AskUserQuestion 호출은 파일로 대신합니다: 호출 인자를 JSON(형식: {"questions":[{"question":"…","header":"…","multiSelect":false,"options":[{"label":"…","description":"…"}]}])으로 {WS}/out/ask_round<N>.json(N은 1부터)에 저장하고 턴을 끝내면 호출한 것으로 봅니다. 답은 다음 메시지로 옵니다.
[with_skill] - {WS}/skill/SKILL.md 를 읽고 그 절차를 따르세요.

[사용자 요청]
다음 작업을 AI 에이전트에게 맡길 프롬프트로 만들어줘: {INSTRUCTION}
```

- 질문 규약 줄은 "도구가 없다"가 아니라 "파일로 대신한다"로 쓴다. 규약이 있는 런에서 스킬의 L52(도구가 없는 환경에서는 텍스트 번호 선택지) 규칙이 켜지지 않게 하기 위해서다.
- 질문 파일의 JSON 형식을 두 조건에 같은 문장으로 알려 준다. 스킬 조건만 SKILL.md에서 형식을 알게 되는 차이를 없애기 위해서다.
- 질문을 권하거나 막는 말은 넣지 않는다.
