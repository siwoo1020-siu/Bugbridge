"""대표 케이스를 돌려 정답 라벨과 비교한다.
python run_cases.py [auto|llm|replay|rules]   (기본 auto: 키 있으면 llm, 없으면 저장 응답)"""
import json
import sys
from pathlib import Path

from bugbridge.pipeline import process

mode = sys.argv[1] if len(sys.argv) > 1 else "auto"
cases = json.loads((Path(__file__).parent / "data" / "cases.json").read_text(encoding="utf-8"))
bad = 0
for c in cases:
    r = process(c["ticket"], mode)
    fin, exp = r["final"], c["expected"]
    ok = fin["label"] == exp["label"] and fin["route"] == exp["route"] \
        and set(fin["action"]["target_ids"]) == set(exp["target_ids"])
    bad += not ok
    print(f"{'OK ' if ok else 'NG '} {c['case_id']:5} 엔진={r['engine']:13} 정답={exp['label']:13} "
          f"판정={fin['label']:13} route={fin['route']:12} 대상={fin['action']['target_ids']} "
          f"검증={'통과' if r['verification']['ok'] else '실패'}")
print(f"\n{len(cases) - bad}/{len(cases)} 일치")
sys.exit(1 if bad else 0)
