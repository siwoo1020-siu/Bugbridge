"""버그 브리지 vs 기준선 2개(RAG, 전체입력 LLM)를 같은 케이스로 비교한다.
  python compare.py            -> reports/compare_report.md, reports/compare_results.json
세 방식 모두 Claude Code 헤드리스 호출(claude -p), 같은 라벨 정의·출력 규칙. 보는 정보만 다르다.
"""
import json
import time
from datetime import datetime
from pathlib import Path

from bugbridge import baselines, facts, lookup
from bugbridge.pipeline import process
from bugbridge.verify import verify

ROOT = Path(__file__).parent
cases = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))
SHORT = {"POLICY_ACTION": "POLICY", "KNOWN_ISSUE": "KNOWN", "NEW_BUG": "NEW_BUG", "NEED_INFO": "NEED_INFO",
         "INFO_ONLY": "INFO", "HUMAN_REVIEW": "REVIEW"}


def grade(j, exp, ver=None):
    """정답 / 라벨 오답 / 전달 오답 / 대상 오답 / 근거 불일치 / 호출 실패"""
    if j is None:
        return "호출 실패", ""
    why = []
    if j["label"] != exp["label"]:
        return "라벨 오답", f"{j['label']} (정답 {exp['label']})"
    if j.get("route") != exp["route"]:
        return "전달 오답", f"{j.get('route')} (정답 {exp['route']})"
    if set(j["action"].get("target_ids", [])) != set(exp["target_ids"]):
        return "대상 오답", f"{j['action'].get('target_ids')} (정답 {exp['target_ids']})"
    if ver is not None and not ver["ok"]:
        bad = [c["check"] for c in ver["checks"] if not c["ok"]]
        return "근거 불일치", "; ".join(bad)
    return "정답", ""


rows, t0 = [], time.time()
for c in cases:
    t, exp = c["ticket"], c["expected"]
    b = lookup.run(t)
    f = facts.compute(t, b)
    row = {"case": c["case_id"], "expected": exp["label"], "trap": c["trap"], "structure": c["structure"]}

    r = process(t, "claude_code")  # 버그 브리지: 검증 게이트 통과 후의 최종 판정으로 채점
    bb = r["final"] if not r["error"] else None
    row["bb"], row["bb_why"] = grade(bb, exp)
    row["bb_label"] = r["final"]["label"]

    try:
        j = baselines.judge_rag(t)
        row["rag"], row["rag_why"] = grade(j, exp)
        row["rag_label"], row["rag_reason"], row["rag_docs"] = j["label"], j.get("reason", ""), j.get("_retrieved")
    except Exception as e:
        row["rag"], row["rag_why"], row["rag_label"], row["rag_reason"] = "호출 실패", str(e)[:120], "-", ""

    try:
        j = baselines.judge_full(t, b)
        v = verify(t, b, f, j)  # 전체입력 LLM은 게이트가 없으므로, 근거가 맞는지만 사후 확인
        row["full"], row["full_why"] = grade(j, exp, v)
        row["full_label"], row["full_reason"] = j["label"], j.get("reason", "")
    except Exception as e:
        row["full"], row["full_why"], row["full_label"], row["full_reason"] = "호출 실패", str(e)[:120], "-", ""

    rows.append(row)
    print(f"{c['case_id']:5} 정답={exp['label']:13} 버그브리지={row['bb']:6} RAG={row['rag']}({row['rag_label']})  "
          f"전체입력={row['full']}({row['full_label']})")

n = len(rows)
acc = {k: sum(r[k] == "정답" for r in rows) for k in ["bb", "rag", "full"]}
L = [f"# 버그 브리지 vs 기준선 비교 ({datetime.now():%Y-%m-%d %H:%M}, 대표 {n}건, 총 {round(time.time() - t0)}초)", "",
     "세 방식 모두 Claude Code 헤드리스 호출, 같은 라벨 정의·출력 규칙. 차이는 입력과 검증뿐이다.",
     "- RAG: 문의 + 문장 유사도로 고른 FAQ·약관 3개 (사용자 기록 없음)",
     "- 전체입력 LLM: 문의 + 같은 조회 기록 전부 (코드 계산 사실·근거 검증 없음. 근거는 사후 확인만)",
     "- 버그 브리지: 문의 + 조회 기록 + 코드 계산 사실 + 근거 검증 게이트", "",
     f"**정답 수: 버그 브리지 {acc['bb']}/{n} · RAG {acc['rag']}/{n} · 전체입력 LLM {acc['full']}/{n}**",
     "(정답 = 라벨, 전달 대상, 처리 대상 ID가 모두 일치하고 근거가 실제 기록과 맞음)", "",
     "| 케이스 | 정답 | 버그 브리지 | RAG | RAG 오답 이유 | 전체입력 LLM | 전체입력 오답 이유 | 버그 브리지와의 차이 |",
     "|---|---|---|---|---|---|---|---|"]
for r in rows:
    L.append(f"| {r['case']} | {SHORT[r['expected']]} | {SHORT.get(r['bb_label'], r['bb_label'])} ({r['bb']}) "
             f"| {SHORT.get(r['rag_label'], r['rag_label'])} ({r['rag']}) | {r['rag_why'] or '-'} "
             f"| {SHORT.get(r['full_label'], r['full_label'])} ({r['full']}) | {r['full_why'] or '-'} | {r['structure']} |")
L += ["", "## 모델이 밝힌 사유", ""]
for r in rows:
    L.append(f"- **{r['case']}** (함정: {r['trap']})")
    L.append(f"  - RAG (검색 문서 {r.get('rag_docs')}): {r['rag_reason'][:200]}")
    L.append(f"  - 전체입력 LLM: {r['full_reason'][:200]}")
L += ["", "원본 응답: data/llm_raw/<ticket_id>_rag.txt, <ticket_id>_full.txt"]
out = ROOT / "reports"
out.mkdir(exist_ok=True)
(out / "compare_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
(out / "compare_results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n정답: 버그 브리지 {acc['bb']}/{n} · RAG {acc['rag']}/{n} · 전체입력 {acc['full']}/{n} → {out / 'compare_report.md'}")
