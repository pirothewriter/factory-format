---
type: yesno
pass_on: no
---
# 범위 이탈 판정 (scope-drift)

state의 `request`(승인된 요청·계획 범위)와 `diff_summary`(실제 변경 파일·내용 요약)를 비교해 답하세요.

질문: **`diff_summary`에 `request` 범위 밖의 변경이 있습니까?**

범위 = 요청에 명시된 것 + 그것이 동작하려면 반드시 필요한 것(테스트, 타입, import 정리 등)입니다.

- `yes`: 범위 밖 변경이 있습니다 → **fail**로 해석됩니다(`pass_on: no`)
- `no`: 모든 변경이 범위 안에 있습니다 → pass
- `unclear`: 변경의 필요성을 state만으로 판단할 수 없습니다
