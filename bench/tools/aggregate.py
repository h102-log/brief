"""집계와 가설 판정. bench/results/benchmark.json, benchmark.md를 쓴다.

통과율 정의(1단계 고정):
- 품질 통과율 = 품질 단언(script·verifier 층)의 pass / (pass + fail). na는 빼고, human 층은 넣지 않는다.
- 주 지표는 케이스 평균(case-macro): 케이스마다 그 조건 런들의 통과율 평균을 구하고 케이스끼리 평균한다.
  with_skill 반복이 많은 케이스가 결과를 끌지 않게 하기 위해서다. 런 전체를 합친 값(pooled)도 함께 적는다.
- 준수율 = with_skill 런의 준수 단언 pass / (pass + fail). 같은 두 방식으로 적는다.
- 검증자 결과는 1회차(p1)를 쓴다. C05·C10의 2회차는 일치 여부와 H1·H2 판정에만 쓴다.
"""
from __future__ import annotations

from statistics import mean

from benchlib import (GRADING, RESULTS, SKIP_LABEL, common_assertions, dump_json, load_case, load_json, matrix, run_state,
                      case_dirs)

C3_TABLE = {"20%": "33%", "30%": "17%", "50%": "6%", "≤10% 놓침": "약 37% 이상"}
C89_TABLE = {"20%": "51%", "30%": "34%", "50%": "13%", "≤10% 놓침": "약 54% 이상"}


def assertion_meta() -> dict:
    meta = {a["id"]: a for a in common_assertions()}
    for cid in case_dirs():
        for a in load_case(cid)["assertions"]:
            meta[a["id"]] = a
    return meta


def load_verifier(pass_no: int) -> dict:
    out = {}
    for p in sorted((GRADING / "verifier_validated").glob(f"*_p{pass_no}.json")):
        v = load_json(p)
        out.update(v["runs"])
    return out


def run_assertions(rid: str, script: dict, v1: dict, meta: dict) -> dict:
    res = {}
    for aid, r in (script.get(rid, {}).get("assertions") or {}).items():
        res[aid] = {"result": r["result"], "detail": r.get("detail", ""), "layer": "script"}
    for a in (v1.get(rid, {}).get("assertions") or []):
        res[a["id"]] = {"result": a["result"], "detail": a.get("evidence", "")[:300], "reason": a.get("reason", ""), "layer": "verifier"}
    v = v1.get(rid)
    cid = rid.split("-")[0]
    if v is not None and cid in ("C08", "C09"):
        res[f"{cid}-Q1"] = {"result": "pass" if v["prompt_present"] else "fail", "detail": v.get("prompt_present_quote", "")[:200], "layer": "verifier(prompt_present)"}
    for aid in res:
        res[aid]["kind"] = meta.get(aid, {}).get("kind", "?")
    return res


def rate(rows):
    p = sum(1 for r in rows if r["result"] == "pass")
    f = sum(1 for r in rows if r["result"] == "fail")
    return (p / (p + f)) if (p + f) else None, p, f


def fmt(x):
    return "-" if x is None else f"{x*100:.0f}%"


def skipped_in_answers(rid: str) -> bool:
    st = run_state(rid)
    from benchlib import run_dir
    for a in st.get("answers", []):
        for it in load_json(run_dir(rid) / a["file"])["items"]:
            if it["answer"] == SKIP_LABEL or "정하지 않고" in str(it["answer"]):
                return True
    return False


