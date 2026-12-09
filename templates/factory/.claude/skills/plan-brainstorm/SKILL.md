---
name: plan-brainstorm
description: 기능·버그 요청을 구현하기 전에 조사부터 해야 할 때 사용한다. plan loop의 첫 단계로, 코드베이스·대상 unit·외부 해법을 조사해 doc/specs/<slug>/01-brainstorm.md 하나(와 HTML)만 만들고 사용자가 결정할 질문을 뽑는다. "브레인스토밍", "조사부터", "계획 세워줘", /intake 이후 plan 진입 시 트리거.
argument-hint: "<task-brief>"
allowed-tools: Read, Grep, Glob, Write, Task, Agent, WebSearch, WebFetch, Bash(git:*), Bash(ls:*), Bash(find:*), Bash(mkdir:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# Plan · Brainstorm

**Task Brief:** $ARGUMENTS

---

## 핵심 제약 (CRITICAL)

**이 단계는 조사 전용(RESEARCH-ONLY)이다.**

**산출물:** `doc/specs/{slug}/01-brainstorm.md` **단 하나**와, 그것을 렌더한 `doc/specs/{slug}/01-brainstorm.html` 만 만든다.

**금지:**
- 코드 변경 금지 (대상 레포·worktree 모두)
- brainstorm 외 문서 파일 생성 금지
- 예제 파일·스크립트·코드 샘플 파일 생성 금지
- `bin/wt create` 금지 — worktree는 execute 단계에서 만든다

**서브에이전트:** 조사 속도를 위해 병렬로 띄워도 되지만, 다음을 반드시 지시한다.
- 읽고 분석만 한다 — 파일 생성 금지
- 결과는 텍스트로 반환하고, 그 내용을 brainstorm 문서에 반영한다
- 코드베이스 조사는 roster의 `explorer` 에이전트를 쓴다(조사 질문 + 판단 기준을 주고 "결론 + 근거(`파일:라인`)만, 파일 덤프 금지"를 함께 적는다 → `doc/dispatch-contract.md` §조사를 넘길 때)

**모든 조사 결과는 하나의 brainstorm 문서 안에 들어간다.**

---

## 워크플로

버그 수정이든 기능 추가든 코드 변경이 필요한 작업에 대해 빠짐없는 조사를 강제하는 구조화된 절차다. 각 단계를 순서대로 수행한다.

### Step 1: Slug 결정 & 준비

1. `doc/specs/*/00-intake.md` 중 이 요청에 해당하는 intake 문서가 있으면 그 slug를 그대로 쓴다. 없으면 `<오늘 날짜(date +%Y%m%d)>-<task brief의 한글 요약>` 으로 slug를 만든다(규칙: `.claude/rules/work-discipline.md` "spec 디렉토리 이름", 예: `20261016-채팅-스크롤-버그-수정`)
2. 기능 디렉토리를 만든다: `mkdir -p doc/specs/{slug}`
3. 시작을 기록한다: `bin/run-log loop_start '{"loop":"plan","slug":"{slug}","step":"brainstorm"}'`

이 디렉토리에는 이 기능의 생애주기(brainstorm → spec → tasks → implementation → feedback) 문서가 모두 모인다. spec 문서는 팩토리 디렉토리에 두고, 대상 레포 변경은 나중에 `bin/wt create <unit> {slug}` 로 만든 worktree(브랜치 `factory/{slug}`)에서만 일어난다.

### Step 2: Echo & Scope

"Intent & Assumptions" 블록을 쓴다.
- task brief를 1~3문장으로 재진술한다
- 명시적 가정을 나열한다
- 범위 밖(out-of-scope)을 명시해 scope creep을 막는다
- **영향받는 unit**을 지목한다 — `CLAUDE.md` 경계 단위(units) 표와 `doc/architecture.md` 를 기준으로 어느 unit(들)이 바뀌는지, unit 간 계약 지점을 건드리는지 적는다. `00-intake.md` 가 있으면 그 영향 unit·risk_paths 접촉·조사 메모를 그대로 출발점으로 쓴다(다시 조사하지 않는다)

이 블록이 brainstorm 파일의 첫 부분이 된다.

### Step 3: 사전 읽기 & 코드베이스 매핑

**intake 재사용:** `00-intake.md` 의 조사 메모(결론 + `파일:라인`)에 이미 답이 있는 질문은 explorer에게 다시 묻지 않는다. 아래 조사는 intake가 다루지 않은 것(문서·패턴·의존성·외부 해법)만 한다.

**병렬화 기회:** `explorer` 에이전트 여러 개를 동시에 띄운다 — 예: 문서 담당 하나, 관련 코드 담당 하나(unit별로 나눠도 좋다), 의존성 담당 하나. 텍스트로만 반환하게 지시한다.

대상 레포 위치는 `CLAUDE.md` units 표의 경로, unit 간 관계는 `doc/architecture.md` 를 본다.

1. 다음을 훑는다.
   - 팩토리 문서: `doc/architecture.md`, `doc/standards/`, `.claude/rules/`
   - 대상 레포의 개발자 가이드·AI 도구 설정(CLAUDE.md, AGENTS.md, rules)
   - 아키텍처 문서, README
   - 관련 spec: `doc/specs/` (이전 기능의 패턴)

2. task에서 추론한 키워드로 관련 코드를 찾는다.
   - 컴포넌트, hook, 유틸리티
   - 스타일·레이아웃 파일
   - 데이터 접근 패턴
   - feature flag·설정

3. 의존성/맥락 지도를 만든다.
   - 주요 컴포넌트/모듈 (unit + 파일 경로)
   - 공유 의존성 (theme/hooks/utils/stores)
   - 데이터 흐름 (source → transform → render)
   - feature flag/설정
   - 잠재적 영향 범위(blast radius) — risk_paths 접촉 여부 포함(`doc/architecture.md`)

결과는 **Pre-reading Log** 와 **Codebase Map** 절에 기록한다.

### Step 4: 근본 원인 분석 (버그일 때만)

기존 기능의 버그 수정이면:

1. 문제를 재현하거나 기능 동작을 모델링한다 (대상 레포를 수정하지 않는 범위에서)
2. 다음을 기록한다.
   - 재현 단계 (번호 목록)
   - 관찰된 동작 vs 기대 동작
   - 관련 로그·에러 메시지
   - UI 관련이면 스크린샷

3. 근거와 함께 그럴듯한 근본 원인 가설을 세운다.
   - 코드 라인, props/state 문제
   - CSS/레이아웃 규칙
   - 이벤트 핸들러, race condition
   - API·데이터 흐름 문제

4. 가장 유력한 가설을 고르고 이유를 설명한다

**Root Cause Analysis** 절에 기록한다.

### Step 5: 리서치

**병렬화 기회:** 해법 각도별로 웹 검색을 병렬로 수행하거나 리서치용 서브에이전트를 띄운다.

1. 웹 검색으로 이 문제를 다루는 기존 해법·라이브러리·패턴을 찾는다
2. 채택도가 높은 오픈소스 도구(GitHub star 100+ 또는 주간 다운로드 1000+)를 찾는다
3. 어떤 해법이 이 코드베이스(해당 unit의 스택)에 가장 적합한지 따진다
4. 유망한 접근을 장단점과 함께 요약하고 추천안을 낸다

**기억:** 모든 결과는 별도 파일이 아니라 brainstorm 문서에 들어간다.

**Research** 절에 기록한다.

### Step 6: 도메인 전문가 자문

**병렬화 기회:** 관련 전문가 관점을 병렬로 받는다. roster에 해당 unit의 `<unit>-engineer` 가 있으면 조사 전용(파일 수정 금지)으로 자문을 받고, 깊은 위험 검토가 필요하면 `reviewer`/`senior-reviewer` 를 읽기 전용으로 쓴다. 모두 텍스트로만 반환하게 지시한다 — 파일 생성 금지.

라이브러리 문서나 API 레퍼런스용 MCP 서버가 있는지도 확인한다.

전문가가 검토할 것:
- 도메인 특유의 함정·엣지 케이스
- 보안·성능·접근성 영향
- 접근법을 검증할 기술적 질문

**기억:** 에이전트는 텍스트 결과를 반환하고, 그것을 brainstorm 문서에 반영한다.

### Step 7: Clarification

이 brainstorm의 1차 목표는 핵심 결정을 직접 내리는 것이 아니라 **사용자가 정해야 할 질문을 빠짐없이 드러내는 것**이다. 100% 자명하지 않은 선택은 미정 요구사항으로 취급한다.

1. 사용자가 결정해야 할 미정 요구사항·확인 사항 목록을 만든다
2. 각 질문에는 리서치에 근거한 2~4개 선택지와 추천안을 함께 적는다(다음 단계 `/plan-clarify` 의 결정 콘솔이 그대로 쓴다). 구현을 막는 질문은 **[blocking]** 으로 표시한다

### Step 8: brainstorm 문서 작성

`doc/specs/{slug}/01-brainstorm.md` 를 다음 구조로 만든다.

```markdown
# {Task Title}

**Slug:** {slug}
**Author:** Claude Code
**Date:** {current-date}
**Branch:** factory/{slug} (worktree, execute 단계에서 생성)
**Units:** {affected-unit-ids}
**Related:** {links-to-issues/PRs/specs}

---

## 1) 의도와 가정 (Intent & Assumptions)
- **Task brief:** {task description}
- **영향 unit:** {unit-id — 이유, 계약 지점 접촉 여부}
- **가정:** {bulleted list}
- **범위 밖:** {bulleted list}

## 2) 사전 읽기 기록 (Pre-reading Log)
{읽은 파일/문서와 1~2줄 요점}
- `path/to/file`: 요점...

## 3) 코드베이스 지도 (Codebase Map)
- **주요 컴포넌트/모듈:** {unit · 경로 + 역할}
- **공유 의존성:** {theme/hooks/utils/stores}
- **데이터 흐름:** {source → transform → render}
- **Feature flag/설정:** {flags, env, owners}
- **잠재 영향 범위:** {영향 영역, risk_paths 접촉 여부}

## 4) 근본 원인 분석 (Root Cause Analysis)
- **재현 단계:** {numbered list}
- **관찰 vs 기대:** {concise description}
- **근거:** {code refs, logs, CSS/DOM snapshots}
- **원인 가설:** {bulleted, 확신도 포함}
- **결정:** {선택한 가설 + 근거}

## 5) 리서치 (Research)
- **가능한 해법:** {번호 목록, 각 장단점}
- **추천:** {간결한 설명}

## 6) Clarification
- **Clarifications:** {사용자가 결정할 질문 번호 목록 — 선택지·추천안 포함, 막는 질문은 [blocking]}
```

버그가 아니면 4)절은 "해당 없음(기능 추가)"으로 남긴다.

### Step 9: HTML 생성 & 안내

1. HTML은 만들지 않는다 — 사용자가 요청할 때만 `bin/console --mode doc --body doc/specs/{slug}/01-brainstorm.md --out doc/specs/{slug}/01-brainstorm.html`. 결정은 2의 질문(plan-clarify의 결정 콘솔·대화)으로 받는다
2. 사용자에게 md 경로와 Clarification 질문 수를 존댓말로 안내하고, 다음 단계로 `/plan-clarify doc/specs/{slug}/01-brainstorm.md` 를 권한다.

---

## 사용 예

```bash
/plan-brainstorm 메시지가 viewport 높이를 넘을 때 채팅 UI 자동 스크롤 버그 수정
```

전체 워크플로를 수행해 `doc/specs/fix-chat-ui-auto-scroll-bug/01-brainstorm.md` (+ `.html`)를 만들고 작업 탐색을 안내한다.
