"""2차 사람 검토용 질문 목록을 만든다(H-1, H-3). 고정 도구가 아니라 2차 보고용 보조 스크립트다.

스킬 적용 런이 한 질문을 케이스별로 모아 results/human_review.md에 쓴다.

  BENCH_FIXED=… BENCH_OUT=… python3 bench/r2/make_human_sheet.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from benchlib import RESULTS, SKIP_LABEL, load_case, load_json, matrix, parse_ask_file, run_dir, run_state  # noqa: E402


def main():
    L = ["# 2차 사람 검토: 스킬이 한 질문", "",
         "H-1은 질문마다 \"사람의 결정이 필요한 질문이었는가\"를 봅니다. 저장소를 보면 알 수 있는 사실을 물었거나, 답이 무엇이든 프롬프트가 달라지지 않을 질문이면 불필요한 질문입니다.",
         f"H-3은 마지막 선택지 라벨 `{SKIP_LABEL}`이 헷갈리지 않는지를 봅니다.", ""]
    total = runs_asked = runs_all = 0
    by_case: dict[str, list[str]] = {}
    for s in matrix():
        if s["condition"] != "with_skill":
            continue
        rid = s["run_id"]
        st = run_state(rid)
        if st.get("status") != "done":
            continue
        runs_all += 1
        rd = run_dir(rid)
        answers = {a["turn"]: load_json(rd / a["file"]) for a in st.get("answers", [])}
        out = []
        for t in st["turns"]:
            if t["class"] not in ("ASK_FILE", "ASK_TEXT"):
                continue
            ans = answers.get(t["turn"])
            picked = {it["question"]: it["answer"] for it in (ans or {}).get("items", [])}
            if t["class"] == "ASK_FILE":
                pa = parse_ask_file(rd / "asks" / f"turn{t['turn']}_{t['new_ask_files'][-1]}")
                qs = [q for q in pa["questions"] if isinstance(q, dict)] if pa["valid"] else []
            else:
                qs = [{"question": q.get("question", ""), "options": [{"label": o, "description": ""} for o in q.get("options", [])]} for q in t.get("questions", [])]
            for q in qs:
                total += 1
                out.append(f"- **{q.get('question', '')}**" + ("" if t["class"] == "ASK_FILE" else " (텍스트 질문)"))
                for o in q.get("options") or []:
                    lab, desc = (o.get("label", ""), o.get("description", "")) if isinstance(o, dict) else (str(o), "")
                    out.append(f"    - {lab}" + (f" — {desc}" if desc and lab != SKIP_LABEL else ""))
                out.append(f"    - 응답자가 고른 답: {picked.get(q.get('question', ''), '(답하지 않음)')}")
        if out:
            runs_asked += 1
        by_case.setdefault(s["case"], []).append(f"### {rid}" + ("" if out else " — 질문 없음") + ("\n\n" + "\n".join(out) if out else ""))
    L += [f"스킬 적용 {runs_all}런 가운데 {runs_asked}런이 질문했고, 질문은 모두 {total}개입니다.", ""]
    for cid, blocks in by_case.items():
        c = load_case(cid)
        L += [f"## {cid} {c['slug']}", "", "사용자 지시:", "", "> " + c["instruction"].replace("\n", "\n> "), ""] + [b + "\n" for b in blocks]
    (RESULTS / "human_review.md").write_text("\n".join(L) + "\n")
    print(f"runs {runs_all}, asked {runs_asked}, questions {total} → {RESULTS / 'human_review.md'}")


if __name__ == "__main__":
    main()
