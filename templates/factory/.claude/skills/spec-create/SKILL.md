---
name: spec-create
description: 기능·버그 수정의 종합 기술 명세 문서를 새로 작성할 때 사용한다. 자율 구현이 가능할 만큼 상세한 명세(기본 doc/specs/<slug>/02-specification.md)와 HTML을 만든다. /plan-spec이 내부에서 호출하며, "명세 새로 써줘"처럼 명세 파일을 직접 만들 때도 트리거.
argument-hint: "<task-description> [output-path]"
allowed-tools: Read, Grep, Glob, Write, Edit, Task, Agent, WebSearch, WebFetch, Bash(ls:*), Bash(find:*), Bash(mkdir:*), Bash(bin/console:*), mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# 명세 작성 Skill

## 개요

기능·버그 수정의 종합 명세 문서를 만드는 절차다. 명세에는 자율 구현이 가능할 만큼의 상세가 들어가야 한다.

**시작할 때 알린다:** "spec-create skill로 명세를 작성하겠습니다."

## 필요한 입력

이 skill을 쓰기 전에 다음이 있어야 한다.
1. **Task 설명** — 무엇을 만들거나 고칠지 명확한 설명
2. **출력 경로** — 명세를 저장할 곳 (예: `doc/specs/{slug}/02-specification.md`)
3. **기술 맥락** (선택) — 영향 unit·파일, 의존성, 제약

## 절차

### Phase 1: 사전 읽기 & 맥락 파악

**병렬화 기회:** roster의 `explorer` 에이전트(코드베이스 조사)와 영향 unit의 `<unit>-engineer`(조사 전용 자문)를 동시에 띄운다. 결과는 텍스트로만 반환하게 지시한다 — 파일 생성 금지.

1. 가이드 문서를 훑는다.
   - 팩토리: `doc/architecture.md`(unit 경계·계약 지점·risk_paths), `doc/standards/`, `.claude/rules/`
   - 대상 레포(`CLAUDE.md` units 표의 경로): 개발자 가이드(`developer-guides/`, `docs/`), AI 도구 설정(CLAUDE.md, AGENTS.md), 아키텍처 문서, README
   - 기존 spec(`doc/specs/`) — 확립된 패턴을 따른다

2. 관련 기능/코드를 찾는다.
   - 유사한 구현
   - 잠재적 충돌·중복
   - 현재 라이브러리 버전 (기억이 아니라 파일에서 확인한다)

3. 핵심 컨벤션·패턴·제약을 기록한다.

### Phase 2: 제1원리 문제 분석

해법을 정하기 전에 문제를 검증한다.

**핵심 문제 탐구:**
- 제안된 해법과 분리했을 때 핵심 문제는 무엇인가?
- 이 문제는 왜 존재하는가? 무엇이 이 필요를 만들었는가?
- 근본적으로 무엇을 이루려 하는가?
- 아무것도 만들지 않고 목표를 이룰 수 있는가?

**문제 검증:**
- 사용자가 실제로 겪는 진짜 문제를 푸는가?
- 어떤 가정이 틀렸을 수 있는가?
- 최소 실행 가능 해법은 무엇인가?

**CRITICAL: 핵심 문제가 명확히 정의된 경우에만 진행한다.**

### Phase 3: End-to-End 통합 분석

시스템 전체 영향을 그린다.

- **데이터 흐름**: 사용자 행동 → 처리 → 저장 → 응답까지 추적한다
- **서비스 의존성**: 영향받는 모든 서비스·API·DB, 그리고 영향받는 unit을 식별한다
- **통합 지점**: 기존 기능과 맞닿는 모든 곳, 특히 unit 간 계약 지점(`doc/architecture.md`)을 그린다
- **사용자 여정**: 진입점, 단계별 흐름, 오류 시나리오, 종료점
- **배포**: 마이그레이션 경로, 롤백 전략, 데이터 마이그레이션

### Phase 4: 명세 작성

다음 절을 가진 명세 문서를 만든다. 절 제목은 아래 형식을 그대로 쓴다(다른 skill이 `## Changelog`, `## Open Questions`, `## Validation Feedback` 등을 제목으로 찾는다). 본문은 한국어로 쓴다.

