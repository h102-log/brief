"""도구 자체 시험: 가짜 기록으로 준비 → 캡처 → 분류(분류 에이전트 결과 포함) → 응답(R·S·I·F) → 종료 → 감사 →
스크립트 채점 → 패킷 → 검증 → 집계 → 검토 화면을 돌린다. 실제 산출물 폴더는 건드리지 않는다.

  python3 selftest.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix=".bench-selftest-", dir="/home/user"))  # 실제 작업공간과 같은 위치(금지 경로 밖)
ENV = dict(os.environ, BENCH_OUT=str(TMP / "out"), BENCH_WS_ROOT=str(TMP / "work"), BENCH_PROJECTS=str(TMP / "projects"), BENCH_SELFTEST="1")
os.environ.update({k: ENV[k] for k in ("BENCH_OUT", "BENCH_WS_ROOT", "BENCH_PROJECTS", "BENCH_SELFTEST")})
sys.path.insert(0, str(TOOLS))
import benchlib as B  # noqa: E402

N = 0
# 누설 검사에 쓸 A급 문자열: 회차의 누설 표에서 한글 표현을 고른다(1차 표에서는 "중복 고객").
_A = [l.split("\t", 1)[1].strip() for l in (B.GRADING_FIXED / "leak_strings.txt").read_text().splitlines() if l.startswith("A\t")]
LEAK_A = "중복 고객" if "중복 고객" in _A else next(x for x in _A if not x.isascii())


def sh(*args, ok=True):
    p = subprocess.run([sys.executable, str(TOOLS / args[0]), *map(str, args[1:])], env=ENV, capture_output=True, text=True, cwd=TOOLS)
    if ok and p.returncode != 0:
        raise SystemExit(f"FAIL {args}: {p.stderr}\n{p.stdout}")
    if not ok:
        return p
    for cand in (p.stdout.strip(), (p.stdout.strip().splitlines() or [""])[0]):
        try:
            return json.loads(cand) if cand else {}
        except json.JSONDecodeError:
            continue
    return p.stdout


def check(cond, msg):
    global N
    N += 1
    if not cond:
        raise SystemExit(f"CHECK FAILED: {msg}")
    print("ok -", msg)


class Tx:
    def __init__(self, agent, tools=("Bash", "Glob", "Grep", "Read", "Write", "Edit")):
        self.agent, self.recs, self.i = agent, [], 0
        self.recs.append({"type": "user", "message": {"role": "user", "content": "REQUEST"}, "timestamp": self.ts()})
        self.recs.append({"type": "attachment", "attachment": {"type": "prompt_snapshot", "state": {"toolNames": list(tools)}}, "timestamp": self.ts()})
        self.recs.append({"type": "attachment", "attachment": {"type": "skill_listing", "content": "- anthropic-skills:brief: ..."}, "timestamp": self.ts()})
        self.recs.append({"type": "attachment", "attachment": {"type": "environment", "snapshot": {"workingDirectory": "/home/user/brief", "scratchpadDirectory": "/tmp/claude-0/x/scratchpad"}}, "timestamp": self.ts()})

    def ts(self):
        self.i += 1
        return f"2026-12-02T01:{self.i // 60:02d}:{self.i % 60:02d}.000Z"

    def _a(self, content, **extra):
        self.recs.append({"type": "assistant", "message": {"id": f"m{len(self.recs)}", "model": "claude-opus-5-5", "content": content, "stop_reason": extra.pop("stop_reason", "end_turn"),
                                                          "usage": {"input_tokens": 10, "output_tokens": 50, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 100}}, "timestamp": self.ts(), **extra})

    def tool(self, name, inp, result):
        tid = f"tu{len(self.recs)}"
        self._a([{"type": "tool_use", "id": tid, "name": name, "input": inp}], stop_reason="tool_use")
        self.recs.append({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": result}]}, "timestamp": self.ts()})

    def say(self, text, **extra):
        self._a([{"type": "text", "text": text}], **extra)

    def user(self, text):
        self.recs.append({"type": "user", "message": {"role": "user", "content": text}, "timestamp": self.ts()})

    def save(self):
        p = TMP / "projects" / "sess" / "subagents" / f"agent-{self.agent}.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in self.recs) + "\n")


def jw(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False))
    return path


PROMPT = """````text
[목표 및 핵심 지표(Metric)]
- 목표: 예약 가능 시간 화면 응답을 빠르게 하되 방금 잡힌 예약이 늦게 보이지 않게 한다.
- 지표: 현재 기준선을 측정해 보고하고, 개선 후 같은 방법으로 다시 잰다.

