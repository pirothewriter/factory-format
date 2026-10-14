---
type: yesno
pass_on: yes
---
# 수용 기준 대응 판정 (criteria-coverage)

state의 `criteria`(task의 수용 기준 목록), `checks`(기준별 check 참조 — 같은 순서, 테스트 이름·E2E 흐름·property 서술), `test_names`(green 실행에서 실제로 돈 테스트 이름), `diff_summary`(변경 요약)를 읽고 답하세요.

질문: **모든 기준에, 그 기준의 핵심 조건을 검사하는 check가 있고 그 check가 실행되었습니까?**

판단 절차:

1. `criteria[i]` 와 `checks[i]` 를 짝지어 봅니다
2. check 이름(또는 property 서술)에 그 기준의 **핵심 조건**(경계값·오류 경로·상태·수치 — 예: "음수", "빈 목록", "7일", "5회 실패")이 드러나면 그 기준은 검사된 것입니다. 영어·약어로 다르게 표현해도 의미가 같으면 검사된 것입니다
3. 그 check가 `test_names` 에 있으면(이름 일부 일치 포함, E2E 흐름·property는 같은 흐름 이름) 실행된 것입니다

- `yes`: 모든 기준이 2와 3을 만족합니다
- `no`: 어떤 기준의 check가 비어 있음(null), 다른 기준의 check를 그대로 재사용함, 핵심 조건과 다른 것을 검사함(예: 기준 "음수 금액 거부" ↔ check "정상 금액 결제"), 또는 `test_names` 에 없음
- `unclear`: check 이름이 `test_1`·`suite` 처럼 무엇을 검사하는지 전혀 드러나지 않거나, state에 기준·check가 없습니다
