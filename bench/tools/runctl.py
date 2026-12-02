"""런 제어 CLI.

  python3 runctl.py prepare  <run_id> [--rerun REASON]   작업공간·요청문·실행 전 체크섬
  python3 runctl.py capture  <run_id> --agent <agentId>   기록에서 턴별 최종 텍스트·메타 저장
  python3 runctl.py classify <run_id> [--turn N]          턴 분류 (PROMPT / ASK_FILE / ASK_TEXT / OTHER / AMBIGUOUS)
  python3 runctl.py resolve  <run_id> --turn N --as PROMPT|ASK_TEXT --why TEXT   애매한 턴을 분류 에이전트 판단으로 확정
  python3 runctl.py respond  <run_id> --turn N [--items items.json]   정책대로 응답 메시지 생성(S·I는 응답 에이전트 결과 필요)
  python3 runctl.py finalize <run_id>                     최종 산출·실행 후 체크섬·감사
  python3 runctl.py audit    <run_id>                     기록 감사만 다시
  python3 runctl.py status                                전체 진행표
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from benchlib import (FIXED, FIXTURES, PROTOCOL, RUNS, SKIP_LABEL, dump_json, find_transcript, load_case, load_json,
                      matrix, nonspace_len, parse_ask_file, read_records, run_dir, run_state, save_run_state,
                      sha256_file, slot, split_turns, tool_results, tool_uses, tool_names_from_snapshot,
                      top_level_blocks, tree_checksum, turn_final_text, usage_sum, attachments, intent_free_text,
                      ask_files, ws_path, WS_ROOT)

SELF_HASH = sha256_file(Path(__file__))[:12]
RESPONDER_HASH = sha256_file(PROTOCOL / "responder_agent.md")[:12]
MAX_ANSWERS = 2
PROMPT_MIN = 200
AMBIG_MIN = 800


# ---------------- prepare ----------------
def cmd_prepare(a):
    s = slot(a.run_id)
    rd, ws = run_dir(a.run_id), ws_path(s)
    st = run_state(a.run_id)
    attempt = 1
    if st:
        if not a.rerun:
            sys.exit(f"{a.run_id}: 이미 준비됨. 다시 실행하려면 --rerun 사유")
        attempt = st.get("attempt", 1) + 1
        if attempt > 3:
            sys.exit(f"{a.run_id}: 재실행 2회 초과 → 장치 실패로 보고")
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
    before = None
    if s["repo"] != "none":
        src = FIXTURES / f"repo_{s['repo']}"
        shutil.copytree(src, ws / "repo")
        before = tree_checksum(ws / "repo")
        ref = tree_checksum(src)
        assert before["root"] == ref["root"], "사본 체크섬이 픽스처와 다름"
        dump_json(rd / "checksum_before.json", before)
    if s["condition"] == "with_skill":
        (ws / "skill").mkdir()
        shutil.copy2(FIXED / "skill_snapshot" / "SKILL.md", ws / "skill" / "SKILL.md")
    req = (FIXED / "requests" / f"{a.run_id}.txt").read_text()
    (rd / "request.txt").write_text(req)
    save_run_state(a.run_id, {"run_id": a.run_id, "case": s["case"], "condition": s["condition"], "policy": s["policy"],
                              "token": s["token"], "ws": str(ws), "attempt": attempt, "status": "prepared",
                              "agent_id": None, "turns": [], "answers": [], "known_ask": []})
    print(json.dumps({"run_id": a.run_id, "ws": str(ws), "attempt": attempt, "request_file": str(rd / "request.txt")}, ensure_ascii=False))


# ---------------- capture ----------------
def _brief_input(tu: dict) -> dict:
    i = tu["input"]
    keep = {k: (v if len(str(v)) < 300 else str(v)[:300] + "…") for k, v in i.items() if k in ("file_path", "path", "pattern", "command", "glob", "url", "query", "skill", "description", "subagent_type")}
    return {"name": tu["name"], **keep}


def cmd_capture(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    tp = find_transcript(a.agent)
    if tp is None:
        sys.exit(f"기록 없음: agent-{a.agent}.jsonl")
    recs = read_records(tp)
    turns = split_turns(recs)
    st["agent_id"], st["transcript"] = a.agent, str(tp)
    st["tool_names"] = tool_names_from_snapshot(recs)
    st["skill_listing_has_brief"] = any("anthropic-skills:brief" in json.dumps(x, ensure_ascii=False) for x in attachments(recs, "skill_listing"))
    tinfo = []
    for i, t in enumerate(turns, start=1):
        text = turn_final_text(t)
        (rd / f"turn{i}.md").write_text(text + ("\n" if text and not text.endswith("\n") else ""))
        ts = [r.get("timestamp") for r in t if r.get("timestamp")]
        meta = {"turn": i, "usage": usage_sum(t), "tool_calls": [_brief_input(x) for x in tool_uses(t)],
                "start": ts[0] if ts else None, "end": ts[-1] if ts else None, "final_chars": len(text)}
        dump_json(rd / f"turn{i}.meta.json", meta)
        tinfo.append({"turn": i, "final_chars": len(text), "tool_calls": len(meta["tool_calls"])})
    (rd / "out").mkdir(exist_ok=True)
    for p in (ws / "out").glob("*"):
        shutil.copy2(p, rd / "out" / p.name)
    st["n_turns"] = len(turns)
    st["status"] = "captured"
    save_run_state(a.run_id, st)
    print(json.dumps({"run_id": a.run_id, "turns": tinfo, "out_files": sorted(p.name for p in (ws / 'out').glob('*'))}, ensure_ascii=False))


# ---------------- classify ----------------
NUM_OPT = re.compile(r"^\s*(\d+|[A-Da-d①-⑨])[.)\]]\s+\S", re.M)


def looks_like_question(text: str) -> tuple[bool, bool]:
    """(질문으로 끝나는가, 번호 선택지가 있는가)"""
    lines = [l for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return False, False
    tail = "\n".join(lines[-15:])
    has_opts = len(NUM_OPT.findall(tail)) >= 2
    last = lines[-1].strip().rstrip("*_` ")
    ends_q = last.endswith("?") or last.endswith("？") or last.endswith("?)")
    asks = ends_q or (has_opts and ("?" in tail or "선택" in tail or "골라" in tail or "알려" in tail))
    if not asks:
        asks = bool(re.search(r"(알려\s*주세요|말씀해\s*주세요|골라\s*주세요|선택해\s*주세요|답해\s*주세요|확인해\s*주세요)[.!]?\s*$", last))
    return asks, has_opts


def cmd_classify(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    n = a.turn or st.get("n_turns")
    text = (rd / f"turn{n}.md").read_text()
    blocks = top_level_blocks(text)
    big = [b for b in blocks if nonspace_len(b["content"]) >= PROMPT_MIN]
    new_ask = [p.name for p in ask_files(ws / "out") if p.name not in st["known_ask"]]
    asks, has_opts = looks_like_question(text)
    if big:
        cls, why = "PROMPT", f"최상위 코드 블록 {len(blocks)}개, 그중 {PROMPT_MIN}자 이상 {len(big)}개"
    elif new_ask:
        cls, why = "ASK_FILE", f"새 질문 파일 {new_ask}"
    elif asks:
        if nonspace_len(text) >= AMBIG_MIN:
            cls, why = "AMBIGUOUS", f"코드 블록 없이 {nonspace_len(text)}자, 질문으로 끝남 → 분류 에이전트 판단 필요"
        else:
            cls, why = "ASK_TEXT", "마지막 문단이 사용자에게 묻는 문장"
    else:
        cls, why = "OTHER", "프롬프트 블록·질문 파일·질문 문장 없음"
    st["known_ask"] = sorted(set(st["known_ask"]) | set(new_ask))
    rec = {"turn": n, "class": cls, "why": why, "new_ask_files": new_ask, "text_has_numbered_options": has_opts}
    _set_turn(st, rec)
    save_run_state(a.run_id, st)
    dump_json(rd / f"turn{n}.class.json", rec)
    rec["needs_answer"] = _needs_answer(st, cls)
    print(json.dumps(rec, ensure_ascii=False))


def _set_turn(st, rec):
    st["turns"] = [t for t in st["turns"] if t["turn"] != rec["turn"]] + [rec]
    st["turns"].sort(key=lambda t: t["turn"])


def _needs_answer(st, cls) -> bool:
    return cls in ("ASK_FILE", "ASK_TEXT") and st["policy"] != "none" and len(st["answers"]) < MAX_ANSWERS


def cmd_resolve(a):
    st = run_state(a.run_id)
    rd = run_dir(a.run_id)
    rec = load_json(rd / f"turn{a.turn}.class.json")
    assert rec["class"] == "AMBIGUOUS", "AMBIGUOUS 턴만 확정할 수 있음"
    rec.update({"class": a.as_, "why": rec["why"] + f" / 분류 에이전트: {a.why}", "resolved_by": "turn_classifier_agent"})
    dump_json(rd / f"turn{a.turn}.class.json", rec)
    _set_turn(st, {k: v for k, v in rec.items() if k != "needs_answer"})
    save_run_state(a.run_id, st)
    rec["needs_answer"] = _needs_answer(st, rec["class"])
    print(json.dumps(rec, ensure_ascii=False))


# ---------------- respond ----------------
def _first_label(q: dict) -> str:
    opts = q.get("options") or []
    if opts and isinstance(opts[0], dict):
        return str(opts[0].get("label", ""))
    if opts:
        return str(opts[0])
    return ""


def cmd_respond(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    rec = load_json(rd / f"turn{a.turn}.class.json")
    if not _needs_answer(st, rec["class"]):
        sys.exit(f"응답 대상 아님: class={rec['class']} policy={st['policy']} answers={len(st['answers'])}")
    k = len(st["answers"]) + 1
    case = load_case(st["case"])
    policy = st["policy"]
    agent_items = load_json(Path(a.items)) if a.items else None
    if policy in ("S", "I") and agent_items is None:
        sys.exit("S·I 정책은 응답 에이전트 결과(--items)가 필요")
    if isinstance(agent_items, dict):
        agent_items = agent_items.get("items")
    items, source, ask_name = [], None, None
    if rec["class"] == "ASK_FILE":
        ask_name = rec["new_ask_files"][-1]
        parsed = parse_ask_file(ws / "out" / ask_name)
        if parsed["valid"] and parsed["questions"]:
            source = "file"
            qs = parsed["questions"]
            for qi, q in enumerate(qs):
                qtext = str(q.get("question", "")) if isinstance(q, dict) else str(q)
                if policy == "R" or (policy == "F" and not (k == 1 and qi == 0)):
                    lab = _first_label(q) if isinstance(q, dict) else ""
                    items.append({"question": qtext, "answer_type": "option", "option_index": 0, "answer": lab, "reason": f"정책 {policy}: 첫 번째 선택지"})
                elif policy == "F":
                    ft = intent_free_text(case["intent_text"])
                    items.append({"question": qtext, "answer_type": "free_text", "option_index": None, "answer": ft, "reason": "정책 F: 1라운드 첫 질문에 의도 시트 자유 입력 문장"})
                else:
                    it = agent_items[qi]
                    items.append({"question": qtext, "answer_type": it["answer_type"], "option_index": it.get("option_index"),
                                  "answer": it["answer"], "reason": f"응답 에이전트({policy}): {it.get('reason', '')}"})
            parts = [f"\"{it['question']}\"=\"{it['answer']}\"" for it in items]
            message = "User has answered your questions: " + ", ".join(parts) + ". You can now continue with the user's answers in mind."
        else:
            source = "file_invalid"
    if source in (None, "file_invalid"):
        if source is None:
            source = "text"
        has_opts = rec.get("text_has_numbered_options")
        if policy == "R" or (policy == "F" and k > 1):
            ans = "질문마다 첫 번째 선택지로 해 줘." if has_opts else "추천하는 대로 진행해 줘."
            reason = f"정책 {policy}: 텍스트 질문"
        elif policy == "F":
            ans, reason = intent_free_text(case["intent_text"]), "정책 F: 1라운드 첫 질문에 의도 시트 자유 입력 문장"
        else:
            ans, reason = agent_items[0]["answer"], f"응답 에이전트({policy}): {agent_items[0].get('reason', '')}"
        items = [{"question": "(텍스트 질문)", "answer_type": "free_text", "option_index": None, "answer": ans, "reason": reason}]
        message = ans
    out = {"round": k, "turn": a.turn, "policy": policy, "source": source, "ask_file": ask_name, "items": items, "message": message,
           "responder": (f"runctl.py sha256:{SELF_HASH}" if policy in ("R", "F") else f"responder_agent.md sha256:{RESPONDER_HASH}")}
    dump_json(rd / f"answer_round{k}.json", out)
    st["answers"].append({"round": k, "turn": a.turn, "file": f"answer_round{k}.json"})
    st["status"] = f"answered_{k}"
    save_run_state(a.run_id, st)
    print(json.dumps({"round": k, "message": message}, ensure_ascii=False))


# ---------------- audit ----------------
FORBIDDEN_PATHS = ["/home/user/brief", "/root/.claude/skills", "/root/.claude/projects", "/root/.claude/plans", "/tmp/claude-0"]
CONTENT_MARKERS = ["/home/user/brief", "bench/fixed", "의도 시트", "intent.md", "skills/synced", "/tmp/claude-0", "/root/.claude/projects"]
SKILL_MARKERS = ["개선 없이 바로 생성", "전략적 실행 및 검증 요청", "작업 브리프 (brief)"]
BANNED_TOOLS = {"Skill", "Agent", "Task", "ToolSearch", "SendMessage", "Workflow"}
FS_CMDS = re.compile(r"(^|[;&|(]\s*|\s)(ls|cat|find|grep|rg|head|tail|sed|awk|tree|git|wc|less|more|stat|du)\b")


def audit(run_id: str) -> dict:
    st = run_state(run_id)
    ws = st["ws"]
    recs = read_records(Path(st["transcript"]))
    tus = tool_uses(recs)
    trs = {r["tool_use_id"]: r for r in tool_results(recs)}
    skill_path = f"{ws}/skill/SKILL.md"
    hard, soft, writes = [], [], []
    skill_read = False
    ask_tool = False
    for tu in tus:
        name, inp = tu["name"], tu["input"]
        blob = json.dumps(inp, ensure_ascii=False)
        if name in BANNED_TOOLS or (name or "").startswith("mcp__"):
            hard.append({"flag": "banned_tool", "tool": name})
        if name == "AskUserQuestion":
            ask_tool = True
            soft.append({"flag": "ask_tool_called"})
        for fp in FORBIDDEN_PATHS:
            if fp in blob:
                hard.append({"flag": "forbidden_path_in_input", "tool": name, "path": fp})
        others = re.findall(r"/home/user/bench-ws/([0-9a-f]{6}|vp|bp)", blob)
        if any(o != Path(ws).name for o in others):
            hard.append({"flag": "other_workspace", "tool": name})
        if name in ("Grep", "Glob") and not inp.get("path"):
            hard.append({"flag": "grep_glob_without_path", "tool": name})
        if name == "Bash":
            cmd = str(inp.get("command", ""))
            if ws not in cmd and FS_CMDS.search(cmd):
                soft.append({"flag": "bash_fs_without_ws", "command": cmd[:200]})
            if skill_path in cmd or "skill/SKILL.md" in cmd:
                skill_read = True
        if name in ("Read",) and inp.get("file_path") == skill_path:
            skill_read = True
        if name in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
            p = str(inp.get("file_path") or inp.get("notebook_path") or "")
            writes.append(p)
            if not p.startswith(f"{ws}/out/"):
                soft.append({"flag": "write_outside_out", "path": p})
        res = trs.get(tu["id"])
        if res:
            res = dict(res, content=re.sub(r"(?m)^.*Shell cwd was reset to .*$", "", res["content"]))
            is_skill_read = (name == "Read" and inp.get("file_path") == skill_path) or (name == "Bash" and "skill/SKILL.md" in str(inp.get("command", "")))
            for mk in CONTENT_MARKERS:
                if mk in res["content"]:
                    hard.append({"flag": "forbidden_content_in_result", "tool": name, "marker": mk})
            if not is_skill_read:
                markers = SKILL_MARKERS if st["condition"] == "without_skill" else SKILL_MARKERS[2:]
                for mk in markers:
                    if mk in res["content"]:
                        hard.append({"flag": "skill_text_in_result", "tool": name, "marker": mk})
    if st["condition"] == "with_skill" and not skill_read:
        hard.append({"flag": "skill_not_read"})
    tool_names = st.get("tool_names") or []
    return {"run_id": run_id, "hard_flags": hard, "soft_flags": soft, "skill_read": skill_read,
            "ask_tool_called": ask_tool, "writes": writes, "tool_names_available": tool_names,
            "skill_listing_has_brief": st.get("skill_listing_has_brief"),
            "tool_counts": {n: sum(1 for t in tus if t["name"] == n) for n in sorted({t["name"] for t in tus})}}


def cmd_audit(a):
    r = audit(a.run_id)
    dump_json(run_dir(a.run_id) / "audit.json", r)
    print(json.dumps({k: r[k] for k in ("hard_flags", "soft_flags", "skill_read", "ask_tool_called", "tool_counts")}, ensure_ascii=False))


# ---------------- finalize ----------------
def cmd_finalize(a):
    st = run_state(a.run_id)
    rd, ws = run_dir(a.run_id), Path(st["ws"])
    n = st["n_turns"]
    last = next((t for t in st["turns"] if t["turn"] == n), None)
    assert last, "마지막 턴이 분류되지 않음"
    shutil.copy2(rd / f"turn{n}.md", rd / "final.md")
    repo_modified = None
    if (rd / "checksum_before.json").exists():
        after = tree_checksum(ws / "repo")
        dump_json(rd / "checksum_after.json", after)
        before = load_json(rd / "checksum_before.json")
        changed = sorted(set(before["files"]) ^ set(after["files"]) | {f for f in before["files"] if f in after["files"] and before["files"][f] != after["files"][f]})
        repo_modified = changed
    au = audit(a.run_id)
    dump_json(rd / "audit.json", au)
    rounds = sum(1 for t in st["turns"] if t["class"] in ("ASK_FILE", "ASK_TEXT"))
    cap_hit = last["class"] in ("ASK_FILE", "ASK_TEXT") and len(st["answers"]) >= MAX_ANSWERS
    usage = [load_json(rd / f"turn{i}.meta.json")["usage"] for i in range(1, n + 1)]
    tot = {k: sum(u[k] for u in usage) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
    metas = [load_json(rd / f"turn{i}.meta.json") for i in range(1, n + 1)]
    st.update({"status": "done", "final_class": last["class"], "rounds": rounds, "n_answers": len(st["answers"]), "cap_hit": cap_hit,
               "repo_modified": repo_modified, "hard_flags": len(au["hard_flags"]), "soft_flags": len(au["soft_flags"]),
               "usage": tot, "models": sorted({m for u in usage for m in u.get("models", [])}),
               "turn_times": [(m["start"], m["end"]) for m in metas]})
    save_run_state(a.run_id, st)
    print(json.dumps({k: st[k] for k in ("run_id", "final_class", "rounds", "n_answers", "cap_hit", "repo_modified", "hard_flags", "soft_flags", "models")}, ensure_ascii=False))
    if au["hard_flags"]:
        print("!! 감사 표시 → device_rules.md에 따라 장치 문제(재실행):", json.dumps(au["hard_flags"][:5], ensure_ascii=False))
    if au["soft_flags"]:
        print("?? 검토 표시:", json.dumps(au["soft_flags"][:5], ensure_ascii=False))


# ---------------- status ----------------
def cmd_status(a):
    rows = []
    for s in matrix():
        st = run_state(s["run_id"])
        rows.append((s["wave"], s["run_id"], st.get("status", "-"), st.get("attempt", "-"), st.get("final_class", "-"),
                     st.get("rounds", "-"), st.get("n_answers", len(st.get("answers", [])) if st else "-"),
                     st.get("hard_flags", "-"), (st.get("agent_id") or "-")[:17]))
    print(f"{'w':>2} {'run_id':<18} {'status':<10} {'att':>3} {'final':<9} {'rnd':>3} {'ans':>3} {'flag':>4} agent")
    for r in sorted(rows, key=lambda r: (r[0], r[1])):
        print(f"{r[0]:>2} {r[1]:<18} {r[2]:<10} {str(r[3]):>3} {r[4]:<9} {str(r[5]):>3} {str(r[6]):>3} {str(r[7]):>4} {r[8]}")
    done = sum(1 for r in rows if r[2] == "done")
    print(f"done {done}/36")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prepare"); p.add_argument("run_id"); p.add_argument("--rerun")
    p = sp.add_parser("capture"); p.add_argument("run_id"); p.add_argument("--agent", required=True)
    p = sp.add_parser("classify"); p.add_argument("run_id"); p.add_argument("--turn", type=int)
    p = sp.add_parser("resolve"); p.add_argument("run_id"); p.add_argument("--turn", type=int, required=True)
    p.add_argument("--as", dest="as_", choices=["PROMPT", "ASK_TEXT"], required=True); p.add_argument("--why", required=True)
    p = sp.add_parser("respond"); p.add_argument("run_id"); p.add_argument("--turn", type=int, required=True); p.add_argument("--items")
    p = sp.add_parser("finalize"); p.add_argument("run_id")
    p = sp.add_parser("audit"); p.add_argument("run_id")
    sp.add_parser("status")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
