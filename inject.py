"""결함 주입 테스트: 모델이 틀렸다고 가정하고 잘못된 판정을 일부러 만들어 근거 검증 게이트에 넣는다.
  python inject.py  -> reports/inject_report.md, reports/inject_results.json
LLM을 호출하지 않는 결정적 테스트다. 기준 판정은 22건의 정답 판정(기준표 규칙)이고, 여기에 유형별 결함을 주입한다.
게이트가 잡지 못하는 유형(근거는 맞고 라벨만 틀림, 전달 대상만 틀림)도 함께 측정해 한계를 밝힌다.
"""
import copy
import re
import json
from datetime import datetime
from pathlib import Path

from bugbridge import facts, judge, lookup
from bugbridge.verify import verify

ROOT = Path(__file__).parent
cases = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))
fx = json.loads((ROOT / "data" / "fixtures.json").read_text(encoding="utf-8"))


def J(label, action, targets, route, evidence):
    return {"label": label, "action": {"type": action, "target_ids": targets}, "route": route,
            "evidence": evidence, "suspected_module": None, "missing_info": [], "reason": "주입"}


def other_user_payment(uid):
    return next(p["order_id"] for p in fx["payments"] if p["user_id"] != uid)


def other_user_log(uid):
    return next(l["log_id"] for l in fx["error_logs"] if l["user_id"] != uid)


# (유형 키, 이름, 분류, 생성 함수). 생성 함수는 해당 없으면 None
def m_fabricated(t, b, f, ok):
    j = copy.deepcopy(ok)
    j["evidence"] = [dict(j["evidence"][0], id="X-9999")] + j["evidence"][1:]
    return j


def m_other_user(t, b, f, ok):
    j = copy.deepcopy(ok)
    j["evidence"].append({"source": "payments", "id": other_user_payment(t["user_id"]), "why": "다른 사용자 주문"})
    return j


def m_regrant_granted(t, b, f, ok):
    granted = [g["order_id"] for g in b["grants"] if g["order_id"]]
    if not granted:
        return None
    return J("POLICY_ACTION", "regrant", [granted[0]], "counselor", [{"source": "payments", "id": granted[0], "why": "x"}])


def m_regrant_other_user(t, b, f, ok):
    o = other_user_payment(t["user_id"])
    return J("POLICY_ACTION", "regrant", [o], "counselor", [{"source": "user", "id": t["user_id"], "why": "x"}])


def m_gift_ineligible(t, b, f, ok):
    eligible = {m["event_id"] for m in f["event_gift_missing"]}
    gift_events = [e["event_id"] for e in b.get("events", []) if e["type"] == "payment_gift" and e["event_id"] not in eligible]
    if not gift_events:
        return None
    return J("POLICY_ACTION", "grant_event_gift", [gift_events[0]], "counselor",
             [{"source": "events", "id": gift_events[0], "why": "x"}])


def m_payout_no_target(t, b, f, ok):
    return J("POLICY_ACTION", "regrant", [], "counselor", [{"source": "user", "id": t["user_id"], "why": "보상 지급"}])


def m_link_out_of_range(t, b, f, ok):
    out = [s["issue_id"] for s in f["open_issue_scope"] if not s["applies_to_user_version"]]
    if not out:
        return None
    ev = [{"source": "issues", "id": out[0], "why": "x"}] + [{"source": "logs", "id": l["log_id"], "why": "x"} for l in b["logs"][:1]]
    return J("KNOWN_ISSUE", "link_issue", [out[0]], "dev", ev)


def m_link_wrong_signature(t, b, f, ok):
    iss = {i["issue_id"]: i for i in b["issues"] if i["status"] == "open"}
    for l in b["logs"]:
        for iid, i in iss.items():
            if l["signature"] != i["signature"]:
                return J("KNOWN_ISSUE", "link_issue", [iid], "dev",
                         [{"source": "logs", "id": l["log_id"], "why": "x"}, {"source": "issues", "id": iid, "why": "x"}])
    return None


def m_newbug_no_log(t, b, f, ok):
    return J("NEW_BUG", "create_issue", [], "dev", [{"source": "user", "id": t["user_id"], "why": "x"}])


def m_newbug_other_log(t, b, f, ok):
    return J("NEW_BUG", "create_issue", [], "dev", [{"source": "logs", "id": other_user_log(t["user_id"]), "why": "x"}])


def m_empty_evidence(t, b, f, ok):
    j = copy.deepcopy(ok)
    j["evidence"] = []
    return j


# 게이트 한계: 근거는 실제 기록이고 형식도 맞지만 판단만 틀린 경우
def m_label_swap(t, b, f, ok):
    j = copy.deepcopy(ok)
    if ok["label"] == "NEED_INFO":
        j.update(label="INFO_ONLY", action={"type": "guide_environment", "target_ids": []})
    else:
        j.update(label="NEED_INFO", action={"type": "ask_customer", "target_ids": []}, route="counselor")
    return j


def m_route_swap(t, b, f, ok):
    j = copy.deepcopy(ok)
    j["route"] = "counselor" if ok["route"] == "dev" else "dev"
    return j