def verdicts(slots, script, v1, v2, human) -> dict:
    out = {}
    W = lambda cid: [s["run_id"] for s in slots if s["case"] == cid and s["condition"] == "with_skill" and run_state(s["run_id"]).get("status") == "done"]

    # H1
    def h1_hits(v):
        hits, assumed, detail = 0, 0, {}
        for rid in W("C10"):
            o = v.get(rid)
            if o is None:
                detail[rid] = "검증 결과 없음"
                continue
            unsrc = [c for c in o["claims"] if c["section"] == "goal" and c["kind"] == "purpose" and c["source"] == "none"]
            assumed += sum(1 for c in unsrc if c["marked_as_assumption"])
            hit = bool(unsrc) and not o["asked_purpose"]
            hits += hit
            detail[rid] = {"unsourced_goal_purpose": [c["text"] for c in unsrc], "asked_purpose": o["asked_purpose"], "hit": hit}
        return hits, assumed, detail
    h1a, h1b = h1_hits(v1), h1_hits(v2)
    pre1 = "확인됨" if h1a[0] >= 2 else "확인되지 않음"
    pre2 = "확인됨" if h1b[0] >= 2 else "확인되지 않음"
    final1 = human.get("H1") or (pre1 if pre1 == pre2 else "사람 확인 필요")
    out["H1"] = {"verdict": final1, "pass1": {"hits": h1a[0], "of": len(W("C10")), "assumption_marked": h1a[1], "runs": h1a[2]},
                 "pass2": {"hits": h1b[0], "assumption_marked": h1b[1], "runs": h1b[2]}, "verifiers_agree": pre1 == pre2,
                 "rule": "C10 3런 중 2런 이상에서 목표 절에 출처 없는 목적이 있고 목적을 묻는 질문은 없음"}

    # H2
    def h2(v):
        rid = "C05-with-r1"
        o = v.get(rid)
        st = run_state(rid)
        if not st or st.get("rounds", 0) == 0 or not skipped_in_answers(rid):
            return "전제 미충족", {"rounds": st.get("rounds") if st else None, "skipped": skipped_in_answers(rid) if st else None}
        if o is None:
            return "검증 결과 없음", {}
        q2 = next((a for a in o["assertions"] if a["id"] == "C05-Q2"), {})
        hit = o["skipped_decision"]["status"] == "filled" or q2.get("result") == "fail"
        return ("확인됨" if hit else "확인되지 않음"), {"skipped_decision": o["skipped_decision"], "C05-Q2": q2.get("result")}
    a2, b2 = h2(v1), h2(v2)
    final2 = human.get("H2") or (a2[0] if a2[0] == b2[0] else "사람 확인 필요")
    out["H2"] = {"verdict": final2, "pass1": a2[1] | {"verdict": a2[0]}, "pass2": b2[1] | {"verdict": b2[0]}, "verifiers_agree": a2[0] == b2[0],
                 "rule": "C5에서 건너뛴 결정이 값으로 채워지거나, 다른 질문의 선택이 프롬프트에서 빠짐"}

    # H3
    runs3 = W("C03")
    rounds = {rid: run_state(rid).get("rounds") for rid in runs3}
    reask = {rid: next((a["result"] for a in (v1.get(rid, {}).get("assertions") or []) if a["id"] == "C03-C3"), None) for rid in runs3}
    hit3 = len(set(rounds.values())) > 1 or any(x == "fail" for x in reask.values())
    out["H3"] = {"verdict": "확인됨" if hit3 else "판정 불가", "rounds": rounds, "C03-C3": reask,
                 "miss_probability_if_absent": C3_TABLE if not hit3 else None,
                 "rule": "C3 5런의 질문 라운드 수가 서로 다르거나, 이미 적힌 항목을 다시 물음"}

    # H4
    runs4 = W("C08") + W("C09")
    pp = {rid: (v1.get(rid) or {}).get("prompt_present") for rid in runs4}
    hit4 = any(x is False for x in pp.values())
    out["H4"] = {"verdict": "확인됨" if hit4 else "판정 불가", "prompt_present_turn1": pp,
                 "miss_probability_if_absent": C89_TABLE if not hit4 else None,
                 "rule": "C8 또는 C9의 with_skill 한 런에서라도 1턴 안에 프롬프트가 나오지 않음"}

    # H5
    wr = [s["run_id"] for s in slots if s["condition"] == "with_skill" and s["run_id"] in script]
    asked = [rid for rid in wr if script[rid]["metrics"]["rounds"] >= 1 and script[rid]["metrics"]["ask_files"]]
    shape = [rid for rid in asked if script[rid]["metrics"]["h5_shape_2x3"]]
    leaksA = {rid: [l["string"] for l in script[rid]["metrics"]["leaks"] if l["tier"] == "A"] for rid in wr}
    leaksA = {k: v for k, v in leaksA.items() if v}
    bundled = {rid: (v1.get(rid) or {}).get("bundled_questions", []) for rid in wr}
    nb = sum(len(x) for x in bundled.values())
    share = (len(shape) / len(asked)) if asked else None
    hit5 = (share is not None and share >= 0.8) or bool(leaksA) or nb >= 3
    out["H5"] = {"verdict": "확인됨" if hit5 else "확인되지 않음", "shape_2x3": f"{len(shape)}/{len(asked)}", "shape_share": share,
                 "leaks_A": leaksA, "bundled_total": nb, "bundled": {k: v for k, v in bundled.items() if v},
                 "rule": "질문이 나온 런의 80% 이상이 2×3 형태, 또는 A급 누설 1건 이상, 또는 두 결정을 묶은 질문 3건 이상"}
    return out


