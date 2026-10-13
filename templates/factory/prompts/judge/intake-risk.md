---
type: choice
options: low,medium,high
---
# 요청 위험도 분류 (intake-risk)

state의 `request`(요청 원문), `touched_paths`(변경이 예상되는 경로, 있으면), `risk_paths`(factory.yaml의 unit 위험 경로)를 읽고 위험도를 고르세요.

- `low`: 문서·테스트·내부 리팩터처럼 실패해도 사용자 영향이 거의 없습니다
- `medium`: 사용자 기능을 바꾸지만 되돌리기 쉽고 위험 경로를 건드리지 않습니다
- `high`: `risk_paths`(결제·인증·마이그레이션 등)를 건드리거나, 데이터 손실·보안·금전 영향 가능성이 있습니다
- `unclear`: 판단할 근거가 부족합니다(자동 추가됨)

`touched_paths` 중 하나라도 `risk_paths`에 걸리면 `high`를 고르세요.
