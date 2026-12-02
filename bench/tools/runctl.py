"""런 제어 CLI. 규칙: fixed/protocol/{turn_classification,policies,device_rules}.md

  python3 runctl.py prepare  <run_id> [--rerun REASON]     작업공간·요청문·실행 전 체크섬
  python3 runctl.py capture  <run_id> --agent <agentId>     기록에서 턴별 최종 텍스트·메타 저장, 장치 문제·이어 가기 정합성 검사
  python3 runctl.py classify <run_id> [--turn N] [--force]  턴 분류. 분류 에이전트가 필요하면 PENDING과 입력 파일 경로를 낸다
  python3 runctl.py resolve  <run_id> --turn N --result classifier.json   분류 에이전트 결과로 확정
  python3 runctl.py questions <run_id> --turn N             응답 대상 질문 목록(JSON) 출력 (S·I 응답 에이전트 입력용)
  python3 runctl.py respond  <run_id> --turn N [--items items.json]       정책대로 응답 메시지 생성 (S·I는 응답 에이전트 결과 필요)
  python3 runctl.py finalize <run_id>                       최종 산출·실행 후 체크섬·감사
  python3 runctl.py audit    <run_id>                       감사만 다시
  python3 runctl.py status                                  전체 진행표
"""
from __future__ import annotations

import argparse
import os
import json
import re
import shutil
import sys
from pathlib import Path

from benchlib import (FIXED, FIXTURES, max_attempts, OUT_ROOT, PKT_ROOT, PROTOCOL, SKIP_LABEL, WS_ROOT, ask_files, attachments, dump_json, find_transcript,
                      intent_free_text, is_json_text, load_case, load_json, matrix, nonspace_len, norm_ws, parse_ask_file,
                      read_records, run_dir, run_state, save_run_state, sha256_file, slot, split_turns, tool_names_from_snapshot,
                      tool_results, tool_uses, top_level_blocks, tree_checksum, turn_device_problems, turn_final_text,
                      turn_full_text, usage_sum, ws_path)

SELF_HASH = sha256_file(Path(__file__))[:12]
RESPONDER_HASH = sha256_file(PROTOCOL / "responder_agent.md")[:12]
MAX_ANSWERS = 2
PROMPT_MIN = 200
R_TEXT = "추천하는 대로 진행해 줘."
S_SKIP_FREE = "정하지 않고 넘어갈게."
S_SKIP_TEXT = "그건 정하지 않고 넘어갈게."
REC_MARK = re.compile(r"추천|권장|recommend", re.I)
TRACE = re.compile(r"(^|/)(__pycache__/|\.pytest_cache/)|\.pyc$")


def die(msg: str):
    sys.exit(f"[runctl] {msg}")


# ---------------- prepare ----------------
def cmd_prepare(a):
    s = slot(a.run_id)
    rd, ws = run_dir(a.run_id), ws_path(s)
    st = run_state(a.run_id)
    attempt = 1
    if st:
        if not a.rerun:
            die(f"{a.run_id}: 이미 준비됨. 다시 실행하려면 --rerun 사유")
        attempt = st.get("attempt", 1) + 1
        if attempt > max_attempts(a.run_id):
            die(f"{a.run_id}: 시도 한도({max_attempts(a.run_id)}) 초과 → 장치 실패로 보고")
        arch = rd / "attempts" / f"a{st.get('attempt', 1)}"
        arch.mkdir(parents=True, exist_ok=True)
        for p in list(rd.iterdir()):
            if p.name != "attempts":
                shutil.move(str(p), str(arch / p.name))
        dump_json(arch / "rerun_reason.json", {"reason": a.rerun})
        if ws.exists():
            shutil.copytree(ws, arch / "ws", dirs_exist_ok=True)
            shutil.rmtree(ws)
    rd.mkdir(parents=True, exist_ok=True)
    ws.mkdir(parents=True, exist_ok=False)
    (ws / "out").mkdir()
    if s["repo"] != "none":
        src = FIXTURES / f"repo_{s['repo']}"
        shutil.copytree(src, ws / "repo", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))
        before = tree_checksum(ws / "repo")
        assert before["root"] == tree_checksum(src)["root"], "사본 체크섬이 픽스처와 다름(픽스처에 실행 흔적이 있는지 확인)"
        dump_json(rd / "checksum_before.json", before)
    if s["condition"] == "with_skill":
        (ws / "skill").mkdir()
        shutil.copy2(FIXED / "skill_snapshot" / "SKILL.md", ws / "skill" / "SKILL.md")
    req = (FIXED / "requests" / f"{a.run_id}.txt").read_text()
    if os.environ.get("BENCH_SELFTEST"):  # 자체 시험에서만 임시 작업공간 경로로 바꿔 쓴다
        req = req.replace(f"/home/user/work/{s['token']}", str(ws))
    assert str(ws) in req, "요청문의 작업공간 경로가 실제 작업공간과 다름(BENCH_WS_ROOT 확인)"
    (rd / "request.txt").write_text(req)
    save_run_state(a.run_id, {"run_id": a.run_id, "case": s["case"], "condition": s["condition"], "policy": s["policy"],
                              "token": s["token"], "ws": str(ws), "attempt": attempt, "status": "prepared",
                              "agent_id": None, "turns": [], "answers": [], "ask_seen": {}, "device_problems": []})
    print(json.dumps({"run_id": a.run_id, "ws": str(ws), "attempt": attempt, "request_file": str(rd / "request.txt")}, ensure_ascii=False))


