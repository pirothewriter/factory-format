---
type: yesno
pass_on: yes
---
# 작업 완료 판정 (task-done)

> 이 질문은 **Check가 `n/a`인 task에서만** 씁니다(문서·설정처럼 실행 가능한 check가 없는 task). 그 밖의 task는 `bin/evidence check`가 증거 JSON으로 결정적으로 판정합니다.

state의 `checklist`(task 완료 조건 목록), `test_results`(verify 명령 실행 결과), `diff_summary`(변경 요약)를 읽고 답하세요.

질문: **`checklist`의 모든 항목이 `diff_summary`로 충족되었고, `test_results`의 모든 verify 명령이 통과했습니까?**

- `yes`: 모든 항목이 충족되었고 실패한 테스트가 없습니다
- `no`: 충족되지 않은 항목이 있거나 실패·건너뛴 테스트가 있습니다
- `unclear`: `test_results`가 비어 있거나, 항목 충족 여부를 state만으로 확인할 수 없습니다

추측으로 `yes`를 고르지 마세요. 증거가 없는 항목은 충족되지 않은 것으로 봅니다.
