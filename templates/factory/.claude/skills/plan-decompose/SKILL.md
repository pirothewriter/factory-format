---
name: plan-decompose
description: 승인된 명세(02-specification.md)를 unit별 실행 가능한 task로 쪼개 03-tasks.md(+ HTML)를 만들거나, 명세 Changelog에 새 항목이 생겼을 때 증분으로 task를 추가할 때 사용한다. "task 분해", "decompose", spec 승인 직후, feedback으로 spec이 바뀐 뒤 트리거.
argument-hint: "[path-to-spec-file]"
allowed-tools: Read, Write, Edit, Grep, Glob, Task, Agent, Bash(ls:*), Bash(find:*), Bash(mkdir:*), Bash(date:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Plan · 명세를 Task로 분해

**Specification (선택):** $ARGUMENTS

---

## 워크플로

승인된 명세를 실행 가능한 task로 분해해 하나의 markdown 파일에서 추적한다. 각 단계를 순서대로 수행한다.

**선행 조건:** 명세는 사용자 승인을 받은 상태여야 한다(`/plan-spec` Step 7, `.claude/rules/loops.md` plan loop lit). 승인 기록이 불분명하면 진행 전에 사용자에게 확인한다.

### Step 1: 명세 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `02-specification.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `02-specification.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다

경로에서 slug를 추출한다(예: `doc/specs/fix-chat-scroll-bug/02-specification.md` → `fix-chat-scroll-bug`).

### Step 2: 모드 결정

`doc/specs/{slug}/03-tasks.md` 가 이미 있는지 확인한다.

**없으면:** **Full Mode** — 처음부터 전체 task 분해를 만든다.

**있으면:** **Incremental Mode**:
1. 기존 03-tasks.md에서 다음을 읽는다.
   - 현재 task 상태
   - 헤더의 **Last Decompose** 일시 (형식: `YYYY-MM-DD HH:MM`)
2. 명세의 **## Changelog** 절을 읽는다
3. changelog 항목 일시를 Last Decompose 일시와 비교한다
4. **Last Decompose 이후의 changelog 항목이 없으면:**
   - "마지막 decompose({datetime}) 이후 spec 변경이 없습니다. 할 일이 없습니다." 를 표시한다
   - 종료한다
5. **새 changelog 항목이 있으면:**
   - 각 항목의 "New Requirements" 를 뽑는다
   - 이것이 새 task의 근거가 된다

모드를 표시한다.
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Mode: {Full | Incremental}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{Incremental이면:}
Last Decompose: {YYYY-MM-DD HH:MM}
새 changelog 항목: {count}
- {YYYY-MM-DD HH:MM}: {changelog entry title}
- {YYYY-MM-DD HH:MM}: {changelog entry title}
```

### Step 3: 명세 읽기와 분석

명세를 읽고 다음을 뽑는다.
- 명세의 구현 phase
- 기술 요구사항과 의존성
- Acceptance criteria
- 테스트 요구사항
- 수정할 파일/컴포넌트 — **어느 unit에 속하는지** (`CLAUDE.md` units 표의 경로 기준)

`doc/architecture.md` 를 읽고 unit 간 계약 지점, 경계 규칙, 의존 패턴, risk_paths를 파악한다.

**병렬화 기회:** 관점별(아키텍처, 테스트 전략, 보안) 분석을 병렬로 받는다. 텍스트로만 반환하게 지시한다 — 파일 생성 금지.

### Step 4: 전문가 자문

roster의 관련 에이전트를 병렬로 띄운다 — 영향 unit의 `<unit>-engineer`(조사 전용, 수정 금지), 테스트 관점이면 `qa`, 코드 사실 확인이면 `explorer`. **결과는 텍스트로만 반환하게 지시한다 — 파일 생성 금지.** 그 결과로:
- task 분해가 모든 요구사항을 덮는지 검증한다
- 빠진 task나 의존성을 찾는다
- 최적의 task 순서를 제안받는다
- 구현상 어려움을 미리 표시한다

### Step 5: Task 분해

명세를 구체적이고 실행 가능한 task로 나눈다.

**핵심 원칙:**
- task마다 하나의 명확한 목표를 가진다
- **task마다 대상 unit은 정확히 하나다** — 여러 unit에 걸친 변경은 unit별 task로 나누고 의존성으로 잇는다(worktree가 `bin/wt create <unit> <slug>` 단위로 만들어지고 담당 `<unit>-engineer` 에게 dispatch되기 때문이다)
- **명세의 구현 상세를 전부 복사한다** — task는 자기완결적이어야 한다
- 구체적 테스트 시나리오를 포함한 acceptance criteria를 넣는다
- **task마다 실행 가능한 check를 먼저 정한다(check-first)** — 성공의 정의는 산문이 아니라 실행해서 통과·실패가 갈리는 것이다. 형식은 아래 `**Check:**` 참고
  - 수용 기준마다 그것을 검사하는 check를 `**Criteria→Check:**` 표로 잇는다. 대응 check가 없는 기준은 기준이 아니라 희망이다
  - check는 "그럴듯하지만 틀린 구현"에서 실패해야 한다. 정상 경로만 보는 check는 경계값·오류 경로 기준을 검사하지 못한다
  - 사용자에게 보이는 기능은 가능하면 E2E 흐름(`doc/feature-map.md`)을 check로 삼는다
  - 실행 가능한 check가 정말 없는 task(문서·설정)는 `n/a — 사유`, 외부 동작이 그대로인 구조 변경은 `refactor — 사유` 로 적는다. 사유 없는 n/a는 만들지 않는다
  - `factory.yaml` `verification.check_first` 가 `required` 면 Check 없는 task를 만들지 않는다(verify가 거부한다)
- task 간 의존성을 문서화한다
- task를 논리적 phase로 묶는다
- **병렬화 기회를 찾는다** — 서로 의존하지 않는 task는 무엇인가?

**Task 구조:**
- **Phase 1: Foundation** — 핵심 인프라, 셋업, 의존성, unit 간 계약(타입) 정의
- **Phase 2: Core Implementation** — 주요 기능
- **Phase 3: Testing & Validation** — 테스트 커버리지, 엣지 케이스
- **Phase 4: Documentation & Polish** — 문서, 정리, 최적화

**병렬화 분석:**
task를 정의한 뒤 무엇을 병렬로 돌릴 수 있는지 분석한다. `.claude/rules/dispatch-protocol.md` 와 `doc/architecture.md` 의존 패턴을 따른다.
- 같은 phase 안에서 `Depends On: none` 인 task는 병렬 후보다
- 서로 다른 unit이거나, 같은 unit이라도 다른 파일을 수정하고 공유 상태가 없으면 병렬 가능하다
- **같은 unit의 같은 경로를 쓰는 task는 순차**로 둔다
- **unit 간 계약(타입·엔드포인트) 변경에 의존하는 task는 계약 task 뒤에 순차**로 둔다 — 계약을 정의하는 쪽(provider unit) task가 먼저다
- risk_paths를 건드리는 task는 표시해 둔다(verify에서 L3 리뷰·lit 승격 대상)
- 병렬 가능한 task를 "## Parallelization Strategy" 절에 묶는다

### Step 6: 03-tasks.md 생성

`doc/specs/{slug}/03-tasks.md` 를 다음 구조로 만든다. 일시는 `date '+%Y-%m-%d %H:%M'` 로 얻는다.

```markdown
# Tasks: {Feature Title}

**Spec:** doc/specs/{slug}/02-specification.md
**Created:** {YYYY-MM-DD HH:MM}
**Last Updated:** {YYYY-MM-DD HH:MM}
**Last Decompose:** {YYYY-MM-DD HH:MM}
**Units:** {unit-ids}
**Branch:** factory/{slug} (unit별 worktree)

## Summary

| Status | Count |
|--------|-------|
| ⏳ Pending | X |
| 🔄 In Progress | X |
| ✅ Completed | X |
| **Total** | **X** |

---

## Phase 1: Foundation

### Task 1.1: {Task Title}
**Status:** ⏳ pending
**Unit:** {unit-id}
**Priority:** high | medium | low
**Depends On:** none | Task X.Y

**Description:**
{명세에서 복사한 전체 구현 상세 — 요약 금지}

**Technical Requirements:**
- {명세의 구체 요구사항}
- {해당하면 코드 예시}

**Check:** {unit|integration|e2e|property|differential}: {테스트 파일 › 테스트 이름 | E2E 흐름 | property 평문}  — 또는 `n/a — 사유` / `refactor — 사유`

**Criteria→Check:**
| 기준 | Check |
|---|---|
| {구체적이고 테스트 가능한 기준} | {그 기준을 검사하는 테스트 이름} |
| {또 다른 기준} | {…} |

**Acceptance Criteria:**
- [ ] {구체적이고 테스트 가능한 기준}
- [ ] {또 다른 기준}
- [ ] check를 먼저 작성해 실패(red)를 기록한 뒤 구현해 통과(green) — `bin/verify` 증거

**Files to Modify:**
- `path/to/file.ts` (unit 루트 기준 경로)

---

### Task 1.2: {Next Task}
...

## Phase 2: Core Implementation
...

## Phase 3: Testing & Validation
...

## Phase 4: Documentation & Polish
...

---

## Parallelization Strategy

서로 의존성이 없어 병렬로 실행할 수 있는 task (doc/architecture.md 의존 패턴 반영):

### Parallel Group 1
- Task X.Y: {title} [unit-a]
- Task X.Z: {title} [unit-b]

### Parallel Group 2
- Task A.B: {title} [unit-a]
- Task A.C: {title} [unit-a, 다른 파일]

### Sequential Dependencies
순서대로 실행해야 하는 task:
1. Task 1.1 → Task 1.2 (1.2가 1.1에 의존)
2. Task 2.1 → Task 2.3 (2.3이 2.1의 계약 변경에 의존)
```

`**Verify Failures:**` 필드는 여기서 넣지 않는다 — `/verify` 가 처음 실패할 때 추가한다.

### Step 7: Incremental Mode 처리

**Incremental Mode라면:**

1. **완료된 task 보존:** `✅ completed` task는 그대로 둔다

2. **진행 중 task 보존:** `🔄 in_progress` task는 현재 내용 그대로 둔다(verify가 추가한 `**Verify Failures:**` 등 필드 포함)

3. **새 changelog 항목 처리:** Last Decompose 이후의 changelog 항목마다:
   - 항목의 **New Requirements** 목록을 읽는다
   - **Changes** 목록으로 어떤 spec 절이 바뀌었는지 파악한다
   - 새 요구사항마다 task를 만든다(unit 하나당 task 하나 원칙 유지)

4. **새 task 추가:** changelog의 새 요구사항마다 `⏳ NEW` 로 표시한 task를 추가한다.
   ```markdown
   ### Task 2.8: {New Task Title} ⏳ NEW
   **Status:** ⏳ pending
   **Unit:** {unit-id}
   **Added:** {YYYY-MM-DD HH:MM}
   **Source:** Changelog {YYYY-MM-DD HH:MM} - {entry title}
   **Depends On:** none | Task X.Y

   {이 요구사항의 전체 구현 상세}

   **Acceptance Criteria:**
   - [ ] {새 요구사항의 기준}
   ...
   ```

5. **번호 이어가기:** 새 task는 해당 phase의 번호를 이어간다(예: Phase 2에 2.1~2.7이 있으면 새 task는 2.8, 2.9, …)

6. **Parallelization Strategy 갱신:** 새 task를 병렬 그룹/순차 의존성에 반영한다

7. **Last Decompose 갱신:** 헤더의 `**Last Decompose:** {YYYY-MM-DD HH:MM}` 를 현재 일시로 바꾼다(`**Last Updated:**` 도 함께)

8. **Summary 갱신:** Summary 표를 다시 계산한다

### Step 8: HTML 생성

```bash
bin/console --mode doc --body doc/specs/{slug}/03-tasks.md --out doc/specs/{slug}/03-tasks.html
```

기록한다: `bin/run-log note '{"loop":"plan","slug":"{slug}","step":"decompose","mode":"full|incremental","tasks":N}'`

### Step 9: 요약 제시

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
분해 완료
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Feature:** {slug}
**Tasks File:** doc/specs/{slug}/03-tasks.md
**HTML:** doc/specs/{slug}/03-tasks.html

### Task 요약
- Phase 1 (Foundation): X개
- Phase 2 (Core): X개
- Phase 3 (Testing): X개
- Phase 4 (Docs): X개
- **합계:** X개
- unit별: {unit-a}: X개, {unit-b}: X개

{Incremental이면:}
### 이번 세션 변경
- 보존: 완료 task X개
- 추가: 새 task X개

### 권장 실행 순서
1. {먼저 시작할 task}
2. {다음 task}
3. {병렬 가능: X.Y, X.Z}

### 다음 단계
`/execute` 로 구현을 시작해주세요.
```

---

## 상태 표시 (Status Markers)

task는 파싱하기 쉽도록 이모지 상태 표시를 쓴다.

| Marker | Status | 의미 |
|--------|--------|------|
| ⏳ | pending | 시작 전 |
| 🔄 | in_progress | 진행 중 |
| ✅ | completed | 완료 및 검증됨 |
| ⏳ NEW | pending (new) | Incremental mode에서 추가됨 |

---

## 사용 예

```bash
# 가장 최근 명세 자동 선택
/plan-decompose

# 경로 명시
/plan-decompose doc/specs/add-user-auth/02-specification.md
```

---

## 내용 보존 요건 (Content Preservation)

**CRITICAL:** task를 만들 때 명세의 구현 상세를 **전부** 복사한다.

❌ **잘못된 예:**
```markdown
**Description:** spec 9절에 명시된 대로 파일 연산을 구현한다.
```

✅ **올바른 예:**
````markdown
**Description:**
`src/utils/filesystem.ts` 를 만들고 다음 함수를 구현한다.

- `validatePath(input: string): boolean` - 경로가 안전한지 확인
- `ensureDir(path: string): Promise<void>` - 디렉토리를 재귀적으로 생성
- `copyWithBackup(src: string, dest: string): Promise<void>` - .bak 백업과 함께 복사

구현:
```typescript
export async function validatePath(input: string): boolean {
  // No directory traversal
  if (input.includes('..')) return false;
  // Must be absolute or relative to project
  return path.isAbsolute(input) || !input.startsWith('/');
}
```
````

각 task는 **자기완결적**이어야 한다 — 명세를 다시 보지 않고도 구현할 수 있어야 한다. execute는 task 본문을 dispatch-contract(`doc/dispatch-contract.md`)의 목표·계약·완료 조건으로 그대로 옮긴다.

---

## 다른 skill과의 연계

- **선행:** `/plan-spec` 승인(필요하면 `/plan-refine` 으로 명세 보완)
- **다음:** `/execute` 로 task 구현 → `/verify` 로 판정
- **진행 추적:** task 상태는 03-tasks.md에서 직접 추적한다
- **피드백 루프:** `/feedback` 이 spec을 갱신하면 `/plan-decompose` 를 다시 실행해 새 요구사항의 task를 만든다(Incremental mode가 changelog 변경을 자동 감지한다)

---

## 참고

- **단일 진실 원천:** 모든 task 상태는 03-tasks.md에 있다(HTML은 사람용 렌더본이며 md를 고칠 때마다 다시 만든다)
- **외부 의존 없음:** task 관리 도구가 필요 없다
- **Git 친화적:** 모든 변경이 버전 관리로 추적된다
- **복원력:** 파일이 세션 간 상태를 유지한다
- **재진입 가능(Re-entrant):** 여러 번 실행해도 안전하며 완료된 작업을 보존한다
