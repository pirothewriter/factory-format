# Tasks: 검증 단계 개념 재정립 (V0~V4 · oracle 강도 · 판정 분리)

**Spec:** doc/specs/20261016-검증-단계-개념-재정립/02-specification.md
**Created:** 2026-10-16 11:18
**Last Updated:** 2026-10-16 11:53
**Last Decompose:** 2026-10-16 11:18

> 마일스톤 태그
> - **[MVP]**: 사양서 Phase 1 (개념·판정 핵심)
> - **[P2]**: 사양서 Phase 2 (V0 승인·상태 머신·문서)
>
> 모든 태스크에 공통으로 적용하는 완료 조건이 있습니다.
> - 실패할 수 있는 테스트를 먼저 쓰고, 구현 전에 실패하는 것을 확인합니다. 확인 결과는 Completion Summary에 적습니다.
> - 기존 테스트 전체, E2E 5종, loop-sim이 계속 통과합니다.
> - 생성물을 바꾸면 Codex 미러가 같은지 확인하는 테스트도 통과합니다.
> - md를 바꾸면 HTML도 다시 생성합니다.

## Summary

| Status | Count |
|--------|-------|
| ⏳ Pending | 0 |
| 🔄 In Progress | 0 |
| ✅ Completed | 9 |
| **Total** | **9** |

---

## Phase 1: Foundation

### Task 1.1: 스키마·파서 — model 종류, Strength·Gates·Check Author, by, gate 요구 강도 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:21
**Priority:** high
**Depends On:** none

**Description:**
- `schemas/evidence.schema.json`
  - `check.kind` 에 `model` 을 추가합니다.
  - 최상위에 `check_author`(string|null), `required_strength`(S0~S4|null), `gates`(string[]), `strength`({required, achieved, recommended, reasons})를 추가합니다.
  - attempt에 `by` 를 추가합니다.
- `schemas/factory.schema.json`: `gates[].required_strength`(enum S0~S4, 선택)를 추가합니다.
- `evidence.parse_task` / `init`
  - `**Strength:** 요구 S3 · 목표 S4 — 사유` → `required_strength`
  - `**Gates:** a, b` → `gates`
  - `**Check Author:** qa-engineer` → `check_author`
  - check 종류 `model` 을 인식합니다.
- `compose`: domain gate의 id·title·trigger에 키워드(`state|machine|reconcile|sweeper|payment|billing|결제|환불|auth|인증|login|secret|token`)가 있으면 `required_strength: S3` 을 기본으로 넣습니다. 사람이 적은 값은 덮어쓰지 않습니다.

**Acceptance Criteria:**
- [ ] 새 필드 3종과 model 종류가 파싱됩니다. 필드가 없으면 null 또는 빈 값입니다.
- [ ] 키워드 gate는 S3이 되고, 그 밖의 gate는 값이 없으며, 사람이 적은 값은 유지됩니다.
- [ ] 스키마가 잘못된 강도 값(S5 등)을 거부합니다.

**Completion Summary:**
evidence 스키마: check.kind model, check_author·required_strength·gates·strength, attempt.by. factory 스키마: gates[].required_strength(S0~S4). parse_task/init: **Strength:**(요구 S등급)·**Gates:**·**Check Author:**. compose.default_gate_strength: 상태머신·결제·인증 키워드 gate → S3, 명시값 유지. red 확인: 8건 구현 전 실패

---

## Phase 2: Core

### Task 2.1: oracle 강도 계산과 판정표 7·10행 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:31
**Priority:** high
**Depends On:** 1.1

**Description:**
사양서 §2·§3을 구현합니다.
- `evidence.strength(data, cfg)` → `{required, achieved, recommended, reasons}`
  - achieved는 §2.1 표를 따릅니다.
    - e2e: pass이고 api 기록이 있으면 S4
    - differential: `<unit>-gate` 의 `unapproved == 0` 이면 S4
    - property·model·integration: red-check ok이면 S3
    - unit: red-check ok이면 S2
    - unsupported·exempt·refactor: S1
    - 정적 검사만, n/a, missing: S0
  - required = max(declared, floor). floor는 S2이고, `changed_files ∩ risk_paths` 이거나 task gates 중 required_strength가 있으면 그 값입니다.
  - recommended: task unit이 프론트엔드 unit(run + tests.e2e_tool)이고 변경 파일이 있으면 S4입니다(OQ1).
