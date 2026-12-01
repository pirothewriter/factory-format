---
name: spec-validate
description: 명세 문서가 자율 구현에 충분히 상세한지 판정하고 과잉설계(YAGNI)를 찾아낼 때 사용한다. decompose 전 명세 검증, /plan-refine 내부 호출, "spec 검증해줘", "이 명세로 구현 가능해?" 에 트리거. 검증 보고서를 텍스트로 반환하며 파일은 만들지 않는다.
argument-hint: "<path-to-spec-file>"
allowed-tools: Read, Grep, Glob, Task, Agent, mcp__*
---
<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) — see THIRD_PARTY_NOTICES.md -->

# 명세 검증 Skill

## 개요

명세 문서가 성공적인 자율 구현에 충분한 상세를 담고 있는지 판정하고, 동시에 과잉설계와 비본질적 복잡성을 찾아낸다.

**시작할 때 알린다:** "spec-validate skill로 명세를 분석하겠습니다."

**산출물:** 검증 보고서를 **텍스트로만** 반환한다. 파일을 만들거나 명세를 고치지 않는다 — 보고서를 명세에 영속화하고 `bin/console --mode doc` 으로 HTML을 갱신하는 것은 호출자(`/plan-refine`)의 몫이다.

## 필요한 입력

- **명세 경로** — 검증할 명세 파일 경로

## 절차

### Phase 1: 명세 읽기와 구조 파악

명세 문서를 읽고 구조를 파악한다. 헤더의 `**Units:**` 필드와 Detailed Design에서 영향 unit을 확인하고, `doc/architecture.md` 에서 해당 unit의 경계 규칙·계약 지점·risk_paths를 읽는다.

### Phase 2: 전문가 자문

**병렬화 기회:** roster의 역할로 관점을 나눠 병렬로 띄운다. 모두 읽기 전용, 분석 결과를 텍스트로만 반환하게 지시한다.
- `reviewer` — 구현 가능성·완전성·테스트 전략 검토
- `senior-reviewer` — risk_paths를 건드리거나 unit 간 계약을 바꾸는 명세의 아키텍처·보안 위험 검토(해당할 때만)
- `explorer` — 명세의 주장(기존 코드·버전·경로)이 실제 코드와 맞는지 사실 확인. "결론 + 근거(`파일:라인`)만, 파일 덤프 금지"
- 영향 unit의 `<unit>-engineer` — 스택 특유의 함정 자문(조사 전용, 수정 금지)

명세의 도메인을 전문가 지식에 맞춰 철저히 검증한다.

### Phase 3: 세 가지 근본 측면 평가

#### 1. WHY — 의도와 목적
- Background/Problem Statement의 명확성
- Goals와 Non-Goals 정의
- 사용자 가치/이점 설명
- 대안 대비 정당성
- 성공 기준

#### 2. WHAT — 범위와 요구사항
- 기능 정의
- 기대 산출물
- API 계약과 인터페이스 (unit 간 계약은 타입 정의 원문이 있는가)
- 데이터 모델과 구조
- 통합 요구사항 (외부 시스템, 인증, 프로토콜)
- 성능 요구사항
- 보안 요구사항

#### 3. HOW — 구현 상세
- 아키텍처와 설계 패턴
- 구현 phase/로드맵 — 여러 레이어·unit을 지나는 기능이면 **첫 단계가 끝에서 끝까지 이어지는 최소 경로(walking skeleton)** 인가. 레이어별로 완성한 뒤 마지막에 잇는 로드맵이면 Critical Gap으로 지적한다
- 기술적 접근 (핵심 로직, 함수, 실행 흐름)
- 오류 처리 (실패 모드, 복구, 엣지 케이스)
- 플랫폼 고려 (크로스 플랫폼, 의존성)
- 자원 관리 (제약, 한도, 정리)
- 테스트 전략 (목적 문서화, 의미 있는 테스트, 엣지 케이스, unit verify 명령)
- 배포 고려

### Phase 4: 추가 품질 점검

**완전성 평가:**
- 빠진 핵심 절
- 미결 결정
- 열린 질문

**명확성 평가:**
- 모호한 진술
- 암묵적 전제 지식
- 불일치

**과잉설계 평가:**
- 핵심 사용자 요구와 맞지 않는 기능
- 섣부른 최적화
- 불필요한 복잡성 패턴

### Phase 5: 과잉설계 탐지

