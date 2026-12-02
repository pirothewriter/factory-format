# judge 판정 회귀 스위트

라벨링된 사례(`templates/factory/evals/judge/*.yaml`, 질문 6종 × 10~16개 — 생성된 팩토리의 `evals/judge/` 와 같은 출처)로 `bin/judge` 의 provider별 판정 일치율을 잽니다. 실제 API를 호출하므로 키가 필요합니다(`TYPESAFE_API_KEY`, Claude Code 로그인).

```bash
.venv/bin/python tests/judge/run_regression.py                                   # 기본: Jev 직결 vs Haiku
.venv/bin/python tests/judge/run_regression.py --providers routed,typesafe/jev-latest,claude/haiku
```

- `routed`: 실제 팩토리 기본 설정입니다. Jev 직결을 쓰고 `judge.routes` 로 질문별 라우팅을 합니다
- 게이트(종료 코드 1): 질문별 일치율이 80% 미만이거나, **확신 오판**(escalate하지 않고 틀린 판정)이 1건 이상인 경우
- 결과는 `reports/<YYYYMMDD-HHMM>.md` 와 `.html` 로 남습니다
- 비용: Jev 75회 ≈ $0.002, Haiku 75회 ≈ 6분(구독 사용량)

## 기준선 (2026-10-15, `reports/20261015-0839`)

질문 6종 × 10~16개, 사례 75개입니다. `routed` 가 실제 팩토리 기본 설정입니다.

| 질문 | routed | Jev 직결 | Haiku |
|---|---|---|---|
| intake-type (migration 추가) | 93% · 0.21s | 93% · 0.21s | 93% · 4.9s |
| intake-risk | 82% · 0.23s | 82% · 0.25s | 64% · 5.7s |
| scope-drift | 100% · 0.22s | 100% · 0.21s | 100% · 4.7s |
| criteria-coverage (신규) | **88% (Haiku로 라우팅)** | 81% | 88% · 7.5s |
| task-done (n/a task 전용) | **92% (Haiku로 라우팅)** | 83% | 92% · 4.9s |
| review-needed | **91% (Haiku로 라우팅)** | 45% | 73% · 5.0s |

- `routed` 는 모든 질문이 80% 이상이고 **확신 오판 0건**입니다. 틀린 사례는 모두 escalate(상위 판정으로 넘김)였습니다
- Jev는 같은 사례에서도 실행마다 일치율이 흔들립니다(2026-10-15 반복 측정: criteria-coverage 75~88%, task-done 75~92%). 결정 OQ5(85% 미만이면 Haiku)에 따라 두 질문을 `judge.routes` 로 Haiku에 보냅니다
- 질문 본문에 판정과 무관한 안내(예: "이 질문은 n/a task 전용")를 넣으면 Jev 판정이 흔들립니다(task-done 92%→75%). 그런 안내는 front matter 주석(`# …`)에 둡니다 — 모델에 보내지 않습니다
- criteria-coverage는 처음 문구("이름이 비슷하다는 이유만으로 yes 금지")에서 Jev 44%·Haiku 75%로 escalate가 과했습니다. 판단 절차(짝 대조 → 핵심 조건 → 실행 여부)를 명시한 현재 문구로 바꿔 측정했습니다

### 이전 기준선 (2026-10-13, `reports/20261013-1336`)

| 질문 | routed | Jev 직결 | Haiku |
|---|---|---|---|
| intake-type | 100% · 0.24s | 100% · 0.24s | 100% · 4.5s |
| intake-risk | 82% · 0.29s | 82% · 0.29s | 64% · 6.3s |
| task-done | 92% · 0.24s | 92% · 0.23s | 92% · 5.1s |
| scope-drift | 100% · 0.24s | 100% · 0.23s | 100% · 4.8s |
| review-needed | **91% (Haiku로 라우팅)** | 45% | 91% · 5.5s |

- Jev는 다단계 정책 판단(review-needed)에 약합니다 → `factory.yaml` `judge.routes` 로 LLM에 보냅니다
- Jev noul(yes/no)은 '판단 불가'를 표현하지 못합니다 → yes/no 질문은 `choice{yes, no, unclear}` 로 보냅니다

## 팩토리 안의 판정자 eval

같은 사례가 생성된 팩토리의 `evals/judge/` 로 복사됩니다. 팩토리에서는 `bin/judge-eval` 이 **그 팩토리의 실제 설정**(wrapper·routes·임계값·질문 문구)으로 이 사례를 돌립니다.

- 판정자 설정의 지문(fingerprint)이 `evals/judge/baseline.json` 과 다르면 `bin/judge` 는 판정을 모두 `escalate` 로 바꿉니다(통과시키지 못함)
- `bin/factory-sync` 가 지문 변경을 감지하면 eval을 돌리고, 통과해야 baseline을 갱신합니다
- 리뷰를 빠져나간 결함·사람에게 넘어간 오판은 `feedback-resolve` 에서 사례로 추가합니다