- 판정표에 두 행을 추가합니다.
  - **7행:** check_author가 있는데 red 시도의 `by` 가 다르면 1(작성자 분리 위반)
  - **10행:** 강도 라우팅
    - achieved ≥ required → 0
    - 1단계 부족 → 3, `L2_REQUIRED: strength` + `LIT: strength`
    - 2단계 이상 부족 → 3, `L2_REQUIRED: strength` + `HUMAN_REQUIRED: strength`
- recommended 미달은 reasons에 경고만 남깁니다.
- 결과를 증거 `strength` 에 기록합니다. `bin/evidence check` 가 저장합니다.
- n/a(4행)·refactor(5행)도 strength를 기록합니다(S0·S1).

**Acceptance Criteria:**
- [ ] S0~S4 각 조건을 표 기반 테스트로 확인합니다.
- [ ] floor 계산: risk_paths 교집합, gate 강도, declared가 floor보다 낮은 경우.
- [ ] 1단계 부족·2단계 부족·충족 각각의 코드와 next 표지가 맞습니다.
- [ ] 7행이 red-check 행보다 먼저 판정됩니다.
- [ ] recommended 미달은 코드를 바꾸지 않습니다.

**Completion Summary:**
evidence.strength(): achieved(e2e pass+API·differential 미승인 0 → S4, e2e/differential/property/model/integration+red-check ok → S3, unit+ok → S2, 테스트 실행만 → S1, 정적·n/a·missing → S0), required=max(선언, floor S2·risk_paths S3·gate 요구 강도), recommended(프론트엔드 unit 변경 → S4, 미달은 경고만). decide()가 1~9행(_decide_rows) 뒤 10행 강도 라우팅(1단계 부족 → 3+L2·LIT, 2단계 이상 → +HUMAN), 7행 작성자 분리(red-check 행보다 먼저). bin/evidence check가 ctx(unit·gates·gate 증거)를 넘기고 strength를 증거에 저장·출력. 동작 변경: advisory·정적 검사만 task는 이제 0이 아니라 3(사람) — 기존 테스트 2건 기대값을 D2에 맞게 수정. red 확인: 21건 중 20건 구현 전 실패

### Task 2.2: 작성자 기록 — bin/verify --by, FACTORY_ROLE [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:22
**Priority:** medium
**Depends On:** 1.1

**Description:**
- `bin/verify --by <role>` 옵션을 추가합니다. 기본값은 `$FACTORY_ROLE`, 없으면 `unknown` 입니다.
- attempt에 `by` 를 기록합니다.
- `bin/evidence init` 이 check_author를 출력에 표시합니다.

**Acceptance Criteria:**
- [ ] `--by` 와 환경변수, 기본값 `unknown` 이 각각 기록됩니다.

**Completion Summary:**
bin/verify --by(기본 $FACTORY_ROLE → unknown), 모든 시도에 by 기록. bin/evidence init이 check 작성자와 red 기록 방법 안내. red 확인: 테스트 구현 전 실패

### Task 2.3: 생성물 재구성 — verification rule, verify·execute·decompose·계약·에이전트 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:43
**Priority:** high
**Depends On:** 2.1, 2.2

