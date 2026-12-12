# 버그 브리지 데이터 규약 v0.1 (2026-12-11)

이영호(데이터·조회·검증)와 김영준(LLM·콘솔·평가)이 공유하는 필드 이름이다. 바꿀 때는 이 파일부터 고친다.

## 1. 입력: 문의 (ticket)

| 필드 | 타입 | 예 |
|---|---|---|
| ticket_id | str | T-1 |
| user_id | str | u001 |
| created_at | ISO 시각 | 2026-12-11T10:00:00 |
| channel | str | in_app |
| body | str | 어제 도넛 결제했는데 안 들어왔어요. |

평가용 케이스(`data/cases.json`)는 `case_id, category, ticket, expected{label, action, target_ids, route}, trap`을 가진다.

## 2. 조회 함수와 최소 반환 필드

모든 레코드는 고유 ID를 가지며, 판정 근거는 `{source, id}`로 이 ID를 인용한다.

| 함수 | 인자 | 반환 키 | 레코드 최소 필드 | 근거 source |
|---|---|---|---|---|
| get_user | user_id | user | user_id, mini_code, current_os, app_version, os_history[{os, from, to}], withdrawn_at, device_flags{rooted, emulator} | user |
| get_payments | user_id, since, until | payments | **order_id**, user_id, store, os, purchased_at, amount_krw, donut_qty, status(completed/pending/failed/refunded), refunded_at | payments |
| get_donut_grants | user_id, since, until | grants | **grant_id**, user_id, order_id, event_id, source(purchase/event_gift/lucky_donut/mission), os, qty, paid, granted_at | grants |
| get_donut_balance | user_id | balances | user_id, os, paid, free | balances (`user_id:os`) |
| get_events | since, until | events | **event_id**, type(payment_gift/lucky_donut/mission), title, start, end | events |
| get_error_logs | user_id, since, until | logs | **log_id**, user_id, at, app_version, os, error_type(code_exception/out_of_memory/network), signature, module | logs |
| get_issues | status? | issues | **issue_id**, title, signature, module, introduced_in, fixed_in, status(open/fixed) | issues |
| get_signature_stats | signature, since, until | (단일 객체) | signature, affected_users, log_count, first_seen, last_seen | (근거 아님, 영향 규모) |

조회 범위: 결제·지급·이벤트 60일, 크래시 로그 7일 (`bugbridge/lookup.py`).

## 3. 코드가 계산하는 사실 (facts)

LLM은 이 값을 다시 계산하지 않는다.

| 필드 | 뜻 | 쓰는 케이스 |
|---|---|---|
| ungranted_orders | 결제 완료인데 같은 order_id의 지급이 없는 주문 | P-01, P-07 |
| appstore_pending_orders | 앱스토어 확인 대기이고 3일 이내 | P-08 |
| purchase_os, current_os, balance_by_os, os_mismatch | 결제 OS와 현재 OS, OS별 잔액 | P-05 |
| event_gift_missing[{event_id, orders, inquiry_after_event_end}] | 결제일이 이벤트 기간 안인데 선물 미지급 | E-03, E-04 |
| user_app_version, crash_logs_in_window | 사용자 버전, 기간 내 로그 수 | B-03, B-05 |
| log_matches[{log_id, signature, error_type, module, matched_open_issues}] | 로그별로 버전 범위에 맞는 열린 이슈 일치 | B-01, B-04, B-10 |
| open_issue_scope[{issue_id, applies_to_user_version}] | 열린 이슈가 사용자 버전에 해당하는지 | B-03 |
| log_matches[].matched_fixed_issues_user_not_updated | 수정된 이슈와 일치하고 사용자가 수정 전 버전 | B-02 |
| payment_gift_events[{event_id, start, end, orders_in_period, gift_granted}] | 결제 이벤트별 기간 안 결제와 선물 지급 여부 | E-03, E-06 |
| completed_payments, all_completed_payments_granted | 완료 결제 수, 전부 지급됐는지 | P-03 |

## 4. 판정 출력 (Judgment)

```json
{
  "label": "POLICY_ACTION | KNOWN_ISSUE | NEW_BUG | NEED_INFO | INFO_ONLY | HUMAN_REVIEW",
  "action": {"type": "regrant | grant_event_gift | guide_login_purchase_os | guide_environment | guide_wait_appstore | guide_donut_location | guide_event_period | guide_update | link_issue | create_issue | ask_customer | review",
             "target_ids": ["GPA.1002"]},
  "route": "counselor | dev | human_review",
  "evidence": [{"source": "payments", "id": "GPA.1002", "why": "결제 완료"}],
  "suspected_module": "closet",
  "missing_info": ["에러 메시지", "발생 시간대"],
  "reason": "주문번호로 대조하면 지급 기록이 없는 결제가 있음",
  "customer_draft": "(llm 모드만)",
  "issue_draft": "(llm 모드, NEW_BUG만)"
}
```

## 5. 근거 검증 (verify) → 실패하면 HUMAN_REVIEW

- 근거 ID가 조회 결과에 있음 / 사용자 소유 레코드는 user_id 일치 / 조회 기간 안
- regrant 대상 ⊆ ungranted_orders, grant_event_gift 대상 ⊆ event_gift_missing
- KNOWN_ISSUE: 이슈가 사용자 버전 범위 안 + 인용한 로그와 시그니처 일치
- NEW_BUG: 로그 근거 1건 이상 + 버전 범위 안의 열린 이슈와 불일치

## 6. 승인 기록 (data/approvals.jsonl)

`ticket_id, decision(approved/rejected), counselor, label, action, customer_draft(수정본), issue_draft, note, at`
재지급·회수·보상·고객 발송은 이 기록이 있어야 실행한다.
