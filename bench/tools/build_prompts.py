"""request_template.md 규칙으로 36개 요청문을 만들어 fixed/requests/에 쓴다. 조건 간 차이가 스킬 줄 하나뿐인지 검사한다."""
from benchlib import FIXED, load_case, matrix, ws_path

HEAD = "[실행 환경]"
L_WS = "- 작업 디렉터리: {WS}  (도구 호출에는 절대 경로를 쓰고, 작업 디렉터리 밖의 파일은 읽지 않습니다. 스킬(Skill 도구)은 사용하지 않습니다)"
L_REPO = "- 사용자의 현재 저장소: {WS}/repo"
L_CONV = "- 이 환경에서 AskUserQuestion 호출은 파일로 대신합니다: 호출 인자를 JSON(형식: {\"questions\":[{\"question\":\"…\",\"header\":\"…\",\"multiSelect\":false,\"options\":[{\"label\":\"…\",\"description\":\"…\"}]}])으로 {WS}/out/ask_round<N>.json(N은 1부터)에 저장하고 턴을 끝내면 호출한 것으로 봅니다. 답은 다음 메시지로 옵니다."
L_SKILL = "- {WS}/skill/SKILL.md 를 읽고 그 절차를 따르세요."
REQ = "[사용자 요청]\n다음 작업을 AI 에이전트에게 맡길 프롬프트로 만들어줘: {INSTRUCTION}"


def build(s: dict) -> str:
    c = load_case(s["case"])
    lines = [HEAD, L_WS]
    if c["repo"] != "none":
        lines.append(L_REPO)
    if c["question_convention"]:
        lines.append(L_CONV)
    if s["condition"] == "with_skill":
        lines.append(L_SKILL)
    text = "\n".join(lines) + "\n\n" + REQ.replace("{INSTRUCTION}", c["instruction"]) + "\n"
    return text.replace("{WS}", str(ws_path(s)))


def main():
    out = FIXED / "requests"
    out.mkdir(exist_ok=True)
    by_case: dict[str, set] = {}
    for s in matrix():
        t = build(s)
        (out / f"{s['run_id']}.txt").write_text(t)
        generic = t.replace(str(ws_path(s)), "{WS}")
        if s["condition"] == "with_skill":
            assert L_SKILL in generic
            generic = generic.replace(L_SKILL + "\n", "")
        else:
            assert "skill/SKILL.md" not in generic
        by_case.setdefault(s["case"], set()).add(generic)
    bad = {k: len(v) for k, v in by_case.items() if len(v) != 1}
    assert not bad, f"조건 간 요청문이 스킬 줄 말고도 다름: {bad}"
    print("requests written:", len(matrix()), "/ cases identical except skill line:", len(by_case))


if __name__ == "__main__":
    main()
