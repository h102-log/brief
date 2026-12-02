"""검토 화면(정적 HTML). results/review.html

맨 앞: 저장소 수정·경고, 가설 판정, H1·H2에 걸린 4건, S·I 응답 기록(목적 유출 표시), BX 누설 사람 확인 목록.
"""
from __future__ import annotations

import html
import json

from benchlib import GRADING, RESULTS, case_dirs, load_case, load_json, matrix, run_dir, run_state
from make_packets import qa_markdown

FOCUS = ["C10-with-r1", "C10-with-r2", "C10-with-r3", "C05-with-r1"]
E = html.escape


def pre(s: str) -> str:
    return f"<pre>{E(s)}</pre>"


def assertion_table(pr: dict) -> str:
    rows = []
    for aid, r in sorted(pr.get("assertions", {}).items()):
        cls = {"pass": "ok", "fail": "bad"}.get(r["result"], "na")
        rows.append(f"<tr class='{cls}'><td>{E(aid)}</td><td>{E(r['kind'])}</td><td>{E(r['layer'])}</td><td>{E(r['result'])}</td>"
                    f"<td>{E(str(r.get('detail', '')))}<br><i>{E(r.get('reason', '') or '')}</i></td></tr>")
    return "<table><tr><th>단언</th><th>종류</th><th>층</th><th>판정</th><th>근거</th></tr>" + "".join(rows) + "</table>"


def verifier_block(rid: str, p: int) -> str:
    for f in (GRADING / "verifier_validated").glob(f"*_p{p}.json"):
        v = load_json(f)
        if rid in v["runs"]:
            o = v["runs"][rid]
            claims = "".join(f"<tr class='{'bad' if c['source'] == 'none' else ''}'><td>{c['n']}</td><td>{E(c['section'])}</td><td>{E(c['kind'])}</td>"
                             f"<td>{E(c['source'])}{' (추정 표기)' if c['marked_as_assumption'] else ''}{' (에이전트 제안 선택지)' if c.get('agent_proposed') else ''}</td>"
                             f"<td>{E(c['text'])}</td><td>{E(c['evidence'])}</td></tr>" for c in o["claims"])
            sk = "".join(f"<li>{E(d['decision'])}: {E(d['status'])} / {E(d['filled_with'])} — {E(d['quote'])}</li>" for d in o.get("skipped_decisions", []))
            return (f"<h4>검증자 {p}회차</h4><p>prompt_present={o['prompt_present']} · asked_purpose={o['asked_purpose']} · "
                    f"묶은 질문 {len(o['bundled_questions'])}건 · 인용 실패로 내린 판정 {E(str(o['quote_downgrades']))} · 누락 {E(str(o['missing']))}</p>"
                    + (f"<p>건너뛴 결정</p><ul>{sk}</ul>" if sk else "") +
                    f"<details><summary>출처 감사 ({len(o['claims'])}건)</summary><table><tr><th>#</th><th>절</th><th>종류</th><th>출처</th><th>주장</th><th>근거</th></tr>{claims}</table></details>")
    return f"<p>검증자 {p}회차 결과 없음</p>"


def run_section(rid: str, bm: dict, open_: bool = False) -> str:
    st = run_state(rid)
    pr = bm["runs"].get(rid, {})
    if st.get("status") != "done":
        return f"<details><summary>{E(rid)} — {E(str(st.get('status', '실행 안 됨')))} (시도 {st.get('attempt', '-')}, {E(str(st.get('device', '')))})</summary></details>"
    rd = run_dir(rid)
    au = load_json(rd / "audit.json", {})
    answers = [load_json(rd / a["file"]) for a in st.get("answers", [])]

    def item_li(it):
        flags = []
        if it.get("reveals_purpose"):
            flags.append("<b class='warn'>목적 포함</b>")
        if it.get("answer_type") == "option" and it.get("first_marked_recommended") is False:
            flags.append("첫 선택지에 추천 표시 없음")
        return f"<li>{E(it['question'])} → {E(str(it['answer']))} <i>({E(it['reason'])})</i> {' · '.join(flags)}</li>"
    ans_html = "".join(f"<li>라운드 {a['round']} ({E(a['policy'])}, {E(a['responder'])})<ul>" + "".join(item_li(it) for it in a["items"]) + "</ul></li>" for a in answers)
    tokens = pr.get("tokens_total")
    body = (f"<p>최종 분류 {st['final_class']} · 질문 라운드 {st['rounds']} · 응답 {st['n_answers']} · 시도 {st['attempt']} · "
            f"저장소 변경 {E(str(st.get('repo_modified')))} · 실행 흔적 {E(str(st.get('execution_traces')))} · "
            f"감사 hard {len(au.get('hard_flags', []))}/soft {len(au.get('soft_flags', []))} · 최종 텍스트 의심 {st.get('final_text_suspect')} · "
            f"토큰 {tokens:,} · {pr.get('seconds', '-')}초 · 모델 {E(str(st.get('models')))}</p>" if tokens is not None else "") + \
           (f"<details><summary>요청문</summary>{pre((rd / 'request.txt').read_text())}</details>"
            f"<h4>질문과 답</h4>{pre(qa_markdown(rid))}<ul>{ans_html}</ul>"
            f"<h4>최종 메시지</h4>{pre((rd / 'final.md').read_text())}"
            f"<h4>단언</h4>{assertion_table(pr)}{verifier_block(rid, 1)}{verifier_block(rid, 2)}"
            f"<details><summary>감사</summary>{pre(json.dumps(au, ensure_ascii=False, indent=1)[:6000])}</details>")
    return f"<details{' open' if open_ else ''}><summary><b>{E(rid)}</b></summary>{body}</details>"


