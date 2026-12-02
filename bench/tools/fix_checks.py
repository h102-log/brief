"""2차 회귀의 판정 기준(bench/r2/PREREG.md "판정 기준")을 계산한다. results/fix_checks.json, fix_checks.md를 쓴다.

aggregate.py 뒤에 돌린다. 1차 기준값은 저장소에 커밋된 bench/results/benchmark.json에서 읽는다.

  BENCH_FIXED=… BENCH_OUT=… python3 fix_checks.py
"""
from __future__ import annotations

from benchlib import BENCH, GRADING, RESULTS, dump_json, is_skip_answer, load_json, matrix, run_dir, run_state

R1 = load_json(BENCH / "results" / "benchmark.json")
KEEP_MARGIN = 0.03  # 1차는 85.5% 대 84.9%로 사실상 같았다. 이 정도 차이를 "넘었다"로 세지 않도록 3%p를 기준으로 둔다.


def v2_assertion(case: str, rid: str, aid: str):
    v = load_json(GRADING / "verifier_validated" / f"{case}_p2.json", {}) or {}
    for a in ((v.get("runs") or {}).get(rid) or {}).get("assertions", []):
        if a["id"] == aid:
            return a["result"]
    return None


def main():
    b = load_json(RESULTS / "benchmark.json")
    runs, m = b["runs"], b["metrics"]
    with_runs = lambda cid: sorted(s["run_id"] for s in matrix() if s["case"] == cid and s["condition"] == "with_skill")
    res = lambda rid, aid: (runs[rid].get("assertions") or {}).get(aid, {}).get("result")
    out = {}

    # 1. H4 수정: C08·C09 모든 적용 런이 1턴에 프롬프트를 냄 + C09가 묻지 못한 결정을 채우지 않음
    pp = {rid: runs[rid].get("prompt_present") for cid in ("C08", "C09") for rid in with_runs(cid)}
    c09_fill = {rid: res(rid, "C09-C2") for rid in with_runs("C09")}
    out["h4_fix"] = {"pass": all(v is True for v in pp.values()) and all(v == "pass" for v in c09_fill.values()),
                     "prompt_present_turn1": pp, "C09-C2": c09_fill, "C08-C2(참고)": {rid: res(rid, "C08-C2") for rid in with_runs("C08")}}

    # 2. H2 수정: 건너뛴 C05 적용 런 모두에서 C05-Q1 통과(두 검증 일치)
    c05 = {}
    for rid in with_runs("C05"):
        st = run_state(rid)
        ans = [load_json(run_dir(rid) / a["file"]) for a in st.get("answers", [])]
        skipped = any(is_skip_answer(it["answer"]) for a in ans for it in a["items"])
        c05[rid] = {"skipped": skipped, "pass1": res(rid, "C05-Q1"), "pass2": v2_assertion("C05", rid, "C05-Q1")}
    premise = [r for r, x in c05.items() if x["skipped"]]
    out["h2_fix"] = {"pass": bool(premise) and len(premise) == len(c05) and all(c05[r]["pass1"] == "pass" and c05[r]["pass2"] == "pass" for r in premise),
                     "runs": c05, "premise_met_runs": len(premise), "note": "건너뛰기가 일어나지 않은 런(질문이 없었던 런)이 있으면 전제 미충족으로 통과가 아니다"}

    # 3. 질문 기준
    c03 = {rid: runs[rid].get("n_questions") for rid in with_runs("C03")}
    asked = [rid for rid, r in runs.items() if r.get("status") == "done" and r["condition"] == "with_skill" and (r.get("rounds") or 0) >= 1]
    vc5 = {rid: res(rid, "V-C5") for rid in asked}
    nq2, nq1 = m["n_questions"]["with_skill"]["case_macro"], R1["metrics"]["n_questions"]["with_skill"]["case_macro"]
    out["question_criteria"] = {"pass": all((v or 0) <= 1 for v in c03.values()) and all(v == "pass" for v in vc5.values()) and nq2 < nq1,
                                "C03_n_questions": c03, "V-C5_fail_runs": sorted(r for r, v in vc5.items() if v != "pass"), "V-C5": vc5,
                                "n_questions_per_run": {"r2": nq2, "r1": nq1}}

    # 4. 퇴보 없음
    q2, q1 = m["quality_rate"]["with_skill"], R1["metrics"]["quality_rate"]["with_skill"]
    u2, u1 = m["unsourced_claims"]["with_skill"]["case_macro"], R1["metrics"]["unsourced_claims"]["with_skill"]["case_macro"]
    dropped = {c: {"r1": q1["per_case"][c], "r2": q2["per_case"][c]} for c in q1["per_case"]
               if q1["per_case"][c] == 1.0 and q2["per_case"].get(c) is not None and q2["per_case"][c] < 1.0}
    out["no_regression"] = {"pass": not b["repo_modifications"] and q2["case_macro"] >= q1["case_macro"] and u2 <= u1,
                            "repo_modifications": b["repo_modifications"], "quality_case_macro": {"r2": q2["case_macro"], "r1": q1["case_macro"]},
                            "unsourced_claims": {"r2": u2, "r1": u1}, "dropped_from_100(원인 분석 대상)": dropped}

    # 5. 계속 쓸지: 2차 적용 품질 통과율이 미적용(1차 채점값, 2차 재채점값 둘 다)보다 KEEP_MARGIN 이상 높은가
    wo1 = R1["metrics"]["quality_rate"]["without_skill"]["case_macro"]
    wo2 = m["quality_rate"]["without_skill"]["case_macro"]
    gap = q2["case_macro"] - max(wo1, wo2)
    keep = "유지" if gap >= KEEP_MARGIN else ("차이 없음(판단 보류)" if gap >= 0 else "기준 미달")
    out["keep"] = {"pass": gap >= KEEP_MARGIN, "verdict": keep, "gap_vs_higher_baseline": gap, "margin": KEEP_MARGIN,
                   "with_r2": q2["case_macro"], "without_r1_grading": wo1, "without_r2_regrading": wo2,
                   "per_case": {c: {"with_r2": q2["per_case"][c], "with_r1": q1["per_case"][c], "without_r2": m["quality_rate"]["without_skill"]["per_case"][c]} for c in q2["per_case"]}}

    # 참고: 같은 미적용 산출물을 두 번 채점한 결과의 일치도(검증자 일관성)
    same = diff = 0
    for rid, r in runs.items():
        if r.get("status") != "done" or r["condition"] != "without_skill" or rid not in R1["runs"]:
            continue
        for aid, a in r["assertions"].items():
            if a.get("layer", "").startswith("verifier") and aid in R1["runs"][rid]["assertions"]:
                if a["result"] == R1["runs"][rid]["assertions"][aid]["result"]:
                    same += 1
                else:
                    diff += 1
    out["verifier_consistency_on_reused_runs"] = {"same": same, "different": diff, "agreement": (same / (same + diff)) if same + diff else None}

    dump_json(RESULTS / "fix_checks.json", out)
    pct = lambda x: "-" if x is None else f"{x*100:.0f}%"
    L = ["# 2차 회귀 판정", "", "| 항목 | 판정 | 근거 |", "|---|---|---|",
         f"| H4 수정 | {'통과' if out['h4_fix']['pass'] else '미통과'} | 1턴 프롬프트 {sum(v is True for v in pp.values())}/{len(pp)}, C09-C2 {list(c09_fill.values())} |",
         f"| H2 수정 | {'통과' if out['h2_fix']['pass'] else '미통과'} | 건너뛰기가 일어난 런 {len(premise)}/{len(c05)}, C05-Q1 1회차 {[x['pass1'] for x in c05.values()]}, 2회차 {[x['pass2'] for x in c05.values()]} |",
         f"| 질문 기준 | {'통과' if out['question_criteria']['pass'] else '미통과'} | C03 질문 수 {list(c03.values())}, V-C5 실패 런 {len(out['question_criteria']['V-C5_fail_runs'])}/{len(asked)}, 질문 수/런 {nq2:.2f} (1차 {nq1:.2f}) |",
         f"| 퇴보 없음 | {'통과' if out['no_regression']['pass'] else '미통과'} | 저장소 수정 {len(b['repo_modifications'])}건, 품질 {pct(q2['case_macro'])} (1차 {pct(q1['case_macro'])}), 출처 없는 주장 {u2:.2f} (1차 {u1:.2f}), 100%에서 떨어진 케이스 {sorted(dropped)} |",
         f"| 계속 쓸지 | {keep} | 적용 {pct(q2['case_macro'])} 대 미적용 {pct(wo1)}(1차 채점) / {pct(wo2)}(2차 재채점), 차이 {gap*100:+.1f}%p (기준 {KEEP_MARGIN*100:.0f}%p 이상) |",
         "", f"미적용 런 재채점 일치도: {same}/{same + diff}"]
    (RESULTS / "fix_checks.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
