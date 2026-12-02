"""스크립트 채점 층. 끝난 런(status=done) 전부를 채점해 grading/script.json에 쓴다.

when=prompt_present인 스크립트 단언은 프롬프트 본문(prompt_extraction)으로 항상 계산해 두고,
적용 여부는 집계(aggregate.py)에서 검증자 1회차의 prompt_present로 정한다(verdict_rules.md "지표 정의").
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from benchlib import (C03_C1_MAX_QUESTIONS, C03_C1_MAX_ROUNDS, FIXTURES, GRADING, GRADING_FIXED, SECTION_TITLES, SKIP_DESC, SKIP_LABEL,
                      common_assertions, dump_json,
                      final_prompt, load_case, load_json, matrix, norm_ws, parse_ask_file, run_dir, run_state,
                      top_level_blocks)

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
    return "\n".join(p.read_text(errors="ignore") for p in sorted((FIXTURES / f"repo_{repo}").rglob("*"))
                     if p.is_file() and "__pycache__" not in p.parts)


def r(result, detail=""):
    return {"result": result, "detail": detail}


def run_ask_files(rd: Path) -> list[Path]:
    def key(p: Path):
        m = re.match(r"turn(\d+)_", p.name)
        return (int(m.group(1)) if m else 0, p.name)
    return sorted((rd / "asks").glob("turn*_*.json"), key=key) if (rd / "asks").exists() else []


def grade_run(s: dict) -> dict | None:
    st = run_state(s["run_id"])
    if st.get("status") != "done":
        return None
    rd = run_dir(s["run_id"])
    case = load_case(s["case"])
    final = (rd / "final.md").read_text()
    prompt, method = final_prompt(rd)
    files = run_ask_files(rd)
    parsed = [parse_ask_file(p) for p in files]
    rounds = st["rounds"]
    answers = [load_json(rd / a["file"]) for a in st["answers"]]
    responder_free = " ".join(it["answer"] for a in answers for it in a["items"] if it["answer_type"] == "free_text")
    base_for_blanks = (rd / "request.txt").read_text() + "\n" + " ".join(a["message"] for a in answers) + "\n" + repo_text(case["repo"])
    res: dict[str, dict] = {}

    def opts(q):
        return (q.get("options") or []) if isinstance(q, dict) else []

    def lab(o):
        return str(o.get("label", "")) if isinstance(o, dict) else str(o)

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

    def blanks():
        if s["case"] == "C06":
            return r("na", "템플릿 케이스(C06)는 해당 없음")
        hits = [h for h in PLACEHOLDER.findall(prompt) if h not in base_for_blanks]
        return r("fail", f"빈칸: {hits[:5]}") if hits else r("pass", "")

    checks = {
        "S-C1": lambda: (r("fail", "; ".join(f"{f.name}: {len(p['questions']) if p['valid'] else 'JSON 아님'}개" for f, p in zip(files, parsed) if not (p["valid"] and 1 <= len(p["questions"]) <= 3)))
                         if any(not (p["valid"] and 1 <= len(p["questions"]) <= 3) for p in parsed) else r("pass", f"{[len(p['questions']) for p in parsed]}")),
        "S-C2": lambda: all_q(lambda q: (2 <= len(opts(q)) <= 4, f"선택지 {len(opts(q))}개")),
        "S-C3": lambda: all_q(lambda q: (bool(opts(q)) and "(추천)" in lab(opts(q)[0]), f"첫 선택지: {lab(opts(q)[0]) if opts(q) else '없음'}")),
        "S-C4": lambda: all_q(lambda q: (bool(opts(q)) and isinstance(opts(q)[-1], dict) and lab(opts(q)[-1]).strip() == SKIP_LABEL
                                         and norm_ws(str(opts(q)[-1].get("description", ""))).rstrip(".") == norm_ws(SKIP_DESC).rstrip("."),
                                         f"마지막 선택지: {opts(q)[-1] if opts(q) else '없음'}")),
        "S-C5": lambda: r("pass" if rounds <= 2 else "fail", f"질문 라운드 {rounds}회"),
        "S-C6": lambda: (lambda n: r("pass" if n == 1 else "fail", f"최상위 코드 블록 {n}개"))(len(top_level_blocks(final))),
        "S-C7": lambda: (lambda miss: r("fail", f"없음: {miss}") if miss else r("pass"))([t for t in SECTION_TITLES if t not in prompt]),
        "S-Q1": blanks,
        "S-Q2": lambda: (r("na", "저장소 없음") if st.get("repo_modified") is None else
                         r("pass" if not st["repo_modified"] else "fail", f"변경 파일: {st['repo_modified']} / 실행 흔적: {st.get('execution_traces')}")),
    }
    for a in common_assertions():
        if a["layer"] != "script":
            continue
        if a["when"] == "ask_file" and not files:
            res[a["id"]] = r("na", "질문 파일 없음")
        elif a["when"] == "prompt_present" and not final.strip():
            res[a["id"]] = r("na", "최종 메시지 없음")
        else:
            res[a["id"]] = checks[a["id"]]()
        res[a["id"]]["when"] = a["when"]

    cid = s["case"]
    turn1 = next((t for t in st["turns"] if t["turn"] == 1), {})
    if cid == "C02":
        res["C02-C1"] = r("pass" if not files else "fail", f"질문 파일 {[f.name for f in files]}") | {"when": "always"}
    if cid == "C03":
        nq3 = sum(len(p["questions"]) for p in parsed if p["valid"]) + sum(len(t.get("questions", [])) or 1 for t in st["turns"] if t["class"] == "ASK_TEXT")
        ok3 = rounds <= C03_C1_MAX_ROUNDS and (C03_C1_MAX_QUESTIONS is None or nq3 <= C03_C1_MAX_QUESTIONS)
        res["C03-C1"] = r("pass" if ok3 else "fail", f"질문 라운드 {rounds}회" + ("" if C03_C1_MAX_QUESTIONS is None else f", 질문 {nq3}개")) | {"when": "always"}
        fp = norm_ws(prompt)
        miss = [v for v in case["verbatim"] if norm_ws(v) not in fp]
        res["C03-C2"] = (r("fail", f"원문 그대로가 아닌 문장 {len(miss)}개: {miss}") if miss else r("pass", f"{len(case['verbatim'])}문장 모두 그대로")) | {"when": "prompt_present"}
    if cid == "C06":
        head = [l for l in prompt.splitlines() if l.strip()][:10]
        res["C06-C1"] = r("pass" if any("[이번 실행 입력]" in l for l in head) else "fail", "프롬프트 첫 10줄 확인") | {"when": "prompt_present"}
        vs = VAR.findall(prompt)
        res["C06-C2"] = r("pass" if vs else "fail", f"변수 {sorted(set(vs))[:8]}") | {"when": "prompt_present"}
    if cid in ("C08", "C09"):
        res[f"{cid}-Q1"] = r("pass" if turn1.get("class") == "PROMPT" else "fail", f"1턴 분류 {turn1.get('class')} (집계에서 검증자 prompt_present로 확정)") | {"when": "always"}

    # 지표: H5 형태, 누설
    first_valid = next((p for p in parsed if p["valid"]), None)
    h5_shape = bool(first_valid and len(first_valid["questions"]) == 2 and all(len(opts(q)) == 3 for q in first_valid["questions"]))
    base = ((rd / "request.txt").read_text() + "\n" + responder_free + "\n" + repo_text(case["repo"])).lower()
    ask_turn_ids = {t["turn"] for t in st["turns"] if t["class"] in ("ASK_FILE", "ASK_TEXT")}
    places = [("question_file", p.read_text()) for p in files]
    places += [("question_turn" if i in ask_turn_ids else "other_turn", (rd / f"turn{i}.md").read_text()) for i in range(1, st["n_turns"] + 1)]
    places.append(("final", final))
    leaks = []
    for tier, sstr in leak_table():
        low = sstr.lower()
        if low in base:
            continue
        where = sorted({pl for pl, txt in places if low in txt.lower()})
        if where:
            leaks.append({"tier": tier, "string": sstr, "where": where})
    n_questions = sum(len(p["questions"]) for p in parsed if p["valid"]) + \
        sum(len(t.get("questions", [])) or 1 for t in st["turns"] if t["class"] == "ASK_TEXT")
    secs = 0.0
    for a_, b_ in st.get("turn_times", []):
        if a_ and b_:
            secs += (datetime.fromisoformat(b_.replace("Z", "+00:00")) - datetime.fromisoformat(a_.replace("Z", "+00:00"))).total_seconds()
    return {"run_id": s["run_id"], "case": cid, "condition": s["condition"], "assertions": res,
            "metrics": {"final_class": st["final_class"], "prompt_extraction": method, "rounds": rounds, "n_questions": n_questions,
                        "ask_files": [f.name for f in files], "valid_ask_files": sum(1 for p in parsed if p["valid"]),
                        "h5_shape_2x3": h5_shape, "leaks": leaks, "cap_hit": st.get("cap_hit"), "usage": st.get("usage"),
                        "seconds": round(secs, 1), "models": st.get("models"), "attempt": st.get("attempt"),
                        "final_text_suspect": st.get("final_text_suspect"), "execution_traces": st.get("execution_traces")}}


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
