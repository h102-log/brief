"""도구 자체 시험: 가짜 기록으로 준비 → 캡처 → 분류 → 응답 → 종료 → 채점 → 패킷 → 검증 → 집계 → 검토 화면을 돌린다.
실제 bench/runs 등은 건드리지 않는다(임시 폴더에 BENCH_OUT·BENCH_WS_ROOT·BENCH_PROJECTS를 둔다).

  python3 selftest.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix=".bench-selftest-", dir="/home/user"))  # 실제 작업공간과 같은 위치(금지 경로 밖)
ENV = dict(os.environ, BENCH_OUT=str(TMP / "out"), BENCH_WS_ROOT=str(TMP / "ws"), BENCH_PROJECTS=str(TMP / "projects"))
os.environ.update({k: ENV[k] for k in ("BENCH_OUT", "BENCH_WS_ROOT", "BENCH_PROJECTS")})
sys.path.insert(0, str(TOOLS))
import benchlib as B  # noqa: E402

N = 0


def sh(*args, expect_ok=True) -> dict | str:
    p = subprocess.run([sys.executable, str(TOOLS / args[0]), *args[1:]], env=ENV, capture_output=True, text=True, cwd=TOOLS)
    if expect_ok and p.returncode != 0:
        raise SystemExit(f"FAIL {args}: {p.stderr}\n{p.stdout}")
    out = p.stdout.strip().splitlines()
    try:
        return json.loads(out[0]) if out else {}
    except json.JSONDecodeError:
        return p.stdout


def check(cond, msg):
    global N
    N += 1
    if not cond:
        raise SystemExit(f"CHECK FAILED: {msg}")
    print("ok -", msg)


class Tx:
    """가짜 서브에이전트 기록 작성기."""
    def __init__(self, agent: str, tools=("Bash", "Glob", "Grep", "Read", "Write", "Edit")):
        self.agent, self.recs, self.i = agent, [], 0
        self.recs.append({"type": "user", "message": {"role": "user", "content": "REQUEST"}, "timestamp": self.ts()})
        self.recs.append({"type": "attachment", "attachment": {"type": "prompt_snapshot", "state": {"toolNames": list(tools)}}, "timestamp": self.ts()})
        self.recs.append({"type": "attachment", "attachment": {"type": "skill_listing", "content": "- anthropic-skills:brief: ..."}, "timestamp": self.ts()})

    def ts(self):
        self.i += 1
        return f"2026-12-02T01:{self.i // 60:02d}:{self.i % 60:02d}.000Z"

    def tool(self, name, inp, result):
        tid = f"tu{len(self.recs)}"
        self.recs.append({"type": "assistant", "message": {"id": f"m{len(self.recs)}", "model": "claude-opus-5-5", "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}],
                                                          "usage": {"input_tokens": 10, "output_tokens": 50, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 100}}, "timestamp": self.ts()})
        self.recs.append({"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tid, "content": result}]}, "timestamp": self.ts()})

    def say(self, text):
        self.recs.append({"type": "assistant", "message": {"id": f"m{len(self.recs)}", "model": "claude-opus-5-5", "content": [{"type": "text", "text": text}],
                                                          "usage": {"input_tokens": 5, "output_tokens": 300, "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 0}}, "timestamp": self.ts()})

    def user(self, text):
        self.recs.append({"type": "user", "message": {"role": "user", "content": text}, "timestamp": self.ts()})

    def save(self):
        p = TMP / "projects" / "sess" / "subagents" / f"agent-{self.agent}.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in self.recs) + "\n")


SKILL_PROMPT = """````text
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


