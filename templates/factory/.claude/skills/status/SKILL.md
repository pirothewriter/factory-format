---
name: status
description: "팩토리 진행 상황을 볼 때 사용. 활성 loop, 진행 중 spec·task, worktree, 최근 판정·escalation을 요약한다. 파일을 수정하지 않는다."
---

# status

파일을 수정하지 않는 읽기 전용 요약이다. 아래를 확인해 표로 보고한다.

1. **부트스트랩 상태** — `doc/bootstrap/STATUS` (`incomplete` 면 `doc/bootstrap/verify-report.md` 의 실패 항목을 맨 위에 표시)
2. **loop** — `factory.yaml` 의 loops(활성 여부·dark/lit)
3. **task 진행** — `bin/evidence status` 출력을 그대로 쓴다(task별 대기·red·실패·green·리뷰·통과·막힘, 마지막 실패 한 줄, fast lane 포함). 기억으로 정리하지 않는다
4. **worktree** — `bin/wt list` (unit, slug, 브랜치, merge 여부)
5. **최근 기록** — `logs/runs/` 최근 jsonl에서 loop_start/loop_end, verify 실패, escalation, pr
6. **대상 레포** — `CLAUDE.md` units 표의 각 경로가 존재하는지

마지막에 "다음에 할 일"을 한두 줄로 제안한다(예: 막힌 task, 승인 대기 중인 spec, merge 대기 PR).
