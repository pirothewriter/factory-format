# Implementation: 에이전트 검증 루프 개선 (Agentic Verification)

**Spec:** doc/specs/agentic-verification-loop/02-specification.md
**Tasks:** doc/specs/agentic-verification-loop/03-tasks.md
**Status:** 완료 (21/21) — MVP 12 · P2 5 · P3 4

## Progress

| 마일스톤 | 완료 | 전체 |
|---|---|---|
| MVP (증거 기반 verify 핵심) | 12 | 12 |
| P2 (oracle 확장과 학습) | 5 | 5 |
| P3 (bootstrap 제안) | 4 | 4 |

테스트: pytest 374건 통과(bootstrap E2E 5종 + loop-sim 포함). judge 회귀 기준선 `tests/judge/reports/20261015-0839`.

## Session 1 — 2026-10-15 (MVP)

### 완료한 task

| task | 커밋 | 내용 |
|---|---|---|
| 1.1 | b1ed957 | `factory.yaml` verify 2단계(fast/gate)·tests·run(자리)·verification 스키마, compose 정규화, DoD fast→gate·예산 경고 |
| 2.6 | 58f0d02 | `criteria-coverage` 질문 신설, intake-type `migration`, task-done n/a 전용 |
| 1.2 | 0c3b73f | detectors: 테스트 globs·관련 테스트 fast 명령(vitest/jest/pytest)·property/E2E 도구, Maven `-am` |
| 1.3 | d8ea83d | 증거 JSON 스키마, `evidence` 런타임 모듈, `bin/evidence init·add-judgment` |
| 2.1 | b1d8609 | `bin/verify`: 고정 환경, `$CHANGED_*`, 실패 요약·마스킹, flaky 판별, `--expect red`, 예산 연속 알림 |
| 2.2 | f5c33f7 | red-check: base 커밋 사본에 이번 task 테스트만 복사해 실행 |
| 2.3 | ce9de3e | `bin/evidence check`: 결정적 task-done(L0') 판정 표 |
| 2.4 | 2c9a5f6 | `05-evidence` md·HTML, 리뷰 `--brief`, `--pr-body` |
| 2.5 | c19fc0c | 격리 목록 add·list·resolve, 스택별 skip 패치 제안 diff |
| 2.7 | e891654 | 생성물 skill·rule·문서: check-first, L0', flaky, gate, 리뷰 계약, 테스트 표준 |
| 2.8 | 859fabf | 결정 콘솔 verify 카드 fast/gate, 직접 입력 2단계 형식, DoD 구조 검사, 개요 |
| 4.1 | 2513949 | loop-sim E2E(정상 1·부정 3) + bootstrap E2E 단언, **task_base 결함 수정** |
| 4.2 | 0ea8df0 | criteria-coverage·migration 회귀 사례, 실측, 라우팅 확정 |
| 5.1 | (이 커밋) | README, 이 문서, 사양서 Changelog |

### 구현 중 발견·변경

- **red-check 기준 커밋 결함(4.1에서 발견):** 같은 worktree에서 앞 task를 커밋하면, worktree 생성 시점 기준 변경 파일에 앞 task의 테스트가 섞였습니다. 그래서 뒤 task의 "항상 통과하는 테스트"가 red-check `ok` 로 새어 나갔습니다. 증거에 `task_base` 를 기록하도록 고쳤습니다. 이 값은 `bin/evidence init` 시점의 worktree HEAD이고, 없으면 첫 red 시도의 HEAD를 씁니다. 변경 파일과 red-check는 이 커밋을 기준으로 계산합니다. loop-sim이 없었으면 놓쳤을 결함입니다
- **판정 라우팅(4.2):** Jev가 같은 사례에서도 실행마다 흔들렸습니다(criteria-coverage 75~88%, task-done 75~92%). 결정 OQ5(85% 미만이면 Haiku)를 criteria-coverage에 적용했습니다. 같은 기준을 task-done에도 적용했는데, 이 확장은 사용자 결정 범위 밖이라 보고 대상입니다. task-done은 n/a task에서만 쓰여 호출이 드뭅니다
- **질문 문구가 판정을 흔듦(4.2):** task-done 본문에 "n/a 전용" 안내를 넣자 Jev 일치율이 92%에서 75%로 떨어졌습니다. 이 안내는 front matter 주석으로 옮겼습니다. criteria-coverage의 첫 문구는 escalate를 과하게 만들어(Jev 44%) 판단 절차를 명시한 문구로 바꿨습니다
- **증거 스키마 위치:** 사양 §2.3은 `templates/factory/.factory/schemas` 였지만, 시드 `schemas/` 에 두었습니다. `install_runtime` 이 `.factory/schemas` 로 복사하므로 결과는 같습니다
- **예산 초과 경고 위치:** STATUS 파일은 한 단어(`ready`/`incomplete`)로 다른 도구가 읽습니다. 그래서 경고는 STATUS가 아니라 verify 리포트(`doc/bootstrap/verify-report.md`)와 터미널 출력에 남깁니다
- **절차 메모:** 2.1은 구현을 먼저 쓰고 테스트를 뒤에 썼습니다. 대신 변이 3종으로 테스트가 실제로 실패하는지 확인했습니다. 나머지 task는 테스트를 먼저 써서 구현 전 실패를 확인했습니다

## Session 2 — 2026-10-15 (P2·P3)

| task | 커밋 | 내용 |
|---|---|---|
| 3.1 | 9f75132 | property 제안: plan-decompose를 템플릿화, 감지 도구·권장 도구·required_risk, 최소 실패 사례 저장 계약 |
| 3.2 | fecb114 | differential skill, `bin/evidence differential approve·record`(사유 필수), 미승인 불일치 = gate 실패 |
| 3.3 | 376c583 | feedback-resolve "교훈 고정"(테스트 > rule > hook 🚧 > doc/lessons.md), run-log `lesson` |
| 3.4 | 2e0e35e | `bin/evidence health`, 런 요약 "루프 건강도" 절, nightly-maintenance 입력 |
| 3.5 | f9dffe4 | app-drive skill(run이 있을 때만), feature map 템플릿, `bin/evidence add-e2e`, 05-evidence E2E 표 |
| 3.6 | 2c6f58e | 실행 진입점·E2E 명령 감지(node·python·Spring Boot·compose) |
| 3.7 | be22f0f | 분석 run·feature_map 제안, 결정 콘솔 B2 카드, feature map 렌더 |
| 4.3 | f236722 | 5번째 E2E 시나리오(ts-web-e2e) |
| 5.2 | (이 커밋) | README·문서 마무리 |

### 구현 중 결정

- **differential CLI 형태:** 사양의 `add-differential` 하나 대신 `differential approve`(승인 기록)와 `differential record`(하네스 결과 대조)로 나눴습니다. 승인 행위와 측정 결과를 섞지 않기 위해서입니다
- **E2E gate 기본값:** 결정 콘솔의 E2E 카드는 "추가 안 함"을 추천합니다. 부트스트랩 DoD가 gate 명령을 실제로 실행하므로, 브라우저·앱 기동 준비가 안 된 상태에서 E2E를 넣으면 DoD가 실패합니다
- **feature map 저장 위치:** 채택한 흐름은 `factory.yaml` 이 아니라 `doc/feature-map.md` 에만 둡니다(설정이 아니라 살아 있는 문서). compose가 작업 디렉토리에 `feature_map.json` 을 남기고 render가 이를 읽습니다

## 사양 Goals ↔ 구현 위치

| Goal | 구현 |
|---|---|
| 모든 task에 실행 가능한 check, red→green 없으면 통과 불가 | plan-decompose `**Check:**`, execute check-first, `bin/verify --expect red`, `evidence.decide` |
| red-check | `lib/factory_bootstrap/red_check.py`, `bin/verify --red-check`, task_base |
| fast/gate 2단계, 60초 예산, 짧은 출력 | `schemas/factory.schema.json`, `compose.tier_verify`, `verify_runtime.py`, `_budget.json` |
| flaky 판별·격리·사람 알림 | `verify_runtime.run_command`, `bin/evidence quarantine`, `doc/quarantine.md`, verify skill 6 |
| L1 task-done → 결정적 판정 + criteria-coverage | `bin/evidence check`, `prompts/judge/criteria-coverage.md`, `judge.routes` |
| 05-evidence + PR 본문 요약 | `evidence.render`·`pr_body`, pr skill |
| 리뷰어 독립성 | dispatch-contract "리뷰 dispatch", `bin/evidence render --brief`, reviewer 정의 |
| property·differential·교훈 | plan-decompose Property, differential skill, feedback-resolve 7b |
| 루프 건강도 | `evidence.health`, 런 요약 절 |
| run·feature map·app-drive, bootstrap 제안 | `detectors/runtime.py`, analyze 스키마·프롬프트, 결정 콘솔 B2, app-drive skill |

## Known Issues

- 실제 대상 레포(vitest·pytest·Gradle)에서 `$CHANGED_FILES` 관련 테스트 명령과 red-check를 돌려 본 적은 없습니다. loop-sim은 셸 테스트 러너로 결정적으로만 검증했습니다
- red-check의 실패 종류 분류(assertion·compile)는 출력 패턴 휴리스틱입니다
- JUnit 경로(`tests.junit`)는 자동 감지하지 않습니다. 기본값은 휴리스틱 요약입니다
- skip 패치 제안은 테스트 이름에서 위치를 추정합니다. 동적으로 생성되는 테스트(파라미터화·each)는 위치를 특정하지 못해 종료 코드 3을 냅니다
- Jev 판정은 실행마다 ±10%p 흔들립니다. 기준선은 단일 측정 값입니다

- 실제 LLM 분석에서 run·feature_map 제안의 품질은 측정하지 않았습니다(fixture로만 검증)
- app-drive는 지시문입니다. 실제 Playwright MCP·CLI로 앱을 조작해 본 적은 없습니다

## Next Steps

- 실제 대상 레포(예: kbo-manager)로 팩토리를 만들고 `claude` 안에서 check-first → verify → gate → PR 한 바퀴를 실사용해 봅니다(fast 명령·red-check·app-drive 실측)
- 원격 저장소 push 후 CI(ubuntu·macOS) 실행 확인(🚧 사용자 승인 필요)
