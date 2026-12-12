"""키가 없을 때 데모용 더미 응답을 data/llm_cache에 만든다 (source=dummy).
실제 LLM 응답(source=llm)이 이미 있는 문의는 덮어쓰지 않는다.  python make_dummy.py"""
import json
from pathlib import Path

from bugbridge import drafts, judge
from bugbridge.pipeline import prepare

cases = json.loads((Path(__file__).parent / "data" / "cases.json").read_text(encoding="utf-8"))
judge.CACHE.mkdir(exist_ok=True)
for c in cases:
    t = c["ticket"]
    p = judge.CACHE / f"{t['ticket_id']}.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")).get("source") in ("llm", "claude_code"):
        print("skip (실제 응답 있음)", p.name)
        continue
    b, f = prepare(t)
    j = judge.judge_rules(t, b, f)
    j["customer_draft"] = drafts.customer_draft(j, f)
    j["issue_draft"] = drafts.issue_draft(t, b, j)
    p.write_text(json.dumps({"source": "dummy", **j}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("dummy", p.name)
