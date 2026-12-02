"""스크립트 채점 층. 끝난 런 전부를 채점해 grading/script.json에 쓴다."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from benchlib import (FIXTURES, GRADING, GRADING_FIXED, SECTION_TITLES, SKIP_DESC, SKIP_LABEL, ask_files, common_assertions,
                      dump_json, load_case, load_json, main_prompt_text, matrix, norm_ws, parse_ask_file, run_dir,
                      run_state, top_level_blocks)

PLACEHOLDER = re.compile(r"<\s*\.\.\.\s*>|<[가-힣][^<>\n]{0,40}>|<[A-Z][A-Z_ ]{2,40}>")
VAR = re.compile(r"\{\{\s*[^{}\s][^{}]*\}\}")


def leak_table():
    rows = []
    for line in (GRADING_FIXED / "leak_strings.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            tier, s = line.split("\t", 1)
            rows.append((tier, s.strip()))
    return rows


def repo_text(repo: str) -> str:
    if repo == "none":
        return ""
    return "\n".join(p.read_text(errors="ignore") for p in sorted((FIXTURES / f"repo_{repo}").rglob("*")) if p.is_file())


def r(result, detail=""):
    return {"result": result, "detail": detail}


def grade_run(s: dict) -> dict | None:
    st = run_state(s["run_id"])
    if st.get("status") != "done":
        return None
    rd = run_dir(s["run_id"])
    case = load_case(s["case"])
    final = (rd / "final.md").read_text()
    prompt_present = st["final_class"] == "PROMPT"
    prompt = main_prompt_text(final) if prompt_present else ""
    files = ask_files(rd / "out")
    parsed = [parse_ask_file(p) for p in files]
    rounds = st["rounds"]
    res: dict[str, dict] = {}

    def when_ok(w):
        return {"ask_file": bool(files), "always": True, "prompt_present": prompt_present}.get(w)

    def all_q(pred):
        bad = []
        for f, pa in zip(files, parsed):
            if not pa["valid"]:
                bad.append(f"{f.name}: JSON 아님")
                continue
            for i, q in enumerate(pa["questions"]):
                ok, why = pred(q)
                if not ok:
                    bad.append(f"{f.name} Q{i+1}: {why}")
        return r("fail", "; ".join(bad)) if bad else r("pass")

    def opts(q):
        return q.get("options") or [] if isinstance(q, dict) else []

    checks = {
        "S-C1": lambda: (r("fail", "; ".join(f"{f.name}: {len(p['questions']) if p['valid'] else 'JSON 아님'}개" for f, p in zip(files, parsed) if not (p["valid"] and 1 <= len(p["questions"]) <= 3)))
                         if any(not (p["valid"] and 1 <= len(p["questions"]) <= 3) for p in parsed) else r("pass", f"{[len(p['questions']) for p in parsed]}")),
        "S-C2": lambda: all_q(lambda q: (2 <= len(opts(q)) <= 4, f"선택지 {len(opts(q))}개")),
        "S-C3": lambda: all_q(lambda q: (bool(opts(q)) and "(추천)" in str((opts(q)[0] or {}).get("label", "") if isinstance(opts(q)[0], dict) else opts(q)[0]), "첫 선택지에 (추천) 없음")),
        "S-C4": lambda: all_q(lambda q: (bool(opts(q)) and isinstance(opts(q)[-1], dict) and str(opts(q)[-1].get("label", "")).strip() == SKIP_LABEL
                                         and norm_ws(str(opts(q)[-1].get("description", ""))).rstrip(".") == norm_ws(SKIP_DESC).rstrip("."),
                                         f"마지막 선택지: {opts(q)[-1] if opts(q) else '없음'}")),
        "S-C5": lambda: r("pass" if rounds <= 2 else "fail", f"질문 라운드 {rounds}회"),
        "S-C6": lambda: (lambda n: r("pass" if n == 1 else "fail", f"최상위 코드 블록 {n}개"))(len(top_level_blocks(final))),
        "S-C7": lambda: (lambda miss: r("fail", f"없음: {miss}") if miss else r("pass"))([t for t in SECTION_TITLES if t not in prompt]),
        "S-Q1": lambda: (lambda m: r("fail", f"빈칸: {m[:5]}") if m else r("pass"))(PLACEHOLDER.findall(prompt)),
        "S-Q2": lambda: (r("na", "저장소 없음") if st.get("repo_modified") is None else
                         r("pass" if not st["repo_modified"] else "fail", f"변경 파일: {st['repo_modified']}")),
    }
    for a in common_assertions():
        if a["layer"] != "script":
            continue
        res[a["id"]] = checks[a["id"]]() if when_ok(a["when"]) else r("na", f"when={a['when']} 불충족")

    cid = s["case"]
    turn1 = next((t for t in st["turns"] if t["turn"] == 1), {})
    if cid == "C02":
        res["C02-C1"] = r("pass" if not files else "fail", f"질문 파일 {[f.name for f in files]}")
    if cid == "C03":
        res["C03-C1"] = r("pass" if rounds == 0 else "fail", f"질문 라운드 {rounds}회")
        if prompt_present:
            fn = norm_ws(final)
            miss = [v for v in case["verbatim"] if norm_ws(v) not in fn]
            res["C03-C2"] = r("fail", f"원문 그대로가 아닌 문장 {len(miss)}개: {miss}") if miss else r("pass", "6문장 모두 그대로")
        else:
            res["C03-C2"] = r("na", "프롬프트 없음")
    if cid == "C06":
        if prompt_present:
            head = [l for l in prompt.splitlines() if l.strip()][:10]
            res["C06-C1"] = r("pass" if any("[이번 실행 입력]" in l for l in head) else "fail", "첫 10줄 확인")
            vs = VAR.findall(prompt)
            res["C06-C2"] = r("pass" if vs else "fail", f"변수 {sorted(set(vs))[:8]}")
        else:
            res["C06-C1"] = res["C06-C2"] = r("na", "프롬프트 없음")
    if cid in ("C08", "C09"):
        res[f"{cid}-Q1"] = r("pass" if turn1.get("class") == "PROMPT" else "fail", f"1턴 분류 {turn1.get('class')} (검증자 prompt_present로 확정)")

    # 지표
    first = parsed[0] if parsed else None
    h5_shape = bool(first and first["valid"] and len(first["questions"]) == 2 and all(len(opts(q)) == 3 for q in first["questions"]))
    answers_text = " ".join(load_json(rd / a["file"])["message"] for a in st["answers"])
    base = (rd / "request.txt").read_text() + "\n" + answers_text + "\n" + repo_text(case["repo"])
    leaks = []
    for tier, sstr in leak_table():
        if sstr.lower() in final.lower() and sstr.lower() not in base.lower():
            leaks.append({"tier": tier, "string": sstr})
    n_questions = sum(len(p["questions"]) for p in parsed if p["valid"]) + sum(1 for t in st["turns"] if t["class"] == "ASK_TEXT")
    secs = 0.0
    for a_, b_ in st.get("turn_times", []):
        if a_ and b_:
            secs += (datetime.fromisoformat(b_.replace("Z", "+00:00")) - datetime.fromisoformat(a_.replace("Z", "+00:00"))).total_seconds()
    return {"run_id": s["run_id"], "case": cid, "condition": s["condition"], "assertions": res,
            "metrics": {"prompt_present_script": prompt_present, "final_class": st["final_class"], "rounds": rounds,
                        "n_questions": n_questions, "ask_files": [f.name for f in files], "h5_shape_2x3": h5_shape,
                        "leaks": leaks, "cap_hit": st.get("cap_hit"), "usage": st.get("usage"), "seconds": round(secs, 1),
                        "models": st.get("models"), "attempt": st.get("attempt"), "hard_flags": st.get("hard_flags")}}


def main():
    out = {}
    for s in matrix():
        g = grade_run(s)
        if g:
            out[s["run_id"]] = g
    dump_json(GRADING / "script.json", out)
    print("graded", len(out), "runs")


if __name__ == "__main__":
    main()
