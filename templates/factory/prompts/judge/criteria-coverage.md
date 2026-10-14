---
type: yesno
pass_on: yes
---
# 수용 기준 대응 판정 (criteria-coverage)

state의 `criteria`(task의 수용 기준 목록), `checks`(기준별로 지정된 check 참조 — 테스트 이름·E2E 흐름·property), `test_names`(green 실행에서 실제로 돈 테스트 이름), `diff_summary`(변경 요약)를 읽고 답하세요.

질문: **`criteria`의 모든 항목에, 그 항목을 실제로 검사하는 check가 대응하고 그 check가 `test_names`에서 실행되었습니까?**

- `yes`: 모든 기준에 대응하는 check가 있고, 그 check가 실행되었습니다
- `no`: 대응 check가 없는 기준이 있거나, 지정된 check가 실행되지 않았거나, check가 기준과 다른 것을 검사합니다(예: 기준은 "음수 금액 거부"인데 check는 정상 금액만 검사)
- `unclear`: check 참조나 테스트 이름만으로는 무엇을 검사하는지 알 수 없습니다

이름이 비슷하다는 이유만으로 `yes`를 고르지 마세요. 기준의 핵심 조건(경계값·오류 경로·권한 등)이 check 이름이나 참조에 드러나지 않으면 `unclear`입니다.
