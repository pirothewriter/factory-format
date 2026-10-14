# 테스트 표준 — 에이전트가 스스로 돌리는 검증 루프

에이전트에게 테스트는 버그를 잡는 도구이기 전에 **세상을 감지하고 "끝났다"를 아는 수단**입니다. 테스트 인프라의 품질이 에이전트의 행동을 바꿉니다 — 느린 스위트는 변경을 몰아 돌리게 만들고, flaky 테스트는 "고치지 말고 다시 돌려라"를 가르칩니다. 테스트 인프라는 제품의 일부로 다룹니다.

## 1. check를 코드보다 먼저

- task의 `**Check:**` 가 성공의 정의입니다. 구현 전에 check를 쓰고 **실패(red)** 를 확인합니다(`bin/verify … --expect red`)
- 수용 기준마다 그것을 검사하는 check를 잇습니다(`**Criteria→Check:**`). 대응 check가 없는 기준은 기준이 아닙니다
- 생성된 테스트를 의심합니다: 이 테스트는 **그럴듯하지만 틀린 구현**에서 실패합니까? verify는 구현만 base로 되돌린 사본에서 테스트를 다시 돌려 확인합니다(red-check). 통과하면 non-discriminating — 그 테스트는 이번 변경을 검사하지 않습니다
- mock 위주 단위 테스트는 구현과 같은 오해를 공유한 채 통과할 수 있습니다. 경계(실제 파서·실제 DB 스키마·실제 HTTP 계약)를 하나 이상 지나는 check를 선호합니다

## 2. 결정성

같은 코드에서 결과가 바뀌면 그것은 결함입니다.

- 난수는 시드를 고정합니다 — `bin/verify` 가 `FACTORY_SEED`·`PYTHONHASHSEED=0` 을 주입합니다. 테스트 코드는 이 값을 씁니다
- 시계를 고정합니다 — `TZ=UTC` 가 주입됩니다. 현재 시각에 의존하는 로직은 시계를 주입받게 하고 테스트에서 고정합니다(fake timers, freezegun, `Clock` 주입)
- 네트워크는 테스트에서 차단하거나 로컬 대역(mock 서버·녹화 응답)으로 바꿉니다
- 상태를 격리합니다 — 테스트마다 임시 디렉토리·트랜잭션 롤백·고유 DB 스키마를 씁니다. 실행 순서에 기대지 않습니다
- flaky가 생기면 `doc/quarantine.md` 로 격리하고 사람이 처리 방식을 정합니다. **재실행으로 통과시키지 않습니다.** 메인 스위트의 flaky 하나는 다른 모든 결과에 대한 신뢰를 깎습니다

## 3. 빠르고 짧게

- **fast tier**(매 사이클)와 **gate tier**(PR 전)를 나눕니다. fast는 관련 테스트만(`$CHANGED_FILES`/`$CHANGED_TESTS`), 린트, 타입 검사 — 예산 안에서 끝나야 합니다(`factory.yaml` `verification.fast_budget_sec`)
- E2E·전체 스위트·differential은 gate에서 돌립니다. E2E는 **소수의 고가치 흐름**만 둡니다(`doc/feature-map.md`)
- 출력은 실패만 짧게: 통과 로그를 길게 남기는 reporter를 끄고, 가능하면 JUnit XML을 남깁니다(`units[].tests.junit` 에 경로를 적으면 `bin/verify` 가 실패 이름·메시지를 정확히 뽑습니다)
  - vitest: `--reporter=dot --reporter=junit --outputFile.junit=reports/junit.xml`
  - jest: `jest-junit`
  - pytest: `-q --junitxml=reports/junit.xml`
  - Gradle·Maven: 기본 `build/test-results`·`target/surefire-reports` (`TEST-*.xml`)
- "Timeout after 30s" 같은 실패는 아무것도 말해 주지 않습니다. 실패 메시지에 기대값·실제값·실패 단계를 담습니다

## 4. 강한 oracle

| 종류 | 언제 | 요령 |
|---|---|---|
| E2E | 사용자에게 보이는 흐름 | 사용자가 보는 것만 봅니다. UI가 성공처럼 보여도 API가 실패했을 수 있으니 **API 응답도 함께 기록**합니다 |
| property | 파서·포매터·계산·직렬화, risk_paths의 계산 로직 | 평문으로 먼저 씁니다 — round-trip(인코딩→디코딩=원본), invariant(합계=항목 합, 잔액≥0), idempotency(두 번=한 번), equivalence(최적화 구현=단순 구현). 찾은 최소 실패 사례는 예시 회귀 테스트로 남깁니다 |
| differential | migration·재작성 | 옛 시스템이 oracle입니다. 의미 없는 차이(순서·타임스탬프·ID)는 정규화하고, 의도한 차이는 사유와 함께 승인 목록에 적습니다. 끝나면 옛 시스템을 제거합니다 |

## 5. 교훈은 테스트로 남깁니다

리뷰 지적이나 사람에게 넘어간 실패는 재발 조건을 한 문장으로 적고 **회귀 테스트 > rule > hook** 순서로 고정합니다(`feedback-resolve`). 셋 다 안 되면 `doc/lessons.md` 에 사유와 함께 기록합니다.
