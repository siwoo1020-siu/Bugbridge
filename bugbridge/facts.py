"""코드가 계산하는 사실. LLM은 이 값을 다시 계산하지 않고 근거로 쓴다.

대조(주문번호), 기간 비교(결제일과 이벤트 기간), 버전 범위, 시그니처 일치처럼
LLM이 긴 로그에서 자주 틀리는 계산을 여기서 한다.
"""
from datetime import datetime, timedelta

APPSTORE_PENDING_DAYS = 3  # F4, F7: 앱스토어 영수증 확인 최대 3일


def ver(v):
    return tuple(int(x) for x in v.split("."))


def issue_applies(issue, app_version):
    """사용자 버전이 이슈 영향 범위 [introduced_in, fixed_in) 안인가"""
    v = ver(app_version)
    if v < ver(issue["introduced_in"]):
        return False
    if issue["fixed_in"] and v >= ver(issue["fixed_in"]):
        return False
    return True


def compute(ticket, b):
    now = datetime.fromisoformat(ticket["created_at"])
    user = b.get("user") or {}
    pays = [p for p in b.get("payments", [])]
    grants = b.get("grants", [])
    granted_orders = {g["order_id"] for g in grants if g["order_id"]}

    # 결제: 주문번호 단위 1:1 대조
    ungranted = [p["order_id"] for p in pays
                 if p["status"] == "completed" and p["order_id"] not in granted_orders]
    pending = [p["order_id"] for p in pays
               if p["status"] == "pending" and p["store"] == "appstore"
               and now - datetime.fromisoformat(p["purchased_at"]) <= timedelta(days=APPSTORE_PENDING_DAYS)]

    # 결제 OS와 현재 OS 불일치 + 잔액 분리
    bal = {x["os"]: x["paid"] + x["free"] for x in b.get("balances", [])}
    cur = user.get("current_os")
    purchase_os = sorted({p["os"] for p in pays if p["status"] == "completed"})
    os_mismatch = bool(cur) and any(o != cur for o in purchase_os) and bal.get(cur, 0) == 0 \
        and any(bal.get(o, 0) > 0 for o in purchase_os if o != cur)

    # 결제 이벤트 선물: 문의일이 아니라 결제일 기준
    event_gift_missing = []
    for e in b.get("events", []):
        if e["type"] != "payment_gift":
            continue
        s, en = datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"])
        in_period = [p["order_id"] for p in pays if p["status"] == "completed"
                     and s <= datetime.fromisoformat(p["purchased_at"]) <= en]
        gifted = any(g["event_id"] == e["event_id"] for g in grants)
        if in_period and not gifted:
            event_gift_missing.append({"event_id": e["event_id"], "orders": in_period,
                                       "inquiry_after_event_end": now > en})

    # 크래시: 로그 시그니처와 열린 이슈의 일치, 사용자 버전 적용 여부
    logs = b.get("logs", [])
    issues = b.get("issues", [])
    app_v = user.get("app_version", "0.0.0")
    open_issues = [i for i in issues if i["status"] == "open"]
    fixed_issues = [i for i in issues if i["status"] == "fixed"]
    log_matches = []
    for l in logs:
        m = [i["issue_id"] for i in open_issues
             if i["signature"] == l["signature"] and issue_applies(i, app_v)]
        fx = [i["issue_id"] for i in fixed_issues
              if i["signature"] == l["signature"] and i["fixed_in"] and ver(app_v) < ver(i["fixed_in"])]
        log_matches.append({"log_id": l["log_id"], "signature": l["signature"],
                            "error_type": l["error_type"], "module": l["module"],
                            "matched_open_issues": m, "matched_fixed_issues_user_not_updated": fx})
    issue_scope = [{"issue_id": i["issue_id"], "applies_to_user_version": issue_applies(i, app_v)}
                   for i in open_issues]

    gift_events = []
    for e in b.get("events", []):
        if e["type"] != "payment_gift":
            continue
        s_, en_ = datetime.fromisoformat(e["start"]), datetime.fromisoformat(e["end"])
        gift_events.append({"event_id": e["event_id"], "start": e["start"], "end": e["end"],
                            "orders_in_period": [p["order_id"] for p in pays if p["status"] == "completed"
                                                 and s_ <= datetime.fromisoformat(p["purchased_at"]) <= en_],
                            "gift_granted": any(g["event_id"] == e["event_id"] for g in grants)})
    completed = [p for p in pays if p["status"] == "completed"]

    return {
        "completed_payments": len(completed),
        "all_completed_payments_granted": bool(completed) and not ungranted,
        "payment_gift_events": gift_events,
        "ungranted_orders": ungranted,
        "appstore_pending_orders": pending,
        "purchase_os": purchase_os,
        "current_os": cur,
        "balance_by_os": bal,
        "os_mismatch": os_mismatch,
        "event_gift_missing": event_gift_missing,
        "user_app_version": app_v,
        "crash_logs_in_window": len(logs),
        "log_matches": log_matches,
        "open_issue_scope": issue_scope,
    }
