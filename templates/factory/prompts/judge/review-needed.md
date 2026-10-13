---
type: choice
options: none,l2,l3,human
---
# 리뷰 필요 수준 판정 (review-needed)

state의 `diff_summary`(변경 요약), `diff_lines`(변경 줄 수), `touched_paths`(변경 경로), `risk_paths`(위험 경로), `failures`(이 task의 누적 검증 실패 횟수)를 읽고 필요한 리뷰 수준을 고르세요.

- `none`: 기계적 변경(포맷·오타·문서)이라 L1 판정으로 충분합니다
- `l2`: 일반 기능 변경입니다. reviewer가 루브릭으로 리뷰합니다
- `l3`: 반복 실패(`failures` ≥ 2), 큰 변경, 설계 판단이 필요한 변경입니다. senior-reviewer가 리뷰합니다
- `human`: `risk_paths`를 건드리거나 게이트 대상(마이그레이션·결제·배포 등)입니다. 사람이 확인해야 합니다
- `unclear`: 판단할 근거가 부족합니다(자동 추가됨)

애매하면 더 높은 수준을 고르세요.
