# 에이전트 검증 루프 개선 (Agentic Verification 반영)

**Slug:** agentic-verification-loop
**Author:** Claude Code
**Date:** 2026-10-15
**Branch:** preflight/agentic-verification-loop
**Status:** Brainstorm — 결정 확정 (2026-10-15)
**Related:** [Addy Osmani, *Agentic Verification*](https://addyo.substack.com/p/agentic-verification), `doc/specs/software-factory-bootstrapper/`

---

## 1) Intent & Assumptions

- **Task brief:** 생성되는 팩토리의 verify·execute·plan·feedback loop를 *Agentic Verification* 글의 원칙에 맞게 개선합니다. 원칙은 다섯 가지입니다.
  - 검증 기준(check)을 코드보다 먼저 정의합니다.
  - 테스트는 빠르고, 결정적이고, 출력을 읽기 쉬워야 합니다.
  - 생성된 테스트가 정말 실패할 수 있는지 확인합니다.
  - 사람은 diff 대신 증거를 검토합니다.
  - 실수에서 얻은 교훈을 테스트·규칙·hook으로 남깁니다.
- **Assumptions:**
  - 개선 대상은 시드의 `templates/factory/`와 bootstrap 분석·스캔입니다. 이미 생성된 팩토리에는 전파하지 않습니다(기존 결정 유지).
  - 판정 cascade(L0→L1→L2→L3→사람)의 골격은 유지합니다. 각 단계에 넣는 입력과 L0의 내용을 바꿉니다.
  - 강제 수단은 기존 결정처럼 지시(skill·rule)와 래퍼 스크립트(`bin/*`)입니다. hook 강제는 선택 사항으로 둡니다.
  - 대상 레포의 테스트 인프라를 팩토리가 직접 고치지 않습니다. 개선은 제안이나 task 형태로만 합니다.
- **Out of scope:**
  - 형식 검증(Lean·TLA+): 메모로만 남깁니다.
  - 실서비스 트래픽 샘플링 인프라.
  - 대상 레포 CI 설정 변경.
  - mutation testing 도구의 정식 통합: 결정 D4에서 범위를 정합니다.

## 2) Pre-reading Log

- **글 요지:**
  - 병목은 코드 작성이 아니라 "맞다는 것을 아는 것"입니다.
  - 모델을 개선하는 것보다 피드백 루프를 개선하는 편이 낫습니다.
  - 사람은 줄 단위 리뷰가 아니라, 에이전트가 스스로 돌릴 수 있는 루프와 성공 기준을 만듭니다.
- **테스트 스펙트럼:**
  - E2E: 하나만 고른다면 E2E입니다. 에이전트가 속이기 어렵고 "완료"의 정의가 됩니다.
  - property: 예시 테스트는 "무엇이 일어나야 하는지"를, property는 "무엇이 절대 일어나면 안 되는지"를 말합니다. 대표 유형은 round-trip, invariant, idempotency, equivalence입니다.
  - differential: 마이그레이션에서는 옛 시스템이 oracle입니다. 차이를 정규화하고, 승인된 변경은 사유와 함께 목록으로 관리하고, 끝나면 옛 시스템을 제거합니다.
- **루프 품질:**
  - retry-as-fix: flaky 테스트가 있으면 에이전트가 고치지 않고 재시도하는 법을 배웁니다.
  - 느린 스위트: 변경을 몰아서 돌리게 되고, 실패 원인을 특정하기 어려워집니다.
  - 좋은 루프의 조건: 빠름, 결정적(시드·시계·네트워크 고정), flaky는 격리, 짧은 출력(실패만), 단계별 실행(fast → gate).
- **보조 관행:**
  - 성공 기준을 먼저 다시 말하게 합니다.
  - 리뷰어는 새 컨텍스트에서 시작합니다.
  - 생성된 테스트가 그럴듯한 오답을 구별하는지 의심합니다.
  - feature map: 사용자 관점의 기능 지도로, 도달 방법·selector·주의점을 담습니다.
  - 실행 중인 앱을 조작하고 관찰하는 skill이나 CLI를 둡니다.
- **댓글:**
  - E2E UI가 성공으로 보여도 API는 실패했을 수 있습니다. 흐름과 API·런타임 증거를 함께 연결해야 합니다.
  - 사람은 무시할 flaky 테스트를 알지만 에이전트는 모릅니다.
- **현재 시드 구현:**
  - `templates/factory/.claude/skills/verify/SKILL.md.j2`
    - L0에서 unit의 verify 명령(build/test/lint/typecheck)을 모두 실행하고, 출력 원문 꼬리를 보관합니다.
    - L1은 `task-done`·`scope-drift`를 판정하는데, 입력은 체크리스트와 테스트 결과의 **텍스트 요약**입니다.
  - `templates/factory/.claude/skills/execute/SKILL.md.j2`: engineer에게 dispatch → verify를 반복합니다. 테스트를 먼저 쓰는 단계는 없습니다.
  - `schemas/factory.schema.json` `units[].verify`: `build|test|lint|typecheck` 네 키뿐입니다. 단계(fast/gate), E2E, 실행(run) 명령이 없습니다.
  - `lib/factory_bootstrap/detectors/*`: 테스트 러너는 감지하지만, E2E·property 도구(playwright, fast-check, hypothesis, jqwik)는 감지하지 않습니다.
  - `templates/factory/.claude/skills/ci-triage/SKILL.md.j2`: flaky를 분류해 보고만 합니다. 격리 목록은 없습니다.
  - `feedback` / `feedback-resolve`: 리뷰 지적을 처리합니다. 교훈을 테스트·규칙으로 남기는 단계는 없습니다.

## 3) Codebase Map

- **Primary modules:**
  - skills: `verify`, `execute`, `plan-decompose`, `plan-spec`, `feedback-resolve`, `pr`
  - rule: `judge-cascade.md.j2`
  - wrappers: `bin/judge`, 신규 `bin/verify`(가칭)
- **Shared:**
  - `factory.yaml` 스키마(`units[].verify` 확장, `verification.*` 신설)
  - `compose.py`(기본값과 검증)
  - `scan` detectors(테스트 도구 감지)
  - `analyze` 프롬프트(feature map·run 명령 제안)
  - `models.LOOP_DEFAULTS`
- **Data flow:**
  - bootstrap에서 scan과 analyze가 verify 단계 명령, run 명령, feature map 초안을 제안합니다.
  - 결정 콘솔에서 사용자가 확정합니다.
  - plan-decompose가 task마다 **실행 가능한 check**를 정의합니다.
  - execute는 check를 먼저 만들고(red), 그다음 구현합니다(green).
  - `bin/verify`가 fast/gate를 실행하고, red-check와 flaky 판별을 거쳐 증거 JSON을 만듭니다.
  - L1 판정에는 그 증거 JSON을 입력합니다.
  - `05-evidence.html`이 PR 본문에 들어갑니다.
  - 실패에서 얻은 교훈은 feedback이 테스트·rule·hook으로 고정합니다.
- **Blast radius:**
  - 생성물 템플릿 다수
  - factory 스키마: 하위 호환을 위해 기존 4키를 유지합니다.
  - fixture 4종과 E2E 기대값
  - judge 회귀 케이스: task-done 입력 형식이 바뀝니다.

## 4) Root Cause Analysis (현재 루프의 약점)

버그 수정이 아니라 설계 공백 분석입니다.

| # | 글의 원칙 | 현재 상태 | 공백 |
|---|---|---|---|
| G1 | check를 코드보다 먼저 | 수용 기준이 산문 체크리스트입니다 | 에이전트가 "완료"를 주장하고, 그 주장을 Jev가 텍스트로 판정하는 구조입니다 |
| G2 | 테스트가 실패할 수 있어야 함 | 새 테스트의 유효성을 확인하지 않습니다 | 구현과 같은 오해를 공유하는 테스트가 그대로 통과합니다 |
| G3 | 결정적 실행, flaky 격리 | 실패하면 재시도·재dispatch하고, 재실행으로 통과하면 그대로 통과입니다 | retry-as-fix를 학습할 위험이 있습니다 |
| G4 | 빠른 내부 루프와 무거운 gate의 분리 | 매 검증마다 unit verify를 전부 실행합니다 | 느린 레포에서는 변경을 몰아서 돌리고, 실패 원인을 특정하기 어렵습니다 |
| G5 | 짧은 출력 | 출력 원문 꼬리를 그대로 넘깁니다 | 컨텍스트를 낭비하고, 실패 위치가 불명확합니다 |
| G6 | E2E와 실행 중인 시스템 | run 명령, E2E 단계, feature map이 없습니다 | UI·API 흐름 검증이 비어 있습니다 |
| G7 | property / differential | 감지도 안내도 없습니다 | 순수 함수와 마이그레이션에서 강한 oracle을 쓰지 못합니다 |
| G8 | 사람은 증거를 검토 | lit verify 요약과 draft PR 본문만 있습니다 | 무엇을 실행해 무엇이 통과했는지 남는 증거 묶음이 없습니다 |
| G9 | 교훈의 누적 | feedback이 지적을 해결하고 끝납니다 | 같은 실수가 반복될 수 있습니다 |
| G10 | 루프 건강도 측정 | 판정 로그만 있습니다 | L0 시간, flaky 수, red-check 실패율 같은 지표가 없습니다 |

## 5) Research — 개선안

1. **verify 단계화 (G4·G5)**
   - 내용:
     - `units[].verify`를 `fast`(매 사이클, 관련 테스트·린트·타입)와 `gate`(통합 전, 전체·E2E·differential)로 나눕니다.
     - 실행은 신규 `bin/verify <unit> <slug> --tier fast|gate`가 맡습니다. 실패만 요약하고, 소요 시간을 기록하고, 증거 JSON(`logs/evidence/<slug>/<task>.json`)을 씁니다.
   - 장점: 글의 핵심 체크리스트를 그대로 반영합니다. 출력이 짧아져 Jev 입력이 정형화됩니다.
   - 단점:
     - 스택별 "관련 테스트만 실행"하는 방법이 다릅니다(`vitest related`, `pytest` 경로, `gradle --tests`).
     - 실패 요약 파서가 러너마다 필요합니다. 대안은 JUnit XML이나 러너의 JSON reporter를 우선 쓰는 것입니다.
2. **check-first (G1)**
   - 내용:
     - plan-decompose가 task마다 `**Check:**`를 정의합니다. 테스트 경로와 이름, 또는 E2E 흐름이나 property를 평문으로 적습니다.
     - execute의 첫 단계에서 check를 작성하고 실행해 **실패(red)**를 확인한 뒤 구현합니다.
     - verify는 red→green 증거가 있어야 통과시킵니다.
   - 장점: "완료"의 정의가 실행 가능해집니다. L1 판정이 주장 판정에서 증거 판정으로 바뀝니다.
   - 단점: 문서·리팩터·설정 task에는 맞지 않습니다. `Check: n/a(사유)`를 허용해야 합니다.
3. **red-check: 테스트가 실패할 수 있는지 (G2)**
   - 내용: 새로 추가하거나 바꾼 테스트를 남긴 채 구현 파일만 base로 되돌려 실행합니다. **반드시 실패해야** 합니다. worktree의 임시 복사본에서 실행합니다.
   - 장점: 구현이나 테스트 도구를 추가로 들이지 않고, 별도 도구 없이 쌉니다. 같은 오해를 공유하는 테스트를 대부분 걸러냅니다.
   - 단점:
     - 테스트와 구현이 같은 파일에 있는 스택(Rust inline 등)에서는 쓸 수 없습니다.
     - 리팩터 task는 원래 green→green이어야 합니다.
   - 대안: mutation testing(Stryker, mutmut, PIT). 더 강하지만 느리고 무겁습니다.
4. **flaky 정책 (G3)**
   - 내용:
     - `bin/verify`는 실패한 테스트를 코드 변경 없이 1회 재실행합니다. 결과가 다르면 **flaky로 판정**합니다.
     - flaky 판정은 통과로 치지 않습니다. `doc/quarantine.md`(사유·발견일·담당)에 등록하고 사람에게 알립니다.
     - rule로 "재시도로 통과시키지 않는다"를 명시합니다.
   - 장점: retry-as-fix를 차단합니다.
   - 단점: 격리 목록을 대상 레포 러너의 skip 설정과 연결하는 방식이 스택별로 다릅니다. 초기에는 목록과 알림만 둡니다.
5. **E2E와 실행 하네스 (G6)**
   - 내용:
     - `units[].run`(앱 기동 명령, health check URL이나 명령)을 둡니다.
     - `doc/feature-map.md`에 사용자 흐름, 도달 경로, selector, 기대 결과, 주의점을 적습니다.
     - `app-drive` skill은 Playwright MCP나 CLI, API 하네스로 앱을 조작하고 스크린샷, trace, API 응답을 증거로 남깁니다.
     - 댓글 지적을 반영해 UI 흐름과 API 응답을 함께 기록합니다.
   - 장점: 글이 가장 강조하는 oracle입니다.
   - 단점:
     - bootstrap 분석 비용이 늘어납니다.
     - 기동에 DB나 외부 서비스가 필요한 레포가 많습니다. run이 null이면 비활성으로 둡니다.
6. **property / differential 안내 (G7)**
   - 내용:
     - detectors가 fast-check, hypothesis, jqwik, proptest를 감지합니다.
     - plan-decompose는 순수 함수나 risk_paths 계산 로직에서 property를 평문으로 먼저 제안합니다. 최소 실패 사례는 회귀 테스트로 저장합니다.
     - intake가 "migration/rewrite"로 분류하면 `differential` skill을 켭니다. 옛 시스템을 oracle로 쓰고, 정규화 규칙과 승인된 변경 목록을 관리하고, 완료 후 옛 시스템을 제거하는 task를 둡니다.
   - 장점: 작은 범위로 강한 oracle을 도입합니다.
   - 단점: 도구가 없는 레포에는 의존성 추가 제안이 필요합니다. 기존 결정상 의존성 추가는 무제한입니다.
7. **증거 묶음 (G8)**
   - 내용:
     - `doc/specs/<slug>/05-evidence.md`와 `.html`에 담습니다.
       - task별 check와 red→green 결과
       - fast/gate 결과와 시간
       - 판정 단계와 근거
       - E2E 스크린샷과 trace 경로
       - 격리된 flaky
       - 승인된 differential 차이
     - pr loop가 PR 본문에 요약과 링크를 넣습니다.
   - 장점: 사람이 diff가 아니라 증거를 검토하게 됩니다.
   - 단점: 문서가 하나 늘어납니다. 대신 생성은 자동입니다.
8. **교훈 고정 (G9)**
   - 내용:
     - 실패가 사람에게 넘어갔거나 리뷰에서 지적이 나왔으면, feedback-resolve 마지막 단계에서 **테스트, rule, hook 중 하나로 고정**합니다.
     - 셋 다 불가능하면 사유와 함께 `doc/lessons.md`에 기록합니다.
   - 장점: taste가 쌓입니다.
   - 단점: 과도한 rule 증식이 우려됩니다. 고정 대상은 테스트를 우선합니다.
9. **루프 건강도 (G10)**
   - 내용:
     - run summary HTML에 다음 지표를 추가합니다: fast tier p50·p95 시간, flaky 수, red-check 실패율, 재dispatch 횟수, 판정 단계 분포.
     - fast가 예산(기본 60초)을 넘으면 개선 task를 제안합니다.
   - 장점: "테스트 인프라는 제품"이라는 원칙을 측정 가능하게 만듭니다.
10. **L1 판정 입력 변경 (G1·G5)**
    - 내용:
      - `task-done`은 증거 JSON의 결정적 필드(check 존재, red→green, fast·gate 통과, flaky 0)로 먼저 판정하고, 래퍼에서 모델 없이 처리합니다.
      - Jev는 "수용 기준 각각에 대응하는 check가 있는가"(`criteria-coverage`, 신규 질문)와 `scope-drift`에 씁니다.
    - 장점: 판정을 더 결정적으로 만들고 비용을 줄입니다.
    - 단점: 회귀 케이스 재구성이 필요합니다(task-done 13건 → coverage 케이스 신설).
11. **리뷰어 독립성 (보조)**
    - 내용:
      - L2·L3 dispatch에는 engineer의 추론이나 대화를 넣지 않습니다. 수용 기준, 증거 JSON, diff만 넣습니다.
      - reviewer에게 "이 테스트가 그럴듯한 오답을 구별하는가"를 질문 항목으로 추가합니다.

**추천:** 1·2·3·4·7·10·11을 1차로 묶습니다(verify 루프의 핵심). 5·6·8·9는 2차로 하되, 5의 `run`·feature map 스키마는 1차에서 자리만 만듭니다.

## 6) Clarification

결정 콘솔(`01-brainstorm.html`)에서 고릅니다.

1. **D1 범위:** 1차에 넣을 개선안 묶음
2. **D2 verify 단계:** fast/gate 2단계로 할지, fast/full/e2e 3단계로 할지
3. **D3 check-first 강제 수준:** 전체 강제 / risk_paths만 강제 / 권고
4. **D4 테스트 유효성 확인 방식:** red-check(구현 되돌리기) / mutation 도구 / 생략
5. **D5 flaky 처리:** 격리와 알림 / 즉시 차단 / 기록만
6. **D6 L1 task-done 판정:** 결정적 증거 판정과 Jev coverage / 현행 유지
7. **D7 증거 묶음:** `05-evidence`와 PR 첨부 / PR 본문만
8. **D8 E2E와 실행 하네스 도입 시점:** bootstrap 분석에서 제안 / 첫 plan에서 / 보류
9. **D9 property 테스트:** risk_paths 순수 함수에 필수 / 제안만 / 생략
10. **D10 differential:** migration intake에서 자동 활성 / 비활성 템플릿 / 생략
11. **D11 교훈 고정:** 사람 escalate·리뷰 지적 시 의무 / 선택
12. **D12 fast tier 시간 예산:** 30초 / 60초 / 120초 / 없음

### 6.1 확정 결정 (2026-10-15)

| # | 결정 |
|---|---|
| D1 | 전부(1~11) 한 번에 — 단 D8에 따라 bootstrap 분석 제안은 마지막 Phase |
| D2 | fast / gate 2단계 |
| D3 | 전체 task check-first 강제(n/a 사유 허용) |
| D4 | red-check: 구현만 base로 되돌려 실행 |
| D5 | flaky → 통과 아님 + `doc/quarantine.md` 등록 + 사람 알림 |
| D6 | 증거 JSON 결정적 판정 + Jev는 criteria-coverage·scope-drift |
| D7 | `05-evidence.md+html`, PR 본문에 요약·링크 |
| D8 | 1차는 스키마 자리만, 2차에 bootstrap 분석이 제안 |
| D9 | decompose가 순수 함수·risk_paths 계산 로직에 평문 property 제안 |
| D10 | intake가 migration으로 분류하면 differential skill 활성 |
| D11 | feedback-resolve 마지막에 테스트>rule>hook 고정 의무, 불가 시 `doc/lessons.md` |
| D12 | fast tier 예산 60초 |
