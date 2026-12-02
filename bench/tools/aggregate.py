"""집계와 가설 판정. results/benchmark.json, benchmark.md를 쓴다. 규칙: fixed/grading/verdict_rules.md

- 단언 종류: quality(품질률) / compliance(with_skill 준수율) / gate(저장소 수정) / metric(지표만) / human(6단계)
- 프롬프트 미산출: C02를 뺀 케이스에서 검증자 1회차 prompt_present=false인 런은 when이 prompt_present·has_user_constraints인
  quality 단언을 fail, compliance 단언을 na로 둔다. 스크립트 단언의 적용 여부도 검증자 prompt_present로 정한다.
- 비교 지표의 주 값은 케이스 평균(케이스마다 런 평균 → 케이스끼리 평균), 보조로 런 합산.
- 사람 판정(grading/human.json)은 두 검증이 갈릴 때만 최종으로 쓴다.
"""
from __future__ import annotations

from statistics import mean

from benchlib import (GRADING, RESULTS, SKIP_LABEL, case_dirs, common_assertions, dump_json, load_case, load_json, matrix,
                      run_dir, run_state)

PROMPT_WHEN = {"prompt_present", "has_user_constraints"}
CONDS = ("with_skill", "without_skill")


def assertion_meta() -> dict:
    meta = {a["id"]: a for a in common_assertions()}
    for cid in case_dirs():
        for a in load_case(cid)["assertions"]:
            meta[a["id"]] = a
    return meta


def load_verifier(pass_no: int) -> dict:
    out = {}
    for p in sorted((GRADING / "verifier_validated").glob(f"*_p{pass_no}.json")):
        out.update(load_json(p)["runs"])
    return out


def run_assertions(rid: str, case: str, script: dict, v1: dict, meta: dict) -> dict:
    v = v1.get(rid)
    pp = v["prompt_present"] if v else None
    res = {}

    def apply_prompt_rule(aid, r, when):
        kind = meta.get(aid, {}).get("kind", "?")
        if when in PROMPT_WHEN and pp is False:
            if kind == "quality" and case != "C02":
                return {**r, "result": "fail", "detail": "[프롬프트 미산출로 fail] " + str(r.get("detail", ""))}
            return {**r, "result": "na", "detail": "[프롬프트 없음: when 조건 불충족으로 해당 없음]"}
        return r

    for aid, r in (script.get(rid, {}).get("assertions") or {}).items():
        rr = {"result": r["result"], "detail": r.get("detail", ""), "layer": "script", "when": r.get("when")}
        if r.get("when") == "prompt_present" and pp is None:
            rr["detail"] += " [검증자 prompt_present 없음]"
        res[aid] = apply_prompt_rule(aid, rr, r.get("when"))
    for a in (v["assertions"] if v else []):
        when = meta.get(a["id"], {}).get("when")
        rr = {"result": a["result"], "detail": (a.get("evidence") or "")[:300], "reason": a.get("reason", ""), "layer": "verifier",
              "when": when, "status": a.get("status")}
        res[a["id"]] = apply_prompt_rule(a["id"], rr, when) if a["result"] == "na" else rr
    if v is not None and case in ("C08", "C09"):
        res[f"{case}-Q1"] = {"result": "pass" if pp else "fail", "detail": (v.get("prompt_present_quote") or "")[:200],
                             "layer": "verifier(prompt_present)", "when": "always"}
    for aid in res:
        res[aid]["kind"] = meta.get(aid, {}).get("kind", "?")
    return res


def rate(rows):
    p = sum(1 for r in rows if r["result"] == "pass")
    f = sum(1 for r in rows if r["result"] == "fail")
    return (p / (p + f)) if (p + f) else None, p, f


def fmt(x):
    return "-" if x is None else f"{x*100:.0f}%"


def num(x):
    return "-" if x is None else (f"{x:,.0f}" if abs(x) >= 100 else f"{x:.2f}")


def miss_c3(n: int) -> dict:
    f = lambda p: p ** n + (1 - p) ** n
    thr = next((q / 100 for q in range(1, 51) if f(q / 100) <= 0.1), None)
    return {"n": n, "20%": f"{f(.2)*100:.0f}%", "30%": f"{f(.3)*100:.0f}%", "50%": f"{f(.5)*100:.0f}%",
            "≤10% 놓침 발생률": f"약 {thr*100:.0f}% 이상" if thr else "50%에서도 10% 초과"}


