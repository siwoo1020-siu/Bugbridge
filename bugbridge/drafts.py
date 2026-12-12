"""rules 모드의 답변·이슈 초안 템플릿. llm 모드에서는 LLM이 초안을 직접 쓴다."""
from datetime import datetime, timedelta

from .tools import get_signature_stats

CUSTOMER = {
    "regrant": "안녕하세요, 포켓미니 고객센터입니다. 결제 내역을 확인한 결과 주문 {targets}의 도넛이 지급되지 않은 것을 확인했습니다. "
               "확인된 주문의 도넛을 지급해 드렸으니 [옵션] → [설정] → [도넛 통장]에서 확인 부탁드립니다. 불편을 드려 죄송합니다.",
    "guide_login_purchase_os": "안녕하세요, 포켓미니 고객센터입니다. 확인해 보니 도넛은 결제하신 {purchase_os} 기기 쪽에 그대로 남아 있습니다. "
               "안드로이드와 아이폰은 마켓이 달라 도넛만은 서로 호환되지 않습니다. 결제하신 기기로 로그인하시면 도넛을 이용하실 수 있고, "
               "그 기기에서 도넛으로 획득한 아이템은 다른 기기에서도 이용 가능합니다.",
    "grant_event_gift": "안녕하세요, 포켓미니 고객센터입니다. 결제 이벤트 기간 중의 결제를 확인했습니다. "
               "이벤트가 끝난 뒤의 문의라도 기간 중 결제라면 선물을 드리고 있어, 해당 선물을 지급해 드렸습니다. 감사합니다.",
    "ask_customer": "안녕하세요, 포켓미니 고객센터입니다. 정확한 확인을 위해 {missing}을(를) 알려주시면 빠르게 도와드리겠습니다. "
               "화면에 나타난 에러 메시지가 있다면 캡처해서 보내주셔도 좋습니다.",
    "create_issue": "안녕하세요, 포켓미니 고객센터입니다. 말씀하신 증상을 오류 기록에서 확인했고 개발팀에 전달했습니다. "
               "수정되는 대로 공지로 안내해 드리겠습니다. 이용에 불편을 드려 죄송합니다.",
    "link_issue": "안녕하세요, 포켓미니 고객센터입니다. 말씀하신 증상은 현재 확인되어 수정 중인 문제입니다. "
               "수정되는 대로 공지로 안내해 드리겠습니다. 이용에 불편을 드려 죄송합니다.",
    "guide_environment": "안녕하세요, 포켓미니 고객센터입니다. 확인해 보니 기기의 메모리나 통신 환경 영향으로 보입니다. "
               "실행 중인 다른 앱을 종료하시고, 앱 안 [설정] > [리소스 삭제]를 진행한 뒤 다시 시도해 주세요.",
    "guide_donut_location": "안녕하세요, 포켓미니 고객센터입니다. 확인해 보니 결제하신 도넛은 정상 지급되어 있습니다. "
               "[옵션] → [설정] → [도넛 통장]에서 확인하실 수 있습니다.",
    "guide_event_period": "안녕하세요, 포켓미니 고객센터입니다. 결제 감사 선물은 이벤트 기간 중의 결제에 지급됩니다. "
               "확인해 보니 결제일이 이벤트 기간에 포함되지 않아 이번 선물 대상이 아닙니다. 양해 부탁드립니다.",
    "guide_update": "안녕하세요, 포켓미니 고객센터입니다. 말씀하신 증상은 최신 버전에서 수정된 문제입니다. "
               "마켓에서 포켓미니를 최신 버전으로 업데이트한 뒤 다시 이용해 주세요.",
    "guide_wait_appstore": "안녕하세요, 포켓미니 고객센터입니다. 앱스토어 결제는 영수증 확인에 최대 3일이 걸릴 수 있습니다. "
               "3일이 지나도 도넛이 들어오지 않으면 다시 문의 주세요.",
}


def customer_draft(j, f):
    t = CUSTOMER.get(j["action"]["type"], CUSTOMER["ask_customer"])
    return t.format(targets=", ".join(j["action"]["target_ids"]),
                    purchase_os="/".join(f["purchase_os"]),
                    missing=", ".join(j["missing_info"]) or "추가 정보")


def issue_draft(ticket, b, j):
    if j["label"] != "NEW_BUG":
        return None
    logs = [l for l in b["logs"] if l["log_id"] in {e["id"] for e in j["evidence"]}]
    l0 = logs[0]
    now = datetime.fromisoformat(ticket["created_at"])
    st = get_signature_stats(l0["signature"], (now - timedelta(days=7)).isoformat(), now.isoformat())
    return (f"[NEW_BUG] {l0['module']} 모듈 크래시: {l0['signature']}\n"
            f"- 재현 조건: 앱 {l0['app_version']} / {l0['os']} / 고객 진술: \"{ticket['body']}\"\n"
            f"- 근거 로그: {', '.join(l['log_id'] for l in logs)}\n"
            f"- 의심 모듈: {j['suspected_module']}\n"
            f"- 영향 규모(최근 7일): 사용자 {st['affected_users']}명, 로그 {st['log_count']}건, "
            f"최초 {st['first_seen']} ~ 최근 {st['last_seen']}\n"
            f"- 관련 문의: {ticket['ticket_id']}")
