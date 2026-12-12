"""근거 검증이 지어낸 근거와 다른 사용자의 기록을 걸러내는지 확인한다.  python -m pytest -q"""
import json
from pathlib import Path

from bugbridge import facts, lookup
from bugbridge.verify import verify

CASES = {c["case_id"]: c for c in json.loads(
    (Path(__file__).resolve().parent.parent / "data" / "cases.json").read_text(encoding="utf-8"))}


def _setup(cid):
    t = CASES[cid]["ticket"]
    b = lookup.run(t)
    return t, b, facts.compute(t, b)


def test_fabricated_id_fails():
    t, b, f = _setup("P-07")
    j = {"label": "POLICY_ACTION", "action": {"type": "regrant", "target_ids": ["GPA.9999"]},
         "evidence": [{"source": "payments", "id": "GPA.9999", "why": "지어낸 주문"}]}
    assert not verify(t, b, f, j)["ok"]


def test_regrant_already_granted_order_fails():
    t, b, f = _setup("P-07")  # GPA.1001은 이미 지급됨: 금액·날짜로 대조한 오답
    j = {"label": "POLICY_ACTION", "action": {"type": "regrant", "target_ids": ["GPA.1001"]},
         "evidence": [{"source": "payments", "id": "GPA.1001", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]


def test_known_issue_out_of_version_range_fails():
    t, b, f = _setup("B-03")  # 사용자 3.0.4, ISS-21은 3.1.0부터
    j = {"label": "KNOWN_ISSUE", "action": {"type": "link_issue", "target_ids": ["ISS-21"]},
         "evidence": [{"source": "issues", "id": "ISS-21", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]


def test_new_bug_without_log_fails():
    t, b, f = _setup("B-04")
    j = {"label": "NEW_BUG", "action": {"type": "create_issue", "target_ids": []},
         "evidence": [{"source": "user", "id": "u004", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]


def test_other_users_log_not_retrievable():
    t, b, f = _setup("B-04")  # l-601은 u006의 로그라 조회 결과에 없음
    j = {"label": "NEW_BUG", "action": {"type": "create_issue", "target_ids": []},
         "evidence": [{"source": "logs", "id": "l-601", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]


def test_known_issue_without_target_fails():
    t, b, f = _setup("B-03")  # 대상 이슈 없이 KNOWN_ISSUE라고만 답한 경우
    j = {"label": "KNOWN_ISSUE", "action": {"type": "link_issue", "target_ids": []},
         "evidence": [{"source": "user", "id": "u005", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]


def test_policy_action_without_target_fails():
    t, b, f = _setup("E-04")
    j = {"label": "POLICY_ACTION", "action": {"type": "grant_event_gift", "target_ids": []},
         "evidence": [{"source": "events", "id": "ev-11", "why": ""}]}
    assert not verify(t, b, f, j)["ok"]