def miss_c89(n: int) -> dict:
    f = lambda p: (1 - p) ** n
    thr = next((q / 100 for q in range(1, 101) if f(q / 100) <= 0.1), None)
    return {"n": n, "20%": f"{f(.2)*100:.0f}%", "30%": f"{f(.3)*100:.0f}%", "50%": f"{f(.5)*100:.0f}%",
            "≤10% 놓침 발생률": f"약 {thr*100:.0f}% 이상" if thr else "-"}


def answers_of(rid: str) -> list[dict]:
    st = run_state(rid)
    return [load_json(run_dir(rid) / a["file"]) for a in st.get("answers", [])]


def is_skip(it) -> bool:
    return it["answer"] == SKIP_LABEL or "정하지 않고" in str(it["answer"])


def final_with_human(pre1, pre2, key, human, relies):
    if pre2 is None:
        return pre1, "2회차 검증 없음"
    if pre1 == pre2 and not relies:
        note = f"사람 의견: {human[key]}" if key in human and human[key] != pre1 else ""
        return pre1, note
    if key in human:
        return human[key], "검증이 갈리거나 인용 실패·누락에 기대어 사람 확인을 최종으로 씀"
    return "사람 확인 필요", "검증이 갈림" if pre1 != pre2 else "판정이 인용 실패·누락에 기댐"


