# Implementation: 검증 단계 개념 재정립

**Spec:** doc/specs/20261016-검증-단계-개념-재정립/02-specification.md
**Tasks:** doc/specs/20261016-검증-단계-개념-재정립/03-tasks.md
**Status:** 완료 (9/9) — MVP 6 · P2 3

테스트: pytest 434건 통과(bootstrap E2E 5종 + loop-sim 포함).

## Session 1 — 2026-10-16

| task | 커밋 | 내용 |
|---|---|---|
| 1.1 | 28b5024 | 스키마·파서: `model` check, `**Strength:**`·`**Gates:**`·`**Check Author:**`, gate `required_strength`(상태머신·결제·인증 키워드 → S3) |
| 2.2 | 318401b | `bin/verify --by`(기본 `$FACTORY_ROLE` → `unknown`) |
| 2.1 | abd3961 | oracle 강도(achieved·required·recommended), 판정표 7행(작성자 분리)·10행(강도 라우팅) |
| 2.4 | 80dba7d | 05-evidence·PR 요약·brief에 강도(달성/요구, ⚠) |
| 2.3 | 6fd061a | 생성물 `rules/verification.md`(V0~V4·S0~S4·판정 라우팅), verify의 "L1은 올리기만", execute의 2단계 dispatch, decompose 필드, 계약·에이전트 정의 |
| 4.1 | dc93099 | loop-sim: S0 → 사람, 1단계 부족 → lit, 작성자 위반 → 1. E2E에 verification rule 단언 |
| 3.1 | cf9bb1e | 검증 설계 콘솔 `bin/evidence design [--accept]`, task 해시로 바뀐 task만 재승인 |
| 3.2 | 7cf0ffe | plan loop 6단계 검증 설계 승인(필수), execute 전제, 미승인 경고, README 개념 재작성 |
| 5.1 | (이 커밋) | 구현 기록, 사양서 Implemented |

### 구현 중 결정·발견

- **동작 변경(의도):**
  - 테스트 러너가 없는 advisory unit이나 정적 검사만 있는 task는 예전에 L0'에서 통과 후보(0)였습니다. 이제는 강도 S0이라 **3 + HUMAN_REQUIRED** 입니다(D2).
  - 기존 테스트 2건의 기대값을 이 결정에 맞게 바꿨습니다.
  - viders-be 8개 unit의 task가 여기에 해당합니다. 테스트 러너를 들이기 전까지는 사람이 증거를 확인합니다.
- **규칙 문서 문체:** 새 `verification.md` 를 처음에 평서체로 썼습니다. 생성물의 language rule("에이전트 정의가 아닌 문서는 존댓말")에 맞게 고쳤습니다.
- **refactor·n/a:** 강도를 기록만 하고(S1·S0) 라우팅에는 쓰지 않습니다. 각자의 판정표 행(기준선 확인·L1 task-done)을 그대로 따릅니다.
- **검증 설계 해시:** task 블록의 상태 줄(Status·Started·Completed·Verify Failures·Completion Summary)은 해시에서 뺐습니다. execute가 상태를 갱신해도 재승인 대상이 되지 않습니다.

## Known Issues

- 실제 대상 레포에서 qa-engineer → engineer 2단계 dispatch를 돌려 본 적은 없습니다. loop-sim은 증거 판정까지만 확인합니다.
- 화면 변경 판별은 unit 단위입니다. 프론트엔드 unit의 비 UI 변경(예: 설정 파일)도 "S4 권장" 경고를 받습니다(경고만).
- integration의 "실제 경계"는 선언을 믿습니다(OQ2). 리뷰어 질문 3에 기대고 있습니다.
- 이미 생성된 팩토리(`claude-factory-viders`)에는 전파되지 않습니다.

## Next Steps

- `claude-factory-viders` 재생성 또는 수동 반영
- 실제 task 하나로 V0(설계 승인) → V1(qa 작성 check) → V2 → V3 → V4를 실사용
