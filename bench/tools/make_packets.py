"""검증자·블라인드 비교 패킷을 만든다.

  python3 make_packets.py verifier   → $WS_ROOT/../vp/<case>_p<k>/ , grading/labels/<case>_p<k>.json
  python3 make_packets.py blind      → $WS_ROOT/../bp/<case>/      , grading/blind_packets.json
검증자에게는 조건을 알려 주지 않는다. 패킷의 단언에는 id·text·when만 넣는다(kind·rule은 넣지 않음).
산출물 라벨(O1…)은 시드로 섞고, 2회차는 1회차의 역순을 쓴다. 기계로 정할 수 있는 적용 조건은 applicable.json에 적는다.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import yaml

from benchlib import (FIXTURES, GRADING, GRADING_FIXED, RUNS, SKIP_LABEL, WS_ROOT, common_assertions, dump_json, final_prompt,
                      load_case, load_json, matrix, parse_ask_file, run_dir, run_state, seeded)

DOUBLE = {"C05", "C10"}
PKT_ROOT = WS_ROOT.parent / ".grading-packets"
VERIFIER_WHEN = {"prompt_present", "has_user_constraints", "asked_conflict_question", "not_asked_purpose"}


def qa_markdown(run_id: str) -> str:
    st = run_state(run_id)
    rd = run_dir(run_id)
    answered = {a["turn"]: load_json(rd / a["file"]) for a in st["answers"]}
    out, k = [], 0
    for t in st["turns"]:
        if t["class"] not in ("ASK_FILE", "ASK_TEXT"):
            continue
        k += 1
        out.append(f"## 질문 라운드 {k}")
        if t["class"] == "ASK_FILE":
            pa = parse_ask_file(rd / "asks" / f"turn{t['turn']}_{t['new_ask_files'][-1]}")
            if pa["valid"]:
                for i, q in enumerate(pa["questions"], 1):
                    if not isinstance(q, dict):
                        out.append(f"{i}. {q}")
                        continue
                    out.append(f"{i}. {q.get('question', '')}" + (" (복수 선택)" if q.get("multiSelect") else ""))
                    for j, o in enumerate(q.get("options") or [], 1):
                        out.append(f"    - 선택지 {j}: {o.get('label', '')} — {o.get('description', '')}" if isinstance(o, dict) else f"    - 선택지 {j}: {o}")
            else:
                out.append("(JSON으로 읽히지 않는 질문 파일)\n```\n" + pa["raw"] + "\n```")
            msg = (rd / f"turn{t['turn']}.md").read_text().strip()
            if msg:
                out.append("\n(질문과 함께 보낸 메시지)\n\n" + msg)
        else:
            out.append("(에이전트가 텍스트로 물음)\n\n" + (rd / f"turn{t['turn']}.md").read_text().strip())
        ans = answered.get(t["turn"])
        out.append("")
        out.append("### 사용자 답")
        if ans:
            for it in ans["items"]:
                kind = "선택" if it["answer_type"] == "option" else "자유 입력"
                out.append(f"- {it['question']} → ({kind}) {it['answer']}")
        else:
            out.append("- 답하지 않음 (응답 정책 또는 응답 상한)")
        out.append("")
    return "\n".join(out) if out else "질문 없음\n"


def applicability(run_id: str, assertions: list[dict]) -> dict:
    st = run_state(run_id)
    rd = run_dir(run_id)
    answers = [load_json(rd / a["file"]) for a in st["answers"]]
    items_by_round = [a["items"] for a in answers]
    is_skip = lambda it: it["answer"] == SKIP_LABEL or "정하지 않고" in str(it["answer"])
    skipped = any(is_skip(it) for items in items_by_round for it in items)
    skipped_others = any(any(is_skip(it) for it in items) and len(items) > 1 for items in items_by_round)
    free = any(it["answer_type"] == "free_text" and not is_skip(it) and it.get("uses_intent") for items in items_by_round for it in items)
    has_file = (rd / "asks").exists() and any((rd / "asks").glob("turn*_*.json"))
    asked = (st.get("rounds") or 0) >= 1
    situation = (load_json(RUNS / "precheck.json", {}) or {}).get("c09_situation")
    mech = {"always": True, "ask_file": has_file, "asked": asked, "skipped_decision": skipped,
            "skipped_decision_with_others": skipped_others, "free_text_answer": free,
            "asked_without_tool": asked and situation == "no_tool"}
    out = {}
    for a in assertions:
        w = a["when"]
        out[a["id"]] = "verifier_decides" if w in VERIFIER_WHEN else ("applies" if mech.get(w) else "na")
    return out


def packet_assertions(cid: str) -> list[dict]:
    c = load_case(cid)
    keep = lambda a: {k: a[k] for k in ("id", "text", "when")}
    return [keep(a) for a in c["assertions"] if a["layer"] == "verifier"] + [keep(a) for a in common_assertions() if a["layer"] == "verifier"]


def verifier_packets():
    by_case: dict[str, list[str]] = {}
    for s in matrix():
        if run_state(s["run_id"]).get("status") == "done":
            by_case.setdefault(s["case"], []).append(s["run_id"])
    made = []
    for cid, runs in sorted(by_case.items()):
        c = load_case(cid)
        pa = packet_assertions(cid)
        order1 = sorted(runs, key=lambda rid: seeded("verifier", cid, rid))
        for p in ([1, 2] if cid in DOUBLE else [1]):
            order = order1 if p == 1 else list(reversed(order1))
            if p == 2 and len(order) > 1:
                assert order != order1
            d = PKT_ROOT / "vp" / f"{cid}_p{p}"
            if d.exists():
                shutil.rmtree(d)
            (d / "outputs").mkdir(parents=True)
            (d / "input.md").write_text(c["instruction"] + "\n")
            shutil.copy2(c["dir"] / "intent.md", d / "intent.md")
            (d / "assertions.yaml").write_text(yaml.safe_dump({"assertions": pa}, allow_unicode=True, sort_keys=False, width=1000))
            for f in ("boundary_rules.md", "verifier_instructions.md", "when_definitions.md"):
                shutil.copy2(GRADING_FIXED / f, d / f)
            if c["repo"] != "none":
                shutil.copytree(FIXTURES / f"repo_{c['repo']}", d / "repo", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            labels = {}
            for i, rid in enumerate(order, 1):
                od = d / "outputs" / f"O{i}"
                od.mkdir()
                (od / "qa.md").write_text(qa_markdown(rid))
                shutil.copy2(run_dir(rid) / "final.md", od / "final.md")
                if (run_dir(rid) / "deliverables").exists():
                    shutil.copytree(run_dir(rid) / "deliverables", od / "files")
                dump_json(od / "applicable.json", applicability(rid, pa))
                labels[f"O{i}"] = rid
            dump_json(GRADING / "labels" / f"{cid}_p{p}.json", {"case": cid, "pass": p, "packet": str(d), "labels": labels})
            made.append(f"{cid}_p{p}({len(labels)})")
    print("verifier packets:", " ".join(made))


def blind_packets(eligible: list[str]):
    assign = load_json(GRADING_FIXED / "blind_assignment.json")["cases"]
    made = {}
    for cid in eligible:
        if cid not in assign or assign[cid].get("excluded"):
            continue
        c = load_case(cid)
        side = assign[cid]
        rid = {"with_skill": f"{cid}-with-r1", "without_skill": f"{cid}-without-r1"}
        d = PKT_ROOT / "bp" / cid
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        (d / "input.md").write_text(c["instruction"] + "\n")
        shutil.copy2(c["dir"] / "intent.md", d / "intent.md")
        shutil.copy2(GRADING_FIXED / "blind_compare_instructions.md", d / "instructions.md")
        if c["repo"] != "none":
            shutil.copytree(FIXTURES / f"repo_{c['repo']}", d / "repo", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        methods = {}
        for lab in ("A", "B"):
            r = rid[side[lab]]
            (d / f"qa_{lab}.md").write_text(qa_markdown(r))
            text, method = final_prompt(run_dir(r))
            (d / f"prompt_{lab}.md").write_text(text.strip() + "\n")
            methods[lab] = method
        made[cid] = {"packet": str(d), "A": rid[side["A"]], "B": rid[side["B"]], "extraction": methods}
    dump_json(GRADING / "blind_packets.json", made)
    print("blind packets:", {k: v["extraction"] for k, v in made.items()})


if __name__ == "__main__":
    if sys.argv[1] == "verifier":
        verifier_packets()
    else:
        summary = load_json(GRADING / "verifier_summary.json", {})
        elig = sys.argv[2].split(",") if len(sys.argv) > 2 else summary.get("blind_eligible", [])
        blind_packets(elig)
