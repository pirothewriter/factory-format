---
name: feedback-resolve
description: 05-feedback.md에 쌓인 대기 피드백을 처리할 때 사용한다. 즉시 수정 항목은 worktree에서 담당 unit engineer에게 dispatch해 고치고 /verify로 판정하며, 요구사항이 바뀌는 항목은 02-specification.md의 Changelog(Changes / New Requirements)에 반영해 /plan-decompose 증분으로 넘긴다. "피드백 처리", "feedback resolve", /feedback으로 항목을 다 모은 뒤 트리거.
argument-hint: "[path-to-feedback-file]"
allowed-tools: Read, Write, Edit, Grep, Glob, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(find:*), Bash(date:*), Bash(git diff:*), Bash(git status:*), Bash(git add:*), Bash(git commit:*), Bash(bin/wt:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Feedback · Resolve

**피드백 파일 (선택):** $ARGUMENTS

---

## 워크플로

`05-feedback.md` 의 대기(Pending) 항목을 모두 처리한다. 항목마다 처리 방향을 확정하고, 즉시 수정은 구현·검증까지, spec 반영은 명세 갱신까지 진행한다. 각 단계를 순서대로 수행한다.

**핵심 제약:**
- **loop 모드:** feedback loop는 `factory.yaml` 에서 기본 lit이다. 수정 dispatch 배치와 명세 변경(plan 범위 변경)은 **반드시 사용자 확인 후** 진행한다(`.claude/rules/loops.md`)
- **원본 레포 직접 수정 금지.** 코드 수정은 `bin/wt path <unit> {slug}`(없으면 `bin/wt create <unit> {slug}`)의 worktree에서만 한다 — 브랜치 `factory/{slug}`
- **완료 = verify 통과.** engineer의 "완료" 보고만으로 해결 처리하지 않는다(`.claude/rules/judge-cascade.md`)
- 커밋은 verify 통과 후 lead가 worktree 브랜치에 한다. 멤버 에이전트는 커밋하지 않는다(`.claude/rules/git-workflow.md`)

시작을 기록한다: `bin/run-log loop_start '{"loop":"feedback","slug":"{slug}","step":"resolve"}'`

### Step 1: 피드백 파일 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `05-feedback.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `05-feedback.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/05-feedback.md (수정 {time})
   ```

**피드백 파일이 없으면:**
```
피드백 파일을 찾지 못했습니다. 먼저 /feedback 으로 피드백을 기록해주세요.
```
종료한다.

경로에서 slug를 추출하고 다음 경로를 정한다.
- 명세: `doc/specs/{slug}/02-specification.md`
- tasks: `doc/specs/{slug}/03-tasks.md`
- 구현 기록: `doc/specs/{slug}/04-implementation.md`

**전제 조건:** `04-implementation.md` 와 `03-tasks.md` 가 없으면 구현 전 상태다.
```
구현 기록(doc/specs/{slug}/04-implementation.md) 또는 tasks(03-tasks.md)가 없습니다.
먼저 /plan-decompose → /execute 로 구현을 진행해주세요.
```
종료한다.

### Step 2: 대기 항목 불러오기

`05-feedback.md` 의 "## Pending" 아래 항목을 모두 읽는다.

**대기 항목이 없으면:**
```
처리할 대기 피드백이 없습니다.

모든 피드백을 처리했습니다. 새 피드백이 있으면 /feedback 으로 기록해주세요.
```
`bin/run-log loop_end '{"loop":"feedback","slug":"{slug}","step":"resolve","resolved":0}'` 로 기록하고 종료한다.

**요약을 보여준다:**
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
피드백 처리: {slug}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

대기 중인 피드백 {count}건:

1. FB-{N}: {간단한 제목} — {Decision 또는 "미결정"}
2. FB-{N}: {간단한 제목} — {Decision 또는 "미결정"}
...
```

### Step 3: 분석 보강

`/feedback` 이 남긴 **Analysis** 가 있고 그 뒤로 관련 코드가 바뀌지 않았으면 그대로 쓴다.

Analysis가 없거나(`**Status:** 조사 중` 에서 끊긴 항목 등) 낡았으면, 해당 항목들을 **한 메시지에서 동시에** roster의 `explorer` 에게 조사시킨다. 읽고 분석만 하고 파일을 만들지 말라고, 결과는 텍스트로만 반환하라고 지시한다. 프롬프트는 `doc/dispatch-contract.md` §조사를 넘길 때를 따른다 — 판단 기준은 관련 코드(`파일:라인`) / 원인(구현 결함·요구 변경·명세 오류) / 영향받는 명세 절 / 복잡도·계약 변경·risk_paths 접촉 / 권장 처리, "결론 + 근거만, 파일 덤프 금지"를 함께 적는다.

dispatch마다 `bin/run-log dispatch '{"loop":"feedback","slug":"{slug}","role":"explorer","feedback":"FB-{N}"}'` 로 기록한다.

모든 분석이 모일 때까지 기다린 뒤 다음 단계로 간다.

### Step 4: 항목별 처리 방향 확정

항목마다 차례로 보여주고 결정을 확정한다.

#### 4a. 피드백 제시

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
피드백 {current}/{total}: FB-{N}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{피드백 원문}

**Analysis:**
- 관련 코드: {unit · 파일:라인}
- 원인: {구현 결함 | 요구 변경 | 명세 오류}
- 영향받는 명세 절: {절 목록 또는 "없음"}
- 복잡도: {low/medium/high}
- 기록된 결정: {Decision 또는 "미결정"}
```

#### 4b. 결정 받기

**AskUserQuestion 도구**로 묻는다. 기록된 결정이 있으면 그 옵션 label 끝에 " (기록됨)"을, 없으면 Analysis의 권장 옵션에 " (추천)"을 붙인다.

```
AskUserQuestion:
  questions:
    - header: "FB-{N}"
      question: "이 피드백을 어떻게 처리할까요?"
      multiSelect: false
      options:
        - label: "즉시 수정"
          description: "명세 범위 안에서 worktree에서 고치고 /verify 합니다"
        - label: "spec 반영"
          description: "명세와 Changelog를 고치고 /plan-decompose 증분으로 넘깁니다"
        - label: "보류"
          description: "타당하지만 이번 반복에서는 다루지 않습니다"
        - label: "범위 밖"
          description: "기능 목표와 맞지 않습니다"
```

#### 4c. 이유 받기 (보류 / 범위 밖)

```
AskUserQuestion:
  questions:
    - header: "이유"
      question: "결정 이유를 간단히 알려주세요. ('Other'로 직접 입력할 수 있습니다)"
      multiSelect: false
      options:
        - label: "시간 부족"
          description: "다음 반복에서 다룹니다"
        - label: "우선순위 낮음"
          description: "다른 항목이 먼저입니다"
        - label: "기술 제약"
          description: "현재 구조로는 지원하기 어렵습니다"
```

#### 4d. 결정 기록

- **보류 / 범위 밖:** 항목을 "## Pending" 에서 빼서 "## Resolved" 로 옮긴다(형식은 Step 7). 바로 저장한다
- **즉시 수정 / spec 반영:** Pending 항목의 `**Decision:**` 을 확정값으로 고치고 `**Status:** pending` 을 유지한다. 바로 저장한다

**save-as-you-go:** 결정마다 즉시 저장한다. 모든 결정을 받은 뒤 HTML을 한 번 다시 만든다(Step 7-3 명령).

### Step 5: 즉시 수정 실행

"즉시 수정" 항목이 없으면 Step 6으로 간다.

#### 5a. tasks에 등록

`/verify` 는 `03-tasks.md` 의 task를 기준으로 판정하므로, 수정 항목마다 task를 등록한다. `03-tasks.md` 끝(Parallelization Strategy 앞)에 `## Phase F: Feedback 수정` 절이 없으면 만들고, 항목마다 다음을 Edit로 추가한다. task ID는 `F.{N}`(N = FB 번호)이다.

```markdown
### Task F.{N}: FB-{N} {간단한 제목}
**Status:** ⏳ pending
**Unit:** {unit-id}
**Priority:** high | medium | low
**Depends On:** none | Task X.Y
**Source:** doc/specs/{slug}/05-feedback.md FB-{N}

**Description:**
{피드백 원문 + Analysis의 원인·관련 코드}

**Acceptance Criteria:**
- [ ] {피드백이 지적한 증상이 재현되지 않음 — 확인 방법}
- [ ] 회귀 테스트 추가 및 통과 (unit verify 명령)

**Files to Modify:**
- `path/to/file` (unit 루트 기준 경로)
```

항목이 여러 unit에 걸치면 unit 하나당 task 하나로 나눈다(`F.{N}a`, `F.{N}b`). Summary 표를 다시 계산하고 HTML을 만든다.
```bash
bin/console --mode doc --body doc/specs/{slug}/03-tasks.md --out doc/specs/{slug}/03-tasks.html
```

#### 5b. 사용자 확인 (lit)

이번 수정 배치의 task 목록·담당 역할·worktree 경로를 보여주고 진행 여부를 AskUserQuestion으로 묻는다. 거절하면 해당 항목을 Pending(`**Decision:** 즉시 수정`)으로 남기고 Step 6으로 간다.

#### 5c. worktree 준비와 dispatch

unit마다 한 번씩 실행한다.
```
bin/wt create <unit> {slug}     # 이미 있으면 재사용
bin/wt path <unit> {slug}       # dispatch 프롬프트의 작업 경로
```

- task 시작 즉시 `03-tasks.md` 상태를 `🔄 in_progress` 로 바꾸고 `**Started:** YYYY-MM-DD HH:MM` 을 추가한다. 05-feedback.md 항목은 `**Status:** in_progress` 로 바꾼다
- 독립 task는 **한 메시지에서 동시에** 담당 unit의 engineer(roster의 `<unit>-engineer`)에게 dispatch한다. 같은 unit의 같은 경로를 쓰는 task, 계약 변경에 의존하는 task는 순차로 실행한다(`doc/architecture.md` 의존 패턴)
- 프롬프트는 `doc/dispatch-contract.md` 골격을 따른다. **목표** 에는 "doc/specs/{slug}/03-tasks.md 의 Task F.{N} (출처: 05-feedback.md FB-{N})"을, **작업 경로** 에는 `bin/wt path` 출력을, **완료 조건** 에는 task의 Acceptance Criteria를 적는다. 에이전트 정의에 있는 정보는 반복하지 않는다
- 회귀 테스트가 별도로 필요하면 `qa-engineer` 에게 같은 형식으로 맡긴다
- dispatch마다 `bin/run-log dispatch '{"loop":"feedback","slug":"{slug}","task":"F.{N}","unit":"<unit>","role":"<role>"}'` 로 기록한다

보고에서 변경 파일·미완료·실패 검증을 확인한다. 보고가 "완료"뿐이면 다시 묻는다. 🚧 gate에 닿았다는 보고면 멈추고 사용자에게 묻는다.

#### 5d. verify

task마다 `/verify {slug} F.{N}` 을 실행한다.
- **통과** → lead가 worktree 브랜치에 커밋한다(`cd <worktree> && git add … && git commit -m "fix: FB-{N} …"`). `03-tasks.md` task를 `✅ completed` + `**Completed:**` 로 표시하고 Summary를 갱신한다
- **실패** → 실패 출력과 리뷰 지적을 붙여 같은 engineer에게 수정 dispatch를 하고 다시 verify한다(실패 카운트는 verify가 관리)
- **사람에게 넘김** → 해당 항목을 멈추고 `05-feedback.md` 에 `**Status:** blocked` 와 이유를 적는다. 나머지 독립 항목은 계속한다

상태를 바꿀 때마다 `03-tasks.html` 을 다시 만든다(5a 명령).

#### 5e. 요구사항이 바뀐 경우

수정 과정에서 명세에 없던 동작을 정하거나 기존 요구를 바꾸게 되었으면(engineer 보고·reviewer 지적·verify 결과로 드러남), 그 내용을 Step 6의 Changelog 항목에 함께 넣는다. 새로 해야 할 일이 생겼으면 이 항목을 "spec 반영"으로 전환할지 사용자에게 묻는다.

### Step 6: 명세 갱신 (spec 반영)

"spec 반영" 항목이나 5e에 해당하는 변경이 없으면 Step 7로 간다.

1. **사용자 확인 (lit):** plan 범위 변경이다. 반영할 변경 목록(항목별로 고칠 명세 절과 새 요구사항)을 보여주고 AskUserQuestion으로 진행 여부를 받는다. 거절한 항목은 Pending으로 남긴다
2. 현재 명세를 **다시 읽는다**
3. 항목마다 **관련 명세 절을 고친다** — 새 요구사항·바뀐 동작·Acceptance Criteria
4. 명세 끝에 **Changelog 항목을 추가한다**("## Changelog" 절이 없으면 만든다).

```markdown
## Changelog

### {YYYY-MM-DD HH:MM} — 피드백 반영

**Source:** /feedback-resolve
**Feedback Items:** FB-{N}, FB-{N}, ...

**Changes:**
- {Section X.Y}: {추가·변경한 내용}
- {Section X.Y}: {추가·변경한 내용}

**New Requirements:**
- {피드백에서 나온 요구사항 1}
- {피드백에서 나온 요구사항 2}
```

**중요:** `/plan-decompose` Incremental mode는 이 항목의 일시를 `03-tasks.md` 의 **Last Decompose** 와 비교하고 **New Requirements** 목록으로 새 task를 만든다. 일시는 24시간제 `YYYY-MM-DD HH:MM` 으로 쓰고, 새로 구현할 것은 빠짐없이 New Requirements에 적는다(즉시 수정으로 이미 끝난 것은 Changes에만 적는다).

5. 명세를 저장하고 HTML을 다시 만든다.
```bash
bin/console --mode doc --body doc/specs/{slug}/02-specification.md --out doc/specs/{slug}/02-specification.html
```
6. 반영한 항목은 Step 7에서 Outcome `spec-updated` 로 Resolved에 옮긴다. 이후 구현 진행은 `/plan-decompose` 가 만든 task(`03-tasks.md`)로 추적한다

### Step 7: 기록 & HTML

1. **05-feedback.md 갱신** — 처리가 끝난 항목을 "## Pending" 에서 빼서 "## Resolved" 로 옮긴다.

```markdown
### FB-{N}: {간단한 제목}
**Added:** {원래 일시}
**Resolved:** {YYYY-MM-DD HH:MM}
**Outcome:** {fixed | spec-updated | defer | out-of-scope}
**Decision:** {사용자 이유 또는 "즉시 수정 승인" / "spec 반영 승인"}
{fixed이면:} **Task:** F.{N} · **Verify:** pass ({level}) · **Branch:** factory/{slug} ({unit})
{spec-updated이면:} **Changelog:** {YYYY-MM-DD HH:MM} — 피드백 반영

{피드백 원문}

```

blocked·거절·미착수 항목은 Pending에 남기고 `**Status:**` 로 현재 상태를 적는다.

2. **04-implementation.md 갱신** — 세션 로그에 `피드백 반영 ({YYYY-MM-DD HH:MM})` 항목으로 처리한 FB, 수정한 task, unit별 변경 파일을 추가한다.

3. **HTML을 다시 만든다.**
```bash
bin/console --mode doc --body doc/specs/{slug}/05-feedback.md --out doc/specs/{slug}/05-feedback.html
bin/console --mode doc --body doc/specs/{slug}/04-implementation.md --out doc/specs/{slug}/04-implementation.html
```

4. 종료를 기록한다: `bin/run-log loop_end '{"loop":"feedback","slug":"{slug}","step":"resolve","fixed":N,"spec_updated":N,"deferred":N,"out_of_scope":N,"blocked":N}'`. feedback을 단독 loop로 돌렸다면 런 요약 규칙(`.claude/rules/loops.md` §런 요약)을 따른다.

### Step 8: 요약 제시

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
피드백 처리 완료
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**결과:**
| Outcome | Count |
|---------|-------|
| 즉시 수정 (verify 통과) | {X} |
| spec 반영 | {X} |
| 보류 | {X} |
| 범위 밖 | {X} |
| 미해결 (blocked·미착수) | {X} |

**피드백 파일:** doc/specs/{slug}/05-feedback.md (HTML: doc/specs/{slug}/05-feedback.html)

{즉시 수정 항목이 있으면:}
**수정한 task:** F.{N}, ... — doc/specs/{slug}/03-tasks.md (HTML: doc/specs/{slug}/03-tasks.html)
**구현 기록:** doc/specs/{slug}/04-implementation.md (HTML: doc/specs/{slug}/04-implementation.html)

{spec 반영 항목이 있으면:}
**명세 갱신:** doc/specs/{slug}/02-specification.md (HTML: doc/specs/{slug}/02-specification.html)

**다음 단계:**
{spec 반영 항목이 있으면:}
1. 명세 변경을 확인해주세요: doc/specs/{slug}/02-specification.md
2. /plan-decompose doc/specs/{slug}/02-specification.md — Changelog를 읽어 새 task를 증분으로 추가합니다
3. /execute — 새 task를 구현합니다

{즉시 수정만 있었으면:}
- 문서 갱신이 필요한지 /doc-update 로 확인한 뒤 pr loop로 진행해주세요

{보류 항목이 있으면:}
**보류 항목 ({count}건):**
- FB-{N}: {제목} — {이유}
다음 반복에서 검토해주세요.

{미해결 항목이 있으면:}
**미해결 항목:**
- FB-{N}: {제목} — {상태와 이유}
```

---

## 사용 예

```bash
# 가장 최근 피드백 파일 자동 선택
/feedback-resolve

# 경로 명시
/feedback-resolve doc/specs/fix-chat-scroll-bug/05-feedback.md
```

수행 내용:
1. 피드백 파일을 찾고 대기 항목을 불러온다
2. 분석이 없는 항목을 `explorer` 로 병렬 조사한다
3. 항목마다 처리 방향을 확정한다
4. 즉시 수정은 tasks에 등록 → worktree에서 unit engineer가 수정 → `/verify` 통과 후 커밋한다
5. spec 반영은 명세와 Changelog를 고쳐 `/plan-decompose` 증분으로 넘긴다
6. 05-feedback.md·04-implementation.md(+ HTML)를 갱신하고 요약한다

---

## 참고

- **배치 처리:** 분석은 먼저 병렬로 모으고, 결정은 항목별로 차례로 받는다
- **save-as-you-go:** 결정·상태 변화마다 즉시 저장한다
- **완료 기준:** 즉시 수정은 `/verify` 통과로만 해결 처리한다
- **명세 연동:** 요구사항 변경은 반드시 Changelog의 Changes / New Requirements로 남겨 `/plan-decompose` 가 감지하게 한다
- **재진입 가능(Re-entrant):** 여러 번 실행해도 Pending 항목만 처리한다