**Description:**
사양서 §1·§4·§5·§8을 반영합니다.
- **rule 교체**
  - `rules/judge-cascade.md.j2` → `rules/verification.md.j2` 로 바꿉니다.
  - 담을 내용: 용어 4종, V0~V4 표, 강도 사다리, 요구 강도, 판정 라우팅(L0·L0'·L1·L2·L3·사람), "모델 판정은 올리기만"
  - 참조 6곳과 Codex 미러를 고칩니다.
- **verify skill**
  - V2 증거 감사로 재서술합니다.
  - L1 결과 1·3·오류는 모두 L2로 보내고, 실패 카운트는 올리지 않습니다.
  - 강도 escalate를 처리합니다.
    - 1단계 부족: L2 → mergeable이면 lit로 사용자 확인 후 통과(OQ3)
    - 2단계 이상 부족: L2와 사람
- **execute**: check_author 대상 task는 두 단계로 dispatch합니다.
  1. qa-engineer가 기준·feature map만 보고 check를 작성하고 `--expect red --by qa-engineer` 로 기록합니다.
  2. engineer가 구현합니다. check는 고치지 않고, 고쳐야 하면 보고합니다.
  - 일반 dispatch에는 `--by <role>` 을 붙입니다.
- **plan-decompose**
  - `**Strength:**`·`**Gates:**`·`**Check Author:**` 필드와 기준을 넣습니다(risk_paths·high 위험 → qa-engineer).
  - 상태 머신 gate 대상 task에는 `model:` check를 제안합니다(D7).
- **dispatch-contract**: "check 작성 dispatch" 절을 추가합니다. 구현 지시와 구현 설명은 넣지 않습니다.
- **_macros/agent.j2**
  - qa-engineer: check 작성 역할을 명시합니다.
  - engineer: 받은 check를 고치지 않습니다.
  - reviewer: 질문 3에 강도·integration 경계 확인을 추가합니다(OQ2).
- **CLAUDE.md·loops 개념 요약**: V0~V4로 바꿉니다.

**Acceptance Criteria:**
- [ ] 렌더 결과에 judge-cascade 참조가 0개이고, verification rule에 V0~V4·S0~S4·"올리기만"이 있습니다.
- [ ] verify skill의 L1 표에 실패 카운트 증가가 없고, 강도 분기가 있습니다.
- [ ] execute에 2단계 dispatch와 `--by` 가 있습니다.
- [ ] placeholder 0개이고, Codex 미러 동일성 테스트가 통과합니다.

**Completion Summary:**
rules/judge-cascade → rules/verification(용어 4종·V0~V4·S0~S4·요구 강도·판정 라우팅·L0' 판정표·원칙·종료 코드·L1 분류·리뷰, 존댓말), 참조 6곳 교체. verify skill: 'V2 증거 감사'로 재서술, L1 1·3·오류는 L2로(카운트 증가 없음), 강도 escalate(LIT→사용자 확인, HUMAN→사용자 결정). execute: --by, Check Author면 qa-engineer check 작성 → engineer 구현(check 수정 금지) 2단계. plan-decompose: Strength·Gates·Check Author 필드, '강도와 작성자' 절(요구/목표 강도, 상태 머신 model check 제안). dispatch-contract: 'check 작성 dispatch' 절, 리뷰 질문 3에 강도·실제 경계. agent 매크로: engineer 0단계(받은 check 수정 금지), qa check 작성자 역할, reviewer 질문 3 확장. loops 그래프·CLAUDE.md에 V0~V4. red 확인: 신규 4건 구현 전 실패

### Task 2.4: 05-evidence·brief에 강도 표시 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:34
**Priority:** medium
**Depends On:** 2.1

**Description:**
- 05-evidence task 표에 `강도` 열(달성/요구, 권장 미달이면 ⚠)을 추가합니다.
- PR 본문 요약에도 같은 열을 넣습니다.
- `--brief` 에 강도와 사유를 넣습니다.

**Acceptance Criteria:**
- [ ] 강도 열·경고 표시와 brief 강도 줄을 스냅샷으로 확인합니다.

**Completion Summary:**
05-evidence task 표·PR 요약에 강도(달성/요구) 열, 요구 또는 권장 미달이면 ⚠, 기록 없으면 '-'. --brief에 강도와 사유. red 확인: 테스트 구현 전 실패

---

## Phase 3: Extended

### Task 3.1: 검증 설계 콘솔 — bin/evidence design·accept, 바뀐 task만 재승인 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:50
**Priority:** high
**Depends On:** 1.1

**Description:**
사양서 §6을 구현합니다.
- `bin/evidence design <slug>`
  - `03-tasks.md` 의 task마다 카드를 만듭니다. 카드에는 Criteria→Check 표, 요구/목표 강도와 사유, check_author, gates, 화면 변경 여부(자동)가 들어갑니다.
  - 선택지는 "승인 / 수정 요청"입니다.
  - 결정 콘솔 데이터를 만들고 `03-design.html` 을 생성합니다.
- `--accept <json|->`: 결과를 `03-design.json` 에 병합합니다. 저장 내용은 task id별 상태·시각·메모·**task 블록 해시**입니다.
- **재승인 범위(OQ4)**: 다음에 design을 만들 때는 해시가 바뀐 task와 미승인 task만 카드로 만들고, 나머지는 "승인됨" 정보로 표시합니다.
- `evidence.design_status(root, slug, task)` → approved / changed / unapproved

**Acceptance Criteria:**
- [ ] 카드 데이터가 콘솔 스키마를 통과합니다.
- [ ] accept 후 승인된 task는 다음 design에 카드로 나오지 않습니다.
- [ ] task 내용을 바꾸면 그 task만 다시 나옵니다.

**Completion Summary:**
evidence: task_hash(상태 줄 제외 task 블록 해시), load_design/design_status(approved·changed·revise·unapproved), design_console(미승인·변경 task만 카드 — Check·요구 강도(선언·gate 하한)·화면 변경 자동 판별·check 작성자·gate·기준↔check 표, 승인/수정 요청, 이미 승인된 task는 그룹 설명에), design_build(03-design-console.json + 03-design.html, 03-tasks 본문 포함), design_accept(결과 스키마 검증, 없는 task·잘못된 값 거부, 메모 저장). bin/evidence design [--accept file|-]('---END---' 꼬리 허용). 카드 0개일 때도 빌드됨. red 확인: 3건 중 2건 구현 전 실패(거부 테스트는 하위 명령 부재로 기존에도 2)

### Task 3.2: plan loop 순서·execute 전제·미승인 경고 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:53
**Priority:** medium
**Depends On:** 3.1, 2.3

**Description:**
- **plan skill**: loop 순서를 brainstorm → clarify → spec(가벼운 확인) → decompose → **검증 설계 승인(lit, 필수)** 로 바꿉니다.
- **plan-decompose**: 마지막 단계에 `bin/evidence design` 을 넣습니다.
- **execute**: 미승인 task는 dispatch하지 않습니다.
- **미승인 경고(OQ5)**
  - `bin/evidence init` 이 미승인·변경 task에 경고를 출력합니다.
  - L0' reasons에 `design: unapproved` 를 남기되 판정 코드는 바꾸지 않습니다.
- **README 개념 절**: V0~V4로 바꿉니다.

**Acceptance Criteria:**
- [ ] 렌더된 plan·execute·decompose에 승인 단계와 전제가 있습니다.
- [ ] 미승인이면 init 경고와 L0' reasons가 나오고, 코드는 그대로입니다.

**Completion Summary:**
plan skill: 사람 판단은 V0(성공 정의)에 — 4 spec 확인(가볍게) → 5 decompose(Unit·Check·Strength 필수) → 6 검증 설계 승인(lit, 필수: design → accept → 수정 요청 task만 재분해) → 7 마무리. plan-decompose Step 8b(design 콘솔). execute: 03-design.json 미승인·변경 task는 dispatch하지 않음. bin/evidence init이 미승인·변경·수정요청 경고, check가 reasons에 'design: unapproved'(코드 불변, OQ5). README 개념 절을 검증·판정·리뷰 분리, V0~V4 표, oracle 강도, 검증 장치, V2 판정 라우팅으로 재작성. red 확인: 2건 구현 전 실패

---

## Phase 4: Testing

### Task 4.1: loop-sim 확장과 E2E 단언 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:46
**Priority:** high
**Depends On:** 2.3

**Description:**
- **loop-sim 추가 시나리오**
  - 정적 검사만 하는 advisory unit task → L0' 3 + `HUMAN_REQUIRED`
  - risk_paths를 건드리는 unit 테스트(S2 < S3) → 3 + `LIT`
  - check_author가 qa-engineer인데 engineer가 red를 기록 → 1
  - 정상 경로의 증거에 strength가 기록됨
- **E2E 5종**: verification rule이 존재하고 judge-cascade가 없는지 단언합니다.

**Acceptance Criteria:**
- [ ] loop-sim의 추가 시나리오가 기대한 종료 코드를 냅니다.
- [ ] E2E 5종과 CI가 통과합니다.

**Completion Summary:**
loop-sim에 시나리오 추가: 정상 경로 증거 strength(S2/S2), 테스트 러너 없는 web unit(S0) → L0' 3 + HUMAN_REQUIRED, risk_paths(src/payments) 접촉 unit 테스트(S2<S3) → 3 + LIT(사람 아님), Check Author qa-engineer인데 engineer가 red 기록 → 1(작성자 분리 위반). bootstrap E2E 5종에 verification rule 존재·judge-cascade 부재 단언. 전체 429 passed

---

## Phase 5: Documentation

### Task 5.1: README·구현 기록·사양서 마무리 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-16 11:53
**Priority:** low
**Depends On:** 3.2, 4.1

**Description:**
- README의 개념·판정 표를 V0~V4와 강도 사다리로 바꿉니다.
- `04-implementation.md`(+HTML)를 작성합니다.
- 사양서 Status를 Implemented로 바꾸고 Changelog를 정리합니다.

**Acceptance Criteria:**
- [ ] README의 명령과 개념이 실제 생성물과 일치합니다.
- [ ] HTML이 모두 재생성되었습니다.

**Completion Summary:**
04-implementation(+HTML), 사양서 Implemented·Changelog. README 개념 재작성은 3.2에서 완료

---

## Parallelization Strategy

### Parallel Group 1
- Task 1.1

### Parallel Group 2 (1.1 완료 후)
- Task 2.1: 강도·판정표
- Task 2.2: --by
- Task 3.1: 설계 콘솔(독립)

### Sequential
- 2.1·2.2 → 2.3 → 4.1
- 2.1 → 2.4
- 3.1 + 2.3 → 3.2 → 5.1
