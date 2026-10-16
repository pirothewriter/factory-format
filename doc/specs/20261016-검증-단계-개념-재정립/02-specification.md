# 검증 단계 개념 재정립 (V0~V4 · oracle 강도 · 판정 분리)

**Status:** Implemented (MVP + P2, 2026-10-16)
**Author:** Claude Code
**Date:** 2026-10-16
**Related:**
- `doc/specs/20261016-검증-단계-개념-재정립/01-brainstorm.md` (§3 어긋남 C1~C7, §6.1 결정 D1~D7)
- `doc/specs/agentic-verification-loop/02-specification.md` (1차 반영: check-first·red-check·fast/gate·증거)
- Addy Osmani, [*Agentic Verification*](https://addyo.substack.com/p/agentic-verification)

---

## Overview

생성되는 팩토리의 "검증"을 글의 정의에 맞게 다시 세웁니다.

- **검증(verification)** = 에이전트가 직접 실행하는 oracle이 증거를 만드는 일입니다.
- **판정(adjudication)** = 증거가 충분한지 결정하는 일입니다.
- **리뷰(review)** = 새 컨텍스트에서 비평하는 일입니다.

이 셋을 분리하고, 검증을 loop 위치에 따라 V0~V4 다섯 단계로 정의합니다.

| 단계 | 이름 | 하는 일 |
|---|---|---|
| V0 | 성공 정의 | 사람이 검증 설계를 승인합니다 |
| V1 | 내부 루프 | 에이전트가 red → green을 반복합니다 |
| V2 | 증거 감사 | 결정적 판정과 강도 라우팅을 합니다 |
| V3 | 통합 gate | PR 전에 전체·E2E·differential을 실행합니다 |
| V4 | 출하 판단 | 사람이 증거를 보고 merge를 결정합니다 |

oracle마다 강도(S0~S4)를 매깁니다. 위험에 비해 강도가 모자라면 dark로 통과시키지 않고 리뷰나 사람에게 보냅니다. 모델 판정(Jev·Haiku)은 **올리기만** 할 수 있습니다.

1차 구현의 도구(`bin/verify`, `bin/evidence`, red-check, flaky 격리, `05-evidence`)는 그대로 씁니다. 바뀌는 것은 개념, 배치, 라우팅 규칙입니다.

## Background/Problem Statement

`01-brainstorm.md` §3에서 찾은 어긋남은 다음과 같습니다.

- **C1:** 검증과 모델 판정이 한 사다리("판정 cascade")에 섞여 있습니다.
- **C2:** verify loop는 실제로 증거 감사인데, 문서상으로는 "검증하는 곳"으로 되어 있습니다.
- **C3:** plan 승인의 중심이 spec 문서입니다. 성공의 정의(Criteria→Check)가 아닙니다.
- **C4:** oracle 강도를 구분하지 않습니다. typecheck만 있는 unit의 task도 dark로 통과할 수 있습니다.
- **C5:** 기능과 테스트를 같은 에이전트가 써서 같은 오해를 공유합니다.
- **C6:** 상태 머신 변경에 강한 oracle이 없습니다.

## Goals

- 생성물 rule·skill·README에서 "판정 cascade" 틀을 **V0~V4 + 검증·판정·리뷰** 틀로 바꿉니다(D1).
- task마다 **요구 강도**와 **달성 강도**(S0~S4)를 증거에 기록합니다. 달성 강도가 요구보다 낮으면 다음과 같이 처리합니다(D2).
  - dark 통과를 막습니다.
  - L2 리뷰를 의무로 합니다.
  - 2단계 이상 부족하면 사람이 증거를 확인합니다.
- 기본 요구 강도는 다음과 같습니다(D3).
  - 일반 task: S2
  - risk_paths를 건드리는 task: S3
  - 상태머신·결제·인증 gate 대상 task: S3
  - 화면 변경 task: S4 권장(경고만)
- risk_paths 또는 high 위험 task는 **qa-engineer가 check를 쓰고**, engineer가 구현합니다. 판정 단계에서 이를 확인합니다(D4).
- 모델 판정(L1)은 **escalate만** 할 수 있고, 통과 결정을 뒤집지 못합니다(D5).
- plan 승인은 **검증 설계 콘솔**에서 받습니다. 콘솔은 task별 Criteria→Check·요구/목표 강도·check 작성자를 보여주고, execute는 승인 기록이 있어야 시작합니다(D6).
- 상태 머신 gate 대상 task에는 decompose가 **모델 기반 테스트**를 제안합니다. 이 테스트는 S3입니다(D7).

## Non-Goals

- 이미 생성된 팩토리로의 전파(기존 결정 #22)
- 판단 전용 모델의 교체, 형식 검증 도구(TLA+·Lean) 통합
- mock 비중 자동 분석으로 S1/S2를 판별하는 일. 선언된 check 종류와 red-check 결과로만 판별합니다

## Detailed Design

### 1. 용어와 단계 (D1)

| 용어 | 정의 | 수행자 |
|---|---|---|
| 검증 | 실행 가능한 oracle(테스트·E2E·differential·모델 검사)이 증거를 만드는 일 | 에이전트 |
| 판정 | 증거가 충분한지 결정하는 일. 결정적 규칙이 먼저 하고, 부족하면 리뷰나 사람에게 올립니다 | `bin/evidence check`, 리뷰어, 사람 |
| 리뷰 | 새 컨텍스트의 비평. 약한 oracle, 위험 경로, 반복 실패를 보완합니다 | reviewer, senior-reviewer |
| 모델 판정 | 증거 메타데이터 분류(기준↔check 대응, 범위 이탈). **올리기만 가능합니다** | `bin/judge` |

| 단계 | loop | 내용 | 통과 조건 |
|---|---|---|---|
| V0 성공 정의 | plan(lit) | task별 Criteria→Check, 요구 강도·목표 강도, check 작성자 | 사람이 검증 설계를 승인(`03-design.json`) |
| V1 내부 루프 | execute | check 작성(→ red) → 구현 → `bin/verify --tier fast` 반복. 재시도로 통과시키지 않습니다 | red → green 증거 |
| V2 증거 감사 | verify | ① 결정적 판정(L0') ② 강도 라우팅 ③ 모델 분류(L1, 올리기만) ④ 필요 시 리뷰(L2·L3)·사람 | 아래 §3 판정표 |
| V3 통합 gate | execute 종료 | `bin/verify --tier gate`, differential·E2E | gate 증거 전부 pass |
| V4 출하 판단 | pr | 사람이 `05-evidence`·PR 요약을 검토하고 merge합니다 | merge(사람) |

L0·L0'·L1·L2·L3은 **V2 안의 판정 라우팅 단계** 이름으로만 남깁니다.

- 생성물 rule `.claude/rules/judge-cascade.md` 를 `.claude/rules/verification.md` 로 바꿉니다. 내용은 V0~V4와 판정 라우팅입니다.
- 이 rule을 참조하는 6개 파일을 고칩니다: CLAUDE.md, loops, work-discipline, dispatch-protocol, feedback-resolve, verify.

### 2. oracle 강도 (D2·D3·D7)

#### 2.1 등급

| 등급 | 조건(증거 기준) |
|---|---|
| **S4** | check `e2e` 이고 task 증거에 status pass + API 기록이 있는 E2E 흐름이 있음. 또는 check `differential` 이고 unit gate의 differential `unapproved == 0` |
| **S3** | check `property`·`model`·`integration` 이고 red-check `ok`. `e2e`·`differential` 인데 S4 증거가 아직 없고 red-check `ok` 인 경우도 S3 |
| **S2** | check `unit` 이고 red-check `ok` |
| **S1** | 테스트는 돌았지만 red-check가 `unsupported`·`exempt`(refactor 기준선 포함)인 경우 |
| **S0** | 실행 증거가 정적 검사(typecheck·lint·build)뿐인 경우. 테스트 명령이 없는 advisory unit, Check `n/a`, `missing` |

- check 종류에 `model` 을 추가합니다. 모델 기반 테스트(fast-check `commands`, Hypothesis `RuleBasedStateMachine`, jqwik `@StatefulProperty` 등)를 뜻하며 S3로 칩니다.
- `integration` 은 "실제 경계(DB·HTTP·파일시스템)를 지나는" 테스트를 뜻합니다. 선언을 믿되 리뷰어 질문 3에 포함합니다(OQ2).

#### 2.2 요구 강도

```
required = max(declared, floor)
floor    = S2(기본) · S3(changed_files ∩ risk_paths ≠ ∅) · S3(task **Gates:** 에 strength:S3 gate 포함)
```

- **declared:** decompose가 task에 적는 `**Strength:** 요구 S3 · 목표 S4 — 사유` 의 요구 값입니다. floor보다 낮게 적으면 무시합니다.
- **gate별 요구 강도:** `factory.yaml` `gates[].required_strength` 로 둡니다(선택, 기본 없음). compose가 기본값을 채웁니다.
  - domain gate의 id·title·trigger에 상태머신·결제·인증 계열 키워드가 있으면 `S3` 를 넣습니다. 키워드: `state|machine|reconcile|sweeper|payment|billing|결제|환불|auth|인증|login|secret|token`.
  - 사람이 `factory.yaml` 에서 바꿀 수 있습니다.
- **task가 걸린 gate:** decompose가 `**Gates:** <gate-id …>` 로 적습니다.
- **화면 변경(S4 권장):**
  - task의 unit이 **프론트엔드 unit** 이고 변경 파일이 있으면 권장 S4입니다. 프론트엔드 unit은 `run` 이 있고 `tests.e2e_tool` 이 있는 unit으로, 자동 판별합니다(OQ1).
  - 달성 강도가 S4보다 낮으면 05-evidence와 L0' 출력에 **권장 미달 경고만** 냅니다. 라우팅은 바뀌지 않습니다.

#### 2.3 라우팅 규칙

L0'의 기존 판정표(§3)를 통과한 뒤에 적용합니다.

| 조건 | 결과 |
|---|---|
| achieved ≥ required | 통과 후보 → L1(분류) |
| achieved = required − 1 | escalate: `L2_REQUIRED: strength` + **lit 승격**(dark 통과 금지) |
| achieved ≤ required − 2 | escalate: `L2_REQUIRED: strength` + `HUMAN_REQUIRED: strength` (사람이 증거를 확인) |

- 결과는 증거 JSON의 `strength: {required, achieved, recommended, reasons}` 에 기록합니다.
- 05-evidence task 표에 `강도` 열(`S2/S3` 처럼 달성/요구)을 추가합니다.

#### 2.4 상태 머신 (D7)

decompose는 task의 `**Gates:**` 에 `required_strength: S3` 인 상태머신 계열 gate가 있으면 `**Check:** model: <평문 모델>` 을 제안합니다. 제안 내용은 다음과 같습니다.

- **모델:** 상태 집합과 허용 전이
- **명령:** 무작위 명령 시퀀스
- **불변식:** 예를 들어 "종료 상태에서 다시 실행되지 않는다", "reconcile 후 실제 상태 = 기록 상태"

테스트 도구가 없으면 property 도구 추가와 같은 경로로 선행 task를 제안합니다.

### 3. V2 판정표 (기존 L0' + 강도 + 작성자)

위에서부터 처음 맞는 행을 씁니다. 1~9행은 기존 행이고, **굵은 행**이 새로 추가된 행입니다.

| # | 조건 | 결과 |
|---|---|---|
| 1 | fast green 기록 없음 / fail·timeout | 1 |
| 2 | flaky만 | 5 |
| 3 | Check 누락 (unit check_first required) | 1 |
| 4 | Check n/a | 3 → L1 task-done (achieved S0) |
| 5 | refactor 기준선 없음 / 있음 | 3 / 0 + L1 scope-drift (S1) |
| 6 | red 기록 없음 (required) | 1 |
| **7** | **check 작성자 분리 대상인데 red 시도의 `by` 가 `qa-engineer` 가 아님** | **1 (작성자 분리 위반)** |
| 8 | red-check unsupported | 3 → L2_REQUIRED: reviewer-q1 |
| 9 | red-check 없음·≠ok | 1 |
| **10** | **강도 라우팅(§2.3)** | **0 / 3 (+lit) / 3 (+사람)** |

### 4. 모델 판정의 권한 (D5)

- verify skill L1 표를 바꿉니다.
  - 모두 통과(0)일 때만 그대로 진행합니다.
  - **1(no)·3(unclear)·오류는 모두 L2로 올립니다.**
  - L1 결과로 실패 카운트를 올리지 않습니다. 실패는 L0'(실행 증거)와 리뷰가 결정합니다.
- L1 yes는 L0'의 1·3 결과나 강도 escalate를 뒤집지 못합니다. 순서상 L1은 L0'가 0일 때만 실행합니다.
- rule에 "모델 판정은 올리기만 한다. 코드가 맞는지의 oracle은 실행 증거다"를 명시합니다.

### 5. check 작성자 분리 (D4)

- **대상 표시:** decompose가 다음 task에 `**Check Author:** qa-engineer` 를 적습니다.
  - risk_paths를 건드릴 것으로 예상되는 task
  - intake 위험이 `high` 인 slug의 task
- **증거 반영:**
  - `bin/evidence init` 이 이 필드를 증거 `check_author` 로 옮깁니다.
  - `bin/verify --expect red --by <role>` 이 red 시도에 `by` 를 기록합니다. 기본값은 환경변수 `FACTORY_ROLE`, 없으면 `unknown` 입니다.
- **execute 순서:** 대상 task는 두 단계로 dispatch합니다.
  1. `qa-engineer` 에게 수용 기준·feature map만 주고 check를 작성시킵니다. 작성자는 `--expect red --by qa-engineer` 로 기록합니다. 이 dispatch에는 구현 지시와 기존 구현 설명을 넣지 않습니다.
  2. 담당 engineer에게 그 check를 통과시키도록 구현을 맡깁니다. engineer는 **check를 고치지 않습니다**. 고쳐야 하면 보고합니다.
- L0' 판정표 7행이 이 분리를 확인합니다.

### 6. 검증 설계 승인 (D6)

- **설계 콘솔 생성:** `bin/evidence design <slug>` 가 `03-tasks.md` 에서 결정 콘솔 데이터를 만들고 `bin/console --mode decide` 로 `03-design.html` 을 띄웁니다.
- **카드 = task 하나:**
  - 표시 내용: Criteria→Check 표, 요구/목표 강도와 사유, check 작성자, 걸린 gate, 화면 변경 여부(자동 판별)
  - 선택지: "승인 / 수정 요청(메모)"
- **결과 저장:** 붙여넣거나 다운로드한 결과를 `bin/evidence design <slug> --accept <json>` 이 `doc/specs/<slug>/03-design.json` 으로 저장합니다. 승인한 task id와 시각, 수정 요청 메모가 들어갑니다.
- **수정 요청 처리:** 수정 요청 task가 있으면 plan-decompose가 그 task만 고쳐 다시 콘솔을 띄웁니다.
- **plan loop 순서:** brainstorm → clarify → spec(참고 승인, 가볍게) → decompose → **검증 설계 승인(lit, 필수)**
- **execute 전제:**
  - 승인되지 않은 task는 dispatch하지 않습니다.
  - `bin/evidence init` 이 미승인 task에 경고를 출력합니다.
  - L0' 출력의 reasons에 `design: unapproved` 를 표시합니다. 판정 결과는 바뀌지 않습니다.

### 7. 스키마·파서 변경

- `schemas/evidence.schema.json`
  - `check.kind` 에 `model` 을 추가합니다.
  - `check_author`, `strength{required,achieved,recommended,reasons}`, attempt의 `by` 를 추가합니다.
- `schemas/factory.schema.json`: `gates[].required_strength`(`S0`~`S4`)를 추가합니다.
- `evidence.parse_task`: `**Strength:**`, `**Gates:**`, `**Check Author:**` 를 파싱합니다. 화면 변경은 unit 설정으로 판별하므로 필드가 없습니다(OQ1).
- `compose`: domain gate에 키워드로 `required_strength` 기본값을 채웁니다.

### 8. 생성물 문서

| 파일 | 변경 |
|---|---|
| `rules/verification.md.j2` (신규, judge-cascade 대체) | 용어, V0~V4, 강도 사다리, 판정 라우팅(L0·L0'·L1·L2·L3·사람), 모델 판정 권한 |
| `skills/plan-decompose` | `**Strength:**`·`**Gates:**`·`**Check Author:**` 필드와 기준, 모델 기반 테스트 제안, 마지막에 검증 설계 승인 |
| `skills/plan` | loop 순서에 검증 설계 승인을 넣고, spec 승인은 가볍게 |
| `skills/execute` | 설계 승인 확인, 작성자 분리 2단계 dispatch, `--by` |
| `skills/verify` | V2 구조로 재서술, L1은 올리기만, 강도 escalate 처리 |
| `doc/dispatch-contract.md` | "check 작성 dispatch(qa-engineer)" 절. 구현 지시 금지, 기준·feature map만 넣습니다 |
| `_macros/agent.j2` | qa-engineer: check 작성 역할(`--by qa-engineer`), engineer: 받은 check 수정 금지, reviewer: 질문 3에 강도·integration 경계 확인 |
| `CLAUDE.md`·`loops`·README | 개념 요약 교체 |

## Testing Strategy

- **단위**
  - 강도 계산을 표 기반으로 확인합니다(S0~S4 각 조건, e2e·differential 승격).
  - 요구 강도 floor를 확인합니다(risk_paths 교집합, gate 강도, declared가 floor보다 낮은 경우).
  - 판정표 7·10행: 강도 escalate, lit, 사람, 작성자 위반, 순서를 확인합니다.
  - 그 밖에 `parse_task` 새 필드, gate 키워드 기본값, 설계 콘솔 데이터 생성과 `--accept` 저장, `--by` 기록을 확인합니다.
- **렌더:** 아래를 확인합니다.
  - verification rule
  - verify skill의 L1 "올리기만" 분기
  - execute의 2단계 dispatch
  - decompose의 필드
  - judge-cascade 참조가 남지 않음
  - placeholder 0
- **loop-sim 확장**
  - 기존 정상 경로에 **S0 unit task → L0' 3(+사람)** 시나리오를 추가합니다.
  - 작성자 분리 대상 task에서 engineer가 red를 기록하면 1이 나오는지 확인합니다.
- **E2E 5종:** 생성물 구조 단언을 갱신합니다.

## Open Questions

### Resolved (2026-10-16)

| # | 결정 | 반영 |
|---|---|---|
| OQ1 | 화면 변경은 자동 판별: task unit이 프론트엔드 unit(run + E2E 도구)이면 권장 S4 (`**Surface:**` 필드 없음) | §2.2, §6, §7 |
| OQ2 | integration의 실제 경계는 선언을 믿고 리뷰어 질문 3에서 확인 | §2.1, §8 |
| OQ3 | 강도 1단계 부족 → L2 mergeable이면 통과(lit로 사용자 확인) | §2.3 |
| OQ4 | 검증 설계 재승인은 바뀐 task만(task 블록 해시로 판별) | §6 |
| OQ5 | 미승인 task는 L0'에서 경고만(판정 영향 없음) | §6 |

## Implementation Phases

**Phase 1 (개념·판정 핵심)**
- 스키마·파서(`model`, Strength·Gates·Check Author, `by`)
- 강도 계산·floor·라우팅
- 판정표 7·10행
- L1 올리기만
- verification rule·verify·execute·decompose·계약·에이전트 정의
- 테스트와 loop-sim 확장

**Phase 2 (V0 승인·상태 머신)**
- `bin/evidence design` 과 설계 콘솔
- plan loop 순서와 execute 전제
- gate `required_strength` 기본값
- 모델 기반 테스트 제안
- 05-evidence 강도 열
- README·문서

## Changelog

### 2026-10-16 — 초안 (01-brainstorm 결정 D1~D7 반영)

### 2026-10-16 — Open Questions 결정 반영

- OQ1은 추천안과 다르게 결정했습니다. `**Surface:**` 필드 대신 unit 설정(run + E2E 도구)으로 화면 변경을 자동 판별합니다.
- 나머지 OQ2~OQ5는 추천안대로 확정했습니다.

### 2026-10-16 — 구현 반영

- **강도 라우팅의 적용 범위:** refactor·n/a task는 강도를 기록만 하고(S1·S0) 각자의 판정표 행을 따릅니다. 1~9행이 통과 후보(0)일 때만 10행을 적용합니다.
- **동작 변경:** advisory·정적 검사만 있는 task는 0이 아니라 3 + `HUMAN_REQUIRED` 입니다(D2 의도).
- **검증 설계 해시:** 상태 줄을 제외합니다. 진행 상태가 바뀌어도 재승인을 요구하지 않습니다.
- **L1 강도 escalate 시 next:** L0'가 강도 escalate를 낼 때도 L1(criteria-coverage·scope-drift)을 함께 지시합니다. L1은 분류용이라 비용이 거의 없습니다.
