"""입력 → 조회 → 사실 계산 → 판정 → 근거 검증 → 초안 → (상담원 승인)"""
import json
from datetime import datetime
from pathlib import Path

from . import drafts, facts, judge, lookup
from .verify import verify

APPROVALS = Path(__file__).resolve().parent.parent / "data" / "approvals.jsonl"


def resolve_mode(ticket, mode):
    """auto: 키가 있으면 llm, 없으면 저장 응답 replay, 그것도 없으면 rules"""
    if mode != "auto":
        return mode
    if judge.has_key():
        return "llm"
    if judge.claude_bin():
        return "claude_code"
    if (judge.CACHE / f"{ticket['ticket_id']}.json").exists():
        return "replay"
    return "rules"


def prepare(ticket):
    """조회와 사실 계산만. 수동 입력 모드에서 프롬프트를 보여줄 때 쓴다."""
    bundle = lookup.run(ticket)
    return bundle, facts.compute(ticket, bundle)


def process(ticket, mode="auto", manual_text=None):
    bundle, f = prepare(ticket)
    engine = resolve_mode(ticket, mode)
    try:
        if engine == "llm":
            j = judge.judge_llm(ticket, bundle, f)
        elif engine == "claude_code":
            j = judge.judge_claude_code(ticket, bundle, f)
        elif engine == "replay":
            j = judge.judge_replay(ticket, bundle, f)
            engine = f"replay:{j.get('source', 'llm')}"
        elif engine == "manual":
            j = judge.judge_manual(manual_text or "")
        else:
            j = judge.judge_rules(ticket, bundle, f)
    except Exception as e:  # 호출·형식 실패는 사람 검토로
        stage = "call" if isinstance(e, judge.CallError) else "json" if isinstance(e, judge.FormatError) else "other"
        error = {"stage": stage, "detail": str(e)}
        j = {"label": "HUMAN_REVIEW", "action": {"type": "review", "target_ids": []}, "route": "human_review",
             "evidence": [], "suspected_module": None, "missing_info": [], "reason": f"판정 실패: {e}"}
    else:
        error = None
    v = verify(ticket, bundle, f, j)

    final = dict(j)
    if not v["ok"]:
        final.update(label="HUMAN_REVIEW", route="human_review",
                     action={"type": "review", "target_ids": []},
                     reason="근거 검증 실패: 고객에게 질문하지 않고 상담원 검토 (C-01)")
    if final["label"] == "HUMAN_REVIEW":
        customer, issue = None, None
    else:
        customer = j.get("customer_draft") or drafts.customer_draft(j, f)
        issue = j.get("issue_draft") or drafts.issue_draft(ticket, bundle, j)

    return {"ticket": ticket, "mode": mode, "engine": engine, "calls": bundle["calls"], "bundle": bundle, "facts": f,
            "judgment": j, "verification": v, "final": final, "error": error,
            "customer_draft": customer, "issue_draft": issue, "requires_approval": True}


def approve(result, decision, counselor, edited_customer_draft=None, note=""):
    """상담원 승인 기록. 실제 발송·재지급은 이 기록이 있어야 실행된다."""
    rec = {"ticket_id": result["ticket"]["ticket_id"], "decision": decision, "counselor": counselor,
           "label": result["final"]["label"], "action": result["final"]["action"],
           "customer_draft": edited_customer_draft if edited_customer_draft is not None else result["customer_draft"],
           "issue_draft": result["issue_draft"], "note": note,
           "at": datetime.now().isoformat(timespec="seconds")}
    with open(APPROVALS, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
