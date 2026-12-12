"""근거 검증. 판정이 인용한 근거가 실제 조회 결과에 있고, 같은 사용자·기간·버전에 맞는지 코드로 확인한다.
하나라도 실패하면 판정을 HUMAN_REVIEW로 바꾸고 고객에게 질문을 보내지 않는다 (기준표 C-01).
"""
from datetime import datetime

from .facts import issue_applies

OWNED = {"payments", "grants", "logs", "balances"}
WINDOW_TOOL = {"payments": ("get_payments", "purchased_at"), "grants": ("get_donut_grants", "granted_at"),
               "logs": ("get_error_logs", "at")}


def _index(b):
    idx = {"user": {}, "payments": {}, "grants": {}, "balances": {}, "events": {}, "logs": {}, "issues": {}}
    if b.get("user"):
        idx["user"][b["user"]["user_id"]] = b["user"]
    for p in b.get("payments", []): idx["payments"][p["order_id"]] = p
    for g in b.get("grants", []): idx["grants"][g["grant_id"]] = g
    for x in b.get("balances", []): idx["balances"][f"{x['user_id']}:{x['os']}"] = x
    for e in b.get("events", []): idx["events"][e["event_id"]] = e
    for l in b.get("logs", []): idx["logs"][l["log_id"]] = l
    for i in b.get("issues", []): idx["issues"][i["issue_id"]] = i
    return idx


def verify(ticket, b, f, j):
    idx = _index(b)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    if not j.get("evidence"):
        check("근거 있음", False, "근거가 비어 있음")
    for ev in j.get("evidence", []):
        src, rid = ev.get("source"), ev.get("id")
        rec = idx.get(src, {}).get(rid)
        check(f"존재 {src}:{rid}", rec is not None, "" if rec else "조회 결과에 없는 ID")
        if rec is None:
            continue
        if src in OWNED:
            check(f"사용자 일치 {src}:{rid}", rec["user_id"] == ticket["user_id"], rec["user_id"])
        if src in WINDOW_TOOL:
            tool, field = WINDOW_TOOL[src]
            s, u = b["window"][tool]
            t = datetime.fromisoformat(rec[field])
            check(f"기간 일치 {src}:{rid}", datetime.fromisoformat(s) <= t <= datetime.fromisoformat(u), rec[field])

    label, act = j.get("label"), j.get("action", {})
    targets = act.get("target_ids", [])
    app_v = f["user_app_version"]
    if label == "POLICY_ACTION":
        check("처리 대상 지정", bool(targets), str(targets))
    if act.get("type") == "regrant":
        check("재지급 대상이 미지급 주문", targets and set(targets) <= set(f["ungranted_orders"]), str(targets))
    if act.get("type") == "grant_event_gift":
        ok_ids = {m["event_id"] for m in f["event_gift_missing"]}
        check("선물 대상 이벤트가 미지급", targets and set(targets) <= ok_ids, str(targets))
    if label == "KNOWN_ISSUE":
        check("연결할 이슈 지정", bool(targets), str(targets))
        check("알려진 이슈는 로그 근거 필요", any(e.get("source") == "logs" for e in j.get("evidence", [])))
        for iid in targets:
            iss = idx["issues"].get(iid)
            check(f"이슈 버전 범위 {iid}", iss and issue_applies(iss, app_v), app_v)
            cited_logs = [idx["logs"][e["id"]] for e in j["evidence"] if e["source"] == "logs" and e["id"] in idx["logs"]]
            check(f"시그니처 일치 {iid}", iss and any(l["signature"] == iss["signature"] for l in cited_logs))
    if label == "NEW_BUG":
        cited = [e for e in j["evidence"] if e["source"] == "logs"]
        check("새 버그는 로그 근거 필요", cited, f"{len(cited)}건")
        check("열린 이슈와 일치하지 않음", not any(m["matched_open_issues"] for m in f["log_matches"]))

    ok = all(c["ok"] for c in checks)
    return {"ok": ok, "checks": checks}