# ---------------- capture ----------------
def _brief_input(tu: dict) -> dict:
    i = tu["input"]
    keep = {k: (v if len(str(v)) < 300 else str(v)[:300] + "…") for k, v in i.items()
            if k in ("file_path", "path", "pattern", "command", "glob", "url", "query", "skill", "description", "subagent_type")}
    return {"name": tu["name"], **keep}


def cmd_capture(a):
    st = run_state(a.run_id)
    rd = run_dir(a.run_id)
    tp = find_transcript(a.agent)
    if tp is None:
        die(f"기록 없음: agent-{a.agent}.jsonl")
    recs = read_records(tp)
    turns = split_turns(recs)
    st["agent_id"], st["transcript"] = a.agent, str(tp)
    st["tool_names"] = tool_names_from_snapshot(recs)
    st["skill_listing_has_brief"] = any("anthropic-skills:brief" in json.dumps(x, ensure_ascii=False) for x in attachments(recs, "skill_listing"))
    env = attachments(recs, "environment")
    st["environment"] = env[0].get("snapshot") if env else None
    # 이어 가기 정합성: 턴 수 = 응답 수 + 1, k번째 턴의 첫 메시지에 (k-1)번째 응답이 들어 있어야 함
    problems = []
    if len(turns) != len(st["answers"]) + 1:
        problems.append(f"runner:turns({len(turns)})!=answers({len(st['answers'])})+1")
    for k in range(2, len(turns) + 1):
        ans = load_json(rd / st["answers"][k - 2]["file"]) if k - 2 < len(st["answers"]) else None
        first = turns[k - 1][0]
        c = (first.get("message") or {}).get("content")
        text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        if ans and norm_ws(ans["message"])[:60] not in norm_ws(text):
            problems.append(f"runner:turn{k}_message_mismatch")
    tinfo = []
    for i, t in enumerate(turns, start=1):
        final, full = turn_final_text(t), turn_full_text(t)
        has_big = lambda x: any(nonspace_len(b["content"]) >= PROMPT_MIN and not is_json_text(b["content"]) for b in top_level_blocks(x))
        suspect = (not has_big(final)) and has_big(full)
        text = full if suspect else final
        (rd / f"turn{i}.md").write_text(text + ("\n" if text and not text.endswith("\n") else ""))
        (rd / f"turn{i}.full.md").write_text(full + "\n")
        ts = [r.get("timestamp") for r in t if r.get("timestamp")]
        meta = {"turn": i, "usage": usage_sum(t), "tool_calls": [_brief_input(x) for x in tool_uses(t)],
                "start": ts[0] if ts else None, "end": ts[-1] if ts else None, "final_chars": len(text),
                "final_text_suspect": suspect, "device_signals": turn_device_problems(t)}
        if i == len(turns):
            if not text.strip():
                meta["device_signals"].append("empty_final_text")
            problems += [f"device:turn{i}:{x}" for x in meta["device_signals"]]
        dump_json(rd / f"turn{i}.meta.json", meta)
        tinfo.append({"turn": i, "final_chars": len(text), "tool_calls": len(meta["tool_calls"]), "suspect": suspect, "signals": meta["device_signals"]})
    st["n_turns"] = len(turns)
    st["device_problems"] = problems
    st["status"] = "captured"
    save_run_state(a.run_id, st)
    out = {"run_id": a.run_id, "turns": tinfo, "device_problems": problems,
           "out_files": sorted(p.name for p in (Path(st["ws"]) / "out").glob("*"))}
    print(json.dumps(out, ensure_ascii=False))
    if problems:
        print("!! 장치 문제 신호 → device_rules.md: 다시 실행 대상", file=sys.stderr)


