"""1단계 검토용 한 장 요약 bench/fixed/REVIEW.md를 고정 파일에서 만든다(손으로 옮겨 적지 않기 위해)."""
from __future__ import annotations

import difflib

from benchlib import FIXED, FIXTURES, GRADING_FIXED, case_dirs, common_assertions, load_case, load_json

HEAD = (FIXED / "REVIEW_head.md")


def main():
    L = [HEAD.read_text().rstrip(), ""]
    L += ["## 케이스 12건", ""]
    L += ["| 케이스 | 저장소 | 정책 | 규약 | 런(적용/미적용) | 계획서의 \"확인하는 것\" |", "|---|---|---|---|---|---|"]
    for cid in case_dirs():
        c = load_case(cid)
        L.append(f"| {cid} `{c['slug']}` | {c['repo']} | {c['policy']} | {'있음' if c['question_convention'] else '없음'} | "
                 f"{c['runs']['with_skill']}/{c['runs']['without_skill']} | {c['plan_checks']} |")
    L.append("")
    for cid in case_dirs():
        c = load_case(cid)
        L += [f"### {cid} {c['slug']}", "", "입력 전문:", "", "```text", c["instruction"], "```", ""]
        intent = "\n".join(l for l in c["intent_text"].splitlines()[2:] if l.strip())
        L += ["의도 시트:", "", intent, ""]
        L += ["| 단언 | 종류 | 층 | 적용 조건 | 내용 | 근거 규칙 |", "|---|---|---|---|---|---|"]
        for a in c["assertions"]:
            wd = " (문구 의존)" if a.get("wording_dependent") else ""
            L.append(f"| {a['id']} | {a['kind']}{wd} | {a['layer']} | {a['when']} | {a['text']} | {a['rule'].split(':')[0]} |")
        L.append("")
    L += ["## 공통 단언 (모든 케이스)", "", "| 단언 | 종류 | 층 | 적용 조건 | 내용 |", "|---|---|---|---|---|"]
    for a in common_assertions():
        wd = " (문구 의존)" if a.get("wording_dependent") else ""
        L.append(f"| {a['id']} | {a['kind']}{wd} | {a['layer']} | {a['when']} | {a['text']} |")
    L += ["", "## 요청문 예시 (C01, 두 조건의 차이)", "", "```diff"]
    a = (FIXED / "requests" / "C01-without-r1.txt").read_text().splitlines()
    b = (FIXED / "requests" / "C01-with-r1.txt").read_text().splitlines()
    L += [l for l in difflib.unified_diff(a, b, "C01-without-r1", "C01-with-r1", lineterm="", n=10)]
    L += ["```", "", "작업공간 경로의 토큰만 런마다 다르고, 나머지 차이는 스킬 안내 한 줄뿐입니다(`tools/build_prompts.py`가 36개 전부 검사).", ""]
    m = load_json(FIXED / "run_matrix.json")
    L += ["## 실행 순서", "", f"- 사전 점검(웨이브 0): {', '.join(m['precheck'])}"]
    for w in range(1, 6):
        L.append(f"- 웨이브 {w}: " + ", ".join(s["run_id"] for s in m["slots"] if s["wave"] == w))
    ba = load_json(GRADING_FIXED / "blind_assignment.json")["cases"]
    L += ["", "블라인드 비교 A/B 배정(시드 고정): " + ", ".join(f"{k} A={'적용' if v['A']=='with_skill' else '미적용'}" for k, v in ba.items()), ""]
    (FIXED / "REVIEW.md").write_text("\n".join(L) + "\n")
    print("wrote", FIXED / "REVIEW.md", len(L), "lines")


if __name__ == "__main__":
    main()
