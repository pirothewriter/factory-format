# 검증 단계 개념 재정립 (Agentic Verification 재검토)

**Slug:** 20261016-검증-단계-개념-재정립
**Author:** Claude Code
**Date:** 2026-10-16
**Status:** Brainstorm — 결정 확정 (2026-10-16)
**Related:** [Addy Osmani, *Agentic Verification*](https://addyo.substack.com/p/agentic-verification), `doc/specs/agentic-verification-loop/` (구현 완료된 1차 반영)

---

## 1) Intent & Assumptions

- **Task brief:** 1차 반영(`agentic-verification-loop`)은 글의 *장치*를 들여왔습니다. check-first, red-check, fast/gate, flaky 격리, 증거 문서가 그것입니다. 하지만 "검증 단계"의 *개념*은 이전의 "판정 cascade" 틀을 그대로 두었습니다. 글의 정의에 맞춰 검증이 무엇인지, 어디서 일어나는지, 누가 소유하는지를 다시 세웁니다.
- **Assumptions:**
  - 구현된 도구(`bin/verify`, `bin/evidence`, red-check 등)는 유지하고, 개념과 배치를 바꿉니다.
  - 이미 생성된 팩토리에는 전파하지 않습니다. 기존 결정 #22를 따릅니다.
- **Out of scope:**
  - 판단 전용 모델(Jev) 자체의 교체
  - CI 연동
  - 형식 검증 도구(TLA+·Lean)의 정식 통합

## 2) 글이 말하는 검증 — 핵심 정의

| 개념 | 글의 정의 | 근거 문장 |
|---|---|---|
| **검증(verification)** | 에이전트가 **스스로 실행하는** 자동 검사입니다. E2E·property·differential, 빠르고 결정적인 스위트가 해당합니다 | "build loops the agent can run itself" |
| **리뷰(review)** | 사람이 diff를 읽는 일입니다. **줄여야 할 대상**입니다 | "less 'review every line'" |
| **사람의 판단(judgment)** | 대부분 **앞단**에 둡니다. 성공이 무엇인지 정의하고, 검사를 개선하고, 출하를 결정합니다 | "define what success looks like" · "A human still owns what ships" |
| **증거 검토** | 사람은 diff가 아니라 검증의 결과를 봅니다 | "review evidence and not just diffs" |

**검증이 일어나는 곳.** 글은 세 곳을 꼽습니다.
1. **에이전트 내부 루프**가 주 무대입니다. 바꾸고, 돌리고, 출력을 읽고, 다시 합니다. 사람이 보기 *전에* 끝납니다.
2. **통합 전**에는 무거운 E2E와 differential 검사를 돌립니다.
3. **사람**은 증거를 검토하고 출하를 결정합니다.

**oracle의 강도.** 글은 암묵적으로 다음 순서를 둡니다.
- E2E는 속이기 어렵습니다.
- differential은 옛 시스템이 oracle입니다.
- property는 "절대 안 되는 것"을 검사합니다.
- **mock 단위 테스트**가 가장 약합니다. 에이전트와 테스트가 같은 오해를 공유할 수 있기 때문입니다.

**같은 오해 문제.** 같은 에이전트가 기능과 테스트를 함께 쓰면 오해를 공유합니다(댓글에서 제기). 글은 이에 대해 두 가지를 권합니다.
- 생성된 테스트를 의심합니다.
- 새 컨텍스트의 리뷰어를 둡니다.

**LLM 판정.** 글은 LLM을 채점자(grader)로 쓰는 방식을 **다루지 않습니다.** 모델의 역할은 다음 두 가지로 언급할 뿐입니다.
- 별도 리뷰어
- 상태 머신 모델링과 반례 찾기

## 3) 현재 설계와의 어긋남

| # | 현재 | 글의 개념 | 어긋남 |
|---|---|---|---|
| C1 | "판정 cascade(L0 → L0' → L1 Jev → L2 → L3 → 사람)"를 **검증 단계**라고 부릅니다 | 검증은 실행 가능한 oracle입니다. 모델 판정은 검증이 아닙니다 | **검증과 판정이 한 사다리에 섞여 있습니다.** L1(Jev·Haiku)이 검증의 한 단계처럼 보입니다 |
| C2 | verify loop는 engineer가 "완료"한 **뒤에** 도는 별도 단계입니다 | 검증의 주 무대는 **구현 중 내부 루프**입니다 | verify loop는 실제로는 *증거 감사*입니다. 그런데 문서상으로는 그곳이 "검증하는 곳"으로 되어 있습니다 |
| C3 | plan에서 사람이 승인하는 대상은 spec·tasks 문서입니다 | 사람의 판단은 **성공의 정의**에 씁니다 | 사람이 실제로 봐야 할 **Criteria→Check 표(검증 설계)** 가 승인 화면의 중심이 아닙니다 |
| C4 | check 종류(unit·e2e·property…)는 서로 동등합니다. 테스트 명령이 없는 unit은 advisory로 낮추기만 합니다 | oracle마다 **강도가 다릅니다** | typecheck만 있는 unit(viders-be)의 task가 L0' 통과 → L1 → dark 통과로 갈 수 있습니다. **약한 oracle에 맞춰 리뷰를 늘리는 규칙이 없습니다** |
| C5 | check(테스트)와 구현을 **같은 engineer**가 씁니다 | 같은 오해를 공유하는 테스트가 위험합니다 | red-check는 "테스트가 구현을 구별하는가"만 봅니다. "테스트가 *요구*를 맞게 이해했는가"는 보지 못합니다 |
| C6 | 상태 머신·동시성 변경은 🚧 gate(사람 승인)만 있습니다 | 상태 머신은 모델로 반례를 찾을 수 있습니다 | viders의 `state-machine-change`·`sweeper-reconcile-change` gate에 붙일 강한 oracle이 없습니다 |
| C7 | 사람의 증거 검토는 PR 본문 요약입니다 | 같습니다 | 맞습니다(유지) |

## 4) 제안 — 다시 세운 검증 개념

### 4.1 세 가지를 분리합니다

- **검증(verification):** 실행 가능한 oracle이 증거를 만드는 일입니다. 수행자는 에이전트이고, 위치는 내부 루프와 통합 gate입니다.
- **판정(adjudication):** 증거가 충분한지 결정하는 일입니다. 결정적 규칙이 먼저 하고(L0'), 모자라면 리뷰나 사람으로 올립니다. **모델 판정(Jev·Haiku)은 증거를 분류하고 다음 단계로 보낼 뿐, 통과를 결정하지 않습니다.**
- **리뷰(review):** 새 컨텍스트에서 비평하는 일입니다. 약한 oracle, 위험 경로, 반복 실패를 보완합니다.

### 4.2 검증 단계 V0~V4 (loop 위치 기준)

| 단계 | 언제·어디 | 누가 | 하는 일 | 산출물 |
|---|---|---|---|---|
| **V0 성공 정의** | plan(lit) | 사람 + planner | 기준마다 oracle을 정하고 **강도**를 고릅니다. 사람이 Criteria→Check 표를 승인합니다 | 승인된 검증 설계 |
| **V1 내부 루프** | execute, 초~분 단위 | 에이전트 | check 작성 → red → 구현 → fast 반복. 재시도로 통과시키지 않습니다 | red→green 증거 |
| **V2 task 증거 감사** | verify | 결정적 규칙(L0') + 필요하면 리뷰 | 증거의 무결성(red-check·flaky·결정성)과 **oracle 강도 대비 위험**을 봅니다. 모자라면 리뷰로 올립니다 | 판정 기록 |
| **V3 통합 gate** | PR 전 | 에이전트 | 전체 스위트·E2E·differential(·모델 기반 검사) | gate 증거 |
| **V4 출하 판단** | PR | 사람 | diff가 아니라 증거를 검토하고 merge 여부를 정합니다 | merge |

현재 L0~L3은 **V2 안의 판정 라우팅**으로 이름과 위치를 옮깁니다. 도구는 그대로 둡니다.

### 4.3 oracle 강도 사다리 S0~S4

| 등급 | oracle | 예 |
|---|---|---|
| S4 | 사용자 행동·옛 시스템 대비 | E2E(UI+API 응답), differential |
| S3 | 불변식·실제 경계 통과 | property, 실제 DB·HTTP를 지나는 integration, 상태 머신 모델 검사 |
| S2 | 구별하는 단위 테스트 | red-check ok인 unit 테스트 |
| S1 | 약한 테스트 | mock 위주, snapshot, red-check unsupported·exempt |
| S0 | 실행 증거 없음 | typecheck·lint·build만 있음, n/a |

**라우팅 규칙 초안**
- task의 **달성 강도**는 그 task check들의 최고 등급입니다.
- 위험(risk_paths·domain gate·intake 위험)별 **요구 강도**를 정합니다.
- 달성 강도가 요구 강도보다 낮으면 다음을 적용합니다.
  - dark로 통과시키지 않습니다.
  - L2 리뷰를 의무화합니다.
  - 요구 강도와 2단계 이상 차이 나면 사람이 증거를 확인합니다.
- 기본 요구 강도는 다음과 같습니다.

  | 대상 | 요구 강도 |
  |---|---|
  | 일반 | S2 |
  | risk_paths | S3 |
  | 상태 머신·결제·인증 gate | S3 이상 |
  | 사용자 화면 변경 | S4 권장 |

### 4.4 같은 오해를 끊습니다 — check 작성자 분리

V1에서 **check를 구현자와 다른 컨텍스트가 씁니다.**
1. `qa-engineer` 가 수용 기준과 feature map만 보고 check를 쓰고 red를 확인합니다.
2. engineer가 구현합니다.
3. red-check가 확인합니다.

이렇게 하면 "테스트가 요구를 잘못 이해했다"를 구현자의 오해와 분리할 수 있습니다. 비용은 dispatch 한 번입니다.

### 4.5 모델 판정의 자리

- **L1(Jev·Haiku):** `criteria-coverage`·`scope-drift` 처럼 *증거 메타데이터*만 분류합니다. **답이 no·unclear이면 올릴 수만 있고, yes여도 L0'나 강도 규칙을 뒤집지 못합니다.**
- **intake 분류:** 유형·위험 분류는 V0의 입력으로 그대로 씁니다.

## 5) 반영 범위 (결정 후 사양으로)

- 문서·rule: `judge-cascade` → **`verification` rule(V0~V4) + `adjudication`(판정 라우팅)** 으로 재구성합니다. README 개념 절과 CLAUDE.md 요약도 바꿉니다.
- 증거·판정:
  - 증거 JSON에 `oracle_strength`(achieved·required)를 넣습니다.
  - `bin/evidence check` 가 강도 규칙을 적용합니다(escalate·lit 승격).
- plan:
  - decompose가 기준마다 oracle과 강도를 적습니다.
  - plan 승인 화면(결정 콘솔)에 **검증 설계 카드**를 둡니다.
- execute: check 작성자 분리(설정에 따라).
- 상태 머신: fast-check `commands`·Hypothesis stateful 기반 **모델 기반 테스트**를 decompose가 제안합니다(설정에 따라).

## 6) Clarification

결정 콘솔(`01-brainstorm.html`)에서 고릅니다.

1. **D1 개념 구조:** V0~V4 + 검증·판정·리뷰 분리를 채택할지, 현행 cascade 이름을 유지할지
2. **D2 oracle 강도:** S0~S4 등급과 라우팅 규칙을 도입할지, 기록만 할지, 도입하지 않을지
3. **D3 기본 요구 강도:** 일반 S2 · risk S3, 또는 더 엄격하게, 또는 더 느슨하게
4. **D4 check 작성자 분리:** 항상 qa-engineer가 작성 / risk·high 위험만 / 현행(같은 engineer + 리뷰어 질문)
5. **D5 모델 판정의 권한:** 올리기만 가능(통과 결정권 없음) / 현행
6. **D6 plan 승인 대상:** 검증 설계 카드(Criteria→Check·강도)를 승인 화면의 중심으로 / 현행
7. **D7 상태 머신 oracle:** 모델 기반 테스트 제안 / 상태 머신 gate에는 필수 / 범위 밖

### 6.1 확정 결정 (2026-10-16)

| # | 결정 |
|---|---|
| D1 | V0~V4 + 검증·판정·리뷰 분리 |
| D2 | oracle 강도 S0~S4 도입. 달성 강도가 요구보다 낮으면 dark 금지·L2 의무, 2단계 이상 부족하면 사람 확인 |
| D3 | 기본 요구 강도: 일반 S2 · risk_paths S3 · 상태머신/결제/인증 gate S3 · 화면 변경 S4 권장 |
| D4 | risk_paths·high 위험 task만 qa-engineer가 check 작성 |
| D5 | 모델 판정은 올리기(escalate)만 — 통과는 결정적 규칙·강도 규칙·리뷰가 결정 |
| D6 | plan 승인은 검증 설계 카드(task별 Criteria→Check·강도) 중심, spec은 참고 |
| D7 | 상태 머신 gate 대상 task에 decompose가 모델 기반 테스트 제안 |
