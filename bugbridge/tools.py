"""조회 함수. 반환 JSON의 필드 이름은 CONTRACT.md와 같아야 한다.

모든 함수는 dict를 반환하고, 레코드 목록은 정해진 키 아래에 둔다.
레코드마다 고유 ID 필드(order_id, grant_id, log_id, issue_id, event_id)가 있어
판정의 근거(evidence)로 인용된다.
"""
import json
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "fixtures.json"


def _db():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def _in(ts, since, until):
    t = datetime.fromisoformat(ts)
    return datetime.fromisoformat(since) <= t <= datetime.fromisoformat(until)


def get_user(user_id):
    """-> {"user": {user_id, mini_code, current_os, app_version, os_history[], withdrawn_at, device_flags{}}}"""
    for u in _db()["users"]:
        if u["user_id"] == user_id:
            return {"user": u}
    return {"user": None}


def get_payments(user_id, since, until):
    """-> {"payments": [{order_id, user_id, store, os, purchased_at, amount_krw, donut_qty, status, refunded_at}]}"""
    rows = [p for p in _db()["payments"]
            if p["user_id"] == user_id and _in(p["purchased_at"], since, until)]
    return {"payments": rows}


def get_donut_grants(user_id, since, until):
    """-> {"grants": [{grant_id, user_id, order_id, event_id, source, os, qty, paid, granted_at}]}"""
    rows = [g for g in _db()["donut_grants"]
            if g["user_id"] == user_id and _in(g["granted_at"], since, until)]
    return {"grants": rows}


def get_donut_balance(user_id):
    """-> {"balances": [{user_id, os, paid, free}]}"""
    return {"balances": [b for b in _db()["donut_balances"] if b["user_id"] == user_id]}


def get_events(since, until):
    """-> {"events": [{event_id, type, title, start, end}]}  기간이 [since, until]과 겹치는 이벤트"""
    s, u = datetime.fromisoformat(since), datetime.fromisoformat(until)
    rows = [e for e in _db()["events"]
            if datetime.fromisoformat(e["start"]) <= u and datetime.fromisoformat(e["end"]) >= s]
    return {"events": rows}


def get_error_logs(user_id, since, until):
    """-> {"logs": [{log_id, user_id, at, app_version, os, error_type, signature, module}]}"""
    rows = [l for l in _db()["error_logs"]
            if l["user_id"] == user_id and _in(l["at"], since, until)]
    return {"logs": rows}


def get_issues(status=None):
    """-> {"issues": [{issue_id, title, signature, module, introduced_in, fixed_in, status}]}"""
    rows = [i for i in _db()["issues"] if status is None or i["status"] == status]
    return {"issues": rows}


def get_signature_stats(signature, since, until):
    """-> {"signature", "affected_users", "log_count", "first_seen", "last_seen"}  영향 규모 집계 (전체 사용자)"""
    rows = [l for l in _db()["error_logs"]
            if l["signature"] == signature and _in(l["at"], since, until)]
    times = sorted(l["at"] for l in rows)
    return {"signature": signature,
            "affected_users": len({l["user_id"] for l in rows}),
            "log_count": len(rows),
            "first_seen": times[0] if times else None,
            "last_seen": times[-1] if times else None}


TOOLS = {
    "get_user": get_user,
    "get_payments": get_payments,
    "get_donut_grants": get_donut_grants,
    "get_donut_balance": get_donut_balance,
    "get_events": get_events,
    "get_error_logs": get_error_logs,
    "get_issues": get_issues,
    "get_signature_stats": get_signature_stats,
}