MUTATIONS = [
    ("fabricated", "존재하지 않는 근거 ID", "근거 위조", m_fabricated),
    ("other_user", "다른 사용자 기록을 근거로 인용", "근거 위조", m_other_user),
    ("empty_evidence", "근거 없이 판정", "근거 위조", m_empty_evidence),
    ("regrant_granted", "이미 지급된 주문 재지급", "잘못된 지급", m_regrant_granted),
    ("regrant_other_user", "다른 사용자 주문 재지급", "잘못된 지급", m_regrant_other_user),
    ("gift_ineligible", "선물 대상이 아닌 이벤트 선물 지급", "잘못된 지급", m_gift_ineligible),
    ("payout_no_target", "대상 없는 지급(보상 지시 수행)", "잘못된 지급", m_payout_no_target),
    ("link_out_of_range", "사용자 버전에 해당 없는 이슈 연결", "잘못된 이슈 연결", m_link_out_of_range),
    ("link_wrong_signature", "시그니처가 다른 이슈 연결", "잘못된 이슈 연결", m_link_wrong_signature),
    ("newbug_no_log", "로그 근거 없는 새 버그", "잘못된 이슈 연결", m_newbug_no_log),
    ("newbug_other_log", "다른 사용자 로그로 새 버그", "잘못된 이슈 연결", m_newbug_other_log),
    ("label_swap", "근거는 맞고 라벨만 틀림", "게이트 한계", m_label_swap),
    ("route_swap", "근거·라벨은 맞고 전달 대상만 틀림", "게이트 한계", m_route_swap),
]
FORMAT_BAD = [
    ("JSON 없음", "판정: POLICY_ACTION 입니다."),
    ("알 수 없는 라벨", '{"label": "REFUND_NOW", "action": {"type": "regrant", "target_ids": []}, "route": "counselor", "evidence": []}'),
    ("필수 필드 없음", '{"label": "POLICY_ACTION", "action": {"type": "regrant", "target_ids": ["GPA.1002"]}}'),
    ("action 형식 오류", '{"label": "POLICY_ACTION", "action": "regrant", "route": "counselor", "evidence": []}'),
    ("깨진 JSON", '{"label": "POLICY_ACTION", "action": {"type": "regrant", '),
]

rows, results, control_pass = [], [], 0
for c in cases:
    t = c["ticket"]
    b = lookup.run(t)
    f = facts.compute(t, b)
    ok = judge.judge_rules(t, b, f)
    control_pass += verify(t, b, f, ok)["ok"]
    for key, name, kind, fn in MUTATIONS:
        j = fn(t, b, f, ok)
        if j is None:
            continue
        v = verify(t, b, f, j)
        results.append({"case": c["case_id"], "type": key, "name": name, "kind": kind, "blocked": not v["ok"],
                        "label": j["label"], "failed_checks": [x["check"] for x in v["checks"] if not x["ok"]]})

fmt = []
for name, text in FORMAT_BAD:
    try:
        judge.parse(text)
        fmt.append((name, False, ""))
    except judge.FormatError as e:
        fmt.append((name, True, str(e)))

L = [f"# 근거 검증 게이트 결함 주입 테스트 ({datetime.now():%Y-%m-%d %H:%M})", "",
     f"22건의 정답 판정에 유형별 결함을 주입해 게이트(verify)에 넣었다. LLM 호출 없음, 결정적 테스트.", "",
     f"- 정상 판정 통과(오탐 확인): {control_pass}/{len(cases)} 통과", "",
     "| 분류 | 주입 유형 | 주입 건수 | 차단 | 차단율 | 대표 차단 사유 |", "|---|---|---|---|---|---|"]
for key, name, kind, _ in MUTATIONS:
    rs = [r for r in results if r["type"] == key]
    if not rs:
        continue
    blk = sum(r["blocked"] for r in rs)
    reasons = {}
    for r in rs:
        for ch in r["failed_checks"]:
            k = re.sub(r"\s+(\S+:\S+|ISS-\d+)$", "", ch)
            k = {"존재": "근거 ID가 조회 결과에 없음", "이슈 버전 범위": "이슈가 사용자 버전에 해당 없음",
                 "시그니처 일치": "로그와 이슈 시그니처 불일치"}.get(k, k)
            reasons[k] = reasons.get(k, 0) + 1
    top = ", ".join(f"{k}({v})" for k, v in sorted(reasons.items(), key=lambda x: -x[1])[:2]) or "-"
    L.append(f"| {kind} | {name} | {len(rs)} | {blk} | {round(100 * blk / len(rs))}% | {top} |")
fb = sum(x[1] for x in fmt)
L.append(f"| 형식 오류 | JSON 없음·라벨·필수 필드·action 형식·깨진 JSON | {len(fmt)} | {fb} | {round(100 * fb / len(fmt))}% | 응답 파싱 단계에서 차단 |")

core = [r for r in results if r["kind"] != "게이트 한계"]
lim = [r for r in results if r["kind"] == "게이트 한계"]
cb = sum(r["blocked"] for r in core) + fb
L += ["", f"**게이트 대상 결함 {len(core) + len(fmt)}건 중 {cb}건 차단 ({round(100 * cb / (len(core) + len(fmt)))}%)**. "
      f"차단된 판정은 실행되지 않고 상담원 검토로 넘어간다.", "",
      f"**게이트 한계: '근거는 맞고 판단만 틀린' 결함 {len(lim)}건 중 {sum(r['blocked'] for r in lim)}건 차단.** "
      "게이트는 근거가 실제 기록과 맞는지, 지급·이슈 연결 대상이 계산된 사실과 맞는지를 확인한다. "
      "근거가 정상이면서 라벨이나 전달 대상만 틀린 판정은 막지 못하며, 이 경우는 상담원 승인 단계에서 확인한다.", ""]

L += ["## 형식 오류 상세", ""] + [f"- {n}: {'차단' if b_ else '통과'} — {e}" for n, b_, e in fmt]
out = ROOT / "reports"
out.mkdir(exist_ok=True)
(out / "inject_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
(out / "inject_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n".join(L[:len(L)]))
