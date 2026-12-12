"""조회 계획과 실행. 결과는 하나의 bundle(dict)로 모은다."""
from datetime import datetime, timedelta

from .tools import TOOLS

PAY_WINDOW_DAYS = 60   # 결제·지급·이벤트 조회 범위
LOG_WINDOW_DAYS = 7    # 크래시 로그 조회 범위


def plan(ticket):
    """조회 계획. 지금은 고정 계획(모든 기본 조회)이고, LLM 계획으로 바꿀 자리다."""
    now = datetime.fromisoformat(ticket["created_at"])
    pay_since = (now - timedelta(days=PAY_WINDOW_DAYS)).isoformat()
    log_since = (now - timedelta(days=LOG_WINDOW_DAYS)).isoformat()
    until = now.isoformat()
    uid = ticket["user_id"]
    return [
        ("get_user", {"user_id": uid}),
        ("get_payments", {"user_id": uid, "since": pay_since, "until": until}),
        ("get_donut_grants", {"user_id": uid, "since": pay_since, "until": until}),
        ("get_donut_balance", {"user_id": uid}),
        ("get_events", {"since": pay_since, "until": until}),
        ("get_error_logs", {"user_id": uid, "since": log_since, "until": until}),
        ("get_issues", {}),
    ]


def run(ticket):
    bundle = {"calls": [], "window": {}}
    for name, args in plan(ticket):
        out = TOOLS[name](**args)
        bundle.update(out)
        n = len(next(iter(out.values()))) if isinstance(next(iter(out.values())), list) else 1
        bundle["calls"].append({"tool": name, "args": args, "count": n})
        if "since" in args:
            bundle["window"][name] = [args["since"], args["until"]]
    return bundle
