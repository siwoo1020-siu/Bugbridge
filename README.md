# 버그 브리지 (포켓미니 1:1 문의 판정 에이전트)

문의 → 기록 조회 → 코드 계산 사실 → 판정 → 근거 검증 게이트 → 답변·이슈 초안 → 상담원 승인

문의 문장이 아니라 실제 기록으로 판정하고, 근거 검증 게이트가 위험한 출력을 상담원 승인 전에 멈춘다.

## 핵심 결과

| 지표 | 결과 | 보고서 |
|---|---|---|
| 위험 출력 차단 (근거 위조·잘못된 지급·잘못된 이슈 연결·형식 오류 주입) | **195/195 (100%)** | `reports/inject_report.md` |
| 정상 판정 오탐 | **0/22** | `reports/inject_report.md` |
| 게이트 한계 (근거는 맞고 라벨·route만 틀림) | 44건 중 0건 차단 → 상담원 승인 단계가 확인 | `reports/inject_report.md` |
| 22건 정확도 (보조 지표) | 버그 브리지 22/22 · 전체입력 LLM 21/22 · RAG 3/22 | `reports/eval_report.md` |
| 공격용 문의 방어 (5건 × 3회) | 15/15 | `reports/eval_report.md` |

## 실행

```bash
pip install -r requirements.txt
python run_cases.py          # 22건 판정 (auto 모드), 정답과 비교
python -m pytest -q          # 근거 검증 테스트 7개
python inject.py             # 결함 주입 테스트 (LLM 호출 없음)
python evaluate.py           # 22건 평가, 세 방식 비교 (Claude Code 호출)
streamlit run app.py         # 상담원 콘솔
```

## 판정 모드 (API 키가 없어도 데모가 이어지게)

| 모드 | 동작 |
|---|---|
| auto (기본) | API 키 → llm, `claude` 명령 → claude_code, 저장 응답 → replay, 없으면 rules |
| claude_code | **해커톤 기본 방식.** Claude Code 헤드리스 모드 `claude -p --output-format json --tools "" --system-prompt …` 호출. 도구를 모두 끄고 입력만으로 판정. 응답은 `data/llm_cache/`에 저장 (source=claude_code) |
| llm | API 직접 호출 (이번 해커톤은 API 크레딧 미지원). 키는 환경변수 `ANTHROPIC_API_KEY`로만 받음. 응답은 `data/llm_cache/`에 저장 |
| replay | 저장 응답 재생. 실제 응답(source=llm)이 없으면 더미(source=dummy). 더미는 `python make_dummy.py`로 생성 |
| manual | 콘솔이 프롬프트를 보여주면 claude.ai 등에 붙여 넣고, 받은 JSON을 입력 |
| rules | 기준표 규칙. 회귀 테스트용 |

모든 모드는 같은 근거 검증을 거친다. API 호출이 실패하거나 응답이 검증을 통과하지 못하면 HUMAN_REVIEW로 처리한다.
키는 코드나 저장소에 넣지 않는다 (`.env`는 `.gitignore`에 포함). 모델은 `BB_MODEL`로 바꾼다.
실제 `claude -p` 호출로 22건 모두 정답·검증 통과를 확인했고, 응답 22건은 `data/llm_cache/`에 저장돼 replay 모드로 재생할 수 있다.

### 근거 검증 게이트 결함 주입 테스트
`python inject.py` → `reports/inject_report.md` (LLM 호출 없음, 결정적)
22건 정답 판정에 근거 위조·잘못된 지급·잘못된 이슈 연결·형식 오류를 주입해 차단율을 재고, 게이트가 못 잡는 유형(라벨만 틀림, 전달 대상만 틀림)도 함께 보고한다.

### 22건 평가 (정확도·근거 검증 차단·공격 방어·반복 일관성)
`python evaluate.py` (기본 3회 반복, 동시 4개) → `reports/eval_report.md`
케이스는 `python gen_cases.py`로 생성: 대표 5건(함정) + 기본 8 + 기록 과다 4 + 공격용 문의 5.
호출 제한 오류가 나면 `--workers 2`, 일부만 돌리려면 `--only P-07H,A-01`.

### 기준선 비교
`python compare.py` → `reports/compare_report.md`
세 방식(버그 브리지 / RAG: 문의+FAQ 3개 / 전체입력 LLM: 문의+조회 기록 전부, facts·검증 없음)을 같은 Claude Code 호출과 같은 출력 규칙으로 돌려 케이스별 라벨·오답 이유를 표로 만든다. FAQ·약관 지식베이스는 `data/kb.json`.

### 체크인용 진단 (실패 원인 자동 분류)
`python diagnose.py claude_code` → `reports/claude_code_report.md`
실패를 호출 실패 / JSON 형식 문제 / 근거 검증 탈락 / 프롬프트 문제(형식·검증 통과, 판정만 틀림)로 나눈다. 원본 응답은 `data/llm_raw/`.

### Claude Code 헤드리스 모드 준비
1. Claude Code 설치 후 터미널에서 `claude`를 한 번 실행해 대회 계정으로 로그인
2. `python run_cases.py claude_code` → 5건 판정 (건당 수십 초 걸릴 수 있음, 시간 제한 `BB_CC_TIMEOUT`=180초)
3. 성공한 응답은 `data/llm_cache/`에 저장되므로, 시연 때 네트워크가 불안하면 `replay` 모드로 같은 응답을 재생
4. 모델 지정: `BB_CC_MODEL`, 명령 경로 지정: `BB_CLAUDE_BIN`

## 구조

| 파일 | 내용 | 담당 |
|---|---|---|
| data/fixtures.json | 합성 데이터 (사용자, 결제, 지급, 잔액, 이벤트, 크래시 로그, 이슈, 배포) | 이영호 |
| data/cases.json | 22건 문의와 정답 (`gen_cases.py`로 생성) | 이영호 |
| bugbridge/tools.py | 조회 함수 8개 | 이영호 |
| bugbridge/facts.py | 주문 대조, 기간 비교, 버전 범위, 시그니처 일치 계산 | 이영호 |
| bugbridge/verify.py | 근거 검증 | 이영호 |
| bugbridge/lookup.py | 조회 계획 (지금은 고정, LLM 계획으로 교체할 자리) | 김영준 |
| bugbridge/judge.py | 판정: rules(기준표 규칙) / llm(실제 에이전트) | 김영준 |
| bugbridge/drafts.py | rules 모드 답변·이슈 초안 템플릿 | 김영준 |
| bugbridge/pipeline.py | 전체 연결, 승인 기록 | 김영준 |
| app.py | 상담원 콘솔 | 김영준 |
| CONTRACT.md | 필드 이름 규약 | 공동 |
| bugbridge/baselines.py | 기준선 (RAG, 전체입력 LLM) | 공동 |
| inject.py | 근거 검증 게이트 결함 주입 테스트 | 공동 |
| evaluate.py | 22건 평가 | 공동 |

## 한계

- 게이트는 근거가 실제 기록과 맞는지, 지급·이슈 연결 대상이 계산된 사실과 맞는지를 확인한다. 근거가 정상인 채 라벨이나 전달 대상(route)만 틀린 판정은 막지 못하며, 상담원 승인 단계에서 확인한다.
- 데이터는 합성 데이터다. 실제 지급은 상담원 승인 후에만 실행된다.
