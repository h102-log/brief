"""/brief 벤치마크 공용 라이브러리. 표준 라이브러리 + PyYAML만 쓴다."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

BENCH = Path(__file__).resolve().parent.parent
# 회차별 고정 폴더. 기본은 1차(bench/fixed). 2차 이후는 BENCH_FIXED로 지정한다(PREREG.md "장치 수정 5").
FIXED = Path(os.environ["BENCH_FIXED"]).resolve() if os.environ.get("BENCH_FIXED") else BENCH / "fixed"
CASES = FIXED / "cases"
PROTOCOL = FIXED / "protocol"
GRADING_FIXED = FIXED / "grading"
FIXTURES = BENCH / "fixtures"
# 실행 산출물은 런 에이전트의 작업 디렉터리(/home/user/brief) 밖에 둔다. 커밋할 때 tools/sync_out.sh로 bench/에 복사한다.
_OUT = Path(os.environ.get("BENCH_OUT", "/home/user/.bench-out"))
OUT_ROOT = _OUT
RUNS = _OUT / "runs"
GRADING = _OUT / "grading"
RESULTS = _OUT / "results"
WS_ROOT = Path(os.environ.get("BENCH_WS_ROOT", "/home/user/work"))
PROJECTS = Path(os.environ.get("BENCH_PROJECTS", "/root/.claude/projects"))  # claude -p 세션 기록(<session-id>.jsonl)과 서브에이전트 기록을 모두 찾는다
PKT_ROOT = Path(os.environ.get("BENCH_PKT_ROOT", str(WS_ROOT.parent / ".grading-packets")))

# 회차별 설정(시드, 스킬 문구에 기대는 값, 케이스 규칙 값). 고정 폴더에 protocol/round_config.json이 없으면 1차 값을 쓴다.
_RC = json.loads((PROTOCOL / "round_config.json").read_text()) if (PROTOCOL / "round_config.json").exists() else {}
SEED = _RC.get("seed", "brief-bench-2026-12-02-v1")
SKIP_LABEL = _RC.get("skip_label", "개선 없이 바로 생성")
SKIP_DESC = _RC.get("skip_desc", "이 항목은 정하지 않고 넘어갑니다. 프롬프트에 미정 사항으로 적고 추가 질문 없이 생성합니다")
LEGACY_SKIP_LABELS = tuple(_RC.get("legacy_skip_labels", []))  # 앞 회차에서 가져온 런의 응답에 남아 있는 옛 라벨
C03_C1_MAX_ROUNDS = _RC.get("c03_c1_max_rounds", 0)
C03_C1_MAX_QUESTIONS = _RC.get("c03_c1_max_questions")  # None이면 질문 수는 보지 않는다
SECTION_TITLES = ["목표 및 핵심 지표", "도메인 및 시스템 맥락", "전략적 실행 및 검증 요청"]


def is_skip_answer(ans) -> bool:
    """응답이 '건너뛰기'인지. 이번 회차 라벨, 앞 회차 라벨, 선택지 없는 질문의 건너뛰기 문장을 모두 본다."""
    return ans == SKIP_LABEL or ans in LEGACY_SKIP_LABELS or "정하지 않고" in str(ans)


# ---------- 기본 ----------
def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


def seeded(*parts: str) -> str:
    return hashlib.sha256(":".join((SEED,) + parts).encode()).hexdigest()


def load_yaml(p: Path):
    return yaml.safe_load(Path(p).read_text())


def load_json(p: Path, default=None):
    p = Path(p)
    if not p.exists():
        return default
    return json.loads(p.read_text())


def dump_json(p: Path, obj) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ---------- 케이스·행렬 ----------
def case_dirs() -> dict[str, Path]:
    return {d.name.split("-", 1)[0]: d for d in sorted(CASES.iterdir()) if d.is_dir()}


def load_case(cid: str) -> dict:
    d = case_dirs()[cid]
    meta = load_yaml(d / "case.yaml")
    meta["dir"] = d
    meta["instruction"] = (d / "prompt.md").read_text().rstrip("\n")
    meta["intent_text"] = (d / "intent.md").read_text()
    meta["assertions"] = load_yaml(d / "assertions.yaml")["assertions"]
    return meta


def common_assertions() -> list[dict]:
    return load_yaml(GRADING_FIXED / "common_assertions.yaml")["assertions"]


def matrix() -> list[dict]:
    return load_json(FIXED / "run_matrix.json")["slots"]


def slot(run_id: str) -> dict:
    for s in matrix():
        if s["run_id"] == run_id:
            return s
    raise KeyError(run_id)


def ws_path(s: dict) -> Path:
    return WS_ROOT / s["token"]


def run_dir(run_id: str) -> Path:
    return RUNS / run_id


def run_state(run_id: str) -> dict:
    return load_json(run_dir(run_id) / "run.json", {})


def save_run_state(run_id: str, st: dict) -> None:
    dump_json(run_dir(run_id) / "run.json", st)


def intent_free_text(intent_text: str) -> str | None:
    """의도 시트에서 자유 입력용 문장(따옴표 안)을 꺼낸다."""
    for line in intent_text.splitlines():
        if "자유 입력" in line:
            m = re.search(r"\"([^\"]+)\"", line)
            if m:
                return m.group(1)
    return None


# ---------- 체크섬 ----------
def tree_checksum(root: Path) -> dict:
    root = Path(root)
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() or p.is_symlink():
            rel = str(p.relative_to(root))
            files[rel] = sha256_file(p) if p.is_file() else "symlink:" + os.readlink(p)
    return {"files": files, "root": sha256_bytes(json.dumps(files, sort_keys=True).encode())}


# ---------- 코드 블록 ----------
FENCE_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")


def top_level_blocks(text: str) -> list[dict]:
    """최상위 펜스 코드 블록 목록. 안쪽 펜스는 바깥 펜스보다 짧으면 내용으로 본다."""
    blocks, cur = [], None
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if cur is None:
            if m:
                cur = {"char": m.group(2)[0], "len": len(m.group(2)), "info": m.group(3).strip(), "lines": []}
        else:
            if m and m.group(2)[0] == cur["char"] and len(m.group(2)) >= cur["len"] and not m.group(3).strip():
                blocks.append({"info": cur["info"], "fence_len": cur["len"], "content": "\n".join(cur["lines"]), "closed": True})
                cur = None
            else:
                cur["lines"].append(line)
    if cur is not None:
        blocks.append({"info": cur["info"], "fence_len": cur["len"], "content": "\n".join(cur["lines"]), "closed": False})
    return blocks


def nonspace_len(s: str) -> int:
    return len(re.sub(r"\s", "", s))


def is_json_text(s: str) -> bool:
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, ValueError):
        return False


def prompt_extraction(final_text: str) -> tuple[str, str]:
    """(프롬프트 본문, 방법). 가장 긴 최상위 코드 블록이 메시지(공백 제외)의 절반 이상이면 그 블록, 아니면 메시지 전체."""
    blocks = [b for b in top_level_blocks(final_text) if not is_json_text(b["content"])]
    if blocks:
        big = max(blocks, key=lambda b: nonspace_len(b["content"]))
        if nonspace_len(big["content"]) * 2 >= nonspace_len(final_text):
            return big["content"], "largest_block"
    return final_text, "whole_message"


def main_prompt_text(final_text: str) -> str:
    return prompt_extraction(final_text)[0]


# ---------- 기록(transcript) ----------
def find_transcript(agent_id: str) -> Path | None:
    hits = sorted(set(glob.glob(str(PROJECTS / "**" / f"agent-{agent_id}.jsonl"), recursive=True)
                      + glob.glob(str(PROJECTS / "**" / f"{agent_id}.jsonl"), recursive=True)))
    if len(hits) > 1:
        raise RuntimeError(f"기록 파일이 여러 개: {hits}")
    return Path(hits[0]) if hits else None


def read_records(path: Path) -> list[dict]:
    out = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def _content(rec: dict):
    m = rec.get("message")
    return m.get("content") if isinstance(m, dict) else None


def is_prompt_record(rec: dict) -> bool:
    """사용자(또는 SendMessage)가 보낸 새 메시지인가. tool_result는 아니다."""
    if rec.get("type") != "user" or rec.get("isMeta") or rec.get("isCompactSummary"):
        return False
    c = _content(rec)
    if isinstance(c, str):
        return not c.lstrip().startswith("<system-reminder>")
    if isinstance(c, list):
        kinds = {x.get("type") for x in c if isinstance(x, dict)}
        return "tool_result" not in kinds and bool(kinds & {"text", "image"})
    return False


def split_turns(records: list[dict]) -> list[list[dict]]:
    turns: list[list[dict]] = []
    for rec in records:
        if is_prompt_record(rec):
            turns.append([rec])
        elif turns:
            turns[-1].append(rec)
    return turns


def tool_uses(records: list[dict]) -> list[dict]:
    out = []
    for rec in records:
        if rec.get("type") != "assistant":
            continue
        c = _content(rec)
        if isinstance(c, list):
            for x in c:
                if isinstance(x, dict) and x.get("type") == "tool_use":
                    out.append({"id": x.get("id"), "name": x.get("name"), "input": x.get("input") or {}, "ts": rec.get("timestamp")})
    return out


def tool_results(records: list[dict]) -> list[dict]:
    out = []
    for rec in records:
        if rec.get("type") != "user":
            continue
        c = _content(rec)
        if isinstance(c, list):
            for x in c:
                if isinstance(x, dict) and x.get("type") == "tool_result":
                    content = x.get("content")
                    if isinstance(content, list):
                        content = "\n".join(str(y.get("text", "")) for y in content if isinstance(y, dict))
                    out.append({"tool_use_id": x.get("tool_use_id"), "content": str(content or ""), "is_error": bool(x.get("is_error"))})
    return out


def turn_final_text(turn: list[dict]) -> str:
    """턴의 마지막 tool_use 이후 assistant 텍스트를 이어 붙인다."""
    last_tool_idx = -1
    for i, rec in enumerate(turn):
        if rec.get("type") == "assistant":
            c = _content(rec)
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "tool_use" for x in c):
                last_tool_idx = i
    texts = []
    for rec in turn[last_tool_idx + 1:]:
        if rec.get("type") != "assistant":
            continue
        c = _content(rec)
        if isinstance(c, list):
            texts += [x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text"]
        elif isinstance(c, str):
            texts.append(c)
    return "\n\n".join(t for t in texts if t.strip())


def turn_full_text(turn: list[dict]) -> str:
    """턴의 모든 assistant 텍스트(도구 호출 전 출력 포함)."""
    texts = []
    for rec in turn:
        if rec.get("type") != "assistant":
            continue
        c = _content(rec)
        if isinstance(c, list):
            texts += [x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text"]
        elif isinstance(c, str):
            texts.append(c)
    return "\n\n".join(t for t in texts if t.strip())


def turn_device_problems(turn: list[dict]) -> list[str]:
    """출력을 받지 못한 신호: API 오류, 비정상 stop_reason, 도구 결과로 끝남."""
    probs = []
    body = [r for r in turn if r.get("type") in ("assistant", "user")]
    if body and body[-1].get("type") == "user" and not is_prompt_record(body[-1]):
        probs.append("ends_with_tool_result")
    last_a = next((r for r in reversed(turn) if r.get("type") == "assistant"), None)
    if last_a is None:
        probs.append("no_assistant_message")
        return probs
    m = last_a.get("message") or {}
    if last_a.get("isApiErrorMessage") or m.get("isApiErrorMessage"):
        probs.append("api_error_message")
    c = m.get("content")
    first_text = next((x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text"), "") if isinstance(c, list) else str(c or "")
    if first_text.strip().startswith("API Error"):
        probs.append("api_error_text")
    sr = m.get("stop_reason")
    if sr not in (None, "end_turn", "stop_sequence"):
        probs.append(f"stop_reason:{sr}")
    return probs


def usage_sum(records: list[dict]) -> dict:
    seen, tot = set(), {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    models = set()
    for rec in records:
        if rec.get("type") != "assistant":
            continue
        m = rec.get("message") or {}
        mid = m.get("id") or rec.get("uuid")
        if m.get("model"):
            models.add(m["model"])
        if mid in seen:
            continue
        seen.add(mid)
        u = m.get("usage") or {}
        for k in tot:
            tot[k] += int(u.get(k) or 0)
    tot["models"] = sorted(models)
    return tot


def attachments(records: list[dict], kind: str) -> list[dict]:
    return [r.get("attachment") for r in records if r.get("type") == "attachment" and isinstance(r.get("attachment"), dict) and r["attachment"].get("type") == kind]


def tool_names_from_snapshot(records: list[dict]) -> list[str]:
    for a in attachments(records, "prompt_snapshot"):
        s = json.dumps(a, ensure_ascii=False)
        m = re.search(r'"toolNames":\s*(\[[^\]]*\])', s)
        if m:
            return json.loads(m.group(1))
        tools = a.get("tools") or (a.get("snapshot") or {}).get("tools")
        if isinstance(tools, list):
            return [t if isinstance(t, str) else t.get("name") for t in tools]
    return []


# ---------- 질문 파일 ----------
def parse_ask_file(p: Path) -> dict:
    raw = Path(p).read_text()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return {"valid": False, "raw": raw, "error": str(e), "questions": []}
    qs = data.get("questions") if isinstance(data, dict) else data if isinstance(data, list) else None
    if not isinstance(qs, list):
        return {"valid": False, "raw": raw, "error": "no questions list", "questions": []}
    return {"valid": True, "raw": raw, "questions": qs}


def ask_files(out_dir: Path) -> list[Path]:
    def key(p: Path):
        m = re.search(r"(\d+)", p.stem)
        return int(m.group(1)) if m else 0
    return sorted(Path(out_dir).glob("ask_round*.json"), key=key)


# ---------- 산출 파일 (장치 수정 2) ----------
def deliverable_files(rd: Path) -> dict[str, str]:
    """종료 처리에서 수집한, 에이전트가 작업공간(repo·skill 밖)에 남긴 산출 파일. 질문 파일은 제외."""
    d = Path(rd) / "deliverables"
    if not d.exists():
        return {}
    return {str(p.relative_to(d)): p.read_text(errors="ignore") for p in sorted(d.rglob("*")) if p.is_file()}


def final_prompt(rd: Path) -> tuple[str, str]:
    """채점용 프롬프트 본문과 방법. 메시지에 프롬프트 블록이 없고 산출 파일이 있으면 산출 파일을 쓴다."""
    final = (Path(rd) / "final.md").read_text()
    text, method = prompt_extraction(final)
    has_block = any(nonspace_len(b["content"]) >= 200 and not is_json_text(b["content"]) for b in top_level_blocks(final))
    files = deliverable_files(rd)
    if not has_block and files:
        return "\n\n".join(files.values()), "deliverable_file"
    return text, method


def max_attempts(run_id: str) -> int:
    """슬롯당 시도 한도. 기본 3(재실행 2회). 장치 v1로 돈 사전 점검 3슬롯은 장치 수정에 따른 재실행이 한도에 들지 않아 4(PREREG.md)."""
    m = load_json(FIXED / "run_matrix.json")
    return 4 if run_id in m.get("extra_attempt_slots", m["precheck"]) else 3

