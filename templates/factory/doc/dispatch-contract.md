# 디스패치 계약

멤버(서브에이전트) 프롬프트에 반드시 담는 필드입니다. **프롬프트 첫 줄은 `[<slug>/<task>]`** 입니다(task가 없으면 `[<slug>]`) — SubagentStop hook이 이 줄로 dispatch 기록과 리뷰 판정을 증거에 붙이므로, lead가 `bin/run-log dispatch`·`bin/evidence add-judgment` 를 따로 부르지 않습니다. **이 계약 + 해당 에이전트 정의(`.claude/agents/*.md`)가 이미 보유한 정보**를 조합합니다. 에이전트가 이미 아는 것(담당 경계·verify 명령·금지사항·커밋 금지)은 다시 쓰지 않습니다.

## 필수 필드

| 필드 | 내용 |
|------|------|
| **목표** | 무엇을 왜 — `doc/specs/<slug>/03-tasks.md` 의 어느 task인지 지목 |
| **작업 경로** | `bin/wt path <unit> <slug>` 출력 (원본 레포 경로 금지) |
| **레퍼런스** | 참고할 코드·계약·타입 파일 **경로** |
| **계약** | 엔드포인트·요청/응답 **타입 정의** 원문. 표만으로 대체하지 않습니다 |
| **완료 조건** | task의 `**Check:**`·Criteria→Check 표 + check-first 순서(아래) |
| **보고 형식** | 변경 파일 목록 + 미완료·막힌 항목 + 실패한 검증 원문 |

🚧 gate에 해당하는 단계가 있으면 **거기서 멈추고 보고하라**고 프롬프트에 적습니다(`.claude/rules/git-workflow.md`).

## 골격

```
[{slug}/{X.Y}]
## 목표
{무엇을 왜} — doc/specs/{slug}/03-tasks.md 의 Task {X.Y}

## 작업 경로
{bin/wt path 출력}

## 레퍼런스
{기존 코드·타입·계약 파일 경로}

## 계약
{타입 정의 원문}

## 완료 조건
Check: {03-tasks.md의 **Check:** 그대로}
순서(check-first):
1. check(테스트)를 먼저 작성하고 `bin/verify {unit} {slug} --tier fast --task {X.Y} --expect red` — 실패(red: ok)여야 한다. 통과하면 check가 아직 아무것도 검사하지 않는 것이니 check를 고친다
2. 구현한 뒤 `bin/verify {unit} {slug} --tier fast --task {X.Y}` 를 통과할 때까지 반복한다. 보고 직전 마지막 실행에는 `--red-check` 를 붙이고 출력 표와 `L0' 판정` 블록을 그대로 보고한다
(Check가 refactor면 1 대신 변경 전에 `--tier fast` 를 한 번 돌려 기준선 green을 남긴다. n/a면 1을 건너뛴다)
(**Property:** 가 있으면 property 테스트를 함께 쓰고, 찾은 최소 실패 사례는 예시 회귀 테스트로 저장한다)

## 제약
{이 작업 고유의 주의사항}

## 보고
변경 파일 목록 / 미완료·막힌 항목 / 실패한 검증
```

## check 작성 dispatch (qa-engineer, V1)

`**Check Author:** qa-engineer` 인 task는 구현 전에 check만 따로 맡깁니다. 같은 에이전트가 기능과 테스트를 함께 쓰면 같은 오해를 공유하기 때문입니다.

- **넣는 것:** 수용 기준(Criteria→Check 표), `**Check:**`·`**Strength:**`, 관련 `doc/feature-map.md` 흐름, 공개 인터페이스(타입·엔드포인트 계약), 작업 경로
- **넣지 않는 것:** 구현 방향, 기존 구현 코드의 설명, "이렇게 만들 예정" 같은 서술
- **완료 조건:** check를 쓰고 `bin/verify {unit} {slug} --tier fast --task {X.Y} --expect red --by qa-engineer` 가 red: ok. 구현하지 않습니다
- **보고:** 작성한 테스트 이름과 각 기준과의 대응, red 출력

## 리뷰 dispatch (L2·L3)

리뷰어는 **새 컨텍스트**에서 판단합니다. 작성자의 추론에 묶이지 않게 입력을 제한합니다.

- **넣는 것:** task의 수용 기준(Criteria→Check 표), `doc/specs/<slug>/02-specification.md` 의 목표·범위 밖 절(사람이 승인한 의도 — 작성자 서술이 아님), `bin/evidence render <slug> --task <X.Y> --brief` 출력, `git -C <worktree> diff <base>` (base는 `bin/wt` index의 base_sha)
- **넣지 않는 것:** engineer의 보고 서술, 이전 대화, 구현 의도 설명, "이렇게 고쳤다" 류의 요약
- **반드시 묻는 질문:**
  1. 이 테스트들은 **그럴듯하지만 틀린 구현**을 구별합니까? 구별하지 못하는 변형(예: 경계값 off-by-one, 오류 경로 누락)을 하나 들어 주세요
  2. 수용 기준 중 check가 실제로 검사하지 않는 것이 있습니까?
  3. check 면제(n/a·refactor)나 red-check unsupported 사유가 타당합니까? 증거의 oracle 강도(달성/요구)가 위험에 맞습니까? integration이라 선언한 check가 실제 경계(DB·HTTP·파일)를 지납니까?
- 답은 mergeable / fix-then-merge / rework 와 근거(`파일:라인`)로 받습니다. 질문 1에서 변형을 찾으면 fix-then-merge 이상입니다
- 프롬프트 첫 줄 `[<slug>/<task>]` 를 빠뜨리지 않습니다. 리뷰어 보고 끝의 ```` ```verdict ```` 블록을 hook이 증거에 기록합니다. 블록이 없거나 형식이 틀리면 그때만 lead가 `bin/evidence add-judgment` 로 남깁니다

## 조사를 넘길 때

`explorer` 에게는 **조사 질문과 판단 기준**을 줍니다. "결론 + 근거(`파일:라인`)만 회수, 파일 덤프 금지"를 함께 적습니다.
