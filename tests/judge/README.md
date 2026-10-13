# judge 판정 회귀 스위트

라벨링된 사례(`cases/*.yaml`, 질문 5종 × 10~12개)로 `bin/judge` 의 provider별 판정 일치율을 잽니다. 실제 API를 호출하므로 키가 필요합니다(`TYPESAFE_API_KEY`, Claude Code 로그인).

```bash
.venv/bin/python tests/judge/run_regression.py                                   # 기본: Jev 직결 vs Haiku
.venv/bin/python tests/judge/run_regression.py --providers routed,typesafe/jev-latest,claude/haiku
```

- `routed`: 실제 팩토리 기본 설정입니다. Jev 직결을 쓰고 `judge.routes` 로 질문별 라우팅을 합니다
- 게이트(종료 코드 1): 질문별 일치율이 80% 미만이거나, **확신 오판**(escalate하지 않고 틀린 판정)이 1건 이상인 경우
- 결과는 `reports/<YYYYMMDD-HHMM>.md` 와 `.html` 로 남습니다
- 비용: Jev 54회 ≈ $0.001, Haiku 54회 ≈ 수십 초(구독 사용량)

## 기준선 (2026-10-13, `reports/20261013-1336`)

| 질문 | routed | Jev 직결 | Haiku |
|---|---|---|---|
| intake-type | 100% · 0.24s | 100% · 0.24s | 100% · 4.5s |
| intake-risk | 82% · 0.29s | 82% · 0.29s | 64% · 6.3s |
| task-done | 92% · 0.24s | 92% · 0.23s | 92% · 5.1s |
| scope-drift | 100% · 0.24s | 100% · 0.23s | 100% · 4.8s |
| review-needed | **91% (Haiku로 라우팅)** | 45% | 91% · 5.5s |

- 세 모드 모두 확신 오판은 0건입니다. 틀린 사례는 모두 escalate(상위 판정으로 넘김)였습니다
- Jev는 다단계 정책 판단(review-needed)에 약합니다 → `factory.yaml` `judge.routes` 로 LLM에 보냅니다
- Jev noul(yes/no)은 '판단 불가'를 표현하지 못합니다 → yes/no 질문은 `choice{yes, no, unclear}` 로 보냅니다
