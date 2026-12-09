---
name: plan-clarify
description: brainstorm 문서(01-brainstorm.md)의 Clarification 질문을 사용자와 해결할 때 사용한다. HTML 결정 콘솔(01-decisions.html) 또는 대화로 하나씩 묻는 방식 중 사용자가 고르게 하고, 답을 brainstorm에 반영한다. "질문 정리", "결정하자", "clarify", plan-brainstorm 직후, 결정 콘솔에서 복사한 "[결정 확정]" 프롬프트가 붙여넣어졌을 때 트리거.
argument-hint: "[path-to-brainstorm-doc]"
allowed-tools: Read, Grep, Glob, Write, Edit, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(find:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Plan · Clarify

**Brainstorm 문서 (선택):** $ARGUMENTS

---

## 워크플로

brainstorm 문서의 clarification 질문을 사용자와 해결하고, 답으로 인해 새 질문이 생겼는지 평가한다. 각 단계를 순서대로 수행한다.

**붙여넣은 결정 프롬프트로 진입한 경우:** 사용자 메시지가 `[결정 확정] {slug}` 로 시작하면(결정 콘솔에서 복사한 프롬프트) Step 1~4를 건너뛰고 해당 slug의 brainstorm을 읽은 뒤 바로 **Step 5**로 간다.

### Step 1: brainstorm 문서 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `01-brainstorm.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `01-brainstorm.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/01-brainstorm.md (수정 {time})
   ```

### Step 2: slug 추출 & 문서 읽기

1. 경로에서 slug를 추출한다(예: `doc/specs/20261016-채팅-스크롤-버그-수정/01-brainstorm.md` → `20261016-채팅-스크롤-버그-수정`)
2. brainstorm 문서를 읽는다
3. 핵심 맥락을 뽑는다.
   - **의도와 가정** (1절) — task brief, 영향 unit, 가정, 범위 밖
   - **코드베이스 지도** (3절) — 영향받는 컴포넌트/모듈
   - **리서치** (5절) — 가능한 해법과 추천
   - **Clarification** (6절) — 사용자 입력이 필요한 질문

### Step 3: 미해결 질문 추출

6절의 질문을 검토한다. **이미 답한 질문은 건너뛴다**("**Answer:**" 가 있거나 `~~` 취소선 처리된 것).

미해결 질문마다 다음을 정리한다: 질문, 맥락(근거·리서치 요약), 2~4개 구체 선택지(각 설명), 추천안, 구현을 막는지(blocking) 여부.

미해결 질문이 없으면 Step 6으로 간다.

### Step 4: 진행 방식 선택

AskUserQuestion으로 방식을 고르게 한다.

```
AskUserQuestion:
  questions:
    - header: "진행 방식"
      question: "미해결 질문 {N}개를 어떻게 결정하시겠어요?"
      multiSelect: false
      options:
        - label: "HTML 결정 콘솔 (추천)"
          description: "01-decisions.html에서 한 화면으로 보고 고른 뒤 프롬프트를 복사해 붙여넣습니다"
        - label: "대화로 하나씩"
          description: "질문을 하나씩 이 대화에서 묻고 답합니다"
```

#### 4-A. HTML 결정 콘솔

1. 콘솔 데이터 JSON `doc/specs/{slug}/01-decisions.json` 을 쓴다. 형식은 `.factory/schemas/decisions.schema.json` 의 `$defs.console` 을 따른다(추가 키 금지 — 스키마가 `additionalProperties: false`).
   ```json
   {
     "runId": "{slug}",
     "title": "{Task Title} — 결정",
     "mode": "decide",
     "promptHeader": "[결정 확정] {slug}",
     "promptIntro": "아래 결정을 doc/specs/{slug}/01-brainstorm.md 의 §6 Clarification에 반영하고(취소선 + Answer, Resolved Decisions 표 갱신) /plan-clarify 절차를 이어서 진행해주세요.",
     "actions": ["prompt", "json", "download"],
     "groups": [
       {
         "id": "blocking",
         "title": "구현을 막는 결정",
         "items": [
           {
             "id": "q1",
             "title": "{짧은 제목}",
             "type": "single",
             "core": true,
             "q": "{질문 원문}",
             "context_md": "{근거·리서치 요약 (markdown)}",
             "options": [
               {"label": "{선택지 A}", "desc": "{설명}", "recommended": true},
               {"label": "{선택지 B}", "desc": "{설명}"}
             ],
             "custom": true
           }
         ]
       },
       {"id": "other", "title": "그 밖의 결정", "items": []}
     ]
   }
   ```
   - item `id` 는 6절 질문 번호와 대응시킨다(`q1`, `q2`, … 후속 질문은 `f1`, `f2`, …) — 반영할 때 매칭에 쓴다
   - 복수 선택이 자연스러운 질문만 `"type": "multi"`, 나머지는 `"single"`
   - blocking 질문은 `"core": true`, 추천 선택지는 정확히 하나 `"recommended": true`
   - 비어 있는 group은 넣지 않는다
2. 콘솔 HTML을 만든다.
   ```bash
   bin/console --mode decide --data doc/specs/{slug}/01-decisions.json --body doc/specs/{slug}/01-brainstorm.md --out doc/specs/{slug}/01-decisions.html
   ```
   스키마 검증 오류가 나면 JSON을 고쳐 다시 실행한다.
3. 사용자에게 존댓말로 안내하고 **멈춘다**.
   ```
   결정 콘솔을 만들었습니다: doc/specs/{slug}/01-decisions.html
   브라우저에서 열어 결정을 고른 뒤 "프롬프트 복사"로 복사한 내용을 이 대화에 붙여넣어주세요.
   ```
   붙여넣은 프롬프트가 오면 Step 5로 간다.

#### 4-B. 대화로 하나씩

미해결 질문마다 **AskUserQuestion 도구**로 하나씩 묻는다.

1. **질문 구성:**
   - `header`: 짧은 라벨(예: "질문 1/5")
   - `question`: 맥락을 포함한 질문
   - `options`: 리서치에 근거한 2~4개 구체 선택지
     - 추천 선택지를 맨 앞에 두고 "(추천)" 을 붙인다
     - 각 선택지는 `label` 과 `description` 을 가진다
   - 사용자는 언제나 "Other" 로 직접 입력할 수 있다

2. **예시:**
   ```
   AskUserQuestion:
     questions:
       - header: "질문 1/3"
         question: "상태 관리 방식은? 리서치 결과 Redux와 Zustand가 유력합니다."
         multiSelect: false
         options:
           - label: "Redux (추천)"
             description: "팀이 익숙하고 DevTools 지원이 좋습니다"
           - label: "Zustand"
             description: "API가 단순하고 보일러플레이트가 적습니다"
           - label: "React Context"
             description: "새 의존성이 없지만 복잡한 상태에는 한계가 있습니다"
   ```

3. **답을 받으면 즉시 Step 5의 형식으로 brainstorm 문서를 갱신하고 저장한 뒤** 다음 질문으로 넘어간다(save-as-you-go).

모든 질문을 처리하면 Step 6으로 간다.

### Step 5: 답 반영

출처가 붙여넣은 프롬프트든 AskUserQuestion이든 같은 방식으로 brainstorm 문서를 갱신한다.

1. 6절 질문마다 원 질문을 취소선으로 보존하고 "(RESOLVED)" 와 답을 단다.
   ```markdown
   1. ~~어떤 상태 관리 방식을 쓸까?~~ (RESOLVED)
      **Answer:** Redux — 팀 숙련도와 DevTools 지원
   ```
   붙여넣은 프롬프트의 item `id` 로 질문을 매칭한다. 사용자가 직접 입력(custom)한 답은 원문 그대로 적는다. 프롬프트에 답이 없는 질문은 미해결로 남긴다.
2. 6절 끝에 **Resolved Decisions** 표를 만들거나 갱신한다.
   ```markdown
   ### Resolved Decisions

   | # | 결정 | 답 | 방식 | 일자 |
   |---|---|---|---|---|
   | q1 | 상태 관리 방식 | Redux | 결정 콘솔 | 2026-01-01 |
   ```
   방식은 `결정 콘솔` 또는 `대화` 로 적는다.
3. `01-brainstorm.html` 이 이미 있을 때만 다시 만든다(`bin/console --mode doc --body doc/specs/{slug}/01-brainstorm.md --out doc/specs/{slug}/01-brainstorm.html`)
4. 기록한다: `bin/run-log note '{"loop":"plan","slug":"{slug}","step":"clarify","resolved":N}'`

### Step 6: 추가 clarification 평가

기존 질문에 모두 답하면 brainstorm 문서를 다시 읽고 답들을 종합적으로 분석한다.

**전문가 자문:** 결론을 내기 전에 쓸 수 있는 전문가 관점을 확인한다 — 영향 unit의 `<unit>-engineer`(조사 전용), 위험이 크면 `reviewer`/`senior-reviewer`, 코드 확인이 필요하면 `explorer`, 그 밖에 사용 가능한 skill·MCP 서버. **여러 개가 해당하면 병렬로 띄운다.** 모두 읽기 전용·텍스트 반환으로 지시한다. 사용자의 답을 고려하면 처음엔 보이지 않던 질문이나 우려가 드러날 수 있다.

답이 새 질문을 낳았는지 검토한다.
- 답이 의존성이나 선행 조건을 드러내는가?
- 답끼리 모순·충돌하는가?
- 답이 새 결정 분기를 여는가? (예: "라이브러리 X 사용" → "어느 버전?")
- 답이 범위 변경(영향 unit 추가 포함)을 함축해 확인이 필요한가?
- 답들의 조합이 통합 문제를 드러내는가?

**추가 clarification이 필요하면:**

1. 새 질문마다 명확하고 구체적인 질문을 만든다(선택지·추천안 포함)
2. 6절에 후속 질문 구분선을 두고 추가한다
3. `01-brainstorm.html` 을 다시 만든다
4. 사용자에게 안내한다.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
추가 확인이 필요합니다
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

답변을 바탕으로 추가 질문이 생겼습니다.

{새 질문 간단 목록}

brainstorm 문서에 질문을 추가했습니다.

**다음 단계:** `/plan-clarify {path}` 를 다시 실행해 후속 질문을 해결해주세요.
```

**추가 clarification이 필요 없으면:**

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Clarification 완료 ✅
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

모든 질문이 해결되었습니다.

**결정 요약:**
{해결한 질문과 답 목록}

**Brainstorm 문서:** doc/specs/{slug}/01-brainstorm.md (HTML: doc/specs/{slug}/01-brainstorm.html)

**다음 단계:** spec 작성 준비가 끝났습니다.
`/plan-spec doc/specs/{slug}/01-brainstorm.md` 를 실행해주세요.
```

---

## 사용 예

```bash
# 가장 최근 brainstorm 자동 선택
/plan-clarify

# 경로 명시
/plan-clarify doc/specs/20261016-채팅-스크롤-버그-수정/01-brainstorm.md
```

수행 내용:
1. brainstorm 문서를 찾는다(경로가 없으면 자동 선택)
2. 결정 콘솔 HTML 또는 대화 중 방식을 고르게 한다
3. 답을 문서에 바로 기록하고 Resolved Decisions 표와 HTML을 갱신한다
4. 답으로 인해 새 질문이 생겼는지 평가한다
5. 다시 clarify를 권하거나 spec 작성 준비 완료를 알린다

---

## 참고

- **반복 전제:** 답이 새 질문을 낳으면 여러 번 실행할 수 있다
- **save-as-you-go:** 답마다 즉시 저장해 유실을 막는다
- **재진입 가능(Re-entrant):** 여러 번 실행해도 안전하다. 이미 답한 질문은 건너뛴다. `01-decisions.json` 은 실행할 때마다 미해결 질문만으로 다시 쓴다
- **산출물:** `01-brainstorm.md`(갱신) + `01-brainstorm.html`, 콘솔 경로를 택하면 `01-decisions.json` + `01-decisions.html`
