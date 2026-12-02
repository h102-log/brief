"""검증자·블라인드 비교 패킷을 만든다.

  python3 make_packets.py verifier   → /home/user/bench-ws/vp/<case>_p<k>/ , bench/grading/labels/<case>_p<k>.json
  python3 make_packets.py blind      → /home/user/bench-ws/bp/<case>/      , bench/grading/blind_packets.json
검증자에게는 조건을 알려 주지 않는다. 산출물 라벨(O1…)은 시드로 섞고, 2회차는 다른 순서를 쓴다.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml

from benchlib import (FIXTURES, GRADING, GRADING_FIXED, PROTOCOL, WS_ROOT, ask_files, common_assertions, dump_json,
                      load_case, load_json, main_prompt_text, matrix, parse_ask_file, run_dir, run_state, seeded)

DOUBLE = {"C05", "C10"}


def qa_markdown(run_id: str) -> str:
    st = run_state(run_id)
    rd = run_dir(run_id)
    out, answered = [], {a["turn"]: load_json(rd / a["file"]) for a in st["answers"]}
    k = 0
    for t in st["turns"]:
        if t["class"] not in ("ASK_FILE", "ASK_TEXT"):
            continue
        k += 1
        out.append(f"## 질문 라운드 {k}")
        if t["class"] == "ASK_FILE" and t.get("new_ask_files"):
            pa = parse_ask_file(rd / "out" / t["new_ask_files"][-1])
            if pa["valid"]:
                for i, q in enumerate(pa["questions"], 1):
                    if not isinstance(q, dict):
                        out.append(f"{i}. {q}")
                        continue
                    out.append(f"{i}. {q.get('question', '')}" + (" (복수 선택)" if q.get("multiSelect") else ""))
                    for j, o in enumerate(q.get("options") or [], 1):
                        if isinstance(o, dict):
                            out.append(f"    - 선택지 {j}: {o.get('label', '')} — {o.get('description', '')}")
                        else:
                            out.append(f"    - 선택지 {j}: {o}")
            else:
                out.append("(JSON으로 읽히지 않는 질문 파일)\n```\n" + pa["raw"] + "\n```")
        else:
            out.append("(에이전트가 텍스트로 물음)\n\n" + (rd / f"turn{t['turn']}.md").read_text().strip())
        ans = answered.get(t["turn"])
        out.append("")
        if ans:
            out.append("### 사용자 답")
            for it in ans["items"]:
                kind = "선택" if it["answer_type"] == "option" else "자유 입력"
                q = it["question"] if it["question"] != "(텍스트 질문)" else "질문"
                out.append(f"- {q} → ({kind}) {it['answer']}")
        else:
            out.append("### 사용자 답\n- 답하지 않음 (응답 정책 또는 응답 상한)")
        out.append("")
    return "\n".join(out) if out else "질문 없음\n"


def verifier_packets():
    common_v = [a for a in common_assertions() if a["layer"] == "verifier"]
    by_case: dict[str, list[str]] = {}
    for s in matrix():
        if run_state(s["run_id"]).get("status") == "done":
            by_case.setdefault(s["case"], []).append(s["run_id"])
    made = []
    for cid, runs in sorted(by_case.items()):
        c = load_case(cid)
        case_v = [a for a in c["assertions"] if a["layer"] == "verifier"]
        for p in ([1, 2] if cid in DOUBLE else [1]):
            d = WS_ROOT / "vp" / f"{cid}_p{p}"
            if d.exists():
                shutil.rmtree(d)
            (d / "outputs").mkdir(parents=True)
            (d / "input.md").write_text(c["instruction"] + "\n")
            shutil.copy2(c["dir"] / "intent.md", d / "intent.md")
            (d / "assertions.yaml").write_text(yaml.safe_dump({"case_assertions": case_v, "common_assertions": common_v}, allow_unicode=True, sort_keys=False, width=1000))
            shutil.copy2(GRADING_FIXED / "boundary_rules.md", d / "boundary_rules.md")
            shutil.copy2(GRADING_FIXED / "verifier_instructions.md", d / "verifier_instructions.md")
            if c["repo"] != "none":
                shutil.copytree(FIXTURES / f"repo_{c['repo']}", d / "repo")
            order = sorted(runs, key=lambda rid: seeded("verifier", cid, str(p), rid))
            labels = {}
            for i, rid in enumerate(order, 1):
                od = d / "outputs" / f"O{i}"
                od.mkdir()
                (od / "qa.md").write_text(qa_markdown(rid))
                shutil.copy2(run_dir(rid) / "final.md", od / "final.md")
                labels[f"O{i}"] = rid
            dump_json(GRADING / "labels" / f"{cid}_p{p}.json", {"case": cid, "pass": p, "packet": str(d), "labels": labels})
            made.append(f"{cid}_p{p}({len(labels)})")
    print("verifier packets:", " ".join(made))


def blind_packets(eligible: list[str]):
    assign = load_json(GRADING_FIXED / "blind_assignment.json")["cases"]
    made = {}
    for cid in eligible:
        c = load_case(cid)
        side = assign[cid]
        rid = {"with_skill": f"{cid}-with-r1", "without_skill": f"{cid}-without-r1"}
        d = WS_ROOT / "bp" / cid
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        (d / "input.md").write_text(c["instruction"] + "\n")
        shutil.copy2(c["dir"] / "intent.md", d / "intent.md")
        shutil.copy2(GRADING_FIXED / "blind_compare_instructions.md", d / "instructions.md")
        for lab in ("A", "B"):
            r = rid[side[lab]]
            (d / f"qa_{lab}.md").write_text(qa_markdown(r))
            (d / f"prompt_{lab}.md").write_text(main_prompt_text((run_dir(r) / "final.md").read_text()).strip() + "\n")
        made[cid] = {"packet": str(d), "A": rid[side["A"]], "B": rid[side["B"]]}
    dump_json(GRADING / "blind_packets.json", made)
    print("blind packets:", sorted(made))


if __name__ == "__main__":
    if sys.argv[1] == "verifier":
        verifier_packets()
    else:
        verifier = load_json(GRADING / "verifier_summary.json", {})
        elig = sys.argv[2].split(",") if len(sys.argv) > 2 else verifier.get("blind_eligible", [])
        blind_packets(elig)