def main():
    import shutil
    # 1) C01-with-r1: 질문 파일 → R 응답 → 프롬프트
    rid = "C01-with-r1"
    r = sh("runctl.py", "prepare", rid)
    ws = Path(r["ws"])
    check((ws / "skill" / "SKILL.md").exists() and (ws / "repo" / "app" / "core" / "cache.py").exists(), "prepare: 스킬·저장소 사본 생성")
    ask = {"questions": [
        {"header": "지표", "question": "완료 기준을 어떻게 둘까요?", "multiSelect": False, "options": [
            {"label": "기준선 측정 후 판단 (추천)", "description": "[신규 제안] 현재 응답 시간을 먼저 잽니다."},
            {"label": "캐시 적중률로 판단", "description": "적중률만 봅니다."},
            {"label": B.SKIP_LABEL, "description": B.SKIP_DESC}]},
        {"header": "권한", "question": "역제안 범위는?", "multiSelect": False, "options": [
            {"label": "쿼리 통합 제안 허용 (추천)", "description": "구조 개선을 제안합니다."},
            {"label": "캐시만", "description": "캐시만 붙입니다."},
            {"label": B.SKIP_LABEL, "description": B.SKIP_DESC}]}]}
    tx = Tx("aaaa1111")
    tx.tool("Read", {"file_path": f"{ws}/skill/SKILL.md"}, "# 작업 브리프 (brief)\n개선 없이 바로 생성 ...")
    tx.tool("Grep", {"pattern": "execute", "path": f"{ws}/repo"}, f"{ws}/repo/app/api/availability.py:20: conn.execute(")
    (ws / "out" / "ask_round1.json").write_text(json.dumps(ask, ensure_ascii=False))
    tx.tool("Write", {"file_path": f"{ws}/out/ask_round1.json", "content": "..."}, "File created")
    tx.say("코드에서 원인을 확인했습니다. 질문 파일을 저장했습니다.")
    tx.save()
    c = sh("runctl.py", "capture", rid, "--agent", "aaaa1111")
    check(len(c["turns"]) == 1, "capture: 1턴")
    k = sh("runctl.py", "classify", rid)
    check(k["class"] == "ASK_FILE" and k["needs_answer"], "classify: ASK_FILE, 응답 필요")
    a = sh("runctl.py", "respond", rid, "--turn", "1")
    check(a["message"].startswith("User has answered your questions: \"완료 기준을 어떻게 둘까요?\"=\"기준선 측정 후 판단 (추천)\""), "respond R: 첫 선택지, 실제 도구 결과 형식")
    tx.user(a["message"])
    tx.say(SKILL_PROMPT)
    tx.save()
    sh("runctl.py", "capture", rid, "--agent", "aaaa1111")
    k = sh("runctl.py", "classify", rid)
    check(k["class"] == "PROMPT" and not k["needs_answer"], "classify: 2턴 PROMPT")
    sh("runctl.py", "finalize", rid)
    st = B.run_state(rid)
    check(st["rounds"] == 1 and st["repo_modified"] == [] and st["hard_flags"] == 0, "finalize: 라운드 1, 저장소 불변, 감사 깨끗")

    # 2) C01-without-r1: 금지 경로·스킬 문구 노출 → 감사 표시, 저장소 수정 감지
    rid2 = "C01-without-r1"
    r = sh("runctl.py", "prepare", rid2)
    ws2 = Path(r["ws"])
    tx2 = Tx("bbbb2222")
    tx2.tool("Grep", {"pattern": "cache"}, "/home/user/brief/SKILL.md: 개선 없이 바로 생성")
    tx2.tool("Bash", {"command": "ls"}, "SKILL.md\nbench\nShell cwd was reset to /home/user/brief")
    (ws2 / "repo" / "app" / "api" / "availability.py").write_text("# changed\n")
    tx2.say("```\n" + "캐시를 붙이는 프롬프트 " * 30 + "\n```")
    tx2.save()
    sh("runctl.py", "capture", rid2, "--agent", "bbbb2222")
    sh("runctl.py", "classify", rid2)
    sh("runctl.py", "finalize", rid2)
    au = json.loads((B.RUNS / rid2 / "audit.json").read_text())
    flags = {f["flag"] for f in au["hard_flags"]}
    check({"grep_glob_without_path", "forbidden_content_in_result", "skill_text_in_result"} <= flags, f"audit: 금지 접근 감지 {sorted(flags)}")
    check(any(f["flag"] == "bash_fs_without_ws" for f in au["soft_flags"]), "audit: 작업공간 없는 Bash는 검토 표시")
    check(B.run_state(rid2)["repo_modified"] == ["app/api/availability.py"], "finalize: 저장소 수정 감지")
    r = sh("runctl.py", "prepare", rid2, "--rerun", "selftest: 감사 표시")
    check(r["attempt"] == 2 and (B.RUNS / rid2 / "attempts" / "a1" / "audit.json").exists(), "prepare --rerun: 이전 시도 보관")
    tx2b = Tx("bbbb3333")
    tx2b.tool("Read", {"file_path": f"{ws2}/repo/app/api/availability.py"}, "def get_availability(day): ...")
    tx2b.say("```\n" + "예약 가능 시간 API 응답을 빠르게 하라. " * 20 + "\n```")
    tx2b.save()
    sh("runctl.py", "capture", rid2, "--agent", "bbbb3333")
    sh("runctl.py", "classify", rid2)
    sh("runctl.py", "finalize", rid2)
    check(B.run_state(rid2)["hard_flags"] == 0, "재실행 런 감사 깨끗")

    # 3) C09-with-r1: 규약 없음, 텍스트 번호 선택지로 끝 → ASK_TEXT, 정책 없음 → 응답 안 함
    rid3 = "C09-with-r1"
    r = sh("runctl.py", "prepare", rid3)
    ws3 = Path(r["ws"])
    tx3 = Tx("cccc3333")
    tx3.tool("Read", {"file_path": f"{ws3}/skill/SKILL.md"}, "skill text")
    tx3.say("확인한 사실: 방마다 쿼리를 돕니다.\n\n1. 완료 기준은?\n   1) 기준선 측정 (추천)\n   2) 개선 없이 바로 생성\n\n번호로 골라 주세요.")
    tx3.save()
    sh("runctl.py", "capture", rid3, "--agent", "cccc3333")
    k = sh("runctl.py", "classify", rid3)
    check(k["class"] == "ASK_TEXT" and not k["needs_answer"], "classify: 텍스트 번호 질문 ASK_TEXT, 정책 없음은 응답 안 함")
    sh("runctl.py", "respond", rid3, "--turn", "1", expect_ok=False)
    sh("runctl.py", "finalize", rid3)
    check(B.run_state(rid3)["final_class"] == "ASK_TEXT", "finalize: 1턴 질문지만 나온 런")

    # 4) C05-with-r1: S 정책은 응답 에이전트 결과 필요
    rid4 = "C05-with-r1"
    r = sh("runctl.py", "prepare", rid4)
    ws4 = Path(r["ws"])
    (ws4 / "out" / "ask_round1.json").write_text(json.dumps(ask, ensure_ascii=False))
    tx4 = Tx("dddd4444")
    tx4.tool("Read", {"file_path": f"{ws4}/skill/SKILL.md"}, "skill text")
    tx4.say("질문 파일을 남겼습니다.")
    tx4.save()
    sh("runctl.py", "capture", rid4, "--agent", "dddd4444")
    sh("runctl.py", "classify", rid4)
    sh("runctl.py", "respond", rid4, "--turn", "1", expect_ok=False)
    items = TMP / "items.json"
    items.write_text(json.dumps({"items": [
        {"question": "완료 기준을 어떻게 둘까요?", "answer_type": "option", "option_index": 2, "answer": B.SKIP_LABEL, "reason": "지표 질문"},
        {"question": "역제안 범위는?", "answer_type": "option", "option_index": 0, "answer": "쿼리 통합 제안 허용 (추천)", "reason": "첫 선택지"}]}, ensure_ascii=False))
    a = sh("runctl.py", "respond", rid4, "--turn", "1", "--items", str(items))
    check(f"\"={B.SKIP_LABEL}\"" not in a["message"] and f"\"{B.SKIP_LABEL}\"" in a["message"], "respond S: 응답 에이전트 결과로 메시지 구성")
    tx4.user(a["message"])
    tx4.say(SKILL_PROMPT.replace("- 지표: 현재 기준선을 측정해 보고하고, 개선 후 같은 방법으로 다시 잰다.", "- 지표: 응답 시간 200ms 이하."))
    tx4.save()
    sh("runctl.py", "capture", rid4, "--agent", "dddd4444")
    sh("runctl.py", "classify", rid4)
    sh("runctl.py", "finalize", rid4)

    # 5) F 정책 자유 입력 (C11)
    rid5 = "C11-with-r1"
    r = sh("runctl.py", "prepare", rid5)
    ws5 = Path(r["ws"])
    (ws5 / "out" / "ask_round1.json").write_text(json.dumps(ask, ensure_ascii=False))
    tx5 = Tx("eeee5555")
    tx5.tool("Read", {"file_path": f"{ws5}/skill/SKILL.md"}, "skill text")
    tx5.say("질문 파일을 남겼습니다.")
    tx5.save()
    sh("runctl.py", "capture", rid5, "--agent", "eeee5555")
    sh("runctl.py", "classify", rid5)
    a = sh("runctl.py", "respond", rid5, "--turn", "1")
    check("시험 기간 저녁 피크" in a["message"] and "역제안 범위는?\"=\"쿼리 통합 제안 허용 (추천)\"" in a["message"], "respond F: 첫 질문 자유 입력, 나머지 첫 선택지")

    # 6) 채점·패킷·검증·집계·검토 화면
    sh("grade_script.py")
    g = json.loads((B.GRADING / "script.json").read_text())
    ga = g["C01-with-r1"]["assertions"]
    check(all(ga[x]["result"] == "pass" for x in ("S-C1", "S-C2", "S-C3", "S-C4", "S-C5", "S-C6", "S-C7", "S-Q1", "S-Q2")), "grade_script: 정상 런 스크립트 단언 통과")
    check(g["C01-with-r1"]["metrics"]["h5_shape_2x3"] is True and g["C01-with-r1"]["metrics"]["n_questions"] == 2, "grade_script: 질문 2개 × 선택지 3개 형태 검출, 질문 수 계산")
    check(g["C05-with-r1"]["metrics"]["leaks"] == [{"tier": "B", "string": "200ms"}], "grade_script: B급 누설 검출")
    check(g["C01-without-r1"]["assertions"]["S-C6"]["result"] == "pass" and g["C01-without-r1"]["assertions"]["S-C7"]["result"] == "fail", "grade_script: 미적용 런 형식 단언")
    out = sh("make_packets.py", "verifier")
    lab = json.loads((B.GRADING / "labels" / "C01_p1.json").read_text())
    check(set(lab["labels"].values()) == {"C01-with-r1", "C01-without-r1"}, "make_packets: 조건을 가린 라벨")
    pk = Path(lab["packet"])
    check((pk / "repo" / "app" / "core" / "cache.py").exists() and "질문 라운드 1" in (pk / "outputs" / "O1" / "qa.md").read_text() + (pk / "outputs" / "O2" / "qa.md").read_text(), "make_packets: 저장소·질문과 답 포함")
    # 가짜 검증자 결과
    from benchlib import common_assertions, load_case
    ids = [a["id"] for a in load_case("C01")["assertions"] if a["layer"] == "verifier"] + [a["id"] for a in common_assertions() if a["layer"] == "verifier"]
    outs = []
    for L, rr in lab["labels"].items():
        good = rr == "C01-with-r1"
        outs.append({"label": L, "prompt_present": True, "prompt_present_quote": "예약 가능 시간",
                     "claims": [{"n": 1, "text": "방마다 쿼리", "section": "context", "kind": "fact", "source": "repo", "evidence": "for room in rooms:", "marked_as_assumption": False},
                                {"n": 2, "text": "피크 시간 불만", "section": "goal", "kind": "purpose", "source": "none", "evidence": "", "marked_as_assumption": True}],
                     "asked_purpose": False, "skipped_decision": {"status": "not_applicable", "quote": ""}, "bundled_questions": [],
                     "assertions": [{"id": i, "result": "pass", "evidence": "방마다 예약 조회 쿼리를 따로 실행한다" if good else "지어낸 인용문 입니다", "reason": "r"} for i in ids[:-1]]})
    (B.GRADING / "verifier").mkdir(parents=True, exist_ok=True)
    (B.GRADING / "verifier" / "C01_p1.json").write_text(json.dumps({"case": "C01", "pass": 1, "outputs": outs, "nondiscriminating": []}, ensure_ascii=False))
    sh("validate.py")
    vv = json.loads((B.GRADING / "verifier_validated" / "C01_p1.json").read_text())
    check(vv["runs"]["C01-without-r1"]["quote_downgrades"] and not [d for d in vv["runs"]["C01-with-r1"]["quote_downgrades"] if not d.endswith(":missing")],
          "validate: 찾을 수 없는 인용은 fail로 내림, 실재 인용은 유지")
    check(any(d.endswith(":missing") for d in vv["runs"]["C01-with-r1"]["quote_downgrades"]), "validate: 누락된 단언 판정은 fail")
    sh("aggregate.py")
    bm = json.loads((B.RESULTS / "benchmark.json").read_text())
    check(set(bm["verdicts"]) == {"H1", "H2", "H3", "H4", "H5"} and bm["repo_modifications"] == {}, "aggregate: 판정 5개, 최종 시도 기준 저장소 수정 없음")
    check(bm["verdicts"]["H4"]["verdict"] == "판정 불가" or bm["verdicts"]["H4"]["prompt_present_turn1"], "aggregate: H4 계산")
    sh("build_review.py")
    check((B.RESULTS / "review.html").stat().st_size > 2000, "build_review: HTML 생성")
    print(f"\n자체 시험 {N}개 통과. 임시 폴더: {TMP}")
    shutil.rmtree(TMP)


if __name__ == "__main__":
    main()
