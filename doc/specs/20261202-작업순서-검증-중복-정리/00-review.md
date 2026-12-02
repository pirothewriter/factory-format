# 작업 순서·테스트·리뷰 재검토

생성되는 팩토리의 흐름(intake → plan → execute → verify → gate → pr)에서 같은 일을 두 번 하는 단계와 규칙끼리 어긋나는 곳을 정리했습니다. 아직 아무 파일도 고치지 않았습니다.

확인한 파일: `templates/factory/.claude/rules/`(work-discipline·loops·verification·dispatch-protocol), `templates/factory/.claude/skills/`(intake·plan·execute·verify·pr), `templates/factory/doc/dispatch-contract.md`, `lib/factory_bootstrap/evidence.py`·`verify_runtime.py`

## 결론

전체 흐름(V0→V4 순서, check-first, PR 직전 gate 1회)은 그대로 둡니다. **같은 일을 두 번 하는 곳 5군데, 규칙이 어긋나는 곳 1군데**가 있습니다.

## 중복·불필요한 단계

| # | 위치 | 문제 |
|---|---|---|
| 1 | engineer 마지막 fast → verify L0 | 같은 코드로 fast tier를 두 번 실행합니다. 새로 얻는 것은 `--red-check` 결과뿐이고, L0 실행이 시도 예산을 task마다 1회씩 더 씁니다(`evidence.py:232`) |
| 2 | verify 2단계 → 3단계(L1) | L0'가 이미 `L2_REQUIRED`·`HUMAN_REQUIRED`를 냈는데도 L1 judge를 부릅니다. L1은 올리기만 하므로 결과가 판정에 영향을 주지 않습니다 |
| 3 | risk_paths task의 L2 → L3 | red zone이면서 L1 escalate·강도 부족이 겹치면 L2와 L3 리뷰를 모두 거칩니다 |
| 4 | intake 2단계 ↔ plan-brainstorm | intake의 `explorer` 조사를 brainstorm에서 다시 합니다 |
| 5 | plan 4단계 "spec 확인(가볍게)" | plan 안에서만 사람이 확인하는 지점이 3번입니다. 4단계는 스스로 "참고 승인"이라고 밝히고 있습니다 |

## 규칙끼리 어긋나는 곳

`verification.md` 라우팅 표의 L3 조건은 "같은 task 실패 2회"뿐인데, zone 표와 `verify` skill 5단계는 risk_paths도 L3로 보냅니다. 3번을 반영하면 라우팅 표도 함께 고칩니다.

## 비용이 작은 것 (선택)

- `05-evidence` 렌더를 task가 통과할 때마다 하고 gate 뒤에 한 번 더 합니다
- `03-tasks.md` 상태가 바뀔 때마다 HTML을 다시 만듭니다

## 유지할 단계

- L0' → L1 → L2 계단식 판정(단계마다 비용 차이가 큼)
- fast(task마다) + gate(PR 전)
- pr 0단계의 gate `head_sha` 재확인
- qa-engineer red / engineer green 분리

## 반영 후 검증

WSL에서 `pytest -q`, `tests/e2e/loop_sim.sh`를 실행해 확인합니다.
