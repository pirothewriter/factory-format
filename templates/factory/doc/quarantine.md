# 격리된 테스트 (flaky)

같은 코드에서 재실행 결과가 바뀐 테스트입니다. **통과로 치지 않습니다.** 결함이 테스트에 있든 코드에 있든, 비결정성 자체가 고칠 대상입니다.

- 등록: `bin/verify` 가 flaky(종료 코드 5)를 내면 verify loop가 `bin/evidence quarantine add …` 로 등록합니다
- 처리: 사람이 셋 중 하나를 고릅니다 — (a) 수정 task 추가 (b) 러너에서 skip하고 인정(`bin/evidence quarantine propose-skip <id>` 가 만든 제안 diff를 확인·승인한 뒤 적용) (c) 재조사
- 종료: `bin/evidence quarantine resolve <id> --fixed|--accepted`
- open 상태의 테스트가 다른 task에서 실패하면 그 실패는 `quarantined` 로 기록되고 판정에서 제외됩니다. 단, (b)를 고르기 전까지 해당 unit의 gate는 통과시키지 않습니다

| id | 테스트 | unit | 발견 | slug·task | 증거 | 상태 | 메모 |
|---|---|---|---|---|---|---|---|

아직 격리된 테스트가 없습니다.