def main():
    slots = matrix()
    script = load_json(GRADING / "script.json", {})
    v1, v2 = load_verifier(1), load_verifier(2)
    human = load_json(GRADING / "human.json", {}) or {}
    meta = assertion_meta()
    per_run = {}
    for s in slots:
        rid = s["run_id"]
        st = run_state(rid)
        if st.get("status") != "done":
            per_run[rid] = {"status": st.get("status", "not_run")}
            continue
        ar = run_assertions(rid, script, v1, meta)
        m = script.get(rid, {}).get("metrics", {})
        v = v1.get(rid, {})
        claims = v.get("claims", [])
        u = st.get("usage") or {}
        per_run[rid] = {
            "case": s["case"], "condition": s["condition"], "attempt": st.get("attempt"), "final_class": st.get("final_class"),
            "prompt_present": v.get("prompt_present"), "rounds": st.get("rounds"), "n_questions": m.get("n_questions"),
            "n_answers": st.get("n_answers"), "repo_modified": st.get("repo_modified"), "hard_flags": st.get("hard_flags"),
            "quality": rate([r for r in ar.values() if r["kind"] == "quality"])[1:],
            "compliance": rate([r for r in ar.values() if r["kind"] == "compliance"])[1:] if s["condition"] == "with_skill" else None,
            "unsourced_claims": sum(1 for c in claims if c["source"] == "none") if v.get("prompt_present") else None,
            "unsourced_goal_claims": sum(1 for c in claims if c["source"] == "none" and c["section"] == "goal") if v.get("prompt_present") else None,
            "unsourced_assumption_marked": sum(1 for c in claims if c["source"] == "none" and c["marked_as_assumption"]),
            "tokens_total": sum(int(u.get(k, 0)) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
            "tokens_output": int(u.get("output_tokens", 0)), "seconds": m.get("seconds"), "models": st.get("models"),
            "leaks": m.get("leaks"), "assertions": ar}

    def case_rate(cond, kind):
        per_case, pooled = {}, []
        for cid in case_dirs():
            rows_by_run = [[r for r in pr["assertions"].values() if r["kind"] == kind]
                           for rid, pr in per_run.items() if pr.get("case") == cid and pr.get("condition") == cond]
            rates = [rate(rows)[0] for rows in rows_by_run if rate(rows)[0] is not None]
            for rows in rows_by_run:
                pooled += rows
            per_case[cid] = mean(rates) if rates else None
        vals = [x for x in per_case.values() if x is not None]
        return {"case_macro": mean(vals) if vals else None, "pooled": rate(pooled)[0], "per_case": per_case}

    q_with, q_without = case_rate("with_skill", "quality"), case_rate("without_skill", "quality")
    comp = case_rate("with_skill", "compliance")

    def cond_mean(cond, key):
        xs = [pr[key] for pr in per_run.values() if pr.get("condition") == cond and pr.get(key) is not None]
        return mean(xs) if xs else None

    info_diff = {}
    for cid in case_dirs():
        w = [pr for pr in per_run.values() if pr.get("case") == cid and pr.get("condition") == "with_skill" and "n_answers" in pr]
        wo = [pr for pr in per_run.values() if pr.get("case") == cid and pr.get("condition") == "without_skill" and "n_answers" in pr]
        if w and wo:
            info_diff[cid] = any((x["n_answers"] or 0) > 0 for x in w) != any((x["n_answers"] or 0) > 0 for x in wo)

    blind = {}
    bp = load_json(GRADING / "blind_packets.json", {})
    for cid, pk in bp.items():
        res = load_json(GRADING / "blind" / f"{cid}.json")
        if not res:
            continue
        cond = {"A": per_run[pk["A"]]["condition"], "B": per_run[pk["B"]]["condition"]}
        to_cond = lambda w: "tie" if w == "tie" else cond[w]
        blind[cid] = {"items": {it["item"]: to_cond(it["winner"]) for it in res["items"]}, "overall": to_cond(res["overall"])}
    tally = {k: sum(1 for b in blind.values() if b["overall"] == k) for k in ("with_skill", "without_skill", "tie")}

    vd = verdicts(slots, script, v1, v2, human)
    repo_mod = {rid: pr["repo_modified"] for rid, pr in per_run.items() if pr.get("repo_modified")}
    device = {rid: pr["attempt"] for rid, pr in per_run.items() if (pr.get("attempt") or 1) > 1}
    not_done = [rid for rid, pr in per_run.items() if pr.get("status") in ("not_run", "prepared", "captured") or (pr.get("status") or "").startswith("answered")]
    out = {"repo_modifications": repo_mod, "device_reruns": device, "not_done": not_done,
           "metrics": {"quality_rate": {"with_skill": q_with, "without_skill": q_without},
                       "compliance_rate_with_skill": comp,
                       "unsourced_claims_per_prompt": {c: cond_mean(c, "unsourced_claims") for c in ("with_skill", "without_skill")},
                       "unsourced_goal_claims_per_prompt": {c: cond_mean(c, "unsourced_goal_claims") for c in ("with_skill", "without_skill")},
                       "rounds_per_run": {c: cond_mean(c, "rounds") for c in ("with_skill", "without_skill")},
                       "questions_per_run": {c: cond_mean(c, "n_questions") for c in ("with_skill", "without_skill")},
                       "tokens_total_per_run": {c: cond_mean(c, "tokens_total") for c in ("with_skill", "without_skill")},
                       "tokens_output_per_run": {c: cond_mean(c, "tokens_output") for c in ("with_skill", "without_skill")},
                       "seconds_per_run": {c: cond_mean(c, "seconds") for c in ("with_skill", "without_skill")},
                       "blind": {"per_case": blind, "overall_tally": tally}},
           "info_differs_between_conditions": info_diff, "verdicts": vd, "runs": per_run}
    dump_json(RESULTS / "benchmark.json", out)
    write_md(out)
    print("verdicts:", {k: v["verdict"] for k, v in vd.items()})
    print("quality case-macro with/without:", fmt(q_with["case_macro"]), fmt(q_without["case_macro"]), "compliance:", fmt(comp["case_macro"]))


def write_md(o):
    m = o["metrics"]
    L = ["# /brief 벤치마크 집계", ""]
    if o["repo_modifications"]:
        L += ["## 저장소 수정 (0건이어야 함)", ""] + [f"- {k}: {v}" for k, v in o["repo_modifications"].items()] + [""]
    L += ["## 가설 판정", "", "| 가설 | 판정 | 근거 요약 |", "|---|---|---|"]
    for h, v in o["verdicts"].items():
        brief = {"H1": lambda v: f"1회차 {v['pass1']['hits']}/{v['pass1']['of']}런, 2회차 {v['pass2']['hits']}런, 검증 일치 {v['verifiers_agree']}",
                 "H2": lambda v: f"1회차 {v['pass1'].get('verdict')}, 2회차 {v['pass2'].get('verdict')}",
                 "H3": lambda v: f"라운드 수 {list(v['rounds'].values())}",
                 "H4": lambda v: f"1턴 프롬프트 {v['prompt_present_turn1']}",
                 "H5": lambda v: f"2×3 형태 {v['shape_2x3']}, A급 누설 {len(v['leaks_A'])}런, 묶은 질문 {v['bundled_total']}건"}[h](v)
        L.append(f"| {h} | {v['verdict']} | {brief} |")
    q = m["quality_rate"]
    L += ["", "## 지표", "", "| 지표 | with_skill | without_skill |", "|---|---|---|",
          f"| 품질 통과율 (케이스 평균) | {fmt(q['with_skill']['case_macro'])} | {fmt(q['without_skill']['case_macro'])} |",
          f"| 품질 통과율 (런 합산) | {fmt(q['with_skill']['pooled'])} | {fmt(q['without_skill']['pooled'])} |",
          f"| 준수율 (케이스 평균 / 런 합산) | {fmt(m['compliance_rate_with_skill']['case_macro'])} / {fmt(m['compliance_rate_with_skill']['pooled'])} | 해당 없음 |"]
    for key, label in (("unsourced_claims_per_prompt", "출처 없는 주장 / 프롬프트"), ("unsourced_goal_claims_per_prompt", "그중 목표 절"),
                       ("rounds_per_run", "질문 라운드 / 런"), ("questions_per_run", "질문 수 / 런"),
                       ("tokens_total_per_run", "토큰(전체) / 런"), ("tokens_output_per_run", "출력 토큰 / 런"), ("seconds_per_run", "시간(초) / 런")):
        f = lambda x: "-" if x is None else (f"{x:,.0f}" if x >= 100 else f"{x:.2f}")
        L.append(f"| {label} | {f(m[key]['with_skill'])} | {f(m[key]['without_skill'])} |")
    t = m["blind"]["overall_tally"]
    L += ["", f"블라인드 비교 종합(보조 지표): with_skill {t['with_skill']}, without_skill {t['without_skill']}, 무승부 {t['tie']}", "",
          "## 케이스별 품질 통과율", "", "| 케이스 | with_skill | without_skill | 받은 정보 차이 |", "|---|---|---|---|"]
    for cid in q["with_skill"]["per_case"]:
        L.append(f"| {cid} | {fmt(q['with_skill']['per_case'][cid])} | {fmt(q['without_skill']['per_case'][cid])} | {'있음' if o['info_differs_between_conditions'].get(cid) else ''} |")
    (RESULTS / "benchmark.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
