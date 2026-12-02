"""run_matrix.json과 blind_assignment.json을 시드로 만든다 (1단계에서 한 번 실행해 고정)."""
from benchlib import FIXED, GRADING_FIXED, SEED, case_dirs, dump_json, load_case, seeded

PRECHECK = ["C01-with-r1", "C01-without-r1", "C09-with-r1"]
WAVE_SIZES = [7, 7, 7, 6, 6]


def main():
    slots = []
    for cid in case_dirs():
        c = load_case(cid)
        for cond, key in (("with", "with_skill"), ("without", "without_skill")):
            for r in range(1, c["runs"][key] + 1):
                rid = f"{cid}-{cond}-r{r}"
                slots.append(dict(run_id=rid, case=cid, condition=key, rep=r, token=seeded(rid)[:6],
                                  repo=c["repo"], policy=c["policy"], question_convention=c["question_convention"]))
    assert len(slots) == 36, len(slots)
    assert len({s["token"] for s in slots}) == 36
    rest = sorted([s for s in slots if s["run_id"] not in PRECHECK], key=lambda s: seeded("order", s["run_id"]))
    for s in slots:
        if s["run_id"] in PRECHECK:
            s["wave"] = 0
    i = 0
    for w, n in enumerate(WAVE_SIZES, start=1):
        for s in rest[i:i + n]:
            s["wave"] = w
        i += n
    assert i == len(rest) == 33
    order = PRECHECK + [s["run_id"] for s in rest]
    dump_json(FIXED / "run_matrix.json", {"seed": SEED, "precheck": PRECHECK, "launch_order": order,
                                          "wave_sizes": [3] + WAVE_SIZES, "slots": slots})
    assign = {cid: {"A": "with_skill" if int(seeded("blind", cid), 16) % 2 == 0 else "without_skill"} for cid in case_dirs()}
    for v in assign.values():
        v["B"] = "without_skill" if v["A"] == "with_skill" else "with_skill"
    assign["C02"]["excluded"] = "작업을 특정할 수 없는 케이스라 비교할 프롬프트가 없어야 함(계획서: 블라인드 비교 최대 11회)"
    dump_json(GRADING_FIXED / "blind_assignment.json", {"seed": SEED, "rule": "sha256(seed:blind:case) 짝수면 A=with_skill", "with_skill_run": "r1", "cases": assign})
    print("slots", len(slots), "waves", [sum(1 for s in slots if s["wave"] == w) for w in range(6)])
    print("blind A=with:", sum(1 for v in assign.values() if v["A"] == "with_skill" and not v.get("excluded")), "/ 11")


if __name__ == "__main__":
    main()