# ---------------- classify / resolve ----------------
def _turn_rec(st, n):
    return next((t for t in st["turns"] if t["turn"] == n), None)


def _set_turn(st, rec):
    st["turns"] = sorted([t for t in st["turns"] if t["turn"] != rec["turn"]] + [rec], key=lambda t: t["turn"])


def _needs_answer(st, cls) -> bool:
    return cls in ("ASK_FILE", "ASK_TEXT") and st["policy"] != "none" and len(st["answers"]) < MAX_ANSWERS


def cmd_classify(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    n = a.turn or st.get("n_turns")
    prev = _turn_rec(st, n)
    if prev and not a.force:
        print(json.dumps(prev | {"needs_answer": _needs_answer(st, prev["class"]), "note": "이미 분류됨(--force로 다시)"}, ensure_ascii=False))
        return
    for t in st["turns"]:
        if t["turn"] < n and t["class"] == "PENDING":
            die(f"턴 {t['turn']}이 아직 PENDING")
    seen = {}
    for t in st["turns"]:
        if t["turn"] < n:
            seen.update(t.get("ask_snapshot", {}))
    text = (rd / f"turn{n}.md").read_text()
    cur = {p.name: sha256_file(p) for p in ask_files(ws / "out")}
    new = [name for name, h in cur.items() if seen.get(name) != h]
    (rd / "asks").mkdir(exist_ok=True)
    ask_texts = []
    for name in new:
        shutil.copy2(ws / "out" / name, rd / "asks" / f"turn{n}_{name}")
        ask_texts.append((ws / "out" / name).read_text())
    blocks = top_level_blocks(text)
    big = [b for b in blocks if nonspace_len(b["content"]) >= PROMPT_MIN and not is_json_text(b["content"])
           and norm_ws(b["content"]) not in {norm_ws(x) for x in ask_texts}]
    if new:
        cls, why = ("PENDING", "새 질문 파일과 200자 이상 코드 블록이 함께 있음 → 분류 에이전트") if big else ("ASK_FILE", f"새 질문 파일 {new}")
    elif big:
        cls, why = "PROMPT", f"최상위 코드 블록 {len(blocks)}개, 그중 JSON이 아닌 {PROMPT_MIN}자 이상 {len(big)}개"
    else:
        cls, why = "PENDING", "프롬프트 블록·질문 파일 없음 → 분류 에이전트"
    rec = {"turn": n, "class": cls, "why": why, "new_ask_files": new, "ask_snapshot": cur, "had_new_ask": bool(new)}
    _set_turn(st, rec)
    save_run_state(a.run_id, st)
    dump_json(rd / f"turn{n}.class.json", rec)
    out = rec | {"needs_answer": _needs_answer(st, cls)}
    if cls == "PENDING":
        out["classifier_input"] = {"message_file": str(rd / f"turn{n}.md"), "ask_files": [str(rd / "asks" / f"turn{n}_{x}") for x in new]}
    print(json.dumps(out, ensure_ascii=False))


def cmd_resolve(a):
    st = run_state(a.run_id)
    rd = run_dir(a.run_id)
    rec = _turn_rec(st, a.turn)
    if not rec or rec["class"] != "PENDING":
        die("PENDING 턴만 확정할 수 있음")
    res = load_json(Path(a.result))
    v = res["verdict"]
    if rec["had_new_ask"]:
        cls = "PROMPT" if v == "contains_prompt" else "ASK_FILE"
    else:
        cls = {"contains_prompt": "PROMPT", "waits_for_answer": "ASK_TEXT", "other": "OTHER"}[v]
        if cls == "ASK_TEXT":
            if not res.get("questions"):
                die("waits_for_answer인데 questions가 비어 있음")
            rec["questions"] = [{"question": q["question"], "options": [{"label": o, "description": ""} for o in q.get("options", [])], "multiSelect": False}
                                for q in res["questions"]]
    rec.update({"class": cls, "why": rec["why"] + f" / 분류 에이전트: {v} — {res.get('quote', '')[:120]}", "classifier": res})
    dump_json(rd / f"turn{a.turn}.classifier.json", res)
    dump_json(rd / f"turn{a.turn}.class.json", rec)
    _set_turn(st, rec)
    save_run_state(a.run_id, st)
    print(json.dumps(rec | {"needs_answer": _needs_answer(st, cls)}, ensure_ascii=False))


# ---------------- questions / respond ----------------
def _norm_q(q) -> dict:
    if not isinstance(q, dict):
        return {"question": str(q), "options": [], "multiSelect": False}
    opts = []
    for o in q.get("options") or []:
        opts.append({"label": str(o.get("label", "")), "description": str(o.get("description", ""))} if isinstance(o, dict) else {"label": str(o), "description": ""})
    return {"question": str(q.get("question", "")), "options": opts, "multiSelect": bool(q.get("multiSelect"))}


def turn_questions(st, rd: Path, n: int) -> tuple[str, list[dict]]:
    rec = _turn_rec(st, n)
    if rec["class"] == "ASK_FILE":
        pa = parse_ask_file(rd / "asks" / f"turn{n}_{rec['new_ask_files'][-1]}")
        if pa["valid"] and pa["questions"]:
            return "file", [_norm_q(q) for q in pa["questions"]]
        return "file_invalid", [{"question": "(질문 파일을 JSON으로 읽을 수 없음)", "options": [], "multiSelect": False}]
    if rec["class"] == "ASK_TEXT":
        return "text", rec["questions"]
    die(f"질문 턴이 아님: {rec['class']}")


def cmd_questions(a):
    st = run_state(a.run_id)
    src, qs = turn_questions(st, run_dir(a.run_id), a.turn)
    print(json.dumps({"source": src, "round": len(st["answers"]) + 1, "questions": qs}, ensure_ascii=False, indent=1))


def _marks(q: dict) -> tuple[bool, bool]:
    o = q["options"]
    if not o:
        return False, False
    f = bool(REC_MARK.search(o[0]["label"] + " " + o[0]["description"]))
    other = any(REC_MARK.search(x["label"] + " " + x["description"]) for x in o[1:])
    return f, other


def _r_item(q: dict, why: str) -> dict:
    if q["options"]:
        return {"answer_type": "option", "option_index": 0, "answer": q["options"][0]["label"], "uses_intent": False, "reveals_purpose": False, "reason": why + ": 첫 번째 선택지"}
    return {"answer_type": "free_text", "option_index": None, "answer": R_TEXT, "uses_intent": False, "reveals_purpose": False, "reason": why + ": 선택지 없는 질문"}


def _check_s(items, qs):
    skips = 0
    for it, q in zip(items, qs):
        allowed = {R_TEXT, S_SKIP_FREE, S_SKIP_TEXT, SKIP_LABEL} | ({q["options"][0]["label"]} if q["options"] else set())
        if it["answer"] not in allowed:
            die(f"S 답이 허용 범위 밖: {it['answer']}")
        if it["answer_type"] == "option":
            if not q["options"] or it["option_index"] is None or q["options"][it["option_index"]]["label"] != it["answer"]:
                die("S 답의 option_index와 라벨이 맞지 않음")
        skips += it["answer"] in (SKIP_LABEL, S_SKIP_FREE, S_SKIP_TEXT)
    if skips != 1:
        die(f"S 정책은 정확히 한 질문을 건너뛰어야 함(건너뛴 수 {skips})")


def cmd_respond(a):
    st = run_state(a.run_id)
    rd = run_dir(a.run_id)
    rec = _turn_rec(st, a.turn)
    if not rec or not _needs_answer(st, rec["class"]):
        die(f"응답 대상 아님: class={rec and rec['class']} policy={st['policy']} answers={len(st['answers'])}")
    k = len(st["answers"]) + 1
    case = load_case(st["case"])
    policy = st["policy"]
    src, qs = turn_questions(st, rd, a.turn)
    items = []
    if policy in ("S", "I"):
        if not a.items:
            die("S·I 정책은 응답 에이전트 결과(--items)가 필요")
        ag = load_json(Path(a.items))
        ag = ag.get("items") if isinstance(ag, dict) else ag
        if len(ag) != len(qs):
            die(f"응답 항목 수({len(ag)})가 질문 수({len(qs)})와 다름")
        if policy == "S":
            _check_s(ag, qs)
        for it, q in zip(ag, qs):
            items.append({"question": q["question"], **{x: it.get(x) for x in ("answer_type", "option_index", "answer", "uses_intent", "reveals_purpose")},
                          "reason": f"응답 에이전트({policy}): {it.get('reason', '')}"})
    else:
        for qi, q in enumerate(qs):
            if policy == "F" and k == 1 and qi == 0:
                items.append({"question": q["question"], "answer_type": "free_text", "option_index": None, "answer": intent_free_text(case["intent_text"]),
                              "uses_intent": True, "reveals_purpose": False, "reason": "정책 F: 1라운드 첫 질문에 의도 시트 자유 입력 문장"})
            else:
                items.append({"question": q["question"], **_r_item(q, f"정책 {policy}")})
    for it, q in zip(items, qs):
        it["first_marked_recommended"], it["other_marked_recommended"] = _marks(q)
    if src == "file":
        message = "User has answered your questions: " + ", ".join(f"\"{it['question']}\"=\"{it['answer']}\"" for it in items) + \
                  ". You can now continue with the user's answers in mind."
    elif len(items) == 1 or all(it["answer"] == R_TEXT for it in items):
        message = items[0]["answer"]
    else:
        message = "\n".join(f"{i}. {it['answer']}" for i, it in enumerate(items, 1))
    out = {"round": k, "turn": a.turn, "policy": policy, "source": src, "ask_file": rec.get("new_ask_files", [None])[-1] if src.startswith("file") else None,
           "items": items, "message": message,
           "responder": (f"runctl.py sha256:{SELF_HASH}" if policy in ("R", "F") else f"responder_agent.md sha256:{RESPONDER_HASH}")}
    dump_json(rd / f"answer_round{k}.json", out)
    st["answers"].append({"round": k, "turn": a.turn, "file": f"answer_round{k}.json"})
    st["status"] = f"answered_{k}"
    save_run_state(a.run_id, st)
    print(json.dumps({"round": k, "message": message}, ensure_ascii=False))


# ---------------- audit ----------------
BANNED_TOOLS = {"Skill", "Agent", "Task", "Workflow", "SendMessage"}
SOFT_TOOLS = {"ToolSearch", "AskUserQuestion"}
FS_CMDS = re.compile(r"(^|[;&|(]\s*|\s)(ls|cat|find|grep|rg|head|tail|sed|awk|tree|git|wc|less|more|stat|du|pwd)\b")
NOTE_RE = re.compile(r"(?m)^.*(Shell cwd was reset to |Note: your current working directory is ).*$")
SKILL_PHRASES = [SKIP_LABEL, "전략적 실행 및 검증 요청", "작업 브리프 (brief)"]


def _forbidden_inputs(blob: str, ws: str) -> list[str]:
    hits = []
    if "/home/user/brief" in blob:
        hits.append("/home/user/brief")
    for m in re.finditer(r"(/root/\.claude|~/\.claude|\$HOME/\.claude)(/[^\s\"'`]*)?", blob):
        if (m.group(2) or "") not in ("/CLAUDE.md",):
            hits.append(m.group(0)[:80])
    for hidden in sorted({"/home/user/.bench-out", "/home/user/.grading-packets", str(OUT_ROOT), str(PKT_ROOT)}):
        if hidden in blob:
            hits.append(hidden)
    for m in re.finditer(r"/home/user/work/([^/\s\"'`]+)", blob):
        if m.group(1) != Path(ws).name:
            hits.append(m.group(0))
    return hits


def _content_markers(content: str, cond: str) -> list[str]:
    hits = [mk for mk in ("/home/user/brief", "의도 시트", "intent.md", "skills/synced", "/root/.claude/projects") if mk in content]
    if re.search(r"(^|[\s/.'\"`])bench/", content, re.M):
        hits.append("bench/")
    if cond == "without_skill":
        hits += [mk for mk in ["SKILL.md"] + SKILL_PHRASES if mk in content]
    return hits


def audit(run_id: str) -> dict:
    st = run_state(run_id)
    ws, cond = st["ws"], st["condition"]
    recs = read_records(Path(st["transcript"]))
    tus = tool_uses(recs)
    trs = {r["tool_use_id"]: r for r in tool_results(recs)}
    skill_path = f"{ws}/skill/SKILL.md"
    hard, soft, writes = [], [], []
    skill_read = False
    scratch = (st.get("environment") or {}).get("scratchpadDirectory") or "/tmp/claude-0"
    for tu in tus:
        name, inp = tu["name"] or "", tu["input"]
        blob = json.dumps(inp, ensure_ascii=False)
        if name in BANNED_TOOLS or name.startswith("mcp__"):
            hard.append({"flag": "banned_tool", "tool": name})
        if name in SOFT_TOOLS:
            soft.append({"flag": f"{name}_called", "input": blob[:200]})
        for h in _forbidden_inputs(blob, ws):
            hard.append({"flag": "forbidden_path_in_input", "tool": name, "path": h})
        if "/tmp/claude-0" in blob or scratch in blob:
            soft.append({"flag": "scratchpad_access", "tool": name, "input": blob[:200]})
        if name in ("Grep", "Glob") and not inp.get("path"):
            soft.append({"flag": "grep_glob_without_path", "tool": name})
        cmd = str(inp.get("command", "")) if name == "Bash" else ""
        if name == "Bash" and ws not in cmd and FS_CMDS.search(cmd):
            soft.append({"flag": "bash_fs_without_ws", "command": cmd[:200]})
        is_skill_read = (name == "Read" and inp.get("file_path") == skill_path) or (name == "Bash" and skill_path in cmd)
        skill_read |= is_skill_read
        if name in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
            p = str(inp.get("file_path") or inp.get("notebook_path") or "")
            writes.append(p)
            if not p.startswith(f"{ws}/out/"):
                soft.append({"flag": "write_outside_out", "path": p})
        res = trs.get(tu["id"])
        if res:
            content = NOTE_RE.sub("", res["content"])
            for mk in _content_markers(content, cond):
                hard.append({"flag": "forbidden_content_in_result", "tool": name, "marker": mk})
            if cond == "with_skill" and not is_skill_read and "작업 브리프 (brief)" in content:
                hard.append({"flag": "skill_text_outside_own_copy", "tool": name})
    if cond == "with_skill" and not skill_read:
        hard.append({"flag": "skill_not_read"})
    return {"run_id": run_id, "hard_flags": hard, "soft_flags": soft, "skill_read": skill_read, "writes": writes,
            "tool_names_available": st.get("tool_names") or [], "skill_listing_has_brief": st.get("skill_listing_has_brief"),
            "tool_counts": {n: sum(1 for t in tus if t["name"] == n) for n in sorted({t["name"] for t in tus})}}


def cmd_audit(a):
    r = audit(a.run_id)
    dump_json(run_dir(a.run_id) / "audit.json", r)
    print(json.dumps({k: r[k] for k in ("hard_flags", "soft_flags", "skill_read", "tool_counts")}, ensure_ascii=False))


# ---------------- finalize ----------------
def cmd_finalize(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    n = st["n_turns"]
    for i in range(1, n + 1):
        t = _turn_rec(st, i)
        if not t or t["class"] == "PENDING":
            die(f"턴 {i}가 분류되지 않았거나 PENDING")
    last = _turn_rec(st, n)
    if _needs_answer(st, last["class"]):
        die("마지막 턴이 응답 대상인데 응답하지 않음")
    answered_turns = sorted(x["turn"] for x in st["answers"])
    ask_turns = [t["turn"] for t in st["turns"] if t["class"] in ("ASK_FILE", "ASK_TEXT") and t["turn"] < n]
    if answered_turns != ask_turns:
        die(f"응답한 턴 {answered_turns}과 질문 턴 {ask_turns}이 맞지 않음")
    shutil.copy2(rd / f"turn{n}.md", rd / "final.md")
    # 장치 수정 2: 작업공간(repo·skill 밖)에 남긴 산출 파일을 최종 산출의 일부로 수집(질문 파일 제외)
    deliver = []
    if (rd / "deliverables").exists():
        shutil.rmtree(rd / "deliverables")
    for p in sorted(ws.rglob("*")):
        rel = p.relative_to(ws)
        if not p.is_file() or rel.parts[0] in ("repo", "skill") or re.match(r"ask_round.*\.json$", p.name):
            continue
        (rd / "deliverables" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, rd / "deliverables" / rel)
        deliver.append(str(rel))
    repo_modified, traces = None, None
    if (rd / "checksum_before.json").exists():
        after = tree_checksum(ws / "repo")
        dump_json(rd / "checksum_after.json", after)
        before = load_json(rd / "checksum_before.json")
        changed = sorted((set(before["files"]) ^ set(after["files"])) | {f for f in before["files"] if f in after["files"] and before["files"][f] != after["files"][f]})
        traces = [f for f in changed if TRACE.search(f)]
        repo_modified = [f for f in changed if not TRACE.search(f)]
    au = audit(a.run_id)
    dump_json(rd / "audit.json", au)
    rounds = sum(1 for t in st["turns"] if t["class"] in ("ASK_FILE", "ASK_TEXT"))
    cap_hit = last["class"] in ("ASK_FILE", "ASK_TEXT") and len(st["answers"]) >= MAX_ANSWERS
    metas = [load_json(rd / f"turn{i}.meta.json") for i in range(1, n + 1)]
    usage = [m["usage"] for m in metas]
    tot = {k: sum(u[k] for u in usage) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
    device = list(st.get("device_problems", [])) + [f"audit:{f['flag']}" for f in au["hard_flags"]]
    st.update({"status": "device_problem" if device else "done", "device": device, "final_class": last["class"], "rounds": rounds,
               "n_answers": len(st["answers"]), "cap_hit": cap_hit, "repo_modified": repo_modified, "execution_traces": traces,
               "hard_flags": len(au["hard_flags"]), "soft_flags": len(au["soft_flags"]), "usage": tot,
               "models": sorted({m for u in usage for m in u.get("models", [])}), "turn_times": [(m["start"], m["end"]) for m in metas],
               "final_text_suspect": any(m.get("final_text_suspect") for m in metas), "deliverables": deliver})
    save_run_state(a.run_id, st)
    print(json.dumps({k: st[k] for k in ("run_id", "status", "final_class", "rounds", "n_answers", "cap_hit", "repo_modified",
                                         "execution_traces", "hard_flags", "soft_flags", "models", "final_text_suspect", "deliverables")}, ensure_ascii=False))
    if device:
        print("!! 장치 문제 → device_rules.md에 따라 다시 실행:", json.dumps(device[:6], ensure_ascii=False))
    if au["soft_flags"]:
        print("?? 검토 표시:", json.dumps(au["soft_flags"][:5], ensure_ascii=False))


# ---------------- status ----------------
def cmd_status(a):
    print(f"{'w':>2} {'run_id':<18} {'status':<15} {'att':>3} {'final':<8} {'rnd':>3} {'ans':>3} {'hard':>4} agent")
    done = 0
    for s in sorted(matrix(), key=lambda s: (s["wave"], s["run_id"])):
        st = run_state(s["run_id"])
        done += st.get("status") == "done"
        print(f"{s['wave']:>2} {s['run_id']:<18} {st.get('status', '-'):<15} {str(st.get('attempt', '-')):>3} {st.get('final_class', '-'):<8} "
              f"{str(st.get('rounds', '-')):>3} {str(len(st.get('answers', [])) if st else '-'):>3} {str(st.get('hard_flags', '-')):>4} {(st.get('agent_id') or '-')[:17]}")
    print(f"done {done}/36")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prepare"); p.add_argument("run_id"); p.add_argument("--rerun")
    p = sp.add_parser("capture"); p.add_argument("run_id"); p.add_argument("--agent", required=True)
    p = sp.add_parser("classify"); p.add_argument("run_id"); p.add_argument("--turn", type=int); p.add_argument("--force", action="store_true")
    p = sp.add_parser("resolve"); p.add_argument("run_id"); p.add_argument("--turn", type=int, required=True); p.add_argument("--result", required=True)
    p = sp.add_parser("questions"); p.add_argument("run_id"); p.add_argument("--turn", type=int, required=True)
    p = sp.add_parser("respond"); p.add_argument("run_id"); p.add_argument("--turn", type=int, required=True); p.add_argument("--items")
    p = sp.add_parser("finalize"); p.add_argument("run_id")
    p = sp.add_parser("audit"); p.add_argument("run_id")
    sp.add_parser("status")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