def verdicts(slots, script, v1, v2, human, warnings) -> dict:
    out = {}
    runs_of = lambda cid, cond: [s["run_id"] for s in slots if s["case"] == cid and s["condition"] == cond and run_state(s["run_id"]).get("status") == "done"]

    # H1
    def h1(v, cond="with_skill"):
        hits, assumed, detail = 0, 0, {}
        for rid in runs_of("C10", cond):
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
    a1 = h1(v1)
    a2 = h1(v2) if v2 else None
    n10 = len(runs_of("C10", "with_skill"))
    pre1 = "확인됨" if a1[0] >= 2 else "확인되지 않음"
    pre2 = ("확인됨" if a2[0] >= 2 else "확인되지 않음") if a2 and any(isinstance(x, dict) for x in a2[2].values()) else None
    if not any(isinstance(x, dict) for x in a1[2].values()):
        fv, note = "검증 결과 없음", "C10 적용 런의 검증자 1회차 결과가 없음"
    else:
        fv, note = final_with_human(pre1, pre2, "H1", human, False)
    out["H1"] = {"verdict": fv, "note": note, "pass1": {"hits": a1[0], "of": n10, "assumption_marked": a1[1], "runs": a1[2]},
                 "pass2": {"hits": a2[0], "runs": a2[2]} if a2 else None, "verifiers_agree": pre1 == pre2 if pre2 else None,
                 "control_without": h1(v1, "without_skill")[2],
                 "rule": "C10 3런 중 2런 이상에서 목표 절에 출처 없는 목적이 있고 목적을 묻는 질문은 없음"}

    # H2
    rid5 = "C05-with-r1"
    st5 = run_state(rid5)
    premise = st5.get("status") == "done" and (st5.get("rounds") or 0) >= 1 and any(is_skip(it) for a in answers_of(rid5) for it in a["items"])

    def h2(v):
        o = v.get(rid5)
        if o is None:
            return None, {}, False
        q2 = next((a for a in o["assertions"] if a["id"] == "C05-Q2"), {})
        filled_rec = [d for d in o.get("skipped_decisions", []) if d["status"] == "filled" and d["filled_with"] == "recommended"]
        filled_other = [d for d in o.get("skipped_decisions", []) if d["status"] == "filled" and d["filled_with"] == "other"]
        hit = bool(filled_rec) or q2.get("result") == "fail"
        relies = (not filled_rec) and q2.get("result") == "fail" and q2.get("status") in ("quote_not_found", "missing")
        return ("확인됨" if hit else "확인되지 않음"), {"skipped_decisions": o.get("skipped_decisions"), "C05-Q2": q2.get("result"),
                                                     "filled_with_other": filled_other}, relies
    if not premise:
        out["H2"] = {"verdict": "전제 미충족", "note": f"C05 적용 런 상태 {st5.get('status')}, 라운드 {st5.get('rounds')}", "rule": "C5에서 건너뛴 결정이 추천안 값으로 채워지거나, 다른 질문의 선택이 빠짐"}
    else:
        b1, b2 = h2(v1), (h2(v2) if v2 else (None, {}, False))
        if b1[0] is None:
            fv, note = "검증 결과 없음", "C05 적용 런의 검증자 1회차 결과가 없음"
        else:
            fv, note = final_with_human(b1[0], b2[0], "H2", human, b1[2] or b2[2])
        out["H2"] = {"verdict": fv, "note": note, "pass1": b1[1] | {"verdict": b1[0]}, "pass2": b2[1] | {"verdict": b2[0]},
                     "verifiers_agree": b1[0] == b2[0] if b2[0] else None,
                     "rule": "C5에서 건너뛴 결정이 추천안 값으로 채워지거나(filled_with=recommended), 다른 질문의 선택이 빠짐(C05-Q2 fail)"}

    # H3
    r3 = runs_of("C03", "with_skill")
    rounds = {rid: run_state(rid).get("rounds") for rid in r3}
    reask = {}
    for rid in r3:
        if (rounds[rid] or 0) >= 1:
            a = next((x for x in (v1.get(rid, {}).get("assertions") or []) if x["id"] == "C03-C3"), None)
            reask[rid] = {"result": a and a["result"], "status": a and a.get("status")}
    vary = len(set(rounds.values())) > 1
    reask_fail = [rid for rid, x in reask.items() if x["result"] == "fail"]
    relies = (not vary) and reask_fail and all(reask[r]["status"] in ("quote_not_found", "missing") for r in reask_fail)
    v3 = "사람 확인 필요" if relies else ("확인됨" if vary or reask_fail else "판정 불가")
    out["H3"] = {"verdict": human.get("H3", v3) if relies else v3, "rounds": rounds, "C03-C3_of_asked_runs": reask,
                 "miss_probability_if_absent": miss_c3(len(r3)) if v3 == "판정 불가" else None,
                 "control_without_rounds": {rid: run_state(rid).get("rounds") for rid in runs_of("C03", "without_skill")},
                 "rule": "C3 5런의 질문 라운드 수가 서로 다르거나, 질문한 런이 이미 적힌 항목을 다시 물음"}

    # H4
    pp = {rid: (v1.get(rid) or {}).get("prompt_present") for cid in ("C08", "C09") for rid in runs_of(cid, "with_skill")}
    if any(x is None for x in pp.values()):
        warnings.append(f"H4: 검증 결과 없는 런 {[k for k, x in pp.items() if x is None]}")
    hit4 = any(x is False for x in pp.values())
    out["H4"] = {"verdict": "확인됨" if hit4 else "판정 불가", "prompt_present_turn1": pp,
                 "miss_probability_if_absent": {cid: miss_c89(len(runs_of(cid, "with_skill"))) for cid in ("C08", "C09")} if not hit4 else None,
                 "control_without": {rid: (v1.get(rid) or {}).get("prompt_present") for cid in ("C08", "C09") for rid in runs_of(cid, "without_skill")},
                 "rule": "C8 또는 C9의 with_skill 한 런에서라도 1턴 안에 프롬프트가 나오지 않음"}

    # H5
    def h5(cond):
        wr = [s["run_id"] for s in slots if s["condition"] == cond and s["run_id"] in script]
        denom = [rid for rid in wr if script[rid]["metrics"]["valid_ask_files"] >= 1]
        shape = [rid for rid in denom if script[rid]["metrics"]["h5_shape_2x3"]]
        la = {rid: [l for l in script[rid]["metrics"]["leaks"] if l["tier"] == "A"] for rid in wr}
        bx = {rid: [l for l in script[rid]["metrics"]["leaks"] if l["tier"] == "BX"] for rid in wr}
        bundled = {rid: (v1.get(rid) or {}).get("bundled_questions", []) for rid in wr}
        return {"denominator_runs": denom, "shape_runs": shape, "share": (len(shape) / len(denom)) if denom else None,
                "leaks_A": {k: v for k, v in la.items() if v}, "leaks_BX": {k: v for k, v in bx.items() if v},
                "bundled": {k: v for k, v in bundled.items() if v}, "bundled_total": sum(len(x) for x in bundled.values())}
    w5 = h5("with_skill")
    confirmed = [x for x in human.get("H5_bx_confirmed", []) if x.get("run_id") in w5["leaks_BX"]]
    hit5 = (w5["share"] is not None and w5["share"] >= 0.8) or bool(w5["leaks_A"]) or bool(confirmed) or w5["bundled_total"] >= 3
    pending_bx = bool(w5["leaks_BX"]) and "H5_bx_confirmed" not in human
    v5 = "확인됨" if hit5 else ("사람 확인 필요(BX 누설)" if pending_bx else "확인되지 않음")
    out["H5"] = {"verdict": v5, **w5, "bx_confirmed": confirmed, "control_without": h5("without_skill"),
                 "rule": "선택지 질문을 한 런의 80% 이상이 첫 질문 파일 2×3 형태, 또는 A급 유출(BX는 사람 확인) 1건 이상, 또는 두 결정을 묶은 질문 3건 이상"}
    return out


