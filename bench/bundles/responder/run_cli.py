"""claude -p 실행기 (3단계 사전 점검에서 확정한 실행 장치. PREREG.md "장치 수정 1" 참조).

런마다 작업공간을 작업 디렉터리로 하는 claude -p 세션을 시작하고(--session-id), 응답은 같은 세션에 이어 보낸다(--resume).
스킬은 끄고(--disable-slash-commands), 도구는 Bash·Read·Write·Edit·Glob·Grep만 준다. 분류 에이전트와 응답 에이전트(S·I)는
고정 지시문(protocol/turn_classification.md, responder_agent.md)과 스키마로 도구 없이 같은 모델에서 돌린다.

  python3 run_cli.py drive <run_id> [<run_id> ...] [--jobs N]
  python3 run_cli.py classify-test <message_file>      분류 에이전트만 한 번 돌려 보기
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchlib import PROTOCOL, SEED, WS_ROOT, max_attempts, dump_json, load_case, load_json, run_dir, run_state, save_run_state

TOOLS_RUN = "Bash,Read,Write,Edit,Glob,Grep"
MODEL = "opus"
TIMEOUT = 1800
AUX_CWD = WS_ROOT / "_aux"
HERE = Path(__file__).resolve().parent
LOCK = threading.Lock()


def log(rid: str, msg: str):
    line = f"{time.strftime('%H:%M:%S')} {rid} {msg}"
    with LOCK:
        print(line, flush=True)
        with open(run_dir(rid) / "driver.log", "a") as f:
            f.write(line + "\n")


def cli_call(cwd: Path, prompt: str, sid: str, resume: bool, tools: str, out_base: Path, schema: dict | None = None) -> dict:
    args = ["claude", "-p"] + (["--resume", sid] if resume else ["--session-id", sid]) + \
           ["--model", MODEL, "--output-format", "stream-json", "--verbose", "--disable-slash-commands", "--tools", tools]
    if tools:  # 장치 수정 2: 비대화형 모드의 권한 거부를 없앤다(저장소 수정 여부는 체크섬 관문이 잰다)
        args += ["--allowedTools", tools]
    if schema:
        args += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
    args += ["--permission-mode", "acceptEdits", prompt]
    t0 = time.time()
    with open(f"{out_base}.jsonl", "w") as fo, open(f"{out_base}.err", "w") as fe:
        try:
            p = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe, timeout=TIMEOUT)
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
    init, result = {}, {}
    for line in Path(f"{out_base}.jsonl").read_text().splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d.get("type") == "system" and d.get("subtype") == "init":
            init = d
        if d.get("type") == "result":
            result = d
    out = {"exit": code, "wall_s": round(time.time() - t0, 1), "session_id": result.get("session_id") or sid,
           "is_error": result.get("is_error", True), "subtype": result.get("subtype"), "result": result.get("result"),
           "structured_output": result.get("structured_output"), "total_cost_usd": result.get("total_cost_usd"),
           "duration_ms": result.get("duration_ms"), "num_turns": result.get("num_turns"),
           "permission_denials": result.get("permission_denials"), "usage": result.get("usage"),
           "init_tools": init.get("tools"), "init_skills": init.get("skills"), "init_cwd": init.get("cwd"), "init_model": init.get("model")}
    dump_json(Path(f"{out_base}.result.json"), out)
    return out


def runctl(*args) -> dict:
    p = subprocess.run([sys.executable, str(HERE / "runctl.py"), *map(str, args)], capture_output=True, text=True, cwd=HERE)
    if p.returncode != 0:
        raise RuntimeError(f"runctl {args[0]} 실패: {p.stderr.strip()[:500]} {p.stdout.strip()[:300]}")
    txt = p.stdout.strip()
    for cand in (txt, (txt.splitlines() or [""])[0]):
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    return {"raw": txt}


def section(md: Path, title: str) -> str:
    text = md.read_text()
    i = text.index(title)
    return text[i + len(title):].strip()


def aux_call(rid: str, name: str, prompt: str, schema: dict) -> dict:
    AUX_CWD.mkdir(parents=True, exist_ok=True)
    for attempt in (1, 2):
        sid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{SEED}:{rid}:{name}:try{attempt}:{time.time_ns()}"))
        r = cli_call(AUX_CWD, prompt, sid, False, "", run_dir(rid) / f"{name}_try{attempt}", schema)
        so = r.get("structured_output")
        if not r["is_error"] and isinstance(so, dict):
            return {"output": so, "cost": r.get("total_cost_usd") or 0.0, "try": attempt}
        log(rid, f"{name} 시도 {attempt} 실패: {r.get('subtype')} {str(r.get('result'))[:120]}")
    raise RuntimeError(f"{name} 두 번 실패")


def classify_with_agent(rid: str, turn: int, cinfo: dict) -> Path:
    instr = section(PROTOCOL / "turn_classification.md", "## 분류 에이전트 지시문")
    msg = Path(cinfo["message_file"]).read_text()
    asks = "\n\n".join(f"[질문 파일 {Path(p).name}]\n{Path(p).read_text()}" for p in cinfo.get("ask_files", []))
    prompt = f"{instr}\n\n[에이전트의 마지막 메시지]\n{msg}\n" + (f"\n{asks}\n" if asks else "")
    schema = load_json(PROTOCOL / "classifier_schema.json")
    r = aux_call(rid, f"classifier_turn{turn}", prompt, schema)
    path = run_dir(rid) / f"turn{turn}.classifier.raw.json"
    dump_json(path, r["output"])
    st = run_state(rid)
    st["aux_cost"] = round(st.get("aux_cost", 0.0) + r["cost"], 6)
    save_run_state(rid, st)
    return path


def respond_with_agent(rid: str, turn: int, policy: str) -> Path:
    q = runctl("questions", rid, "--turn", turn)
    case = load_case(run_state(rid)["case"])
    prompt = (PROTOCOL / "responder_agent.md").read_text() + f"\n\n[정책]\n{policy}\n\n[라운드]\n{q['round']}\n\n[질문 목록]\n" + \
        json.dumps(q["questions"], ensure_ascii=False, indent=1) + (f"\n\n[의도 시트]\n{case['intent_text']}" if policy == "I" else "")
    schema = load_json(PROTOCOL / "responder_schema.json")
    r = aux_call(rid, f"responder_round{q['round']}", prompt, schema)
    path = run_dir(rid) / f"responder_round{q['round']}.items.json"
    dump_json(path, r["output"])
    st = run_state(rid)
    st["aux_cost"] = round(st.get("aux_cost", 0.0) + r["cost"], 6)
    save_run_state(rid, st)
    return path


def run_turn(rid: str, prompt: str, resume: bool):
    st = run_state(rid)
    n = len(st.get("cli_calls", [])) + 1
    if not resume:
        st["session_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{SEED}:{rid}:a{st['attempt']}"))
        save_run_state(rid, st)
    r = cli_call(Path(st["ws"]), prompt, st["session_id"], resume, TOOLS_RUN, run_dir(rid) / f"cli_turn{n}")
    st = run_state(rid)
    st.setdefault("cli_calls", []).append({"turn": n, "exit": r["exit"], "is_error": r["is_error"], "subtype": r["subtype"],
                                           "cost": r["total_cost_usd"], "wall_s": r["wall_s"], "denials": r["permission_denials"],
                                           "init_tools": r["init_tools"], "init_skills": r["init_skills"], "init_cwd": r["init_cwd"]})
    st["run_cost"] = round(sum(c["cost"] or 0 for c in st["cli_calls"]), 6)
    save_run_state(rid, st)
    log(rid, f"턴 {n} 끝: exit={r['exit']} error={r['is_error']} cost={r['total_cost_usd']} {r['wall_s']}s")
    return r


def device_stop(rid: str, reasons: list[str]):
    st = run_state(rid)
    st.update({"status": "device_problem", "device": reasons})
    save_run_state(rid, st)


def drive_one(rid: str) -> str:
    try:
        if not run_state(rid):
            runctl("prepare", rid)
        while True:
            st = run_state(rid)
            if st["status"] == "done":
                return f"{rid}: done ({st['final_class']}, 라운드 {st['rounds']}, 비용 {st.get('run_cost')}+{st.get('aux_cost', 0)})"
            if st["status"] == "device_problem":
                if st["attempt"] >= max_attempts(rid):
                    return f"{rid}: 장치 실패 {st.get('device')}"
                log(rid, f"장치 문제 → 재실행: {st.get('device')}")
                runctl("prepare", rid, "--rerun", "; ".join(st.get("device", []))[:300])
                continue
            if st["status"] == "prepared":
                r = run_turn(rid, Path(run_dir(rid) / "request.txt").read_text(), False)
            elif st["status"].startswith("answered_"):
                k = int(st["status"].split("_")[1])
                msg = load_json(run_dir(rid) / f"answer_round{k}.json")["message"]
                r = run_turn(rid, msg, True)
            else:
                return f"{rid}: 알 수 없는 상태 {st['status']}"
            if r["exit"] != 0 or r["is_error"]:
                c = runctl("capture", rid, "--agent", run_state(rid)["session_id"]) if Path(run_dir(rid) / "cli_turn1.jsonl").exists() else {}
                device_stop(rid, [f"cli:exit={r['exit']},error={r['is_error']},subtype={r['subtype']}"] + c.get("device_problems", []))
                continue
            c = runctl("capture", rid, "--agent", r["session_id"])
            if c.get("device_problems"):
                device_stop(rid, c["device_problems"])
                continue
            k = runctl("classify", rid)
            if k["class"] == "PENDING":
                path = classify_with_agent(rid, k["turn"], k["classifier_input"])
                k = runctl("resolve", rid, "--turn", k["turn"], "--result", path)
                log(rid, f"분류 에이전트 → {k['class']}")
            else:
                log(rid, f"분류 → {k['class']}")
            if k["needs_answer"]:
                pol = run_state(rid)["policy"]
                if pol in ("S", "I"):
                    items = respond_with_agent(rid, k["turn"], pol)
                    a = runctl("respond", rid, "--turn", k["turn"], "--items", items)
                else:
                    a = runctl("respond", rid, "--turn", k["turn"])
                log(rid, f"응답 라운드 {a['round']}: {a['message'][:100]!r}")
                continue
            f = runctl("finalize", rid)
            log(rid, f"종료: {f.get('status')} {f.get('final_class')}")
    except Exception as e:  # 러너 오류는 멈추고 사람에게 보고
        log(rid, f"러너 오류: {e}")
        return f"{rid}: 러너 오류 {e}"


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("drive"); p.add_argument("run_ids", nargs="+"); p.add_argument("--jobs", type=int, default=4)
    p = sp.add_parser("classify-test"); p.add_argument("message_file")
    a = ap.parse_args()
    if a.cmd == "drive":
        with ThreadPoolExecutor(max_workers=a.jobs) as ex:
            for res in ex.map(drive_one, a.run_ids):
                print("RESULT", res, flush=True)
    else:
        instr = section(PROTOCOL / "turn_classification.md", "## 분류 에이전트 지시문")
        AUX_CWD.mkdir(parents=True, exist_ok=True)
        r = cli_call(AUX_CWD, f"{instr}\n\n[에이전트의 마지막 메시지]\n{Path(a.message_file).read_text()}", str(uuid.uuid4()), False, "",
                     AUX_CWD / "classify_test", load_json(PROTOCOL / "classifier_schema.json"))
        print(json.dumps({k: r[k] for k in ("is_error", "structured_output", "total_cost_usd", "init_tools")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
