# 디스패치 원칙

역할·경계·완료 조건은 **각 에이전트 정의(`.claude/agents/*.md`)가 보유**합니다. 디스패치 프롬프트에는 **작업 내용 + 계약 + 작업 경로**만 담고, 에이전트가 이미 아는 것은 다시 쓰지 않습니다.

- 프롬프트 필수 필드(목표/레퍼런스/계약/완료 조건/제약/보고) → `doc/dispatch-contract.md`
- 구현 task의 작업 경로는 항상 `bin/wt path <unit> <slug>` 출력입니다. worktree가 없으면 `bin/wt create <unit> <slug>` 를 먼저 실행합니다
- **병렬이 기본**입니다(`factory.yaml` `execution.parallel_max` — null이면 상한 없음). 독립 task는 한 메시지에서 동시에 dispatch합니다
- 같은 unit의 같은 경로를 쓰는 task, 계약(타입) 변경에 의존하는 task는 순차로 실행합니다 → `doc/architecture.md` 의존 패턴
- 프롬프트 첫 줄은 `[<slug>/<task>]` 입니다. dispatch 기록(역할·slug·task·소요 시간)과 리뷰 판정은 SubagentStop hook이 남깁니다 — `bin/run-log dispatch` 를 따로 부르지 않습니다
- 에이전트의 "완료"는 검증 전까지 완료가 아닙니다 → `.claude/rules/verification.md`
