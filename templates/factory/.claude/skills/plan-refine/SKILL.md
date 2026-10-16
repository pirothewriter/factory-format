---
name: plan-refine
description: 명세(02-specification.md)를 spec-validate로 검증하고 지적 사항(gap·질문·과잉설계·위험)을 사용자와 하나씩 해결해 명세에 반영할 때 사용한다. "spec 검증", "refine", "명세 보완", decompose 전에 명세가 구현 가능한지 확인하고 싶을 때 트리거. 명세가 Ready가 될 때까지 반복 실행한다.
argument-hint: "[path-to-spec-file]"
allowed-tools: Read, Grep, Glob, Edit, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(find:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Plan · Spec Refine

**Specification (선택):** $ARGUMENTS

---

## 워크플로

명세를 검증한 뒤 이슈·질문·우려를 사용자와 대화로 해결한다. 명세가 구현 준비될 때까지 여러 번 실행한다.

**산출물:** 기존 `doc/specs/{slug}/02-specification.md` 갱신과 `02-specification.html` 재생성만 한다. 다른 파일은 만들지 않는다.

### Step 1: 명세 찾기

**경로가 주어졌으면:** 그 경로를 그대로 쓴다.

**경로가 없으면:** `doc/specs/` 에서 가장 최근에 수정된 `02-specification.md` 를 찾는다.
1. `doc/specs/` 아래 모든 `02-specification.md` 를 검색한다
2. 수정 시각이 가장 최근인 것을 고른다
3. 자동 선택한 파일을 사용자에게 알린다.
   ```
   자동 선택: doc/specs/{slug}/02-specification.md (수정 {time})
   ```

이후 쓸 slug를 경로에서 추출한다.

### Step 2: 기존 미해결 피드백 확인

검증을 돌리기 전에 명세에 "## Validation Feedback" 절이 있고 미해결 항목(`~~` 취소선이 없는 항목)이 남아 있는지 확인한다.

**미해결 항목이 있으면:** 기존 항목으로 Step 4(이슈 해결)로 건너뛴다.

**없으면:** Step 3으로 가서 새로 검증한다.

### Step 3: 검증 실행과 결과 저장

`spec-validate` skill을 **쓰여 있는 그대로** 따라 `doc/specs/{slug}/02-specification.md` 를 분석한다. (spec-validate는 전문가 관점으로 roster의 `reviewer`·`senior-reviewer`·`explorer` 등을 쓴다.)

검증 결과에서 다음을 뽑는다.
- **Critical Gaps** — 구현을 막는 필수 수정 사항
- **Missing Details** — 명확히 해야 할 영역
- **Open Questions** — 명세 안의 미결 결정
- **Overengineering Concerns** — 잘라내거나 단순화할 기능
- **Risk Areas** — 구현상 잠재적 어려움

**검증 결과가 Ready이면:**

"Recommendations" 나 "Missing Details (Minor)" 항목이 있는지 확인한다.

**권고가 전혀 없으면:**
```
명세 준비 완료 ✅

명세가 검증을 통과해 구현 준비가 되었습니다.

다음 단계: /plan-decompose doc/specs/{slug}/02-specification.md
```
(명세가 아직 사용자 승인 전이면 `/plan-spec` Step 7의 승인 절차를 먼저 거치라고 덧붙인다.) 종료한다.

**권고가 있으면 AskUserQuestion으로 제시한다:**

```
명세 준비 완료 ✅ (사소한 권고 {N}개)

구현 가능한 상태지만, 검증에서 선택적 개선 사항이 나왔습니다.
```

권고마다 AskUserQuestion을 쓴다.
```
AskUserQuestion:
  questions:
    - header: "권고 {N}"
      question: "{권고 설명}. 이 개선을 적용할까요?"
      multiSelect: false
      options:
        - label: "적용"
          description: "이 개선으로 명세를 고칩니다"
        - label: "건너뛰기"
          description: "변경 없이 진행합니다"
```

"적용"이면 명세를 고치고 다음 권고로 간다.
"건너뛰기"면 "확인했으나 미적용"으로 기록하고 다음으로 간다.

모든 권고를 처리하면 Step 6(요약)으로 간다.

**조치할 항목이 있으면:** 명세 끝에 "## Validation Feedback" 절을 추가하거나 갱신한다.

```markdown
## Validation Feedback

*{date} /plan-refine 이 생성*

### Critical Gaps
1. {Gap description}
2. {Gap description}

### Missing Details
1. {Detail needed}
2. {Detail needed}

### Open Questions
1. {Question}
2. {Question}

### Overengineering Concerns
1. {Concern} - Recommendation: {recommendation}
2. {Concern} - Recommendation: {recommendation}

### Risk Areas
1. {Risk description}
```

세션이 끊겨도 결과가 사라지지 않도록 저장하는 것이다. 저장 후 HTML을 다시 만든다(Step 5-6 명령).

### Step 4: 이슈 해결 제시

검증의 조치 항목마다 **AskUserQuestion 도구**로 결정을 받는다.

1. 묻기 전에 메시지로 **이슈를 보여준다:**
   ```
   이슈 {current}/{total}: {Category}
   {검증의 이슈 설명}
   ```

2. 이슈 유형에 따라 **AskUserQuestion을 쓴다:**

   **Critical Gaps / Missing Details:**
   ```
   AskUserQuestion:
     questions:
       - header: "Gap {N}/{total}"
         question: "{gap 설명}. 어떻게 처리할까요?"
         multiSelect: false
         options:
           - label: "내용 제공"
             description: "빠진 정보를 제가 알려드리겠습니다"
           - label: "불필요"
             description: "구현에 필요 없는 내용입니다"
           - label: "보류"
             description: "다음 반복에서 다룹니다"
   ```

   **Overengineering Concerns:**
   ```
   AskUserQuestion:
     questions:
       - header: "단순화?"
         question: "{concern}. 권고: {recommendation}. 어떻게 할까요?"
         multiSelect: false
         options:
           - label: "제거 (추천)"
             description: "명세에서 완전히 뺍니다"
           - label: "단순화"
             description: "범위/복잡도를 줄입니다"
           - label: "유지"
             description: "평가에 동의하지 않습니다"
           - label: "보류"
             description: "향후 작업으로 옮깁니다"
   ```

   **Risk Areas:**
   ```
   AskUserQuestion:
     questions:
       - header: "위험"
         question: "{risk 설명}. 어떻게 다룰까요?"
         multiSelect: false
         options:
           - label: "완화책 추가"
             description: "완화 전략을 제가 알려드리겠습니다"
           - label: "위험 수용"
             description: "인지하고 명세에 기록합니다"
           - label: "범위 축소"
             description: "위험한 부분을 잘라냅니다"
   ```

3. **"내용 제공" 이나 "완화책 추가"를 고르면** AskUserQuestion으로 한 번 더 묻거나 텍스트 입력을 요청한다.

4. 이슈마다 **결정을 기록한다**

### Step 5: 명세 갱신

해결한 이슈마다 명세를 고친다.

1. 현재 내용을 얻기 위해 **명세를 다시 읽는다**

2. **결정에 따라 갱신한다:**

   - **빠진 상세 해결:** 새 정보를 알맞은 절에 추가한다
   - **질문 답변:** Open Questions 절을 취소선 형식으로 고친다.
     ```markdown
     ~~1. Original question~~ (RESOLVED)
     **Answer:** 사용자의 결정
     ```
   - **기능 제거:** 관련 절에서 빼고 "Non-Goals" 또는 "Deferred Work" 에 추가한다
   - **위험 완화:** 관련 절에 완화 전략을 추가한다
   - **단순화:** 영향받는 절을 더 단순한 접근으로 고친다
   - **이미 decompose된 명세라면**(`03-tasks.md` 존재) 요구사항을 바꾼 변경은 명세 `## Changelog` 에 `### {YYYY-MM-DD HH:MM} — {제목}` 항목으로 **Changes** 와 **New Requirements** 를 남긴다 — `/plan-decompose` Incremental mode가 이를 읽는다

3. **Validation Feedback 절에서 해결 표시:**

   각 항목을 해결하면 Validation Feedback 절에서 취소선으로 표시한다.
   ```markdown
   ~~1. {Original issue}~~ (RESOLVED)
   **Resolution:** {처리 방법}
   ```

   다음 `/plan-refine` 실행이 어떤 항목을 처리했는지 알 수 있게 하기 위함이다.

4. **갱신마다 저장한다** (save-as-you-go)

5. **갱신마다 확인 메시지를 낸다:**
   ```
   ✅ 반영했습니다: {변경 간단 설명}
   ```

6. **HTML을 다시 만든다** (세션 중 저장할 때마다, 늦어도 세션 끝에 한 번):
   ```bash
   bin/console --mode doc --body doc/specs/{slug}/02-specification.md --out doc/specs/{slug}/02-specification.html
   ```

### Step 6: 요약과 다음 단계

이번 세션의 이슈를 모두 처리하면:

`bin/run-log note '{"loop":"plan","slug":"{slug}","step":"refine","resolved":N}'` 로 기록한 뒤 다음을 보여준다.

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Refine 세션 완료
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**Specification:** doc/specs/{slug}/02-specification.md
**HTML:** doc/specs/{slug}/02-specification.html
**이번 세션 해결:** {count}건

### 변경 사항

1. {변경 1 간단 설명}
2. {변경 2 간단 설명}
...

### 상태

{이슈가 더 남았거나 재검증이 필요하면:}

명세를 고쳤습니다. `/plan-refine` 을 다시 실행해 재검증하고 남은 이슈를 처리해주세요.

{알려진 이슈를 모두 해결했으면:}

확인된 이슈를 모두 처리했습니다. `/plan-refine` 을 한 번 더 실행해 준비 상태를 확인하거나,
명세 승인(`/plan-spec` Step 7) 후 다음으로 진행해주세요.

/plan-decompose doc/specs/{slug}/02-specification.md
```

---

## 사용 예

```bash
# 가장 최근 명세 자동 선택
/plan-refine

# 경로 명시
/plan-refine doc/specs/20261016-채팅-스크롤-버그-수정/02-specification.md
```

수행 내용:
1. 명세 문서를 찾는다
2. 검증을 돌려 이슈를 찾는다
3. 이슈마다 대화로 결정을 받는다
4. 결정에 따라 명세(+ HTML)를 고친다
5. 변경을 요약하고 다음 단계를 권한다

---

## 참고

- **재진입 가능(Re-entrant):** 명세가 준비될 때까지 여러 번 실행한다 — 매 실행이 새 검증 패스다
- **save-as-you-go:** 갱신마다 즉시 저장해 유실을 막는다
- **비파괴적:** 질문을 해결해도 원문은 취소선으로 보존한다
- **사용자 주도:** 모든 결정은 사용자가 내리며, 가정하지 않는다