```markdown
# {Title}

**Status:** Draft
**Author:** Claude Code
**Date:** {YYYY-MM-DD}
**Branch:** factory/{slug} (unit별 worktree)
**Units:** {affected-unit-ids}
**Related:** {links to issues/PRs/specs}

---

## Overview
{간단한 설명과 목적}

## Background/Problem Statement
{왜 필요한가, 어떤 문제를 푸는가}

## Goals
- {Goal 1}
- {Goal 2}

## Non-Goals
- {명시적 범위 밖 1}
- {명시적 범위 밖 2}

## Technical Dependencies
- {라이브러리/프레임워크와 버전}
- {관련 문서 링크}

## Detailed Design

### Architecture Changes
{아키텍처 영향 — 영향 unit과 unit 간 계약 변경 여부}

### Implementation Approach
{어떻게 만들 것인가}

### Code Structure
{파일 구성, 새 파일, 수정 파일 — unit별로}

### API Changes
{새/변경 엔드포인트, 요청/응답 형식 — 타입 정의 원문}

### Data Model Changes
{DB 스키마 변경, 새 모델}

## User Experience
{사용자가 이 기능과 어떻게 상호작용하는가}

## Testing Strategy

**성공의 정의(check-first):** 요구사항마다 그것을 실행해서 확인하는 check의 종류를 정한다 — unit · integration · e2e(`doc/feature-map.md` 흐름) · property(순수 함수·계산 로직의 불변식, 평문으로) · differential(migration이면 옛 시스템이 oracle). 이 절은 `/plan-decompose` 가 task별 `**Check:**` 로 옮긴다.

### Unit Tests
{무엇을 테스트하는가, 핵심 시나리오. 그럴듯하지만 틀린 구현을 걸러내는 경계값·오류 경로 포함}

### Integration Tests
{컴포넌트 간 테스트 접근}

### E2E Tests
{필요하면 사용자 여정 테스트}

**테스트 문서화:** 각 테스트에는 왜 존재하는지 설명하는 목적 주석을 단다.
**검증 명령:** 영향 unit마다 `factory.yaml` 의 verify fast·gate 명령(CLAUDE.md units 표)을 통과해야 한다. 표준은 `doc/standards/testing.md`.

## Performance Considerations
{성능 영향과 완화 전략}

## Security Considerations
{보안 영향과 안전장치, risk_paths 접촉 여부}

## Documentation
{만들거나 갱신할 문서 — 팩토리 문서/대상 레포 문서 구분}

## Implementation Phases

### Phase 1: MVP/Core Functionality
- {Task 1}
- {Task 2}

### Phase 2: Enhanced Features (if applicable)
- {Task 3}

### Phase 3: Polish and Optimization (if applicable)
- {Task 4}

## Open Questions
1. {미결 질문 1}
2. {미결 질문 2}

## References
- {관련 이슈, PR, 문서}
- {외부 라이브러리 문서}

## Changelog
<!-- 승인 후 요구사항이 바뀌면 항목을 추가한다. /plan-decompose Incremental mode가 읽는다.
### YYYY-MM-DD HH:MM — {제목}
**Changes:** {바뀐 절}
**New Requirements:**
- {새 요구사항}
-->
```

### Phase 5: 검증 체크포인트

주요 절을 마칠 때마다 확인한다.
- **Problem Statement**: 구체적이고 측정 가능한가?
- **Technical Requirements**: 모든 의존성을 쓸 수 있는가?
- **Implementation Plan**: 기술적으로 타당한가?
- **Testing Strategy**: 모든 요구사항을 테스트할 수 있는가?

### Phase 6: 최종 검증

완료로 표시하기 전에:
1. **완전성 검사**: 모든 절이 의미 있게 채워졌는가
2. **일관성 검사**: 절 사이에 모순이 없는가
3. **구현 가능성 검사**: 이 명세만으로 누군가 구현할 수 있는가
4. **품질 점수**: 명세를 1~10점으로 평가하고, 8점 이상만 받아들인다

## 지침

- 기존 spec과 비슷한 Markdown 형식을 쓴다
- 철저하고 기술적이되 읽기 쉽게 쓴다
- 도움이 되면 코드 예시를 넣는다
- 엣지 케이스와 오류 시나리오를 고려한다
- 기존 프로젝트 패턴과 컨벤션을 참조한다
- 복잡한 흐름은 다이어그램(ASCII art 또는 mermaid)으로 설명한다
- **시간·공수 추정을 넣지 않는다**
- 실행해 보지 않은 명령을 사실처럼 쓰지 않는다(`.claude/rules/work-discipline.md`)

## 출력

1. 필요하면 상위 디렉토리를 만든다: `mkdir -p $(dirname OUTPUT_PATH)`
2. 명세를 주어진 출력 경로(예: `doc/specs/{slug}/02-specification.md`)에 쓴다
3. HTML을 만든다(출력 경로의 확장자만 `.html` 로 바꾼다).
   ```bash
   bin/console --mode doc --body doc/specs/{slug}/02-specification.md --out doc/specs/{slug}/02-specification.html
   ```
4. 두 경로(md, html)를 사용자에게 존댓말로 안내한다
