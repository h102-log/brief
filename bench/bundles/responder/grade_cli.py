"""검증자·블라인드 비교를 claude -p로 돌린다 (PREREG.md "장치 수정 3").

작업 디렉터리 = 패킷 폴더, 도구 = Read·Glob·Grep, 스킬 끔, 구조화 출력(--json-schema). 파일은 쓰지 않는다.

  python3 grade_cli.py verifier [--names C01_p1,C05_p2] [--jobs 4]
  python3 grade_cli.py blind    [--cases C01,C03]       [--jobs 4]
"""
from __future__ import annotations

import argparse
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchlib import GRADING, GRADING_FIXED, SEED, dump_json, load_json
from run_cli import cli_call

TOOLS = "Read,Glob,Grep"
LOCK = threading.Lock()


def record_cost(kind: str, name: str, cost: float, tries: int, ok: bool):
    with LOCK:
        p = GRADING / "costs.json"
        d = load_json(p, {}) or {}
        d.setdefault(kind, {})[name] = {"cost_usd": cost, "tries": tries, "ok": ok}
        dump_json(p, d)
        print(f"{time.strftime('%H:%M:%S')} {kind} {name}: ok={ok} tries={tries} cost={cost:.4f}", flush=True)


def call_with_retry(kind: str, name: str, cwd: Path, prompt: str, schema: dict) -> dict | None:
    (GRADING / "calls").mkdir(parents=True, exist_ok=True)
    total = 0.0
    for t in (1, 2):
        sid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{SEED}:{kind}:{name}:try{t}:{time.time_ns()}"))
        r = cli_call(cwd, prompt, sid, False, TOOLS, GRADING / "calls" / f"{kind}_{name}_try{t}", schema)
        total += r.get("total_cost_usd") or 0.0
        so = r.get("structured_output")
        if not r["is_error"] and isinstance(so, dict):
            record_cost(kind, name, total, t, True)
            return so
    record_cost(kind, name, total, 2, False)
    return None


def run_verifier(name: str) -> str:
    lab = load_json(GRADING / "labels" / f"{name}.json")
    packet = Path(lab["packet"])
    prompt = (GRADING_FIXED / "verifier_instructions.md").read_text() + (
        "\n\n[실행 메모]\n"
        f"- 패킷 폴더는 현재 작업 디렉터리({packet})입니다. 이 폴더 밖의 파일은 읽지 마세요.\n"
        f"- 산출물 라벨은 {', '.join(sorted(lab['labels']))}입니다. 라벨마다 outputs 항목을 하나씩 내세요.\n"
        "- 파일로 저장하지 말고, 지정된 스키마의 구조화 출력으로만 답하세요.\n"
        f"- case에는 \"{lab['case']}\", pass에는 {lab['pass']}를 쓰세요.\n")
    so = call_with_retry("verifier", name, packet, prompt, load_json(GRADING_FIXED / "verifier_schema.json"))
    if so is None:
        return f"{name}: 실패"
    dump_json(GRADING / "verifier" / f"{name}.json", so)
    return f"{name}: 저장"


def run_blind(cid: str) -> str:
    pk = load_json(GRADING / "blind_packets.json")[cid]
    packet = Path(pk["packet"])
    prompt = (packet / "instructions.md").read_text() + (
        "\n\n[실행 메모]\n"
        f"- 자료는 현재 작업 디렉터리({packet})에 있습니다: input.md(사용자 지시), intent.md(의도 시트), qa_A.md·qa_B.md(각 쪽의 질문과 사용자 답), "
        "prompt_A.md·prompt_B.md(비교할 프롬프트), repo/(저장소 사본, 있을 때만). 이 폴더 밖의 파일은 읽지 마세요.\n"
        "- 파일로 저장하지 말고, 지정된 스키마의 구조화 출력으로만 답하세요. 항목 네 개(omission_distortion, fabrication, undecided_kept, context_sufficiency)를 모두 내세요.\n"
        f"- case에는 \"{cid}\"를 쓰세요.\n")
    so = call_with_retry("blind", cid, packet, prompt, load_json(GRADING_FIXED / "blind_schema.json"))
    if so is None:
        return f"{cid}: 실패"
    dump_json(GRADING / "blind" / f"{cid}.json", so)
    return f"{cid}: 저장"


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("verifier"); p.add_argument("--names"); p.add_argument("--jobs", type=int, default=4)
    p = sp.add_parser("blind"); p.add_argument("--cases"); p.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "verifier":
        names = a.names.split(",") if a.names else sorted(p.stem for p in (GRADING / "labels").glob("*.json"))
        fn = run_verifier
    else:
        names = a.cases.split(",") if a.cases else sorted(load_json(GRADING / "blind_packets.json"))
        fn = run_blind
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for res in ex.map(fn, names):
            print("RESULT", res, flush=True)


if __name__ == "__main__":
    main()