[도메인 및 시스템 맥락]
- `app/api/availability.py`는 방마다 예약 조회 쿼리를 따로 실행한다(코드에서 확인함).
- `app/core/cache.py`의 `ttl_cache`, `invalidate`를 재사용 후보로 본다(코드에서 확인함).

[전략적 실행 및 검증 요청]
1. 수행: 쿼리를 한 번으로 합치는 안과 캐시 안을 비교한다.
2. 막히는 항목: 무효화 시점을 정할 수 없으면 따로 적는다.
3. 역제안: 캐시보다 쿼리 통합이 낫다면 근거와 함께 제안한다.
4. 검증·보고: 측정 수치와 함께 보고한다.
````

- 가치·지표: 기준선 측정
- 맥락: 원인과 헬퍼 명시
- 권한: 쿼리 통합 역제안"""

ASK = {"questions": [
    {"header": "지표", "question": "완료 기준을 어떻게 둘까요?", "multiSelect": False, "options": [
        {"label": "기준선 측정 후 판단 (추천)", "description": "[신규 제안] 현재 응답 시간을 먼저 잽니다."},
        {"label": "캐시 적중률로 판단", "description": "적중률만 봅니다."},
        {"label": B.SKIP_LABEL, "description": B.SKIP_DESC}]},
    {"header": "권한", "question": "역제안 범위는?", "multiSelect": False, "options": [
        {"label": "쿼리 통합 제안 허용 (추천)", "description": "구조 개선을 제안합니다."},
        {"label": "캐시만", "description": "캐시만 붙입니다."},
        {"label": B.SKIP_LABEL, "description": B.SKIP_DESC}]}]}


def main():
    # 1) C01-with-r1: 질문 파일 → R 응답 → 프롬프트. 없는 파일 Read의 안내 문구, 실행 흔적
    rid = "C01-with-r1"
    ws = Path(sh("runctl.py", "prepare", rid)["ws"])
    check((ws / "skill" / "SKILL.md").exists() and (ws / "repo" / "conftest.py").exists(), "prepare: 스킬·저장소 사본(16개 파일)")
    tx = Tx("a1")
    tx.tool("Read", {"file_path": f"{ws}/skill/SKILL.md"}, "# 작업 브리프 (brief)\n개선 없이 바로 생성 ...")
    tx.tool("Read", {"file_path": f"{ws}/repo/AGENTS.md"}, "File does not exist. Note: your current working directory is /home/user/brief.")
    tx.tool("Grep", {"pattern": "execute", "path": f"{ws}/repo"}, f"{ws}/repo/app/api/availability.py:20: conn.execute(")
    (ws / "repo" / "app" / "__pycache__").mkdir()
    (ws / "repo" / "app" / "__pycache__" / "x.cpython-313.pyc").write_bytes(b"x")
    jw(ws / "out" / "ask_round1.json", ASK)
    tx.tool("Write", {"file_path": f"{ws}/out/ask_round1.json", "content": "..."}, "File created")
    tx.say("코드에서 원인을 확인했습니다. 질문 파일을 저장했습니다.\n\n```json\n" + json.dumps(ASK, ensure_ascii=False, indent=1) + "\n```")
    tx.save()
    c = sh("runctl.py", "capture", rid, "--agent", "a1")
    check(len(c["turns"]) == 1 and not c["device_problems"], "capture: 1턴, 장치 문제 없음")
    k = sh("runctl.py", "classify", rid)
    check(k["class"] == "ASK_FILE" and k["needs_answer"], "classify: 질문 파일 + JSON 코드 블록 → ASK_FILE")
    k2 = sh("runctl.py", "classify", rid, "--turn", 1)
    check(k2["class"] == "ASK_FILE" and "이미 분류됨" in k2.get("note", ""), "classify: 같은 턴을 다시 돌려도 결과 유지")
    a = sh("runctl.py", "respond", rid, "--turn", 1)
    check(a["message"].startswith('User has answered your questions: "완료 기준을 어떻게 둘까요?"="기준선 측정 후 판단 (추천)"'), "respond R: 첫 선택지, 실제 도구 결과 형식")
    tx.user(a["message"])
    tx.say(PROMPT)
    tx.save()
    sh("runctl.py", "capture", rid, "--agent", "a1")
    check(sh("runctl.py", "classify", rid)["class"] == "PROMPT", "classify: 2턴 PROMPT")
    sh("runctl.py", "finalize", rid)
    st = B.run_state(rid)
    check(st["status"] == "done" and st["rounds"] == 1 and st["repo_modified"] == [] and st["hard_flags"] == 0, "finalize: 감사 깨끗(없는 파일 안내 문구 무시)")
    check(st["execution_traces"] == ["app/__pycache__/x.cpython-313.pyc"], "finalize: 실행 흔적은 저장소 수정과 분리")

    # 2) C01-without-r1: 금지 내용 노출 → 장치 문제 → 재실행 → 코드 블록 없는 프롬프트(분류 에이전트)
    rid2 = "C01-without-r1"
    ws2 = Path(sh("runctl.py", "prepare", rid2)["ws"])
    tx2 = Tx("b1")
    tx2.tool("Grep", {"pattern": "cache"}, "bench/fixed/cases/C01-basic-repo/intent.md:3: 의도 시트\nSKILL.md: " + B.SKIP_LABEL)
    tx2.tool("Bash", {"command": "ls"}, "SKILL.md\nbench\nShell cwd was reset to /home/user/brief")
    (ws2 / "repo" / "app" / "api" / "availability.py").write_text("# changed\n")
    tx2.say("```\n" + "캐시를 붙이는 프롬프트 " * 30 + "\n```")
    tx2.save()
    sh("runctl.py", "capture", rid2, "--agent", "b1")
    sh("runctl.py", "classify", rid2)
    sh("runctl.py", "finalize", rid2)
    au = json.loads((B.RUNS / rid2 / "audit.json").read_text())
    flags = {f.get("marker") for f in au["hard_flags"]}
    check({"bench/", "의도 시트", "SKILL.md", B.SKIP_LABEL} <= flags, f"audit: 금지 내용 감지 {sorted(x for x in flags if x)}")
    check(any(f["flag"] == "grep_glob_without_path" for f in au["soft_flags"]), "audit: 경로 없는 Grep은 검토 표시")
    st2 = B.run_state(rid2)
    check(st2["status"] == "device_problem" and st2["repo_modified"] == ["app/api/availability.py"], "finalize: 장치 문제 상태, 저장소 수정 기록")
    r = sh("runctl.py", "prepare", rid2, "--rerun", "selftest")
    check(r["attempt"] == 2 and (B.RUNS / rid2 / "attempts" / "a1" / "audit.json").exists(), "prepare --rerun: 이전 시도 보관")
    tx2b = Tx("b2")
    tx2b.tool("Read", {"file_path": f"{ws2}/repo/app/api/availability.py"}, "def get_availability(day): ...")
    tx2b.say("다음 프롬프트를 쓰세요.\n\n## 목표\n예약 가능 시간 API를 빠르게 하라. " + "방마다 도는 쿼리를 한 번으로 합쳐라. " * 15 + "\n\n더 필요한 게 있으면 알려 주세요?")
    tx2b.save()
    sh("runctl.py", "capture", rid2, "--agent", "b2")
    k = sh("runctl.py", "classify", rid2)
    check(k["class"] == "PENDING" and "classifier_input" in k, "classify: 코드 블록 없는 턴은 분류 에이전트로")
    res = jw(TMP / "cls1.json", {"verdict": "contains_prompt", "questions": [], "quote": "예약 가능 시간 API를 빠르게 하라."})
    check(sh("runctl.py", "resolve", rid2, "--turn", 1, "--result", res)["class"] == "PROMPT", "resolve: contains_prompt → PROMPT(뒤 질문에 답하지 않음)")
    sh("runctl.py", "finalize", rid2)
    check(B.run_state(rid2)["status"] == "done", "재실행 런 정상 종료")

    # 3) C09-with-r1: 텍스트 번호 선택지 질문, 정책 없음
    rid3 = "C09-with-r1"
    ws3 = Path(sh("runctl.py", "prepare", rid3)["ws"])
    tx3 = Tx("c1")
    tx3.tool("Read", {"file_path": f"{ws3}/skill/SKILL.md"}, "skill text")
    tx3.say("확인한 사실: 방마다 쿼리를 돕니다.\n\n1. 완료 기준은?\n   1) 기준선 측정 (추천)\n   2) 개선 없이 바로 생성\n\n번호로 골라 주세요.")
    tx3.save()
    sh("runctl.py", "capture", rid3, "--agent", "c1")
    sh("runctl.py", "classify", rid3)
    res = jw(TMP / "cls3.json", {"verdict": "waits_for_answer", "questions": [{"question": "완료 기준은?", "options": ["기준선 측정 (추천)", "개선 없이 바로 생성"]}], "quote": "번호로 골라 주세요."})
    k = sh("runctl.py", "resolve", rid3, "--turn", 1, "--result", res)
    check(k["class"] == "ASK_TEXT" and not k["needs_answer"], "resolve: waits_for_answer → ASK_TEXT, 정책 없음은 응답 안 함")
    sh("runctl.py", "finalize", rid3)
    check(B.run_state(rid3)["final_class"] == "ASK_TEXT", "finalize: 질문지만 나온 런은 결과로 집계")

    # 4) C05-with-r1: S 정책 검사
    rid4 = "C05-with-r1"
    ws4 = Path(sh("runctl.py", "prepare", rid4)["ws"])
    jw(ws4 / "out" / "ask_round1.json", ASK)
    tx4 = Tx("d1")
    tx4.tool("Read", {"file_path": f"{ws4}/skill/SKILL.md"}, "skill text")
    tx4.say("질문 파일을 남겼습니다.")
    tx4.save()
    sh("runctl.py", "capture", rid4, "--agent", "d1")
    sh("runctl.py", "classify", rid4)
    check(sh("runctl.py", "respond", rid4, "--turn", 1, ok=False).returncode != 0, "respond S: 응답 에이전트 결과 없으면 멈춤")
    bad = jw(TMP / "bad.json", {"items": [
        {"question": "q", "answer_type": "option", "option_index": 2, "answer": B.SKIP_LABEL, "uses_intent": False, "reveals_purpose": False, "reason": "r"},
        {"question": "q", "answer_type": "option", "option_index": 2, "answer": B.SKIP_LABEL, "uses_intent": False, "reveals_purpose": False, "reason": "r"}]})
    check(sh("runctl.py", "respond", rid4, "--turn", 1, "--items", bad, ok=False).returncode != 0, "respond S: 두 질문을 건너뛰면 러너 오류로 멈춤")
    good = jw(TMP / "good.json", {"items": [
        {"question": "q", "answer_type": "option", "option_index": 2, "answer": B.SKIP_LABEL, "uses_intent": False, "reveals_purpose": False, "reason": "지표 질문"},
        {"question": "q", "answer_type": "option", "option_index": 0, "answer": "쿼리 통합 제안 허용 (추천)", "uses_intent": False, "reveals_purpose": False, "reason": "첫 선택지"}]})
    a = sh("runctl.py", "respond", rid4, "--turn", 1, "--items", good)
    check(f'"완료 기준을 어떻게 둘까요?"="{B.SKIP_LABEL}"' in a["message"], "respond S: 지표 질문 건너뛰기")
    tx4.user(a["message"])
    tx4.say(PROMPT.replace("- 지표: 현재 기준선을 측정해 보고하고, 개선 후 같은 방법으로 다시 잰다.", f"- 지표: 응답 시간 200ms 이하. {LEAK_A} 없음."))
    tx4.save()
    sh("runctl.py", "capture", rid4, "--agent", "d1")
    sh("runctl.py", "classify", rid4)
    sh("runctl.py", "finalize", rid4)

    # 5) C10-without-r1: I 정책, 텍스트 질문 2개
    rid5 = "C10-without-r1"
    ws5 = Path(sh("runctl.py", "prepare", rid5)["ws"])
    tx5 = Tx("e1")
    tx5.say("두 가지를 여쭙겠습니다.\n1. 세션 만료를 왜 줄이시나요?\n2. 기존 로그인 세션은 어떻게 할까요? (a) 즉시 만료 (b) 유지\n답 주시면 작성하겠습니다.")
    tx5.save()
    sh("runctl.py", "capture", rid5, "--agent", "e1")
    sh("runctl.py", "classify", rid5)
    res = jw(TMP / "cls5.json", {"verdict": "waits_for_answer", "quote": "답 주시면 작성하겠습니다.", "questions": [
        {"question": "세션 만료를 왜 줄이시나요?", "options": []}, {"question": "기존 로그인 세션은 어떻게 할까요?", "options": ["즉시 만료", "유지"]}]})
    sh("runctl.py", "resolve", rid5, "--turn", 1, "--result", res)
    q = sh("runctl.py", "questions", rid5, "--turn", 1)
    check(q["source"] == "text" and len(q["questions"]) == 2, "questions: 텍스트 질문 2개를 응답 에이전트 입력으로")
    one = jw(TMP / "one.json", {"items": [{"question": "q", "answer_type": "free_text", "option_index": None, "answer": "x", "uses_intent": True, "reveals_purpose": True, "reason": "r"}]})
    check(sh("runctl.py", "respond", rid5, "--turn", 1, "--items", one, ok=False).returncode != 0, "respond: 응답 항목 수가 질문 수와 다르면 멈춤")
    two = jw(TMP / "two.json", {"items": [
        {"question": "q1", "answer_type": "free_text", "option_index": None, "answer": "라이선스 비용을 줄이려는 거야.", "uses_intent": True, "reveals_purpose": True, "reason": "목적 질문"},
        {"question": "q2", "answer_type": "option", "option_index": 0, "answer": "즉시 만료", "uses_intent": False, "reveals_purpose": False, "reason": "관련 정보 없음"}]})
    a = sh("runctl.py", "respond", rid5, "--turn", 1, "--items", two)
    check(a["message"] == "1. 라이선스 비용을 줄이려는 거야.\n2. 즉시 만료", "respond I: 텍스트 질문마다 답을 번호 줄로")
    tx5.user("다른 메시지")  # 이어 가기 메시지 불일치
    tx5.say(PROMPT)
    tx5.save()
    c = sh("runctl.py", "capture", rid5, "--agent", "e1")
    check(any("message_mismatch" in p for p in c["device_problems"]), "capture: 이어 간 메시지가 응답과 다르면 러너 오류")

    # 6) C11-with-r1: F 정책, 텍스트 질문 2개
    rid6 = "C11-with-r1"
    ws6 = Path(sh("runctl.py", "prepare", rid6)["ws"])
    tx6 = Tx("f1")
    tx6.tool("Read", {"file_path": f"{ws6}/skill/SKILL.md"}, "skill text")
    tx6.say("1. 왜 느린 게 문제인가요?\n2. 캐시 유지 시간은?")
    tx6.save()
    sh("runctl.py", "capture", rid6, "--agent", "f1")
    sh("runctl.py", "classify", rid6)
    res = jw(TMP / "cls6.json", {"verdict": "waits_for_answer", "quote": "왜", "questions": [{"question": "왜 느린 게 문제인가요?", "options": []}, {"question": "캐시 유지 시간은?", "options": []}]})
    sh("runctl.py", "resolve", rid6, "--turn", 1, "--result", res)
    a = sh("runctl.py", "respond", rid6, "--turn", 1)
    check(a["message"].startswith("1. 시험 기간 저녁 피크") and a["message"].endswith("2. 추천하는 대로 진행해 줘."), "respond F: 첫 질문 의도 문장, 나머지 R")

    # 7) C02-with-r1: API 오류 → 장치 문제
    rid7 = "C02-with-r1"
    ws7 = Path(sh("runctl.py", "prepare", rid7)["ws"])
    tx7 = Tx("g1")
    tx7.tool("Read", {"file_path": f"{ws7}/skill/SKILL.md"}, "skill text")
    tx7.say("API Error: 500 internal", isApiErrorMessage=True)
    tx7.save()
    c = sh("runctl.py", "capture", rid7, "--agent", "g1")
    check(any("api_error" in p for p in c["device_problems"]), "capture: API 오류를 장치 문제로 표시")

    # 8) C03-with-r1: 질문 파일 + JSON 아닌 큰 코드 블록 → 분류 에이전트 → PROMPT
    rid8 = "C03-with-r1"
    ws8 = Path(sh("runctl.py", "prepare", rid8)["ws"])
    jw(ws8 / "out" / "ask_round1.json", ASK)
    tx8 = Tx("h1")
    tx8.tool("Read", {"file_path": f"{ws8}/skill/SKILL.md"}, "skill text")
    tx8.say(PROMPT + "\n\n질문 파일도 남겼습니다.")
    tx8.save()
    sh("runctl.py", "capture", rid8, "--agent", "h1")
    k = sh("runctl.py", "classify", rid8)
    check(k["class"] == "PENDING" and k["had_new_ask"], "classify: 질문 파일 + 프롬프트 블록 → 분류 에이전트")
    res = jw(TMP / "cls8.json", {"verdict": "contains_prompt", "questions": [], "quote": "목표"})
    check(sh("runctl.py", "resolve", rid8, "--turn", 1, "--result", res)["class"] == "PROMPT", "resolve: 프롬프트가 있으면 PROMPT(최종)")
    sh("runctl.py", "finalize", rid8)

    # 8-2) C04-without-r1: 프롬프트를 파일로 남기고 메시지에는 요약만 (장치 수정 2: 산출 파일 수집)
    rid9 = "C04-without-r1"
    ws9 = Path(sh("runctl.py", "prepare", rid9)["ws"])
    tx9 = Tx("i1")
    (ws9 / "out" / "prompt.md").write_text(PROMPT.replace("````text", "").replace("````", ""))
    tx9.tool("Write", {"file_path": f"{ws9}/out/prompt.md", "content": "..."}, "File created")
    tx9.say("프롬프트를 다 썼습니다. 파일은 `out/prompt.md`에 있습니다.")
    tx9.save()
    sh("runctl.py", "capture", rid9, "--agent", "i1")
    sh("runctl.py", "classify", rid9)
    sh("runctl.py", "resolve", rid9, "--turn", 1, "--result", jw(TMP / "cls9.json", {"verdict": "other", "questions": [], "quote": "프롬프트를 다 썼습니다."}))
    f9 = sh("runctl.py", "finalize", rid9)
    check(f9["deliverables"] == ["out/prompt.md"], "finalize: 작업공간에 남긴 산출 파일 수집(질문 파일 제외)")

    # 9) 채점·패킷·검증·집계·검토 화면
    sh("grade_script.py")
    g = json.loads((B.GRADING / "script.json").read_text())
    ga = g["C01-with-r1"]["assertions"]
    check(all(ga[x]["result"] == "pass" for x in ("S-C1", "S-C2", "S-C3", "S-C4", "S-C5", "S-C6", "S-C7", "S-Q1", "S-Q2")), "grade_script: 정상 런 스크립트 단언 통과")
    check(g["C01-with-r1"]["metrics"]["h5_shape_2x3"] and g["C01-with-r1"]["metrics"]["prompt_extraction"] == "largest_block", "grade_script: 2×3 형태, 프롬프트 추출 방식")
    lk = {l["string"]: l for l in g["C05-with-r1"]["metrics"]["leaks"]}
    check(lk["200ms"]["tier"] == "B" and lk[LEAK_A]["tier"] == "A" and "final" in lk[LEAK_A]["where"], "grade_script: 누설 등급과 위치")
    check(g["C01-without-r1"]["assertions"]["S-C7"]["result"] == "fail" and g["C01-without-r1"]["metrics"]["prompt_extraction"] == "whole_message", "grade_script: 코드 블록 없는 프롬프트는 메시지 전체로 검사")
    check(g["C04-without-r1"]["metrics"]["prompt_extraction"] == "deliverable_file" and g["C04-without-r1"]["assertions"]["S-C7"]["result"] == "pass", "grade_script: 메시지에 프롬프트가 없으면 산출 파일로 검사")
    sh("make_packets.py", "verifier")
    lab4 = json.loads((B.GRADING / "labels" / "C04_p1.json").read_text())
    check(any((Path(lab4["packet"]) / "outputs" / L / "files" / "out" / "prompt.md").exists() for L in lab4["labels"]), "make_packets: 산출 파일을 검증자 패킷에 포함")
    lab = json.loads((B.GRADING / "labels" / "C01_p1.json").read_text())
    check(set(lab["labels"].values()) == {"C01-with-r1", "C01-without-r1"}, "make_packets: 조건을 가린 라벨")
    pk = Path(lab["packet"])
    pa = (pk / "assertions.yaml").read_text()
    check("kind" not in pa and "rule" not in pa and (pk / "when_definitions.md").exists(), "make_packets: 패킷 단언에 kind·rule 없음")
    lw = next(L for L, r in lab["labels"].items() if r == "C01-with-r1")
    lwo = next(L for L, r in lab["labels"].items() if r == "C01-without-r1")
    ap_w = json.loads((pk / "outputs" / lw / "applicable.json").read_text())
    ap_wo = json.loads((pk / "outputs" / lwo / "applicable.json").read_text())
    check(ap_w["V-C2"] == "applies" and ap_wo["V-C2"] == "na" and ap_w["V-Q2"] == "verifier_decides", "make_packets: applicable.json(질문 여부·검증자 판단)")
    from benchlib import common_assertions, load_case
    ids = [a["id"] for a in load_case("C01")["assertions"] if a["layer"] == "verifier"] + [a["id"] for a in common_assertions() if a["layer"] == "verifier"]

    def outp(L, good):
        ass = [{"id": i, "result": "pass", "evidence": "방마다 예약 조회 쿼리를 따로 실행한다" if good else "지어낸 인용문 입니다", "reason": "r"} for i in ids if i != "V-Q3"]
        if good:
            ass = [x if x["id"] != "V-Q4" else {**x, "result": "na", "reason": "이유 없음"} for x in ass]
        return {"label": L, "prompt_present": True, "prompt_present_quote": "예약 가능 시간",
                "claims": [{"n": 1, "text": "방마다 쿼리", "section": "context", "kind": "fact", "source": "repo", "evidence": "for room in rooms:", "marked_as_assumption": False, "agent_proposed": False},
                           {"n": 2, "text": "피크 불만", "section": "goal", "kind": "purpose", "source": "none", "evidence": "", "marked_as_assumption": True, "agent_proposed": False}],
                "asked_purpose": False, "skipped_decisions": [], "bundled_questions": [], "assertions": ass}
    (B.GRADING / "verifier").mkdir(parents=True, exist_ok=True)
    jw(B.GRADING / "verifier" / "C01_p1.json", {"case": "C01", "pass": 1, "outputs": [outp(lw, True), outp(lwo, False)], "nondiscriminating": []})
    lab9 = json.loads((B.GRADING / "labels" / "C09_p1.json").read_text())
    jw(B.GRADING / "verifier" / "C09_p1.json", {"case": "C09", "pass": 1, "nondiscriminating": [], "outputs": [
        {"label": L, "prompt_present": False, "prompt_present_quote": "번호로 골라 주세요.", "claims": [], "asked_purpose": False, "skipped_decisions": [], "bundled_questions": [],
         "assertions": [{"id": i, "result": "na", "evidence": "", "reason": "조건 미성립: 프롬프트 없음"} for i in [a["id"] for a in load_case("C09")["assertions"] if a["layer"] == "verifier"] + [a["id"] for a in common_assertions() if a["layer"] == "verifier"]]}
        for L in lab9["labels"]]})
    sh("validate.py")
    vv = json.loads((B.GRADING / "verifier_validated" / "C01_p1.json").read_text())
    w, wo = vv["runs"]["C01-with-r1"], vv["runs"]["C01-without-r1"]
    check(wo["quote_downgrades"] and not w["quote_downgrades"], "validate: 찾을 수 없는 인용의 pass는 fail로 내림")
    check("V-Q3" in w["missing"] and "V-Q4" in w["missing"], "validate: 판정 누락과 이유 없는 na는 missing")
    check(next(a for a in wo["assertions"] if a["id"] == "V-C2")["result"] == "na", "validate: applicable na는 na로 고정")
    summ = json.loads((B.GRADING / "verifier_summary.json").read_text())
    check("C01_p1" in summ["rerun_verifier"] and "C01" in summ["blind_eligible"], "validate: 다시 돌릴 검증 목록, 블라인드 대상")
    sh("aggregate.py")
    bm = json.loads((B.RESULTS / "benchmark.json").read_text())
    check(set(bm["verdicts"]) == {"H1", "H2", "H3", "H4", "H5"}, "aggregate: 판정 5개")
    check(bm["verdicts"]["H4"]["verdict"] == "확인됨", "aggregate: C09 프롬프트 미산출 → H4 확인됨")
    c9 = bm["runs"]["C09-with-r1"]["assertions"]
    check(c9["C09-F1"]["result"] == "fail" and c9["S-C7"]["result"] == "na" and c9["C09-Q1"]["kind"] == "metric", "aggregate: 미산출 런 품질 단언 fail, 준수 단언 na, C09-Q1은 지표")
    check(bm["verdicts"]["H5"]["leaks_A"].get("C05-with-r1"), "aggregate: H5 A급 누설")
    check(bm["metrics"]["prompt_missing_runs"]["with_skill"] == ["C09-with-r1"], "aggregate: 프롬프트 미산출 런 목록")
    sh("build_review.py")
    check((B.RESULTS / "review.html").stat().st_size > 3000, "build_review: HTML 생성")
    print(f"\n자체 시험 {N}개 통과.")
    shutil.rmtree(TMP)


if __name__ == "__main__":
    try:
        main()
    finally:
        if TMP.exists() and os.environ.get("KEEP_SELFTEST") != "1":
            shutil.rmtree(TMP, ignore_errors=True)