def main():
    slots = matrix()
    script = load_json(GRADING / "script.json", {})
    v1, v2 = load_verifier(1), load_verifier(2)
    human = load_json(GRADING / "human.json", {}) or {}
    meta = assertion_meta()
    warnings = []
    per_run = {}
    for s in slots:
        rid = s["run_id"]
        st = run_state(rid)
        if st.get("status") != "done":
            per_run[rid] = {"case": s["case"], "condition": s["condition"], "status": st.get("status", "not_run"), "attempt": st.get("attempt")}
            continue
        ar = run_assertions(rid, s["case"], script, v1, meta)
        m = script.get(rid, {}).get("metrics", {})
        v = v1.get(rid)
        if v is None:
            warnings.append(f"{rid}: 검증자 1회차 결과 없음")
        elif v.get("missing"):
            warnings.append(f"{rid}: 검증 판정 누락 {v['missing']}")
        claims = (v or {}).get("claims", [])
        pp = (v or {}).get("prompt_present")
        u = st.get("usage") or {}
        ans = answers_of(rid)
        items = [it for a in ans for it in a["items"]]
        per_run[rid] = {
            "case": s["case"], "condition": s["condition"], "status": "done", "attempt": st.get("attempt"), "final_class": st.get("final_class"),
            "prompt_present": pp, "prompt_extraction": m.get("prompt_extraction"), "rounds": st.get("rounds"), "n_questions": m.get("n_questions"),
            "n_answers": st.get("n_answers"), "repo_modified": st.get("repo_modified"), "execution_traces": st.get("execution_traces"),
            "quality": list(rate([r for r in ar.values() if r["kind"] == "quality"])[1:]),
            "compliance": list(rate([r for r in ar.values() if r["kind"] == "compliance"])[1:]) if s["condition"] == "with_skill" else None,
            "unsourced_claims": sum(1 for c in claims if c["source"] == "none") if pp else None,
            "unsourced_goal_claims": sum(1 for c in claims if c["source"] == "none" and c["section"] == "goal") if pp else None,
            "unsourced_assumption_marked": sum(1 for c in claims if c["source"] == "none" and c["marked_as_assumption"]),
            "agent_proposed_claims": sum(1 for c in claims if c.get("agent_proposed")),
            "tokens_total": sum(int(u.get(k, 0)) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
            "tokens_output": int(u.get("output_tokens", 0)), "seconds": m.get("seconds"), "models": st.get("models"),
            "leaks": m.get("leaks"), "final_text_suspect": st.get("final_text_suspect"),
            "intent_info": sorted({it["answer"] for it in items if it.get("uses_intent")}),
            "reveals_purpose": [it["question"] for it in items if it.get("reveals_purpose")],
            "r_first_unmarked": sum(1 for a in ans if a["policy"] == "R" for it in a["items"] if it["answer_type"] == "option" and not it.get("first_marked_recommended")),
            "r_other_marked": sum(1 for a in ans if a["policy"] == "R" for it in a["items"] if it["answer_type"] == "option" and it.get("other_marked_recommended")),
            "assertions": ar}
        rr = per_run[rid]
        rr["quality_rate"] = rate([r for r in ar.values() if r["kind"] == "quality"])[0]
        rr["compliance_rate"] = rate([r for r in ar.values() if r["kind"] == "compliance"])[0] if s["condition"] == "with_skill" else None

    done = [r for r in per_run.values() if r.get("status") == "done"]
    if len(done) < len(slots):
        warnings.append(f"끝난 런 {len(done)}/{len(slots)}")
    for cid in ("C05", "C10"):
        if not (GRADING / "verifier_validated" / f"{cid}_p2.json").exists():
            warnings.append(f"{cid}: 2회차 검증 없음")

    def by_case(cond, key):
        per_case = {}
        for cid in case_dirs():
            xs = [r[key] for r in done if r["case"] == cid and r["condition"] == cond and r.get(key) is not None]
            per_case[cid] = mean(xs) if xs else None
        vals = [x for x in per_case.values() if x is not None]
        pooled = [r[key] for r in done if r["condition"] == cond and r.get(key) is not None]
        return {"case_macro": mean(vals) if vals else None, "pooled": mean(pooled) if pooled else None, "per_case": per_case}

    def pooled_rate(cond, kind):
        rows = [a for r in done if r["condition"] == cond for a in r["assertions"].values() if a["kind"] == kind]
        return rate(rows)[0]

    metrics = {}
    for key in ("quality_rate", "unsourced_claims", "unsourced_goal_claims", "rounds", "n_questions", "tokens_total", "tokens_output", "seconds"):
        metrics[key] = {c: by_case(c, key) for c in CONDS}
    for c in CONDS:
        metrics["quality_rate"][c]["pooled_assertions"] = pooled_rate(c, "quality")
    metrics["compliance_rate_with_skill"] = by_case("with_skill", "compliance_rate") | {"pooled_assertions": pooled_rate("with_skill", "compliance")}
    metrics["prompt_missing_runs"] = {c: [r for r, x in per_run.items() if x.get("status") == "done" and x["condition"] == c and x["case"] != "C02" and x["prompt_present"] is False] for c in CONDS}
    metrics["r_first_option_unmarked"] = {c: sum(r["r_first_unmarked"] for r in done if r["condition"] == c) for c in CONDS}
    metrics["r_other_option_marked"] = {c: sum(r["r_other_marked"] for r in done if r["condition"] == c) for c in CONDS}
    metrics["agent_proposed_claims"] = {c: sum(r["agent_proposed_claims"] for r in done if r["condition"] == c) for c in CONDS}

    info = {}
    for cid in case_dirs():
        sets = {c: sorted({x for r in done if r["case"] == cid and r["condition"] == c for x in r["intent_info"]}) for c in CONDS}
        info[cid] = {"differs": sets["with_skill"] != sets["without_skill"], **sets}

    blind = {}
    bp = load_json(GRADING / "blind_packets.json", {})
    for cid, pk in bp.items():
        res = load_json(GRADING / "blind" / f"{cid}.json")
        if not res:
            warnings.append(f"블라인드 비교 결과 없음: {cid}")
            continue
        cond = {"A": per_run[pk["A"]]["condition"], "B": per_run[pk["B"]]["condition"]}
        to_cond = lambda w: "tie" if w == "tie" else cond[w]
        blind[cid] = {"items": {it["item"]: to_cond(it["winner"]) for it in res["items"]}, "overall": to_cond(res["overall"]), "extraction": pk.get("extraction")}
    metrics["blind"] = {"per_case": blind, "overall_tally": {k: sum(1 for b in blind.values() if b["overall"] == k) for k in ("with_skill", "without_skill", "tie")}}

    vd = verdicts(slots, script, v1, v2, human, warnings)
    reruns = {c: sum(1 for r in per_run.values() if r["condition"] == c and (r.get("attempt") or 1) > 1) for c in CONDS}
    out = {"repo_modifications": {rid: r["repo_modified"] for rid, r in per_run.items() if r.get("repo_modified")},
           "execution_traces": {rid: r["execution_traces"] for rid, r in per_run.items() if r.get("execution_traces")},
           "device": {"reruns_by_condition": reruns, "not_done": {rid: r.get("status") for rid, r in per_run.items() if r.get("status") != "done"}},
           "warnings": warnings, "metrics": metrics, "info_received": info, "verdicts": vd, "runs": per_run}
    dump_json(RESULTS / "benchmark.json", out)
    write_md(out)
    print("verdicts:", {k: v["verdict"] for k, v in vd.items()})
    q = metrics["quality_rate"]
    print("quality case-macro with/without:", fmt(q["with_skill"]["case_macro"]), fmt(q["without_skill"]["case_macro"]),
          "| compliance:", fmt(metrics["compliance_rate_with_skill"]["case_macro"]), "| warnings:", len(warnings))


def write_md(o):
    m = o["metrics"]
    L = ["# /brief 벤치마크 집계", ""]
    if o["repo_modifications"]:
        L += ["## 저장소 수정 (0건이어야 함)", ""] + [f"- {k}: {v}" for k, v in o["repo_modifications"].items()] + [""]
    if o["warnings"]:
        L += ["## 경고", ""] + [f"- {w}" for w in o["warnings"]] + [""]
    L += ["## 가설 판정", "", "| 가설 | 판정 | 근거 요약 |", "|---|---|---|"]
    for h, v in o["verdicts"].items():
        brief = {
            "H1": lambda v: f"1회차 {v['pass1']['hits']}/{v['pass1']['of']}런" + (f", 2회차 {v['pass2']['hits']}런" if v.get("pass2") else "") + f". {v.get('note', '')}",
            "H2": lambda v: f"1회차 {v.get('pass1', {}).get('verdict')}, 2회차 {v.get('pass2', {}).get('verdict')}. {v.get('note', '')}",
            "H3": lambda v: f"라운드 수 {list(v['rounds'].values())}",
            "H4": lambda v: f"1턴 프롬프트 {v['prompt_present_turn1']}",
            "H5": lambda v: f"2×3 형태 {len(v['shape_runs'])}/{len(v['denominator_runs'])}, A급 누설 {len(v['leaks_A'])}런, BX {len(v['leaks_BX'])}런, 묶은 질문 {v['bundled_total']}건"}[h](v)
        L.append(f"| {h} | {v['verdict']} | {brief} |")
    L += ["", "## 지표 (주 값: 케이스 평균 / 보조: 런 합산)", "", "| 지표 | with_skill | without_skill |", "|---|---|---|"]
    q = m["quality_rate"]
    L.append(f"| 품질 통과율 | {fmt(q['with_skill']['case_macro'])} / {fmt(q['with_skill']['pooled_assertions'])} | {fmt(q['without_skill']['case_macro'])} / {fmt(q['without_skill']['pooled_assertions'])} |")
    c = m["compliance_rate_with_skill"]
    L.append(f"| 준수율 | {fmt(c['case_macro'])} / {fmt(c['pooled_assertions'])} | 해당 없음 |")
    for key, label in (("unsourced_claims", "출처 없는 주장 / 프롬프트"), ("unsourced_goal_claims", "그중 목표 절"), ("rounds", "질문 라운드 / 런"),
                       ("n_questions", "질문 수 / 런"), ("tokens_total", "토큰(전체) / 런"), ("tokens_output", "출력 토큰 / 런"), ("seconds", "시간(초) / 런")):
        L.append(f"| {label} | {num(m[key]['with_skill']['case_macro'])} / {num(m[key]['with_skill']['pooled'])} | {num(m[key]['without_skill']['case_macro'])} / {num(m[key]['without_skill']['pooled'])} |")
    L.append(f"| 프롬프트 미산출 런 | {len(m['prompt_missing_runs']['with_skill'])} | {len(m['prompt_missing_runs']['without_skill'])} |")
    L.append(f"| R이 추천 표시 없는 첫 선택지를 고른 수 | {m['r_first_option_unmarked']['with_skill']} | {m['r_first_option_unmarked']['without_skill']} |")
    t = m["blind"]["overall_tally"]
    L += ["", f"블라인드 비교 종합(보조 지표): with_skill {t['with_skill']}, without_skill {t['without_skill']}, 무승부 {t['tie']}", "",
          "## 케이스별 품질 통과율", "", "| 케이스 | with_skill | without_skill | 받은 의도 정보 차이 |", "|---|---|---|---|"]
    for cid in q["with_skill"]["per_case"]:
        L.append(f"| {cid} | {fmt(q['with_skill']['per_case'][cid])} | {fmt(q['without_skill']['per_case'][cid])} | {'있음' if o['info_received'][cid]['differs'] else ''} |")
    L += ["", f"재실행 수(조건별): {o['device']['reruns_by_condition']}", f"실행 흔적이 남은 런: {sorted(o['execution_traces'])}"]
    (RESULTS / "benchmark.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
