---
name: feedback
description: 구현을 수동으로 확인한 뒤 나온 피드백(버그·개선·변경 요청) 하나를 기록할 때 사용한다. feedback loop의 입구로, explorer로 관련 코드와 명세 영향을 조사해 doc/specs/<slug>/05-feedback.md(+ HTML)에 FB-N 항목으로 남기고 처리 방향(즉시 수정 / spec 반영 / 보류 / 범위 밖)을 사용자와 정한다. "피드백", "이거 이상해", "여기 고쳐줘", execute·verify 이후 수동 테스트 결과를 전할 때 트리거.
argument-hint: "[path-to-spec-file] [피드백 내용]"
allowed-tools: Read, Write, Edit, Glob, Grep, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(find:*), Bash(date:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Feedback · 기록

**입력 (선택):** $ARGUMENTS

---

## 워크플로

구현 후 수동 테스트에서 나온 피드백을 **한 번에 하나만** 기록한다. 조사와 처리 방향 결정까지만 하고, 실제 수정과 명세 갱신은 `/feedback-resolve` 가 한다. 각 단계를 순서대로 수행한다.

**핵심 제약:**
- **실행당 피드백 1건.** 여러 건이면 이번 건을 마친 뒤 `/feedback` 을 다시 실행하라고 안내한다
- **코드 변경 금지.** 대상 레포·worktree 모두 고치지 않는다. `bin/wt create` 도 하지 않는다
- **산출물:** `doc/specs/{slug}/05-feedback.md` 생성·갱신과 `05-feedback.html` 재생성만 한다. 명세(02)·tasks(03)는 건드리지 않는다
- **loop 모드:** feedback loop는 `factory.yaml` 에서 기본 lit이다. plan 범위를 바꾸는 결정(spec 반영)은 반드시 사용자 확인으로만 정하고, 가정하지 않는다(`.claude/rules/loops.md`)

### Step 1: 입력 해석과 명세 찾기

`$ARGUMENTS` 의 첫 토큰이 `.md` 로 끝나는 경로면 명세 경로로 쓰고, 나머지를 피드백 본문으로 본다. 그렇지 않으면 전체를 피드백 본문으로 본다.

**명세 경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `02-specification.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `02-specification.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/02-specification.md (수정 {time})
   ```

**명세가 없으면:**
```
명세를 찾지 못했습니다. 먼저 /plan-brainstorm → /plan-spec 또는 /spec-create 로 명세를 만들어주세요.
```
종료한다.

경로에서 slug를 추출한다(예: `doc/specs/20261016-채팅-스크롤-버그-수정/02-specification.md` → `20261016-채팅-스크롤-버그-수정`).

### Step 2: 전제 조건 확인

피드백은 구현된 것에 대해서만 받는다. `doc/specs/{slug}/04-implementation.md` 가 있는지 확인한다.

**없으면:**
```
아직 구현 기록(doc/specs/{slug}/04-implementation.md)이 없습니다.
먼저 /execute 로 구현을 진행한 뒤 피드백을 남겨주세요.
명세 자체에 대한 의견이라면 /plan-refine 을 사용해주세요.
```
종료한다.

**있으면:** 04-implementation.md(완료 task, unit별 변경 파일, Known Issues)와 `03-tasks.md` 의 상태를 읽어 무엇이 구현되었는지 파악한다.

### Step 3: 피드백 파일 준비

`doc/specs/{slug}/05-feedback.md` 가 있는지 확인한다.

**없으면:** 다음 구조로 만든다.

```markdown
# Feedback: {명세의 기능 제목}

**Spec:** doc/specs/{slug}/02-specification.md
**Created:** {YYYY-MM-DD}

## Pending

{/feedback 이 항목을 여기에 추가한다}

## Resolved

{/feedback-resolve 가 처리한 항목을 여기로 옮긴다}
```

**있으면:** 읽어서 다음 피드백 ID(FB-N)를 정한다. ID는 Pending·Resolved 전체에서 가장 큰 번호 + 1이며, 해결된 뒤에도 재사용하지 않는다.

### Step 4: 피드백 받기

Step 1에서 본문을 받았으면 그대로 쓴다.

**본문이 없으면 AskUserQuestion으로 받는다:**
```
AskUserQuestion:
  questions:
    - header: "Feedback"
      question: "어떤 피드백이 있나요? ('Other'를 골라 내용을 입력해주세요)"
      multiSelect: false
      options:
        - label: "취소"
          description: "피드백을 남기지 않고 종료합니다"
```

"취소"면 다음을 보여주고 종료한다.
```
피드백을 추가하지 않았습니다. 기록할 내용이 생기면 /feedback 을 다시 실행해주세요.
```

본문에 서로 다른 문제가 여러 개 섞여 있으면 첫 번째(또는 사용자가 고른 하나)만 이번에 기록하고, 나머지는 `/feedback` 을 다시 실행해 따로 남기라고 안내한다.

**조사 전에 먼저 저장한다** (save-as-you-go). "## Pending" 끝에 추가한다.

```markdown
### FB-{N}: {간단한 제목 — 앞 5단어 남짓 또는 요약}
**Added:** {YYYY-MM-DD HH:MM}
**Status:** 조사 중

{피드백 원문 그대로}

```

### Step 5: 조사

roster의 `explorer` 에이전트에게 조사를 맡긴다. **읽고 분석만 하고 파일을 만들거나 고치지 말라고, 결과는 텍스트로만 반환하라고 지시한다.** 프롬프트는 `doc/dispatch-contract.md` §조사를 넘길 때를 따른다 — 조사 질문과 판단 기준을 주고 "결론 + 근거(`파일:라인`)만, 파일 덤프 금지"를 함께 적는다.

```
## 조사 질문
다음 피드백의 원인과 영향 범위를 찾는다. 파일을 수정하지 말고 결과를 텍스트로만 반환한다.

피드백: {FB-N 원문}
기능 명세: doc/specs/{slug}/02-specification.md
구현 기록: doc/specs/{slug}/04-implementation.md
작업 경로: {변경된 unit마다 bin/wt path <unit> {slug} 출력 — worktree가 없으면 원본 레포 경로(읽기 전용)}

## 판단 기준
1. 관련 코드 — 어느 unit의 어느 파일인가 (`파일:라인`)
2. 원인 — 구현이 명세와 다른가(구현 결함), 명세에 없던 요구인가(요구 변경), 명세 자체가 틀렸는가
3. 영향받는 명세 절 — 반영한다면 고쳐야 할 02-specification.md 절
4. 복잡도 — low / medium / high, unit 간 계약 변경 여부, risk_paths 접촉 여부
5. 권장 처리 — 즉시 수정 / spec 반영 / 보류 / 범위 밖 중 하나와 이유

## 보고
위 다섯 항목의 결론 + 근거만. 파일 덤프 금지.
```

dispatch를 기록한다: `bin/run-log dispatch '{"loop":"feedback","slug":"{slug}","role":"explorer","feedback":"FB-{N}"}'`

### Step 6: 결과 제시와 처리 방향 결정

조사 결과를 보여준다.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FB-{N}: {간단한 제목}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{피드백 원문}

**조사 결과:**
- 관련 코드: {unit · 파일:라인}
- 원인: {구현 결함 | 요구 변경 | 명세 오류} — {설명}
- 영향받는 명세 절: {절 목록 또는 "없음"}
- 복잡도: {low/medium/high} {계약 변경·risk_paths 접촉이면 명시}
- 권장: {처리 방향} — {이유}
```

**AskUserQuestion으로 처리 방향을 받는다.** 권장 옵션 label 끝에 " (추천)"을 붙인다.

```
AskUserQuestion:
  questions:
    - header: "FB-{N}"
      question: "이 피드백을 어떻게 처리할까요?"
      multiSelect: false
      options:
        - label: "즉시 수정"
          description: "명세 범위 안의 구현 결함입니다. /feedback-resolve 가 worktree에서 고치고 /verify 합니다"
        - label: "spec 반영"
          description: "요구사항이 바뀝니다. 명세 Changelog에 반영한 뒤 /plan-decompose 증분으로 task를 만듭니다"
        - label: "보류"
          description: "타당하지만 이번 반복에서는 다루지 않습니다"
        - label: "범위 밖"
          description: "기능 목표와 맞지 않습니다"
```

**"보류" 또는 "범위 밖"이면** 이유를 한 번 더 묻는다.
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

**"즉시 수정"인데 조사 결과가 요구 변경이거나 unit 간 계약 변경을 동반하면** 그 사실을 알리고 "spec 반영"이 맞지 않는지 한 번 더 확인한다. 최종 결정은 사용자가 한다.

### Step 7: 기록

`05-feedback.md` 의 FB-{N} 항목을 결정에 따라 고친다.

**즉시 수정 / spec 반영 — Pending에 남긴다:**
```markdown
### FB-{N}: {간단한 제목}
**Added:** {YYYY-MM-DD HH:MM}
**Status:** pending
**Decision:** {즉시 수정 | spec 반영}
**Unit:** {unit-id 목록}

{피드백 원문}

**Analysis:**
- 관련 코드: {unit · 파일:라인}
- 원인: {구현 결함 | 요구 변경 | 명세 오류}
- 영향받는 명세 절: {절 목록 또는 "없음"}
- 복잡도: {low/medium/high}

```

**보류 / 범위 밖 — Pending에서 빼서 "## Resolved" 로 옮긴다:**
```markdown
### FB-{N}: {간단한 제목}
**Added:** {YYYY-MM-DD HH:MM}
**Resolved:** {YYYY-MM-DD HH:MM}
**Outcome:** {defer | out-of-scope}
**Decision:** {사용자가 고른 이유}

{피드백 원문}

**Analysis:** {조사 결과 한두 줄}

```

저장한 뒤 HTML을 다시 만든다.
```bash
bin/console --mode doc --body doc/specs/{slug}/05-feedback.md --out doc/specs/{slug}/05-feedback.html
```

기록한다: `bin/run-log note '{"loop":"feedback","slug":"{slug}","step":"add","feedback":"FB-{N}","decision":"fix|spec|defer|out-of-scope"}'`

### Step 8: 요약 제시

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FB-{N} 기록 완료 — {즉시 수정 | spec 반영 | 보류 | 범위 밖}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**피드백 파일:** doc/specs/{slug}/05-feedback.md
**HTML:** doc/specs/{slug}/05-feedback.html
**대기 중인 항목:** {Pending 개수}건

{Pending 항목이 있으면:}
다음 단계:
- 피드백이 더 있으면 /feedback 을 다시 실행해주세요 (실행당 1건)
- 모두 기록했으면 /feedback-resolve 로 대기 항목을 처리해주세요
  (즉시 수정 → worktree 수정 + /verify, spec 반영 → 명세 Changelog 갱신 → /plan-decompose 증분 → /execute)

{Pending 항목이 없으면:}
처리할 대기 항목이 없습니다. 피드백이 더 있으면 /feedback 을 다시 실행해주세요.
```

---

## 사용 예

```bash
# 가장 최근 명세 자동 선택, 피드백은 질문으로 받기
/feedback

# 피드백 본문을 바로 전달
/feedback 스크롤을 올려도 새 메시지가 오면 맨 아래로 튑니다

# 명세 경로 명시
/feedback doc/specs/20261016-채팅-스크롤-버그-수정/02-specification.md 새 메시지 알림 배지가 사라지지 않습니다
```

수행 내용:
1. 명세를 찾고 구현 기록(04-implementation.md)이 있는지 확인한다
2. 05-feedback.md를 만들거나 읽고, 피드백 1건을 즉시 저장한다
3. `explorer` 로 원인·영향 범위를 조사한다
4. 처리 방향을 사용자와 정한다
5. 결과를 05-feedback.md(+ HTML)에 기록하고 다음 단계를 안내한다

---

## 참고

- **실행당 1건:** 피드백마다 조사와 결정을 따로 받는다. 여러 건이면 반복 실행한다
- **save-as-you-go:** 조사 전에 원문부터 저장해 유실을 막는다
- **재진입 가능(Re-entrant):** 여러 번 실행해 항목을 쌓는다
- **ID 영구 보존:** FB ID는 해결된 뒤에도 재사용하지 않는다
- **기록만 한다:** 코드 수정·명세 갱신·task 추가는 `/feedback-resolve` 와 `/plan-decompose` 몫이다
