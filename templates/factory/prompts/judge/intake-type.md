---
type: choice
options: feature,bugfix,refactor,chore
---
# 요청 유형 분류 (intake-type)

state의 `request`(사용자 요청 원문)와 `context`(관련 파일·이슈 요약, 있으면)를 읽고 이 요청의 유형을 하나 고르세요.

- `feature`: 새 기능이나 사용자에게 보이는 동작을 추가합니다
- `bugfix`: 기존 동작이 기대와 다르게 동작하는 결함을 고칩니다
- `refactor`: 외부 동작은 그대로 두고 구조·가독성·성능을 개선합니다
- `chore`: 빌드·의존성·설정·문서처럼 제품 동작과 무관한 작업입니다
- `unclear`: 요청만으로는 유형을 정할 수 없습니다(자동 추가됨)

여러 유형이 섞여 있으면 가장 큰 비중을 차지하는 유형을 고르고, 비중이 비슷하면 `unclear`를 고르세요.