**핵심 가치 정렬 분석:**
- 이 기능은 실제적이고 당장의 문제를 푸는가?
- 복잡성을 정당화할 만큼 자주 쓰이는가?
- 더 단순한 해법이 80%의 사용 사례에 통하는가?

**YAGNI 원칙 (You Aren't Gonna Need It):**
기능을 적극적으로 잘라낸다.
- 필요한지 확신이 없으면 → 자른다
- "미래의 유연성"을 위한 것이면 → 자른다
- 사용자 20%만 필요하면 → 자른다
- 복잡성을 조금이라도 더하면 → 의심하고, 아마 자른다

**흔한 과잉설계 패턴:**

1. **섣부른 최적화 (Premature Optimization)**
   - 거의 접근하지 않는 데이터의 캐싱
   - 벤치마크 없는 성능 최적화
   - 작은 데이터셋에 복잡한 알고리즘

2. **기능 비대화 (Feature Creep)**
   - "있으면 좋은" 기능 (자른다)
   - 일어날 법하지 않은 엣지 케이스 처리 (자른다)
   - 같은 일을 하는 여러 방법 (하나만 남긴다)

3. **과잉 추상화 (Over-abstraction)**
   - 특정 문제에 대한 범용 해법
   - 너무 많은 설정 옵션
   - 불필요한 플러그인/확장 시스템

4. **인프라 오버헤드 (Infrastructure Overhead)**
   - 단순한 도구에 복잡한 빌드 파이프라인
   - 내부 도구에 여러 배포 환경

5. **테스트 극단주의 (Testing Extremism)**
   - 100% 커버리지 요구
   - 구현 상세를 테스트
   - 모든 것을 mock

### Phase 6: 출력 생성

구조화된 분석 보고서를 만든다. 섹션 제목은 아래 그대로 쓴다(`/plan-refine` 이 이 제목으로 항목을 파싱한다). 본문은 한국어로 쓴다.

```markdown
## Specification Validation Report

**Spec:** {path}
**Status:** Ready / Ready (with recommendations) / Not Ready
**Date:** {YYYY-MM-DD}

---

### Summary
{전반적 준비도 평가와 간단한 설명}

### Critical Gaps
{구현을 막는 필수 수정 사항}
1. {Gap 1}
2. {Gap 2}

### Missing Details
{명확히 해야 할 구체 영역}
1. {Detail 1}
2. {Detail 2}

### Open Questions
{명세 안의 미결 결정}
1. {Question 1}
2. {Question 2}

### Risk Areas
{구현상 잠재적 어려움}
1. {Risk 1}
2. {Risk 2}

### Overengineering Analysis

**제거할 비핵심 기능:**
- {Feature 1} - 이유: {왜 잘라야 하는가}
- {Feature 2} - 이유: {왜 잘라야 하는가}

**단순화 제안:**
- {Simplification 1}
- {Simplification 2}

**필수 범위 (최소 실행 가능):**
- {Core item 1}
- {Core item 2}

### Recommendations
{명세를 개선할 다음 단계}
1. {Recommendation 1}
2. {Recommendation 2}
```

## 결과 해석

- **Ready**: 명세가 decompose로 진행할 수 있다
- **Ready (with recommendations)**: 사소한 개선 제안이 있으나 막지는 않는다
- **Not Ready**: 진행 전에 Critical gap을 해결해야 한다

## 과잉설계 탐지 예시

**불필요한 캐싱:**
- 명세: "Redis로 사용자 설정을 캐싱한다"
- 분석: 사용자 설정은 세션당 한 번 접근한다
- 권고: MVP에는 메모리 저장소나 localStorage를 쓴다

**섣부른 엣지 케이스:**
- 명세: "동시 접속 10,000+ 처리"
- 분석: 예상 사용량은 동시 사용자 100명 미만이다
- 권고: 완전히 잘라낸다 — 규모 문제가 생기면 그때 대응한다

**과잉 추상화된 아키텍처:**
- 명세: "커스텀 validator용 플러그인 시스템"
- 분석: validator는 3개뿐이고 모두 미리 알려져 있다
- 권고: validator를 직접 구현하고 플러그인 시스템은 만들지 않는다

**기능 비대화:**
- 명세: "내보내기 형식 5종 지원 (JSON, CSV, XML, YAML, TOML)"
- 분석: 사용자 95%가 JSON만 필요하다
- 권고: JSON을 제외한 형식을 모두 자른다 — YAGNI
