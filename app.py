"""상담원 콘솔.  streamlit run app.py"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from bugbridge import judge
from bugbridge.pipeline import approve, prepare, process

MODES = {"auto": "자동", "claude_code": "Claude Code 헤드리스 (claude -p)", "llm": "API 호출",
         "replay": "저장 응답 재생",
         "manual": "수동 입력 (claude.ai에 붙여 넣기)", "rules": "규칙"}

st.set_page_config(page_title="버그 브리지 상담원 콘솔", layout="wide")
CASES = json.loads((Path(__file__).parent / "data" / "cases.json").read_text(encoding="utf-8"))

with st.sidebar:
    st.header("문의함")
    labels = [f"{c['ticket']['ticket_id']} · {c['category']} · {c['ticket']['body'][:16]}…" for c in CASES]
    i = st.radio("문의 선택", range(len(CASES)), format_func=lambda k: labels[k], key="case")
    mode = st.selectbox("판정 모드", list(MODES), format_func=MODES.get, key="mode")
    st.caption("claude 명령: " + (judge.claude_bin() or "없음") + " · API 키: " + ("설정됨" if judge.has_key() else "없음"))
    counselor = st.text_input("상담원", "상담원A")

case = CASES[i]
t = case["ticket"]
st.title("버그 브리지")
st.subheader(f"① 문의 {t['ticket_id']}")
st.info(f"**{t['body']}**\n\n사용자 {t['user_id']} · 접수 {t['created_at']} · 채널 {t['channel']}")

manual_text = None
if mode == "manual":
    b0, f0 = prepare(t)
    with st.expander("1) 이 프롬프트를 복사해 claude.ai에 붙여 넣으세요", expanded=True):
        st.code(judge.manual_prompt(t, b0, f0), language="text")
    manual_text = st.text_area("2) 받은 JSON 응답을 붙여 넣으세요", height=150, key="manual")

if st.button("처리 시작", type="primary", key="run"):
    st.session_state["result"] = process(t, mode, manual_text)
    st.session_state["result_for"] = t["ticket_id"]
    st.session_state.pop("approved", None)

r = st.session_state.get("result")
if r and st.session_state.get("result_for") == t["ticket_id"]:
    st.subheader("② 기록 조회")
    st.dataframe(pd.DataFrame([{"조회 함수": c["tool"], "건수": c["count"]} for c in r["calls"]]),
                 hide_index=True, width="stretch")
    with st.expander("조회 결과 원문"):
        st.json({k: r["bundle"][k] for k in ["user", "payments", "grants", "balances", "events", "logs", "issues"]})
    with st.expander("코드가 계산한 사실"):
        st.json(r["facts"])

    st.subheader("③ 판정과 근거 검증")
    fin, v = r["final"], r["verification"]
    c1, c2, c3 = st.columns(3)
    c1.metric("판정", fin["label"])
    c2.metric("전달", {"counselor": "상담원 처리", "dev": "개발팀 전달", "human_review": "상담원 검토"}[fin["route"]])
    c3.metric("근거 검증", "통과" if v["ok"] else "실패")
    st.caption(f"판정 엔진: {r['engine']} · 사유: {fin['reason']} · 처리: {fin['action']['type']} {fin['action']['target_ids']}")
    if r["engine"] == "replay:dummy":
        st.warning("API 키가 없어 더미 응답으로 시연 중입니다.")
    st.dataframe(pd.DataFrame([{"출처": e["source"], "ID": e["id"], "설명": e["why"]} for e in r["judgment"]["evidence"]]),
                 hide_index=True, width="stretch")
    with st.expander("검증 항목"):
        st.dataframe(pd.DataFrame([{"항목": c["check"], "결과": "통과" if c["ok"] else "실패", "값": c["detail"]}
                                   for c in v["checks"]]), hide_index=True, width="stretch")

    st.subheader("④ 초안")
    draft = None
    if r["customer_draft"]:
        draft = st.text_area("고객 답변 초안 (수정 가능)", r["customer_draft"], height=130, key="draft")
    else:
        st.warning("근거 검증 실패 또는 판정 불가로 고객 답변 초안을 만들지 않았습니다. 상담원이 직접 검토하세요.")
    if r["issue_draft"]:
        st.text_area("개발팀 이슈 초안", r["issue_draft"], height=160, key="issue")

    st.subheader("⑤ 상담원 승인")
    a, b = st.columns(2)
    if a.button("승인하고 실행", type="primary", key="approve"):
        st.session_state["approved"] = approve(r, "approved", counselor, draft)
    if b.button("반려", key="reject"):
        st.session_state["approved"] = approve(r, "rejected", counselor, draft)
    if st.session_state.get("approved"):
        rec = st.session_state["approved"]
        st.success(f"{rec['decision']} · {rec['counselor']} · {rec['at']} · 기록 data/approvals.jsonl")
