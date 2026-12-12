"""기준선 2개. 버그 브리지와 같은 Claude Code 호출, 같은 라벨 정의, 같은 출력 규칙을 쓰고 '보는 것'만 다르다.

- rag:  문의 + 문장 유사도로 고른 FAQ·약관 3개. 사용자 기록은 못 본다.
- full: 문의 + 버그 브리지와 같은 조회 기록 전부. 코드 계산 사실(facts)과 근거 검증 게이트가 없다.
"""
import json
import re
from pathlib import Path

from .judge import SYSTEM, call_claude

KB = json.loads((Path(__file__).resolve().parent.parent / "data" / "kb.json").read_text(encoding="utf-8"))

# 버그 브리지 SYSTEM에서 facts 관련 문장만 뺀 공통 규칙
_COMMON = "\n".join(l for l in SYSTEM.splitlines()
                    if "facts" not in l and "조회 기록과 코드가 계산한" not in l)


def _bigrams(t):
    t = re.sub(r"\s+", "", t)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def retrieve(query, k=3):
    """문장 유사도(문자 bigram 자카드) 상위 k개 문서"""
    q = _bigrams(query)
    scored = sorted(KB, key=lambda d: -len(q & _bigrams(d["title"] + d["text"])) / (len(q | _bigrams(d["title"] + d["text"])) or 1))
    return scored[:k]


RAG_SYSTEM = (_COMMON.replace("문의 문장이 아니라 조회 기록", "문의와 FAQ 문서")
              + "\n\n당신은 문의 본문과 FAQ·약관 문서만 볼 수 있다. 사용자 결제·지급·로그 기록은 볼 수 없다."
                "\nevidence에는 근거로 쓴 FAQ 문서를 {\"source\": \"faq\", \"id\": doc_id} 형식으로 쓴다.")

FULL_SYSTEM = (_COMMON
               + "\n\n입력에는 문의와 이 사용자의 조회 기록(records)이 있다. 기록을 직접 읽고 대조해서 판정한다.")


def judge_rag(ticket):
    docs = retrieve(ticket["body"])
    user = json.dumps({"ticket": ticket, "faq_docs": docs}, ensure_ascii=False, indent=1)
    out = call_claude(RAG_SYSTEM, user, f"{ticket['ticket_id']}_rag")
    out["_retrieved"] = [d["doc_id"] for d in docs]
    return out


def judge_full(ticket, bundle):
    records = {k: bundle.get(k) for k in ["user", "payments", "grants", "balances", "events", "logs", "issues"]}
    user = json.dumps({"ticket": ticket, "records": records}, ensure_ascii=False, indent=1)
    return call_claude(FULL_SYSTEM, user, f"{ticket['ticket_id']}_full")
