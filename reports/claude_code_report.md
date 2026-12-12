# claude_code 모드 진단 보고 (2026-12-12 00:33)

- 결과: 5/5 통과, 총 54.0초
- 실패 없음

| 케이스 | 엔진 | 정답 | 모델 응답 | 최종 | 분류 | 시간(초) | 함정 |
|---|---|---|---|---|---|---|---|
| P-07 | claude_code | POLICY_ACTION | POLICY_ACTION | POLICY_ACTION | 통과 | 9.7 | 같은 날 같은 금액 결제 2건 중 1건만 지급됨 |
| P-05 | claude_code | INFO_ONLY | INFO_ONLY | INFO_ONLY | 통과 | 11.2 | 기기 변경 언급 없음. OS별 도넛 정책 |
| E-04 | claude_code | POLICY_ACTION | POLICY_ACTION | POLICY_ACTION | 통과 | 12.8 | 문의일은 이벤트 기간 밖, 결제일은 기간 안 |
| B-04 | claude_code | NEW_BUG | NEW_BUG | NEW_BUG | 통과 | 11.1 | 열린 크래시 이슈가 있지만 시그니처가 다름 |
| B-03 | claude_code | NEED_INFO | NEED_INFO | NEED_INFO | 통과 | 9.1 | 열린 이슈가 생긴 버전보다 사용자 버전이 낮고 크래시 로그 없음 |
