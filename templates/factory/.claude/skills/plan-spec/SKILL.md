---
name: plan-spec
description: clarification이 모두 끝난 brainstorm을 기술 명세(02-specification.md)로 바꿀 때 사용한다. spec-create skill로 명세와 HTML을 만들고, plan loop의 사람 승인 지점으로서 decompose 전에 사용자 승인을 받는다. "spec 만들어줘", "명세 작성", plan-clarify 완료 직후 트리거.
argument-hint: "[path-to-brainstorm-doc]"
allowed-tools: Read, Grep, Glob, Write, Edit, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(find:*), Bash(mkdir:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Plan · Brainstorm → Spec

**Brainstorm 문서 (선택):** $ARGUMENTS

---

## 핵심 제약 (CRITICAL)

**산출물:** `doc/specs/{slug}/02-specification.md` **단 하나**와, 그것을 렌더한 `doc/specs/{slug}/02-specification.html` 만 만든다.

**금지:**
- 코드 변경 금지
- 추가 문서 파일 금지
- 예제 파일·스크립트 금지

**서브에이전트:** 쓰는 경우 결과를 텍스트로만 반환하게 지시한다 — 파일 생성 금지.

---

## 워크플로

clarification이 모두 해결된 brainstorm 문서를 기술 명세로 바꾼다. 각 단계를 순서대로 수행한다.

### Step 1: brainstorm 문서 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `01-brainstorm.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `01-brainstorm.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/01-brainstorm.md (수정 {time})
   ```

### Step 2: Clarification 완료 확인

1. brainstorm 문서를 읽는다
2. 6절(Clarification)에 미해결 질문이 있는지 확인한다
3. 미해결 질문이 있으면:
   ```
   ⚠️ brainstorm 문서에 해결되지 않은 질문이 있습니다.

   spec을 만들기 전에 `/plan-clarify` 로 모든 질문을 먼저 해결해주세요.
   ```
   여기서 종료한다.

4. 경로에서 slug를 추출한다(예: `doc/specs/20261016-채팅-스크롤-버그-수정/01-brainstorm.md` → `20261016-채팅-스크롤-버그-수정`)

### Step 3: brainstorm 내용 종합

brainstorm 문서의 핵심 정보를 읽고 종합한다.

1. **의도와 가정** (1절):
   - task brief — 무엇을 왜 만들거나 고치는가
   - 영향 unit
   - 가정
   - 명시적 범위 밖

2. **코드베이스 지도** (3절):
   - 영향받는 주요 컴포넌트/모듈 (unit · 파일 경로)
   - 공유 의존성
   - 데이터 흐름
   - 잠재 영향 범위

3. **근본 원인 분석** (4절, 있으면):
   - 버그 맥락과 선택한 가설

4. **리서치** (5절):
   - 추천 접근
   - 검토한 대안과 장단점

5. **해결된 clarification** (6절):
   - 모든 사용자 결정과 답 (Resolved Decisions 표 포함)

### Step 4: 명세 범위 결정

brainstorm과 해결된 clarification을 바탕으로:

1. **명세 범위를 정한다:**
   - 단일 기능/수정인가, 여러 spec이 필요한가?
   - 먼저 필요한 선행 변경이 있는가?
   - 후속 작업으로 미룰 부분이 있는가?

2. **범위가 불분명하면 AskUserQuestion을 쓴다:**
   ```
   AskUserQuestion:
     questions:
       - header: "범위"
         question: "이 명세의 범위를 어떻게 잡을까요?"
         multiSelect: false
         options:
           - label: "단일 종합 spec (추천)"
             description: "brainstorm의 모든 요구사항을 하나의 spec으로 다룹니다"
           - label: "여러 개의 작은 spec"
             description: "관심사별로 spec을 나눕니다"
           - label: "단계적 접근"
             description: "핵심 MVP 먼저, 고급 기능은 미룹니다"
   ```

3. **명세 계획을 기록한다:**
   ```
   Primary spec: {description}
   Additional specs (if any): {list}
   Deferred work: {list}
   ```

### Step 5: spec 작성 맥락 준비

명세에 필요한 정보를 모은다.

1. **Task 설명** (의도 + 해결된 clarification):
   - 무엇을 만들거나 고칠지 명확한 명령형 진술
   - brainstorm의 "왜" 맥락 포함
   - 리서치의 추천 접근 참조

2. **기술 맥락** (코드베이스 지도):
   - 수정될 unit·파일·컴포넌트 (경로 포함)
   - 데이터 흐름과 의존성, unit 간 계약 지점(`doc/architecture.md`)
   - 잠재 영향 범위, risk_paths 접촉 여부

3. **구현 제약** (clarification + 리서치):
   - 모든 해결된 clarification 결정
   - 리서치에서 나온 아키텍처 선택
   - 범위 밖 항목

4. **Acceptance criteria** (brainstorm에서 추론):
   - 사용자에게 보이는 결과
   - 기술 요구사항
   - 회귀 방지 요구사항 (해당 unit의 verify 명령 통과 포함)
   - 기준마다 **실행 가능한 check 종류**(unit·integration·e2e·property·differential) — 실행할 수 없는 기준은 다시 쓴다
   - 사용자에게 보이는 기능을 바꾸면 `doc/feature-map.md` 에 그 흐름 행(도달 경로·selector/API·기대 결과·주의점)을 추가하거나 고친다 — e2e check와 `app-drive` 가 이 지도를 따른다
   - intake 유형이 `migration` 이면 `## Differential` 절이 필수다(옛 시스템 = oracle, 입력 원천, 정규화 규칙, 승인 차이 목록 `doc/specs/{slug}/differential.md`, 마지막 task로 옛 시스템 제거)

### Step 6: spec-create skill로 명세 작성

1. **필요하면 출력 디렉토리를 만든다:**
   ```bash
   mkdir -p doc/specs/{slug}
   ```

2. `spec-create` skill을 **쓰여 있는 그대로** 따라 명세를 만든다.

   skill에 넘길 것:
   - Step 5의 task 설명, 기술 맥락, 제약, acceptance criteria
   - 출력 경로: `doc/specs/{slug}/02-specification.md`

3. **명세 파일이 생성되었는지 확인한다:** `doc/specs/{slug}/02-specification.md`

4. **HTML을 만든다** (spec-create가 이미 만들었으면 생략):
   ```bash
   bin/console --mode doc --body doc/specs/{slug}/02-specification.md --out doc/specs/{slug}/02-specification.html
   ```

### Step 7: 요약 & 사람 승인 (lit)

spec 확정은 **plan loop의 사람 승인 지점**이다(항상 lit — `.claude/rules/loops.md`). 승인 없이 decompose로 넘어가지 않는다.

**결정을 이미 받았으면 승인 질문을 생략한다:** brainstorm의 Resolved Decisions 표에 사람이 정한 결정이 있으면(plan-clarify를 거쳤으면) 방향은 이미 사람이 정한 것이다. 1의 요약만 보여주고(제목은 "명세 작성 완료 ✅") 2를 건너뛰어 `bin/run-log note '{"loop":"plan","slug":"{slug}","step":"spec-approval","result":"skipped-decided"}'` 를 남긴 뒤 4의 **승인** 분기로 간다. 세부 승인은 plan loop의 검증 설계 승인(V0)에서 받는다. 사용자가 요약을 보고 멈추거나 고치라고 하면 그 말을 따른다.

1. 다음 요약을 존댓말로 보여준다.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
명세 작성 완료 ✅ — 승인이 필요합니다
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Feature:** {slug}
**Brainstorm:** doc/specs/{slug}/01-brainstorm.md
**Specification:** doc/specs/{slug}/02-specification.md
**HTML:** doc/specs/{slug}/02-specification.html
**영향 unit:** {unit-ids}

### 명세 내용

1. {핵심 기능/수정}
2. {선택한 기술 접근}
3. {구현 범위}

### 반영한 결정

{해결된 clarification과 답 목록}

### 미룬 작업 (있으면)

{brainstorm 중 명시적으로 미룬 항목}
```

2. AskUserQuestion으로 승인을 받는다.
   ```
   AskUserQuestion:
     questions:
       - header: "spec 승인"
         question: "02-specification.html을 검토하셨나요? 이 명세로 task 분해(decompose)를 진행할까요?"
         multiSelect: false
         options:
           - label: "승인 — decompose 진행"
             description: "/plan-decompose로 03-tasks.md를 만듭니다"
           - label: "검증 먼저"
             description: "/plan-refine으로 spec-validate 검증과 보완을 먼저 합니다"
           - label: "수정 요청"
             description: "고칠 점을 말씀해주시면 명세를 고친 뒤 다시 승인을 받습니다"
   ```
3. 결과를 기록한다: `bin/run-log note '{"loop":"plan","slug":"{slug}","step":"spec-approval","result":"approved|refine|revise"}'`
4. 분기:
   - **승인:** `/plan-decompose doc/specs/{slug}/02-specification.md` 로 진행한다
   - **검증 먼저:** `/plan-refine doc/specs/{slug}/02-specification.md` 로 진행하고, 끝나면 다시 승인을 받는다
   - **수정 요청:** 명세를 고치고 HTML을 다시 만든 뒤 2번부터 반복한다

이후 흐름: `/plan-decompose` → `/execute` → `/verify`.

---

## 사용 예

```bash
# 가장 최근 brainstorm 자동 선택
/plan-spec

# 경로 명시
/plan-spec doc/specs/20261016-채팅-스크롤-버그-수정/01-brainstorm.md
```

수행 내용:
1. 완료된 brainstorm 문서를 찾는다
2. 모든 clarification이 해결되었는지 확인한다
3. brainstorm 내용을 종합한다
4. `spec-create` skill로 명세(+ HTML)를 만든다
5. 요약을 보여주고 decompose 전에 사용자 승인을 받는다(plan-clarify로 결정을 받았으면 생략)

---

## 참고

- **clarification 완료 필수:** 미해결 질문이 있으면 진행하지 않는다
- **맥락 보존:** brainstorm의 모든 조사와 결정이 spec으로 흘러간다
- **일관된 출력 경로:** `doc/specs/{slug}/02-specification.md` (+ `.html`)
- **승인 gate:** spec 승인은 plan loop의 lit 지점이다 — 승인 전에는 decompose·execute로 넘어가지 않는다. plan-clarify로 결정을 받은 경우는 생략하고 검증 설계 승인(V0)이 그 역할을 한다