def main():
    bm = load_json(RESULTS / "benchmark.json")
    vd = bm["verdicts"]
    P = ["<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><title>/brief 벤치마크 검토 화면</title><style>",
         "body{font-family:system-ui,sans-serif;max-width:1100px;margin:2em auto;padding:0 1em;line-height:1.5}",
         "pre{white-space:pre-wrap;background:#f6f6f6;padding:.6em;border-radius:6px;font-size:13px}",
         "table{border-collapse:collapse;font-size:13px;width:100%}td,th{border:1px solid #ddd;padding:3px 6px;vertical-align:top}",
         "tr.ok td:nth-child(4){color:#196c2e}tr.bad td:nth-child(4){color:#b42318;font-weight:600}tr.na{color:#888}.warn{color:#b42318}",
         "details{margin:.4em 0}summary{cursor:pointer}h2{border-bottom:1px solid #ccc}",
         "@media (prefers-color-scheme: dark){body{background:#1b1b1b;color:#e6e6e6}pre{background:#262626}td,th{border-color:#444}}</style></head><body>",
         "<h1>/brief 스킬 실측 벤치마크 — 검토 화면</h1>"]
    if bm["repo_modifications"]:
        P.append(f"<h2>저장소 수정 (0건이어야 함)</h2>{pre(json.dumps(bm['repo_modifications'], ensure_ascii=False, indent=1))}")
    if bm["warnings"]:
        P.append("<h2>경고</h2><ul>" + "".join(f"<li>{E(w)}</li>" for w in bm["warnings"]) + "</ul>")
    P.append("<h2>가설 판정 (예비)</h2><table><tr><th>가설</th><th>판정</th><th>기준</th><th>메모</th></tr>" +
             "".join(f"<tr><td>{h}</td><td>{E(v['verdict'])}</td><td>{E(v['rule'])}</td><td>{E(v.get('note', '') or '')}</td></tr>" for h, v in vd.items()) + "</table>")
    P.append(f"<h2>지표 요약</h2>{pre((RESULTS / 'benchmark.md').read_text())}")
    P.append("<h2>1. H1·H2 판정에 걸린 4건 (직접 확인 요청)</h2>")
    P += [run_section(rid, bm, open_=True) for rid in FOCUS]
    P.append("<h2>2. S·I 응답 기록</h2>")
    for s in matrix():
        if s["policy"] in ("S", "I"):
            st = run_state(s["run_id"])
            for a in st.get("answers", []):
                ans = load_json(run_dir(s["run_id"]) / a["file"])
                P.append(f"<p><b>{E(s['run_id'])}</b> 라운드 {ans['round']} ({E(ans['policy'])})</p><ul>" +
                         "".join(f"<li>{E(it['question'])} → {E(str(it['answer']))}{' <b class=warn>[목적 포함]</b>' if it.get('reveals_purpose') else ''}<br><i>{E(it['reason'])}</i></li>" for it in ans["items"]) + "</ul>")
    bx = vd["H5"]["leaks_BX"]
    P.append("<h2>3. BX급 누설 사람 확인 목록 (예시에서 새어 나온 것인지)</h2>" + (pre(json.dumps(bx, ensure_ascii=False, indent=1)) if bx else "<p>없음</p>"))
    P.append("<h2>4. 케이스별 전체 런</h2>")
    for cid in case_dirs():
        c = load_case(cid)
        P.append(f"<h3>{cid} {E(c['slug'])} — 정책 {c['policy']}</h3><p>{E(c['plan_checks'])}</p>")
        P += [run_section(s["run_id"], bm) for s in matrix() if s["case"] == cid]
    blind = bm["metrics"]["blind"]["per_case"]
    if blind:
        P.append("<h2>5. 블라인드 비교 (보조 지표)</h2><table><tr><th>케이스</th><th>누락·왜곡</th><th>지어낸 내용</th><th>미정 유지</th><th>맥락</th><th>종합</th><th>추출</th></tr>" +
                 "".join(f"<tr><td>{cid}</td>" + "".join(f"<td>{E(b['items'].get(k, '-'))}</td>" for k in ("omission_distortion", "fabrication", "undecided_kept", "context_sufficiency")) +
                         f"<td>{E(b['overall'])}</td><td>{E(str(b.get('extraction')))}</td></tr>" for cid, b in blind.items()) + "</table>")
    P.append("<h2>6. 사람 검토 항목</h2><ul><li>H-1 질문이 사람의 결정이 필요한 것이었는가</li><li>H-2 프롬프트를 손대지 않고 쓸 만한가</li>"
             "<li>H-3 선택지 라벨이 헷갈리는가 (H2의 사람 검토 항목)</li><li>검증이 갈린 H1·H2 건의 최종 판정</li><li>BX급 누설이 예시에서 온 것인지</li></ul></body></html>")
    (RESULTS / "review.html").write_text("\n".join(P))
    print("wrote", RESULTS / "review.html")


if __name__ == "__main__":
    main()
