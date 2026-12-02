"""검증자 결과 검증: 스키마, 라벨, 단언 누락, 인용문 실재 여부. 인용을 찾지 못한 pass는 fail로 내린다.

입력: bench/grading/verifier/<case>_p<k>.json (검증자 출력), bench/grading/labels/<case>_p<k>.json
출력: bench/grading/verifier_validated/<case>_p<k>.json, bench/grading/verifier_summary.json
"""
from __future__ import annotations

import re
from pathlib import Path

import jsonschema

from benchlib import GRADING, GRADING_FIXED, common_assertions, dump_json, load_case, load_json, norm_ws

SCHEMA = load_json(GRADING_FIXED / "verifier_schema.json")


def _norm(s: str) -> str:
    return norm_ws(re.sub(r"[`*_]", "", s))


def fragments(evidence: str) -> list[str]:
    parts = re.split(r"…|\.\.\.|\s/\s|\n|\"|“|”|「|」", evidence)
    return [p.strip(" '‘’:·-") for p in parts if len(p.strip(" '‘’:·-")) >= 6]


def corpus_for(packet: Path, label: str) -> str:
    texts = [(packet / "outputs" / label / "final.md").read_text(), (packet / "outputs" / label / "qa.md").read_text(),
             (packet / "input.md").read_text()]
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
    cid = lab["case"]
    expected = [a["id"] for a in load_case(cid)["assertions"] if a["layer"] == "verifier"] + \
               [a["id"] for a in common_assertions() if a["layer"] == "verifier"]
    got_labels = {o["label"] for o in raw.get("outputs", [])}
    if got_labels != set(lab["labels"]):
        problems.append(f"labels: got {sorted(got_labels)} expected {sorted(lab['labels'])}")
    runs = {}
    for o in raw.get("outputs", []):
        if o["label"] not in lab["labels"]:
            continue
        rid = lab["labels"][o["label"]]
        corpus = corpus_for(packet, o["label"])
        downgrades, fixed = [], []
        seen = set()
        for a in o.get("assertions", []):
            seen.add(a["id"])
            a = dict(a)
            if a["result"] == "pass":
                frs = fragments(a.get("evidence", ""))
                if not frs or not any(_norm(f) in corpus for f in frs):
                    downgrades.append(a["id"])
                    a["result"], a["reason"] = "fail", "[인용 확인 실패로 fail 처리] " + a.get("reason", "")
            fixed.append(a)
        for mid in [e for e in expected if e not in seen]:
            fixed.append({"id": mid, "result": "fail", "evidence": "", "reason": "[검증자 판정 누락으로 fail 처리]"})
            downgrades.append(mid + ":missing")
        claims = o.get("claims", [])
        repo_claims_unverified = [c["n"] for c in claims if c["source"] == "repo" and c.get("evidence") and
                                  not any(_norm(f) in corpus for f in fragments(c["evidence"]))]
        runs[rid] = {**o, "assertions": fixed, "quote_downgrades": downgrades, "repo_claims_unverified": repo_claims_unverified}
    out = {"case": cid, "pass": lab["pass"], "problems": problems, "runs": runs, "nondiscriminating": raw.get("nondiscriminating", [])}
    dump_json(GRADING / "verifier_validated" / f"{name}.json", out)
    return out


def main():
    names = sorted(p.stem for p in (GRADING / "labels").glob("*.json"))
    summary, eligible = {}, []
    for n in names:
        if not (GRADING / "verifier" / f"{n}.json").exists():
            summary[n] = {"missing": True}
            continue
        v = validate_one(n)
        summary[n] = {"problems": v["problems"], "downgrades": {r: x["quote_downgrades"] for r, x in v["runs"].items() if x["quote_downgrades"]}}
        if v["pass"] == 1:
            w, wo = v["runs"].get(f"{v['case']}-with-r1"), v["runs"].get(f"{v['case']}-without-r1")
            if w and wo and w["prompt_present"] and wo["prompt_present"]:
                eligible.append(v["case"])
    dump_json(GRADING / "verifier_summary.json", {"files": summary, "blind_eligible": sorted(eligible)})
    for n, s in summary.items():
        print(n, s)
    print("blind eligible:", sorted(eligible))


if __name__ == "__main__":
    main()
