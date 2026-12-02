"""검증자 결과 검증: 스키마, 라벨, 적용 조건, 단언 누락, 인용문 실재 여부.

- applicable.json이 na인 단언은 검증자 판정과 관계없이 na로 둔다.
- applies·verifier_decides인 단언에 검증자가 na를 냈으면 reason에 "조건 미성립"이 있을 때만 받아들이고, 아니면 missing으로 둔다.
- 인용을 원문에서 찾지 못한 pass는 fail로 내리고 표시한다.
- 판정이 빠진 단언은 fail이 아니라 missing으로 두고, 검증자를 다시 돌릴 목록에 올린다.

입력: grading/verifier/<case>_p<k>.json, grading/labels/<case>_p<k>.json, 패킷의 applicable.json
출력: grading/verifier_validated/<case>_p<k>.json, grading/verifier_summary.json
"""
from __future__ import annotations

import re
from pathlib import Path

import jsonschema

from benchlib import GRADING, GRADING_FIXED, dump_json, load_json, norm_ws

SCHEMA = load_json(GRADING_FIXED / "verifier_schema.json")


def _norm(s: str) -> str:
    return norm_ws(re.sub(r"[`*_]", "", s))


def fragments(evidence: str) -> list[str]:
    parts = re.split(r"…|\.\.\.|\s/\s|\n|\"|“|”|「|」", evidence)
    return [p.strip(" '‘’:·-") for p in parts if len(p.strip(" '‘’:·-")) >= 6]


def corpus_for(packet: Path, label: str) -> str:
    texts = [(packet / "outputs" / label / "final.md").read_text(), (packet / "outputs" / label / "qa.md").read_text(),
             (packet / "input.md").read_text()]
    files = packet / "outputs" / label / "files"
    if files.exists():
        texts += [p.read_text(errors="ignore") for p in sorted(files.rglob("*")) if p.is_file()]
    repo = packet / "repo"
    if repo.exists():
        texts += [p.read_text(errors="ignore") for p in sorted(repo.rglob("*")) if p.is_file()]
    return _norm("\n".join(texts))


def validate_one(name: str) -> dict:
    raw = load_json(GRADING / "verifier" / f"{name}.json")
    lab = load_json(GRADING / "labels" / f"{name}.json")
    packet = Path(lab["packet"])
    problems = []
    try:
        jsonschema.validate(raw, SCHEMA)
    except jsonschema.ValidationError as e:
        problems.append(f"schema: {e.message[:200]}")
    got = {o["label"] for o in raw.get("outputs", [])}
    if got != set(lab["labels"]):
        problems.append(f"labels: got {sorted(got)} expected {sorted(lab['labels'])}")
    runs = {}
    for o in raw.get("outputs", []):
        if o["label"] not in lab["labels"]:
            continue
        rid = lab["labels"][o["label"]]
        appl = load_json(packet / "outputs" / o["label"] / "applicable.json")
        corpus = corpus_for(packet, o["label"])
        given = {a["id"]: a for a in o.get("assertions", [])}
        fixed, downgraded, missing = [], [], []
        for aid, ap in appl.items():
            a = dict(given.get(aid) or {})
            if ap == "na":
                fixed.append({"id": aid, "result": "na", "evidence": "", "reason": "applicable.json: na", "status": "mechanical_na"})
                continue
            if not a:
                missing.append(aid)
                fixed.append({"id": aid, "result": "missing", "evidence": "", "reason": "검증자 판정 누락", "status": "missing"})
                continue
            if a["result"] == "na" and "조건 미성립" not in a.get("reason", ""):
                missing.append(aid)
                a.update(result="missing", status="na_without_reason")
            elif a["result"] == "pass":
                frs = fragments(a.get("evidence", ""))
                if not frs or not any(_norm(f) in corpus for f in frs):
                    downgraded.append(aid)
                    a.update(result="fail", status="quote_not_found", reason="[인용 확인 실패로 fail 처리] " + a.get("reason", ""))
            fixed.append(a)
        claims = o.get("claims", [])
        repo_claims_unverified = [c["n"] for c in claims if c["source"] == "repo" and c.get("evidence") and
                                  not any(_norm(f) in corpus for f in fragments(c["evidence"]))]
        runs[rid] = {**o, "assertions": fixed, "quote_downgrades": downgraded, "missing": missing, "repo_claims_unverified": repo_claims_unverified}
    out = {"case": lab["case"], "pass": lab["pass"], "problems": problems, "runs": runs, "nondiscriminating": raw.get("nondiscriminating", [])}
    dump_json(GRADING / "verifier_validated" / f"{name}.json", out)
    return out


def main():
    names = sorted(p.stem for p in (GRADING / "labels").glob("*.json"))
    summary, eligible, rerun = {}, [], []
    for n in names:
        if not (GRADING / "verifier" / f"{n}.json").exists():
            summary[n] = {"missing_file": True}
            rerun.append(n)
            continue
        v = validate_one(n)
        miss = {r: x["missing"] for r, x in v["runs"].items() if x["missing"]}
        summary[n] = {"problems": v["problems"], "downgrades": {r: x["quote_downgrades"] for r, x in v["runs"].items() if x["quote_downgrades"]}, "missing": miss}
        if v["problems"] or miss:
            rerun.append(n)
        if v["pass"] == 1 and v["case"] != "C02":
            w, wo = v["runs"].get(f"{v['case']}-with-r1"), v["runs"].get(f"{v['case']}-without-r1")
            if w and wo and w["prompt_present"] and wo["prompt_present"]:
                eligible.append(v["case"])
    dump_json(GRADING / "verifier_summary.json", {"files": summary, "blind_eligible": sorted(eligible), "rerun_verifier": rerun})
    for n, s in summary.items():
        print(n, s)
    print("blind eligible:", sorted(eligible), "| rerun verifier:", rerun)


if __name__ == "__main__":
    main()
