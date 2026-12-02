"""run_matrix.json과 blind_assignment.json을 시드로 만든다 (고정 단계에서 한 번 실행해 고정).

1차는 설정 없이 36슬롯(사전 점검 3 + 다섯 웨이브)을 만든다.
2차 이후는 고정 폴더의 protocol/round_config.json "matrix" 항목으로 정한다(PREREG.md "장치 수정 5").
  precheck            먼저 돌릴 런
  wave_sizes          나머지 런의 웨이브 크기
  extra_attempt_slots 시도 한도 4를 줄 슬롯(없으면 기본 3)
  reuse               {"condition": "without_skill", "matrix": "<앞 회차 run_matrix.json, 고정 폴더 기준 상대 경로>", "label": "r1"}
                      그 조건의 슬롯은 앞 회차 것을 그대로 가져오고 실행 순서에 넣지 않는다(웨이브 -1).
"""
from benchlib import FIXED, GRADING_FIXED, PROTOCOL, SEED, case_dirs, dump_json, load_case, load_json, seeded

CFG = (load_json(PROTOCOL / "round_config.json", {}) or {}).get("matrix")
PRECHECK = CFG["precheck"] if CFG else ["C01-with-r1", "C01-without-r1", "C09-with-r1"]
WAVE_SIZES = CFG["wave_sizes"] if CFG else [7, 7, 7, 6, 6]
REUSE = (CFG or {}).get("reuse")


def main():
    reused = {}
    if REUSE:
        prev = load_json((FIXED / REUSE["matrix"]).resolve())
        reused = {s["run_id"]: s for s in prev["slots"] if s["condition"] == REUSE["condition"]}
    slots = []
    for cid in case_dirs():
        c = load_case(cid)
        for cond, key in (("with", "with_skill"), ("without", "without_skill")):
            for r in range(1, c["runs"][key] + 1):
                rid = f"{cid}-{cond}-r{r}"
                if REUSE and key == REUSE["condition"]:
                    assert rid in reused, f"가져올 슬롯이 앞 회차에 없음: {rid}"
                    slots.append({k: v for k, v in reused[rid].items() if k != "wave"} | {"wave": -1, "reused_from": REUSE["label"]})
                    continue
                slots.append(dict(run_id=rid, case=cid, condition=key, rep=r, token=seeded(rid)[:6],
                                  repo=c["repo"], policy=c["policy"], question_convention=c["question_convention"]))
    new = [s for s in slots if "reused_from" not in s]
    if not CFG:
        assert len(slots) == 36, len(slots)
    assert len({s["token"] for s in slots}) == len(slots), "작업공간 토큰이 겹침"
    assert all(p in {s["run_id"] for s in new} for p in PRECHECK), "사전 점검 런이 새로 돌릴 슬롯에 없음"
    rest = sorted([s for s in new if s["run_id"] not in PRECHECK], key=lambda s: seeded("order", s["run_id"]))
    for s in new:
        if s["run_id"] in PRECHECK:
            s["wave"] = 0
    i = 0
    for w, n in enumerate(WAVE_SIZES, start=1):
        for s in rest[i:i + n]:
            s["wave"] = w
        i += n
    assert i == len(rest), f"웨이브 크기 합({sum(WAVE_SIZES)})이 남은 런 수({len(rest)})와 다름"
    order = PRECHECK + [s["run_id"] for s in rest]
    out = {"seed": SEED, "precheck": PRECHECK, "launch_order": order, "wave_sizes": [len(PRECHECK)] + WAVE_SIZES, "slots": slots}
    if CFG:
        out["extra_attempt_slots"] = CFG.get("extra_attempt_slots", [])
        out["reused"] = {"label": REUSE["label"], "condition": REUSE["condition"], "runs": sorted(reused)} if REUSE else None
    dump_json(FIXED / "run_matrix.json", out)
    assign = {cid: {"A": "with_skill" if int(seeded("blind", cid), 16) % 2 == 0 else "without_skill"} for cid in case_dirs()}
    for v in assign.values():
        v["B"] = "without_skill" if v["A"] == "with_skill" else "with_skill"
    assign["C02"]["excluded"] = "작업을 특정할 수 없는 케이스라 비교할 프롬프트가 없어야 함(계획서: 블라인드 비교 최대 11회)"
    dump_json(GRADING_FIXED / "blind_assignment.json", {"seed": SEED, "rule": "sha256(seed:blind:case) 짝수면 A=with_skill", "with_skill_run": "r1", "cases": assign})
    print("slots", len(slots), "new", len(new), "waves", [sum(1 for s in new if s["wave"] == w) for w in range(len(WAVE_SIZES) + 1)])
    print("blind A=with:", sum(1 for v in assign.values() if v["A"] == "with_skill" and not v.get("excluded")), "/ 11")


if __name__ == "__main__":
    main()
