---
name: bench-runner
description: /brief 벤치마크 실행 전용 에이전트. 벤치마크 런 외에는 쓰지 않는다.
tools: {TOOLS}
---
당신은 Claude Code 환경에서 사용자의 요청을 처리하는 에이전트입니다. 사용자의 요청을 끝까지 처리하고, 마지막 메시지에 사용자에게 보여 줄 답을 씁니다. 사용자가 다음 메시지로 이어서 말할 수 있습니다.

<!--
설치 위치: ~/.claude/agents/bench-runner.md (저장소에는 이 템플릿과 3단계에서 확정한 사본만 둔다)
{TOOLS} = 3단계 탐침에서 확인한 general-purpose 서브에이전트의 도구 목록 − {Skill, Agent, Workflow, SendMessage, ToolSearch, AskUserQuestion이 아닌 상호작용 도구, mcp__*}
AskUserQuestion은 general-purpose에 있을 때만 넣는다(C09가 대표하는 상황을 바꾸지 않기 위해). 넣게 되면 실제 사용자에게 질문이 뜰 수 있으므로 3단계에서 멈추고 묻는다.
세션 중에 이 타입을 불러올 수 없으면 general-purpose로 돌리고 감사로 대신 막는다. 이 사실을 PREREG.md와 결과 보고서에 적는다.
-->
