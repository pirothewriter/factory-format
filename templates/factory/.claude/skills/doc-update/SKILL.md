---
name: doc-update
description: 구현이 끝난 뒤 팩토리 문서와 대상 레포 문서 중 갱신이 필요한 곳을 찾아 반영할 때 사용한다. docs-sync loop의 본체다. "문서 갱신", "docs sync", "README 업데이트", 기능 구현·verify 완료 후 PR 전에 트리거.
argument-hint: "[path-to-spec-file]"
allowed-tools: Read, Write, Edit, Glob, Grep, Task, Agent, AskUserQuestion, Bash(ls:*), Bash(find:*), Bash(git diff:*), Bash(git status:*), Bash(bin/wt:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# 문서 갱신 검토 (docs-sync)

**Specification (선택):** $ARGUMENTS

---

## 워크플로

기능 구현 후 갱신이 필요한 문서를 모두 찾는다. 기능 마무리 전 마지막 단계로 실행한다(팩토리에서는 **docs-sync loop** — `.claude/rules/loops.md`). 각 단계를 순서대로 수행한다.

**수정 위치 원칙:**
- **대상 레포 문서**(README, docs/, 대상 레포의 CLAUDE.md 등)는 원본 레포에서 직접 고치지 않는다. 해당 unit의 worktree(`bin/wt path <unit> {slug}`, 없으면 `bin/wt create <unit> {slug}`)에서 고친다 — 브랜치 `factory/{slug}`
- **팩토리 문서**(`doc/architecture.md`, `doc/standards/`, 팩토리 `CLAUDE.md` 함정 절 등)는 팩토리 디렉토리에서 직접 고친다
- 커밋은 lead가 검증 후 worktree 브랜치에 한다. 멤버 에이전트는 커밋하지 않는다(`.claude/rules/git-workflow.md`)

시작을 기록한다: `bin/run-log loop_start '{"loop":"docs-sync","slug":"{slug}"}'`

### Step 1: 명세 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `02-specification.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `02-specification.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/02-specification.md (수정 {time})
   ```

경로에서 slug를 추출한다.

### Step 2: 구현 맥락 수집

무엇이 구현되었는지 이해하기 위해 기능의 전체 맥락을 읽는다.

1. **명세:** `doc/specs/{slug}/02-specification.md`
   - 무엇을 계획했는가
   - Acceptance criteria

2. **구현 요약:** `doc/specs/{slug}/04-implementation.md` (있으면)
   - 실제로 무엇을 만들었는가
   - 수정한 파일 (unit별)
   - 명세와 달라진 점

3. **피드백 기록:** `doc/specs/{slug}/05-feedback.md` (있으면)
   - 구현을 바꾼 해결된 피드백

4. **실제 diff:** 변경된 unit마다 worktree에서 `cd "$(bin/wt path <unit> {slug})" && git diff <base>...HEAD --stat` 로 실제 변경 범위를 확인한다(계획이 아니라 실제로 반영된 것이 기준이다)

**변경 요약을 만든다:**
- 추가된 기능
- 바뀐 동작·인터페이스 (unit 간 계약 포함)
- deprecated 또는 제거된 기능
- 새 설정 옵션
- 새 명령·API

### Step 3: 문서 파일 전부 찾기

두 범위에서 문서를 찾는다.

**팩토리 문서** (팩토리 디렉토리):
```
CLAUDE.md
doc/architecture.md
doc/standards/**/*.md
doc/rubrics/**/*.md
```

**대상 레포 문서** (변경된 unit마다 worktree 경로 기준):
```
*.md (root)
docs/**/*.md
doc/**/*.md
developer-guides/**/*.md
```

제외:
- `doc/specs/**` (기능 spec이지 사용자 문서가 아니다)
- `doc/bootstrap/**`, `doc/reports/**` (생성 이력·리포트)
- `node_modules/**`
- `CHANGELOG.md` (자동 생성)

찾은 파일을 나열한다.
```
문서 {count}개를 찾았습니다:
- [factory] CLAUDE.md
- [factory] doc/architecture.md
- [unit-a] README.md
- [unit-a] docs/installation.md
- ...
```

### Step 4: 문서 병렬 검토

**병렬화 기회:** 모든 문서 파일에 대해 검토 에이전트를 동시에 띄운다. **분석 후 텍스트로만 반환하게 지시한다 — 파일 생성·수정 금지.**

roster의 `doc-writer` 에이전트를 기본으로 쓴다(문서 갱신안 작성 담당). 코드 사실 확인이 많이 필요한 파일은 `explorer` 로 근거를 먼저 모은다. roster에 없으면 `general-purpose` 를 쓴다.

문서 파일마다 다음 프롬프트로 띄운다(텍스트 전용 출력을 강조한다).

```
기능 구현 후 이 문서 파일에 필요한 갱신을 검토한다. 파일을 수정하지 말고 결과를 텍스트로만 반환한다.

## 기능 요약
{Step 2의 변경 요약}

## 문서 파일
{문서 파일 경로 (worktree 또는 팩토리 경로)}

## 검토 항목

다음을 찾는다.

1. **낡은 내용 (Outdated)** — 바뀐 기능을 설명하는 절
   - 해당 문구를 인용한다
   - 무엇이 바뀌었는지 설명한다
   - 고친 문구를 제안한다

2. **폐기된 내용 (Deprecated)** — 제거/폐기된 기능을 설명하는 절
   - 해당 문구를 인용한다
   - 심각도: CRITICAL(사용자가 깨짐) 또는 WARNING(낡았을 뿐)

3. **빠진 내용 (Missing)** — 문서화해야 할 새 기능
   - 무엇이 빠졌는가
   - 어디에 넣을지 (어느 절)
   - 제안 문구 초안

## 출력 형식

### {filename}

**Status:** Needs Updates | Minor Updates | No Updates Needed

#### Outdated Content
- **Location:** {section/line}
- **Current:** "{quote}"
- **Issue:** {what changed}
- **Suggested:** "{new text}"

#### Deprecated Content
- **Location:** {section/line}
- **Current:** "{quote}"
- **Severity:** CRITICAL | WARNING

#### Missing Content
- **Feature:** {feature name}
- **Placement:** {after which section}
- **Draft:** "{suggested text}"

갱신이 필요 없으면: "{filename}: 갱신 불필요 — 문서가 최신입니다."
```

dispatch할 때마다 `bin/run-log dispatch '{"loop":"docs-sync","slug":"{slug}","role":"doc-writer","file":"…"}'` 로 기록한다.

### Step 5: 결과 통합

모든 에이전트가 끝나면:

1. **우선순위별로 결과를 모은다:**
   - **P0 (Critical):** 폐기된 기능이 여전히 현행처럼 문서화됨
   - **P1 (High):** 사용자를 오도할 잘못된 문서
   - **P2 (Medium):** 새 기능 문서 누락
   - **P3 (Low):** 사소한 명확화

2. **요약 표를 만든다:**
   ```
   | File | P0 | P1 | P2 | P3 | Status |
   |------|----|----|----|----|--------|
   | [unit-a] README.md | 1 | 2 | 1 | 0 | Needs Updates |
   | [factory] CLAUDE.md | 0 | 0 | 2 | 1 | Minor Updates |
   | [unit-a] docs/api.md | 0 | 0 | 0 | 0 | Current |
   ```

3. **상세 결과를 우선순위 순(P0 → P1 → …)으로 보여준다**

### Step 6: 진행 방식 묻기

**AskUserQuestion 도구**로 선택지를 제시한다.

```
AskUserQuestion:
  questions:
    - header: "조치"
      question: "문서 갱신 {count}건을 어떻게 처리할까요?"
      multiSelect: false
      options:
        - label: "전부 반영 (추천)"
          description: "모든 파일에 제안된 변경을 적용합니다"
        - label: "중요한 것만"
          description: "P0, P1만 적용합니다"
        - label: "하나씩 검토"
          description: "변경마다 승인을 받습니다"
        - label: "건너뛰기"
          description: "결과만 기록하고 변경하지 않습니다"
```

반영을 고르면:
- 대상 레포 문서는 해당 unit worktree 경로에서 고친다(`doc-writer` 에게 worktree 경로와 확정된 변경안을 dispatch-contract 형식으로 넘기거나 lead가 직접 Edit)
- 팩토리 문서는 팩토리 디렉토리에서 직접 고친다
- 무엇을 고쳤는지 보고한다

### Step 7: 결과 기록 & HTML

1. `doc/specs/{slug}/04-implementation.md` 끝에 `## 문서 갱신 (doc-update)` 절을 추가하거나 갱신한다 — 일자, Step 5 요약 표, 반영/미반영 항목, 수정한 파일(`[unit]`/`[factory]` 구분). 04-implementation.md가 없으면 이 절만 담아 새로 만든다.
2. HTML을 다시 만든다.
   ```bash
   bin/console --mode doc --body doc/specs/{slug}/04-implementation.md --out doc/specs/{slug}/04-implementation.html
   ```
3. 종료를 기록한다: `bin/run-log loop_end '{"loop":"docs-sync","slug":"{slug}","files_updated":N}'`. docs-sync를 단독 loop로 돌렸다면 런 요약 규칙(`.claude/rules/loops.md` §런 요약)을 따른다.

### Step 8: 요약 제시

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
문서 검토 완료
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Feature:** {slug}
**검토한 파일:** {count}개

**요약:**
- P0 (Critical): {count}건
- P1 (High): {count}건
- P2 (Medium): {count}건
- P3 (Low): {count}건

{변경했으면:}
**수정한 파일:**
- [unit-a] {file1}: {변경 간단 설명}
- [factory] {file2}: {변경 간단 설명}

{변경이 필요 없으면:}
모든 문서가 최신입니다. 갱신할 것이 없습니다.

**기록:** doc/specs/{slug}/04-implementation.md (HTML: doc/specs/{slug}/04-implementation.html)

**다음 단계:**
- 변경 확인: 각 worktree에서 `git diff`, 팩토리에서 `git diff`
- 커밋: lead가 worktree 브랜치 `factory/{slug}` 에 커밋합니다(`.claude/rules/git-workflow.md`)
- push·PR: pr loop로 진행합니다(draft PR 외에는 🚧 gate)
```

---

## 사용 예

```bash
# 가장 최근 명세 자동 선택
/doc-update

# 경로 명시
/doc-update doc/specs/add-user-auth/02-specification.md
```

수행 내용:
1. 명세를 찾고 구현 맥락을 모은다
2. 팩토리·대상 레포 문서를 모두 찾는다
3. 각 문서를 병렬로 검토한다
4. 우선순위별로 결과를 보여준다
5. 승인받은 변경을 적용한다(대상 레포는 worktree, 팩토리 문서는 직접)
6. 결과를 04-implementation.md(+ HTML)에 기록하고 요약한다

---

## 참고

- **마지막에 실행:** 완료된 기능을 커밋·PR하기 전 마지막 단계다
- **병렬화:** 모든 문서를 동시에 검토한다
- **비파괴적:** 사용자가 승인한 변경만 적용한다
- **맥락 인지:** 계획만이 아니라 구현 요약과 실제 diff로 실제 반영된 것을 기준으로 한다
- **원본 레포 직접 수정 금지:** 대상 레포 문서는 반드시 worktree에서 고친다
