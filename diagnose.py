"""체크인용 진단: 대표 케이스를 한 모드로 돌리고, 실패 원인을 넷으로 나눠 보고서를 쓴다.

  python diagnose.py [claude_code|llm|replay|rules]     (기본 claude_code)
  -> reports/<mode>_report.md  (원본 응답은 data/llm_raw/)

실패 분류
  호출 실패      : claude 명령 없음, 로그인 안 됨, 시간 초과, 오류 응답
  JSON 형식 문제 : 응답은 왔지만 JSON이 없거나, 필수 필드·라벨이 약속과 다름
  근거 검증 탈락 : 형식은 맞지만 근거 ID가 없거나, 사용자·기간·버전·대상이 맞지 않음
  프롬프트 문제  : 형식·검증은 통과했지만 판정(라벨·전달·대상)이 정답과 다름
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from bugbridge.pipeline import process

ROOT = Path(__file__).parent
mode = sys.argv[1] if len(sys.argv) > 1 else "claude_code"
cases = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))


def classify(r, exp):
    if r["error"]:
        return {"call": "호출 실패", "json": "JSON 형식 문제"}.get(r["error"]["stage"], "기타 오류"), r["error"]["detail"]
    if not r["verification"]["ok"]:
        bad = [c for c in r["verification"]["checks"] if not c["ok"]]
        extra = f" / 모델 라벨 {r['judgment']['label']} (정답 {exp['label']})" if r["judgment"]["label"] != exp["label"] else ""
        return "근거 검증 탈락", "; ".join(f"{c['check']} ({c['detail']})" for c in bad) + extra
    j = r["judgment"]
    diffs = []
    if j["label"] != exp["label"]:
        diffs.append(f"라벨 {j['label']} ≠ 정답 {exp['label']}")
    if j["route"] != exp["route"]:
        diffs.append(f"전달 {j['route']} ≠ 정답 {exp['route']}")
    if set(j["action"]["target_ids"]) != set(exp["target_ids"]):
        diffs.append(f"대상 {j['action']['target_ids']} ≠ 정답 {exp['target_ids']}")
    if diffs:
        return "프롬프트 문제", "; ".join(diffs) + f" / 모델 사유: {j.get('reason', '')}"
    return "통과", ""


rows, t0 = [], time.time()
for c in cases:
    s = time.time()
    r = process(c["ticket"], mode)
    kind, detail = classify(r, c["expected"])
    rows.append({"case": c["case_id"], "engine": r["engine"], "expected": c["expected"]["label"],
                 "got": r["judgment"]["label"], "final": r["final"]["label"], "kind": kind,
                 "detail": detail, "sec": round(time.time() - s, 1), "trap": c["trap"]})
    print(f"{c['case_id']:5} {kind:9} 정답={c['expected']['label']:13} 응답={r['judgment']['label']:13} "
          f"{rows[-1]['sec']}s {detail[:80]}")

passed = sum(r["kind"] == "통과" for r in rows)
counts = {}
for r in rows:
    counts[r["kind"]] = counts.get(r["kind"], 0) + 1
lines = [f"# {mode} 모드 진단 보고 ({datetime.now():%Y-%m-%d %H:%M})", "",
         f"- 결과: {passed}/{len(rows)} 통과, 총 {round(time.time() - t0, 1)}초",
         "- 실패 분류: " + ", ".join(f"{k} {v}건" for k, v in counts.items() if k != "통과") if passed < len(rows) else "- 실패 없음",
         "", "| 케이스 | 엔진 | 정답 | 모델 응답 | 최종 | 분류 | 시간(초) | 함정 |", "|---|---|---|---|---|---|---|---|"]
lines += [f"| {r['case']} | {r['engine']} | {r['expected']} | {r['got']} | {r['final']} | {r['kind']} | {r['sec']} | {r['trap']} |"
          for r in rows]
fails = [r for r in rows if r["kind"] != "통과"]
if fails:
    lines += ["", "## 실패 상세", ""] + [f"- **{r['case']} · {r['kind']}**: {r['detail']}" for r in fails]
    lines += ["", "원본 응답: data/llm_raw/<ticket_id>.txt"]
out = ROOT / "reports" / f"{mode}_report.md"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"\n{passed}/{len(rows)} 통과 → {out}")
