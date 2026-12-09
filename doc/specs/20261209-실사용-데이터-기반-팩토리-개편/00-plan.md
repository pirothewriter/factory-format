# 실사용 데이터 기반 팩토리 개편 계획

> **상태:** 승인 (2026-12-09, 12절 결정 반영) · 구현 중 · **대상:** factory-format 시드(`templates/factory/`, `lib/factory_bootstrap/`)
> **출발점:** Gergely Orosz, *What's a "software factory" anyway?* (The Pragmatic Engineer, 2026-12-08) + 생성된 팩토리 3곳의 실사용 데이터(2026-12-02 ~ 12-09)
> **관계:** `20261208-성과-피드백-자기개선-하네스` 계획의 Phase 0~1을 이 계획의 Phase 0으로 축소해 흡수하고, Phase 2~3은 보류합니다(7절)

## 1. 요약

기사의 결론은 "팩토리보다 좋은 엔지니어링 기반이 먼저"이고, 불확실성이 낮은 반복 작업에만 자동 루프를 쓰라는 것입니다. 실사용 데이터도 같은 방향을 가리킵니다. 다만 데이터가 보여 준 **묶인 제약은 품질이 아니라 속도와 흐름**입니다.

- 사람 메시지에서 "계속 진행해·쭉쭉 진행해"가 54건, "진행상황 보고"가 18건이었습니다. 세 팩토리 모두에서 "너무 느리다"는 말이 나왔습니다
- 사용자는 intranet 팩토리에 fast lane(`issue-run`)을 직접 만들었습니다. 작은 이슈가 **7~29분**에 끝났습니다. 정식 plan 경로는 4시간 46분~17시간이 걸렸습니다
- lead 세션이 장부성 호출(run-log·console·evidence·judge)을 `bin/verify` 호출의 약 2.6배 했습니다. 토큰의 83~85%를 lead가 썼고, 컨텍스트 압축이 16번 일어났습니다
- L1 판정자(`bin/judge`)는 199번 호출됐지만 그것만으로 통과가 확정된 경우는 4번이었습니다
- 사람에게 올라간 경보 대부분은 잡음이었습니다. fast 예산 초과 26건, 그리고 병렬 실행의 자원 경합이 만든 가짜 flaky 9건입니다
- UI 작업에서는 사람이 oracle 역할을 했습니다(실기 확인 요청 20건). 유일한 `flawed` 는 테스트가 모두 통과한 뒤 실제 앱에서 깨진 건이었습니다

그래서 이 계획은 **덜어 내는 것**이 먼저이고, 더하는 것은 데이터가 요구한 두 가지(UI 실기 확인, 정적 규칙으로 교훈 고정)뿐입니다.

## 2. 근거 데이터

### 2.1 범위

| 팩토리 | 기간 | 작업(slug) | run 로그 | transcript |
|---|---|---|---|---|
| anchors-intranet | 12/03~12/08 | 12 | 467줄 | 74개 |
| herdr-custom-ui | 12/02~12/08 | 5 | 715줄 | 144개 |
| lolesports-manager | 12/07~12/09 | 9 | 593줄 | 148개 |

사용자 한 명이 일주일 남짓 쓴 데이터입니다. 아래 수치는 방향을 정하는 데 쓰고, 효과 판정은 Phase 0의 측정 도구로 다시 합니다.

### 2.2 주요 수치

| 지표 | intranet | herdr | lol | 해석 |
|---|---|---|---|---|
| 런 결과 | success 5 · blocked 2 · manual 1 | success 3 · manual 1 · flawed 1 | success 5 | 품질 사고는 1건(UI 실기) |
| `bin/verify` 호출 | 200 | 371 | 199 | — |
| 장부성 호출(run-log·console·evidence·judge) | 약 470 | 약 955 | 약 560 | verify 대비 2.6배 |
| lead(main) 토큰 비중(cache read 기준) | 85% | 83% | 41% | lead가 장부와 조율에 컨텍스트를 씀 |
| 컨텍스트 압축 | 6 | 6 | 4 | lead가 진행 상황을 잃음 → "진행상황 보고" 요청 |
| L1 judge 호출 / L1만으로 통과 확정 | 64 / 2 | 77 / 2 | 58 / 0 | L1은 거의 항상 L2로 넘김 |
| L2 리뷰 fail | 9 | 15 | (리뷰어 dispatch 19) | 결함은 L2가 잡음 |
| 사람 escalation | fast 예산 26 | L3→사람 2 | flaky 9 | 대부분 잡음 |
| gate-guard 차단 / 오탐 | 4 / 1 | 4 / 2 | 1 / 0 | heredoc 본문·로컬 브랜치 삭제 오탐 |

### 2.3 경로별 소요 시간 (intranet)

| 경로 | 작업 | 소요 | 비고 |
|---|---|---|---|
| fast lane(`issue-run`) | INTR-29 코드값 한글 표시 | 29분 | success |
| fast lane | INTR-29 계약 형태 한글 표시 | 9분 | success |
| fast lane | INTR-30 다크 paper 글자색 | 7분 | success |
| fast lane | INTR-31 다크모드 회귀 방지 | 12분 | success |
| 정식 plan | 연차 잔여 부족 오류 | 4시간 46분 | verify 106 · escalation 18 |
| 정식 plan | 다크모드 추가 | 16시간 57분 | 밤 포함 |
| 정식 plan | 모바일 로컬 수동 테스트 환경 | 1시간 16분 | 기존 task와 겹쳐 취소 |

### 2.4 쓰이지 않은 장치 (3곳 합계)

- 사용 0회: `bin/xreview`(Codex 교차 리뷰), `differential`, `app-drive`, `nightly-maintenance`, `ci-triage`, `doc-update`
- 거의 쓰이지 않음: `spec-validate` 1회, `judge-eval` 1회, `evidence health` 9회
- 교훈 고정: `lesson` 이벤트 3건, 그중 테스트·rule·hook으로 고정된 것 0건

### 2.5 사람 메시지에서 나온 신호

- "개발 엔지니어를 여러 개로 나누어 병렬로", "병렬로 할 수 있는 건 최대한 병렬로" → 병렬화 요구가 있습니다. 그런데 lol 팩토리의 교훈은 "worktree 여러 곳에서 전체 테스트를 동시에 돌리면 10~14배 느려져 시간 초과가 대거 난다"였습니다
- "이거 앱에 또 다른 기능·페이지가 추가되면 다크모드 작업을 또 새로 해야 할 텐데" → 산문이 아니라 구조로 막아 달라는 요구입니다(기사의 Lauren Tan 피라미드 상단)
- "기존에 만든 task와 중복되는 부분 있는지 확인 → 겹치는 게 너무 많다. 작업 취소" → intake에 중복 확인이 없습니다
- "야 실제로 적용하니까 깨짐", "싱크해서 확인", "1~5 정상" → UI 실기 확인을 사람이 하고 있습니다

## 3. 목표 / 비목표

**목표**

- G1. 불확실성이 낮은 작은 변경은 **fast lane이 기본 경로**가 됩니다. 정식 plan은 필요할 때만 탑니다
- G2. lead의 장부 작업을 도구로 옮깁니다. **장부성 호출을 verify 1회당 1회 이하**로 줄입니다
- G3. 사람에게 올라가는 경보는 **사람이 판단할 일**만 남깁니다(가짜 flaky·예산 초과 0건)
- G4. UI 변경은 **실기 확인을 증거로** 남기고, 사람 확인은 한 번에 묶어 받습니다
- G5. 교훈은 가능하면 **대상 레포의 결정적 규칙**(테스트·lint·의존성 규칙)으로 고정합니다
- G6. 이 개편의 효과를 **같은 지표로 전후 비교**합니다

**비목표**

- merge 자동화. merge와 계획 승인은 계속 lit입니다
- 하네스 자기 수정 루프(`20261208` 계획 Phase 3). 7절 참고
- 새 판정 모델 도입·모델 라우팅 튜닝
- 이미 생성된 팩토리로 자동 전파. 시드 정책상 전파하지 않습니다. 필요한 팩토리는 10절의 수동 이식 목록을 따릅니다

## 4. 설계 원칙

1. **덜어 내기가 먼저입니다.** 새 장치를 넣기 전에, 쓰이지 않거나 잡음만 내는 장치를 끄거나 뺍니다
2. **실행 증거는 줄이지 않습니다.** fast lane도 `bin/verify` green, 테스트 약화 금지, gate-guard는 그대로 둡니다. 줄이는 것은 문서·승인·모델 판정입니다
3. **장부는 도구가 씁니다.** 에이전트가 따로 기록 명령을 부르지 않아도 `bin/verify`·hook이 남깁니다
4. **사람에게는 묶어서 묻습니다.** 확인 요청은 작업 단위로 모아 한 번에 받습니다
5. **불확실성에 맞춰 경로를 고릅니다.** Tornhill 모델처럼 낮음은 fast lane, 중간은 정식 plan, 높음은 사람 주도로 갑니다

## 5. 단계별 계획

### Phase 0 — 측정 도구 (기준선)

이후 Phase의 효과를 판정하려면 지금 상태를 같은 방식으로 재야 합니다. 이번 분석에 쓴 일회성 스크립트를 도구로 만듭니다.

| Task | 변경 | 어디 | 완료 조건 |
|---|---|---|---|
| 0.1 | `bin/factory-stats` — run 로그와 Claude Code transcript(`~/.claude/projects/<팩토리 경로 인코딩>/**/*.jsonl`)를 읽어 집계합니다. 항목: 역할·모델별 토큰(메시지 id로 중복 제거), 장부성 호출/verify 비율, 사람 메시지 분류(계속·진행상황·확인·지적), 컨텍스트 압축 횟수, 경로별(fast lane·plan) 소요 시간, escalation 사유, L1 효용(L1만으로 통과 확정 비율) | 새 `templates/factory/bin/factory-stats`, 새 `lib/factory_bootstrap/stats.py`(`RUNTIME_MODULES` 에 추가) | 픽스처 transcript·run 로그로 단위 테스트. transcript가 없으면 run 로그 항목만 출력하고 종료 코드 0 |
| 0.2 | 기준선 기록 — 세 팩토리에 0.1을 돌려 결과를 이 문서 11절에 남깁니다 | 이 문서 | 2.2 표의 수치와 ±5% 이내로 일치 |

**`20261208` 계획과의 관계:** 그 계획의 Phase 0(transcript에 usage가 있는지 실측)은 이번 분석으로 답이 나왔습니다. usage는 있습니다. Phase 1.1(hook으로 토큰 합산)은 hook 대신 사후 집계(0.1)로 대신합니다. 세션을 막을 위험이 없고, 지난 데이터도 소급해서 잴 수 있기 때문입니다.

### Phase 1 — fast lane과 중복 확인 (G1)

#### 1.1 fast lane 시드 흡수

intranet의 `issue-run` 을 이슈 트래커와 무관한 일반 경로로 바꿔 시드에 넣습니다.

- **진입:** `/quick <요청>` (새 skill). intake가 fast lane 조건을 만족한다고 판단하면 `/quick` 을 권합니다
- **흐름:** 요청 읽기 → 계획서 `01-brainstorm.md`(6절 경량형) → **사용자가 구현 방향 선택**(생략 불가) → `bin/wt create` → 구현 → `bin/verify --tier fast` green(현재 HEAD 기준) → 전달
- **fast lane 조건**(구현 전 점검, 전달 직전 도구가 다시 확인):
  - red zone(`risk_paths`)·도메인 gate 비접촉
  - diff 400줄 이하(lock 파일 제외)
  - yellow zone은 characterization 선행
  - 외부 발송·운영 데이터 변경·배포가 필요하지 않음
  - 하나라도 어긋나면 그 건만 정식 plan으로 승격합니다(계획서가 그대로 `/plan-spec` 입력이 됩니다)
- **생략하는 것:** 02-spec·03-tasks·04-implementation 문서, V0 검증 설계 승인, L1·L2·L3, gate tier, 05-evidence HTML
- **생략하지 않는 것:** 계획서와 방향 선택, worktree, fast green, 테스트 약화 금지(L0' test-integrity), gate-guard, run 로그
- **구현 주체:** 단일 unit의 작은 변경은 lead가 worktree에서 직접 구현해도 됩니다(dispatch 왕복이 더 비쌉니다). 여러 unit이면 engineer를 병렬로 dispatch합니다
- **전달 방식:** **draft PR만** 씁니다(결정 1). 기존 `bin/wt push` + `gh pr create --draft` 를 그대로 씁니다. 통합 브랜치 직접 push 옵션은 만들지 않습니다(필요하면 intranet의 `bin/issue-push` 를 참고해 팩토리에서 직접 추가)
- **전달 전 기계 확인:** `bin/evidence fast-lane <unit> <slug>` 가 조건을 확인하고, 통과하지 못하면 PR을 만들지 않습니다: worktree 깨끗함 · diff 상한 · red zone 없음(종료 3) · yellow characterization · unit별 현재 HEAD 기준 fast green
- **이슈 트래커 연동은 이번 범위에서 뺍니다.** 트래커마다 다르므로 팩토리에서 skill을 덧붙이는 방식(intranet `issue-run`)으로 둡니다
- **어디:** 새 `skills/quick/SKILL.md.j2`, `evidence.py`·`bin/evidence`(`fast-lane`), `rules/loops.md.j2`(fast lane 절), `rules/verification.md.j2`(fast lane의 V0~V4 표), `schemas/factory.schema.json`(`fast_lane`), `compose.py`(기본값), `CLAUDE.md.j2`(시작하는 법에 `/quick`)
- **완료 조건:**
  - `loop_sim.sh` 에 fast lane 정상 1건(fast green → `bin/evidence fast-lane` 통과)
  - 부정 3건: red zone 변경 → 종료 3 / diff 상한 초과 → 거부 / HEAD가 fast green 이후 바뀜 → 거부
  - 5개 픽스처 렌더와 `factory-check` 통과

#### 1.2 intake의 경로 선택

- intake가 유형·위험에 더해 **불확실성(low·mid·high)** 을 정하고 경로를 권합니다

  | 불확실성 | 신호 | 경로 |
  |---|---|---|
  | low | 재현이 명확한 버그, 문구·스타일, 단일 unit, 기존 패턴 반복 | `/quick` |
  | mid | 새 기능, 여러 unit, 계약 변경 | `/plan` |
  | high | 낯선 도메인, 요구가 열려 있음, 탐색이 필요함 | `/plan` + brainstorm에서 사람이 주도(스파이크 먼저) |

- 판정은 lead가 합니다(L1 judge를 쓰지 않습니다, Phase 2.2). red zone 접촉 예상은 경로로 결정적으로 판단합니다
- **어디:** `skills/intake/SKILL.md.j2`, `00-intake.md` 형식
- **완료 조건:** intake 문서 형식 테스트, `loop_sim.sh` 에서 low 요청이 `/quick` 으로 권해지는지 확인

#### 1.3 중복 확인

- intake와 `/quick` 의 첫 단계에서 아래를 검색해 겹침을 보고합니다. 겹치면 이어서 할지, 새로 할지, 취소할지 묻습니다
  - `doc/specs/*/00-intake.md`·`01-brainstorm.md` 의 제목·요약
  - 열린 worktree(`bin/wt list`)와 그 브랜치의 변경 파일
  - 미완료 task(`03-tasks.md` 의 열린 항목)
- `bin/evidence overlap "<요청>" [--paths …]` — 키워드와 경로가 겹치는 후보를 결정적으로 뽑습니다. 의미 비교는 lead가 합니다
- **어디:** `lib/factory_bootstrap/evidence.py`, `bin/evidence`, intake·quick skill
- **완료 조건:** 겹치는 spec·worktree 픽스처 2건으로 단위 테스트

### Phase 2 — 장부 자동화와 판정 단순화 (G2)

#### 2.1 장부를 도구가 씁니다

| 지금 lead가 하는 일 | 바꾼 뒤 |
|---|---|
| `bin/evidence init` 을 task마다 호출 | `bin/verify` 가 처음 실행될 때 증거 파일이 없으면 자동으로 init합니다 |
| `bin/verify --red-check` 뒤 `bin/evidence check` 를 따로 호출 | `bin/verify --red-check` 가 끝에 L0' 판정까지 하고 결과 한 줄을 출력합니다(`--no-check` 로 끔) |
| `bin/run-log dispatch …` 수동 기록 | `SubagentStart`·`SubagentStop` hook이 `agent_type`·시간을 기록합니다. slug·task는 dispatch brief의 첫 줄(`[slug/task]`)에서 읽습니다 |
| `bin/run-log loop_start/loop_end/note` | loop 시작·끝은 skill 첫·마지막 단계의 `bin/evidence` 하위 명령이 함께 남깁니다. `note` 는 사람 결정 기록에만 씁니다 |
| `bin/evidence add-judgment` 를 리뷰마다 호출 | 리뷰어 결과 보고 형식에 판정 JSON 블록을 넣고, `SubagentStop` hook이 그 블록을 증거에 붙입니다 |
| 모든 산출물을 `bin/console` 로 HTML 변환 | HTML은 **사람이 결정하는 지점**에서만 만듭니다: plan 승인(02-spec·03-tasks), 05-evidence, 런 요약. 00-intake·01-brainstorm은 사람이 요청할 때만 만듭니다 |
| "진행상황 보고"를 lead가 기억으로 정리 | `bin/evidence status [<slug>]` — task별 상태(대기·red·green·리뷰·통과·막힘)와 마지막 실패 한 줄을 증거 파일에서 출력합니다. `/status` 가 이것을 씁니다 |

- **어디:** `templates/factory/bin/verify`, `lib/factory_bootstrap/verify_runtime.py`, `evidence.py`, `bin/run-log`, `settings.json.j2`(hook), `doc/dispatch-contract.md`(brief 첫 줄 형식), `_macros/agent.j2`(리뷰어 보고 형식), `rules/work-discipline.md`(HTML 규칙), skills(execute·verify·plan·status)에서 수동 호출 지시 삭제
- **완료 조건:**
  - `loop_sim.sh` 정상 시나리오에서 lead가 부르는 장부성 명령 수를 세어, verify 1회당 1 이하인지 검사합니다(테스트로 고정)
  - hook 실패가 세션을 막지 않습니다(종료 코드 0)
  - 기존 증거 형식과 호환되어 `bin/evidence render` 결과가 바뀌지 않습니다

#### 2.2 L1 판정을 삭제합니다 (결정 2)

- V2 라우팅에서 L1을 뺍니다: **L0 → L0' → (강도·zone·diff 크기에 따른 결정적 라우팅) → L2 또는 L3 → 사람**
- scope-drift(범위 이탈)는 모델 대신 결정적 검사로 바꿉니다. task가 선언한 경로(`**Paths:**`, 없으면 unit 경로)를 벗어난 diff 파일 목록을 L0'가 출력하고, 있으면 L2로 올립니다
- intake 분류(유형·위험)는 lead가 합니다. 위험은 risk_paths 접촉 여부와 도메인 gate로 결정적으로 정하고, lead는 그 위에서만 조정합니다
- **지금 삭제합니다:** `bin/judge`·`bin/judge-eval`·`evals/judge/`·`prompts/judge/`·생성물 `schemas/verdict.schema.json`, 시드 `lib/factory_bootstrap/judge_eval.py`·`schemas/verdict.schema.json`·`tests/judge/`, `factory.yaml` 의 `judge` 절과 `models.wrappers.judge`, judge 전용 provider(Jev·OpenRouter·Ollama), 결정 콘솔의 judge 카드, CI의 judge 회귀 작업, README 판정 절
- `providers` 는 `bin/xreview`(Codex)가 쓰는 것만 남깁니다
- **어디:** 위 파일들, `rules/verification.md.j2`(V2 표), `skills/verify/SKILL.md.j2`, `skills/intake/SKILL.md.j2`, `evidence.py`(scope 검사), `compose.py`·`models.py`·`decide.py`·`preflight.py`(API 키 감지), `factory-sync`·`check.py`(baseline 지문), `render.py`(`RUNTIME_MODULES`)
- **완료 조건:**
  - 렌더된 팩토리와 시드에 `judge` 참조가 남지 않습니다(grep 테스트)
  - `loop_sim.sh` 가 judge 없이 통과합니다
  - 범위 이탈 픽스처에서 L0'가 이탈 파일을 출력하고 L2로 올립니다

#### 2.3 check 작성자 분리 범위

- 지금 `plan-decompose` 는 "risk_paths를 건드리거나 intake 위험이 high"면 qa-engineer가 check를 씁니다. lol 팩토리는 위험 high라서 사실상 모든 task가 분리됐습니다(qa-engineer dispatch 56회, output 1.8M 토큰으로 구현 엔지니어 합계와 비슷)
- **바꿀 것:** 분리는 **red zone task에만** 적용합니다. 프로젝트 위험 등급 high는 요구 강도(S3)와 L3 리뷰로 반영하고, 작성자 분리 조건에서는 뺍니다
- **어디:** `skills/plan-decompose/SKILL.md.j2`(140·204행)
- **완료 조건:** decompose 형식 테스트. lol 팩토리 tasks로 수동 검토해 분리 대상 task 수를 이 문서 11절에 기록합니다

### Phase 3 — 경보 잡음 제거 (G3)

#### 3.1 무거운 검증은 하나씩

- `bin/verify` 가 **무거운 실행**(gate tier, fast의 `test_all` 대체 실행, flaky 재실행)에는 머신 단위 lock을 잡습니다. 동시 실행 상한은 `execution.heavy_concurrency`(기본 1)입니다
- lock은 Windows·macOS·Linux에서 모두 동작하도록 원자적 디렉토리 생성 방식(`logs/.locks/heavy-N`)으로 하고, 오래된 lock(프로세스 없음)은 회수합니다
- 관련 테스트만 도는 fast 실행은 lock을 잡지 않습니다. 병렬 engineer의 내부 루프는 그대로 병렬입니다
- **flaky 판정은 lock 안에서 단독 재실행한 결과로만** 합니다. 부하 중의 시간 초과는 flaky로 격리하지 않습니다(lol 교훈 반영)
- **어디:** `verify_runtime.py`, `bin/verify`, `schemas/factory.schema.json`(`execution.heavy_concurrency`)
- **완료 조건:** 두 프로세스가 동시에 gate를 요청하면 직렬화되는지 통합 테스트(WSL). 부하 중 시간 초과 → 단독 재실행 통과 시나리오에서 flaky가 아니라 pass로 기록됩니다

#### 3.2 fast 예산 보정과 경보 하향

- bootstrap DoD 단계에서 fast 명령을 실제로 돌린 시간을 재서 `fast_budget_sec` 를 unit별로 정합니다: `max(60, ceil(실측 p50 × 2))`. 기존 전역 값은 기본값으로 남깁니다
- `BUDGET_ALERT` 는 **사람에게 올리지 않습니다.** 런 로그와 런 요약에만 남기고, 연속 5회가 넘으면 lead에게 "관련 테스트 선택이 안 되는지 확인" 한 줄을 출력합니다
- **어디:** `check.py`(DoD 실측), `compose.py`, `bin/verify`(escalation 대상 변경), `rules/verification.md.j2`
- **완료 조건:** 예산 초과 시 escalation 이벤트의 `to` 가 `human` 이 아닌지 단위 테스트. 픽스처 실측값으로 unit별 예산이 렌더되는지 확인합니다

#### 3.3 gate-guard 오탐 수정

| 오탐 | 원인 | 수정 |
|---|---|---|
| heredoc으로 넘긴 Python 본문이 `external-send` 로 막힘 | `SEGMENT_SPLIT` 이 줄바꿈으로 나눠 heredoc 본문 줄을 명령으로 봄 | 분할 전에 heredoc 본문(`<<'X'` ~ `X`)을 지웁니다 |
| `bin/gate-guard --check '<문자열>'` 자기 검사가 `merge` 로 막힘 | 인자 문자열 안의 명령을 검사함 | `bin/gate-guard` 자신의 호출은 검사하지 않습니다 |
| 로컬 `git branch -D factory/<slug>` 가 막힘 | 로컬과 원격 삭제를 구분하지 않음 | 로컬 `factory/*` 브랜치 삭제는 허용합니다. 원격 삭제(`push --delete`, `push :ref`)는 계속 막습니다 |

- **어디:** `templates/factory/bin/gate-guard`
- **완료 조건:** 위 3건이 통과하고, 기존 차단 사례(직접 push·force push·merge·원격 삭제)는 계속 막히는 회귀 테스트

### Phase 4 — UI 실기 확인을 증거로 (G4)

#### 4.1 실기 반영 명령

- unit 설정에 `run.apply` 를 추가합니다. 작업 결과를 실제 앱에 반영하는 명령입니다(예: herdr `npm run apply:factory`, 웹은 dev 서버 재시작)
- scan·analyze가 `package.json` 스크립트(`apply*`·`sync*`·`deploy:local*`)에서 후보를 찾고, 결정 콘솔에서 확정합니다
- **어디:** `detectors/node.py`, `prompts/analyze-unit.md`, `schemas/analysis.schema.json`·`factory.schema.json`, 결정 콘솔 카드

#### 4.2 실기 확인 증거

- 화면을 바꾸는 task(프론트엔드 unit, 또는 `**Kind:** ui`)는 통과 전에 아래 중 하나를 **권장**합니다. 없으면 L0'가 경고하고 런 요약·05-evidence에 "실기 확인 없음"으로 남깁니다. 통과를 막지는 않습니다(결정 3)
  1. E2E 증거(기존 `app-drive`, 도구가 있을 때)
  2. **사람 실기 확인 증거** — `bin/evidence human-check <slug> --task <X.Y> --items "<확인 항목>…" --result pass|fail --note "…"`
- **묶어서 묻습니다.** execute는 UI task가 green이 될 때마다 묻지 않고, 묶음이 끝나면 `run.apply` 를 한 번 실행한 뒤 확인 항목을 `AskUserQuestion` 하나로 모아 묻습니다. 사람 답은 task별 `human-check` 증거가 됩니다
- 확인 항목은 plan-decompose가 task의 Criteria에서 "눈으로 확인할 것"을 뽑아 `**Visual:**` 줄로 적습니다
- 스크린샷 자동 수집은 E2E 도구가 있는 unit에서만 `app-drive` 로 합니다. 없으면 사람 확인만 합니다
- **어디:** `evidence.py`(새 증거 종류, `strength()` 에 반영), `bin/evidence`, `skills/execute/SKILL.md.j2`, `skills/plan-decompose/SKILL.md.j2`, `rules/verification.md.j2`
- **완료 조건:**
  - UI task가 human-check 없이 통과할 때 경고가 나오는지 단위 테스트
  - 묶음 3개 task에 대해 확인 질문이 1번만 생성되는지 `loop_sim.sh` 로 확인
  - human-check `fail` 이면 해당 task가 execute로 돌아갑니다

### Phase 5 — 교훈을 대상 레포의 규칙으로 (G5)

#### 5.1 고정 순서에 정적 규칙 단계 추가

- `feedback-resolve` 의 교훈 고정 순서를 바꿉니다: **회귀 테스트 > 정적 규칙(대상 레포의 lint·의존성 규칙·디자인 토큰 규칙) > 산문 rule > hook**
- 정적 규칙은 대상 레포 worktree에 추가하고 같은 PR에 넣습니다. 오류 메시지에 "왜 막는지, 근본적으로 어떻게 고치는지"를 적습니다(Lauren Tan 사례)
- `lesson` 이벤트의 `kind` 에 `static` 을 추가합니다
- **어디:** `skills/feedback-resolve/SKILL.md.j2`(Step 7b), `bin/run-log`(lesson kind), `evidence.py`(05-evidence "고정된 교훈" 절)

#### 5.2 경계를 기계 규칙으로

- scan이 대상 레포의 lint 설정과 경계 도구를 감지합니다: `eslint-plugin-boundaries`·`eslint-plugin-import`(`no-restricted-paths`)·`dependency-cruiser`(TS/JS), `import-linter`(Python), `ArchUnit`(JVM)
- analyze가 `doc/architecture.md` 의 경계 규칙마다 "기계 규칙으로 옮길 수 있는가"를 표시합니다. 옮길 수 있는데 아직 없는 규칙은 **첫 작업 후보**로 `CLAUDE.md` 에 한 줄 올립니다(테스트 러너 없는 unit을 안내하는 방식과 같음)
- 다크모드처럼 **반복될 횡단 관심사**(색상은 디자인 토큰만 사용 등)는 feedback-resolve가 정적 규칙 후보로 먼저 제안합니다
- **어디:** `detectors/node.py`·`python.py`·`jvm.py`, `prompts/analyze-unit.md`, `doc/architecture.md.j2`, `CLAUDE.md.j2`
- **완료 조건:** 경계 도구가 있는 픽스처·없는 픽스처 감지 테스트. 렌더된 architecture 문서에 "기계 규칙 여부" 열이 나옵니다

### Phase 6 — 쓰이지 않는 장치를 opt-in으로

- 기본 렌더에서 빼고 `factory.yaml` 이나 결정 콘솔에서 켤 때만 렌더합니다. 기존 `{# when: … #}` 헤더를 씁니다

  | 장치 | 켜는 조건 |
  |---|---|
  | `bin/xreview`·Codex 교차 리뷰(L3) | `models.wrappers.xreview` 지정 |
  | `differential` skill | intake 유형 `migration` 이 예상되거나 사용자가 선택 |
  | `nightly-maintenance`·`ci-triage` skill | 해당 loop `enabled: true` |
  | `doc-update` skill | `loops.docs-sync.enabled: true` |
  | `app-drive` skill | unit에 E2E 도구가 있음(Phase 4와 연결) |

  `bin/judge` 일체는 opt-in이 아니라 삭제합니다(Phase 2.2)

- L3는 Codex 없이 senior-reviewer(Opus) 단독이 기본입니다
- `spec-validate`·`plan-refine` 은 plan 체인 안에서 쓰이므로 그대로 둡니다
- **어디:** 각 템플릿 머리의 `when` 조건, `compose.py` 기본값, `factory-check`(빠진 파일을 오류로 보지 않게), README 5절
- **완료 조건:** 기본 렌더에서 위 파일이 없고 `factory-check` 가 통과합니다. 각 조건을 켜면 렌더됩니다(픽스처 매트릭스 테스트)

## 6. 순서와 의존

```
0.1 ─▶ 0.2(기준선)
          │
          ├─▶ 1.1 ─▶ 1.2 ─▶ 1.3
          ├─▶ 2.1 ─▶ 2.2 ─▶ 2.3
          ├─▶ 3.3 (독립, 작음)
          ├─▶ 3.1 ─▶ 3.2
          ├─▶ 4.1 ─▶ 4.2
          └─▶ 6 (2.2 이후)
5.1 ─▶ 5.2 (Phase 1~4와 독립, 마지막)
```

권장 순서: **0 → 1 → 2 → 3.3 → 3.1·3.2 → 4 → 6 → 5.** Phase 1과 2가 체감 속도에 가장 큰 영향을 줍니다. 3.3은 작아서 아무 때나 끼울 수 있습니다.

## 7. 하지 않는 것 (보류)

| 항목 | 출처 | 보류 사유 | 다시 볼 조건 |
|---|---|---|---|
| goals 선언·묶인 제약 자동 지목·`harness-retro` 하네스 자기 수정 | `20261208` Phase 2~3 | 병목은 지표 자동화 없이도 분명했습니다(속도). 사용자 한 명의 데이터로는 실험 창을 채우기 어렵습니다 | Phase 0 지표가 한 달 쌓이고, 이 계획을 적용한 뒤에도 병목이 불분명할 때 |
| 스코어카드를 세션 시작·dispatch brief에 주입 | `20261208` Phase 1.3 | 컨텍스트가 이미 부족합니다(압축 16회). 넣으려면 2.1로 lead 부담을 먼저 줄여야 합니다 | 2.1 이후 압축 횟수가 절반 이하가 되면 |
| 땜질·주석 패턴 감지(L0') | 기사(Cursor 사례) | 실사용 데이터에 해당 사례가 없었습니다 | 리뷰 지적에 땜질이 반복될 때 |
| 의존성 업그레이드 dark loop | 기사(Tornhill) | 수요 신호가 없었습니다 | 사용자 요청 시 |
| 배포 후 revert 자동 추적·운영 신호 intake | 기사(OpenAI·Ramp) | `flawed` 1건, 운영 신호 연동 대상 없음 | fast lane `push` 전달을 쓰는 팩토리가 늘 때 |
| 코드 건강도 지표 | 기사(Dex Horthy) | 근거 데이터 없음 | Phase 0 도구에 쉽게 붙일 수 있으면 함께 |

## 8. 위험과 대응

| 위험 | 대응 |
|---|---|
| fast lane이 넓어져 검증이 약해짐 | 조건을 도구(`fast-push`·L0')가 기계적으로 다시 확인. 실행 증거는 생략하지 않음. Phase 0 지표로 fast lane 건의 `flawed` 비율을 따로 봄 |
| L1을 지우면 놓치는 것이 생김 | 범위 이탈은 결정적 검사로 대체. L1만으로 통과가 확정된 건은 199회 중 4회였음. 필요해지면 git 이력에서 되살림 |
| hook 기반 기록이 Claude Code 버전에 따라 깨짐 | 실패해도 종료 0. 누락은 `factory-stats` 가 transcript에서 보완 집계 |
| 실기 확인이 경고뿐이라 UI 결함이 다시 통과함 | 묶음 질문으로 확인 비용을 낮춤. `flawed` 비율을 Phase 0 지표로 보고, 늘면 필수로 올림 |
| heavy lock이 병렬 이득을 없앰 | 관련 테스트만 도는 fast는 lock 없음. lock 대기 시간을 런 로그에 남겨 Phase 0에서 확인 |
| opt-in 전환으로 기존 사용자가 기능을 잃음 | 결정 콘솔에서 켤 수 있음. 이미 생성된 팩토리는 영향 없음 |

## 9. 검증 전략

- 테스트는 **WSL에서** 실행합니다. Windows에서 돌리면 실제 레포에 커밋이 남습니다
- 착수 전 전체 테스트 통과 수를 이 문서 11절에 기록하고, 실패 0을 유지합니다
- 단위: 각 Task의 완료 조건
- 통합: 5개 픽스처 렌더 + `factory-check`, opt-in 조건 매트릭스
- E2E: `loop_sim.sh` 에 fast lane 정상 1·부정 3, 장부 호출 비율 검사, judge 0회, UI 묶음 확인 1회 시나리오 추가
- **효과 판정:** 개편 후 새로 만든 팩토리(또는 10절대로 이식한 팩토리)에서 2주 쓴 뒤 `bin/factory-stats` 로 아래 목표와 비교합니다

  | 지표 | 기준선 | 목표 |
  |---|---|---|
  | 작은 변경(fast lane 대상) 중앙 소요 시간 | 정식 plan 4시간 이상 | 30분 이하 |
  | 장부성 호출 / verify | 2.6 | 1.0 이하 |
  | task당 "계속 진행해" 사람 메시지 | 54건 / 26 slug | 절반 이하 |
  | 사람 escalation 중 잡음(예산·가짜 flaky) | 35건 | 0건 |
  | L1 judge 호출 | 199 | 0 |
  | 작업당 컨텍스트 압축 | 16회 / 26 slug | 절반 이하 |
  | `flawed` 비율 | 1/18 | 악화되지 않음(짝 지표) |

## 10. 이미 생성된 팩토리 이식 (선택)

시드 정책상 자동 전파하지 않습니다. 효과가 큰 것만 수동으로 옮길 수 있습니다.

| 팩토리 | 이식 권장 | 비고 |
|---|---|---|
| anchors-intranet | 3.3 gate-guard, 3.1 heavy lock, 3.2 예산 하향, 2.2 L1 끄기 | fast lane은 이미 있음(`issue-run`). 시드 버전이 나오면 비교만 |
| herdr-custom-ui | 4.1·4.2 실기 확인, 1.1 fast lane, 2.2 | UI 실기 확인 수요가 가장 큼 |
| lolesports-manager | 3.1 heavy lock(가짜 flaky의 원인), 2.3 작성자 분리 범위 | 병렬 dispatch가 가장 많음 |

## 11. 기준선과 구현 기록

- **착수 전 테스트(WSL, gate `-m ""`):** 538 passed (60초)

### Phase 0 — 기준선 (`bin/factory-stats`, 2026-12-09 측정, 전체 기간)

| 팩토리 | 장부성 호출/verify | 리드 토큰 비중 | 컨텍스트 압축 | 경로 소요 중앙값 | L1 judge 호출 / L1만으로 통과 | 사람 escalation |
|---|---|---|---|---|---|---|
| intranet | 2.37 | 0.85 | 7 | fast 12.0분(n=5) · plan 286.6분(n=3) | 60 / 3 | 26 |
| herdr | 2.57 | 0.83 | 7 | plan 291.1분 | 71 / 2 | 2 |
| lol | 2.8 | 0.41 | 3 | — | 68 / 0 | 10 |

### Phase 2.2 — L1 judge 삭제 (구현 완료)

- 삭제: `bin/judge`·`bin/judge-eval`·`prompts/judge/`·`evals/judge/`·`judge_eval.py`·`tests/judge/`·judge 회귀 CI 작업, 결정 콘솔의 judge provider 카드, preflight의 TypeSafe·OpenRouter·Ollama 감지, providers(claude·codex만 남김), `dark_policy.judge_unclear`, `run-log` judge 이벤트, 런 요약의 판정 호출 표
- 옮김: `judge.escalation` → `verification.escalation`(l3 2 · human 3), `judge.accept_threshold` → `models.wrappers.xreview.threshold`(0.8). `verdict` 스키마는 xreview가 쓰므로 유지
- 대체: scope-drift 질문 → L0' 결정적 검사(task `**Paths:**` 또는 `**Files to Modify:**` 밖의 비테스트 변경 → `L2_REQUIRED: scope-drift`, 경로를 적지 않은 task는 검사 안 함). n/a task의 task-done 질문 → `L2_REQUIRED: task-done`. criteria-coverage 질문 → 없앰(V0 설계 승인과 red-check가 이미 담당). intake 분류 → lead가 정하고 불확실하면 사용자에게 묻기
- 바뀐 판정: 통과 후보가 red zone 변경이면 `3 · L3_REQUIRED: red-zone`(이전에는 skill이 L1 뒤에 L3로 보냄)
- 이전 기록 호환: 증거의 `L1` 판정·run 로그의 `judge` 이벤트는 그대로 읽힙니다(`LEVEL_RANK`, `factory-stats` 의 "(이전) L1" 행)
- 테스트(WSL gate): **511 passed** (judge 전용 테스트 삭제분 반영, 실패 0). 생성물에 judge 흔적이 없는지 보는 `test_no_judge_left_in_rendered_factory` 추가

### Phase 1 — fast lane·경로 선택·중복 확인 (구현 완료)

- 1.1 새 `/quick` skill(`fast_lane.enabled` 가 false면 생성 안 함), `bin/evidence fast-lane <unit> <slug>`(`verify_runtime.fast_lane_check`): 0 전달 가능 · 1 아직 안 됨(커밋 안 한 변경·fast green 없음/실패·green 이후 코드 변경 — `diff_sha` 비교·yellow characterization 없음) · 3 승격(red zone·diff 상한 초과·테스트 약화). 스키마 `fast_lane{enabled, diff_lines_max}`, compose 기본 `{true, 400}`. loops·verification rule에 fast lane 절, CLAUDE.md 시작하는 법에 `/quick`
- 1.2 intake: lead 분류에 불확실성(low·mid·high)과 경로(quick·plan) 추가, 00-intake.md에 불확실성·경로·겹치는 작업 기록, 00-intake HTML은 요청 시에만
- 1.3 `bin/evidence overlap "<요청>" [--paths …]`(`evidence.overlap`): spec 키워드(2개 이상), 미완료 task 제목·경로, 열린 worktree slug·변경 파일 경로. intake 2단계·quick 1단계에서 호출
- 테스트: loop_sim fast lane 정상 1 · 부정 3(+ 커밋 안 한 변경), `tests/unit/test_fast_lane.py` 4건. WSL gate **515 passed**

### Phase 2.1 — 기록을 기계로 (구현 완료)

- `bin/verify`: task 증거가 없으면 자동 초기화(task_base = worktree HEAD), `--red-check` 통과 뒤 L0' 판정(`evidence.check_task`)을 이어서 실행해 `L0' 판정: <verdict> (코드 N)` 블록을 출력(종료 코드는 그대로, `--no-check` 로 끔)
- SubagentStop hook(항상 켬, 동기 15초): `bin/run-log subagent_stop -` → `hooks.subagent_stop` 이 transcript 첫 메시지의 `[<slug>/<task>]` 태그로 dispatch 이벤트를 남기고, reviewer 보고 끝의 ```` ```verdict ```` 블록을 판정으로 기록(`by=역할`). hook 오류는 note 이벤트로만 남고 막지 않음
- `bin/evidence status [<slug>]`(`evidence.status`): task별 상태(green·red·fail·판정·마지막 실패)와 fast lane 증거. status skill·진행 보고가 이 출력을 씀
- 수동 단계 제거: execute의 `evidence init`·`run-log dispatch`, verify의 판정 기록(대체 경로로만 남김). HTML은 사람이 결정하는 지점에서만 생성(work-discipline)
- 테스트: `tests/unit/test_hooks.py` 4건, loop_sim 정상 경로(자동 초기화·L0' 블록·status), settings hook 집합. WSL gate **519 passed**

### Phase 2.3 — check 작성자 분리 축소 (구현 완료)

- plan-decompose: `**Check Author:** qa-engineer` 는 red zone(risk_paths)을 건드리는 task에만. intake 위험 high만으로는 분리하지 않음

### Phase 3 — 경보 잡음 제거 (구현 완료)

- 3.1 `verify_runtime.HeavyLock`: 원자적 mkdir 슬롯 `logs/.locks/heavy-N`(`execution.heavy_concurrency`, 기본 1). gate tier·`test_all` 대체 실행은 lock 안에서, fast의 실패 재실행은 재실행 구간만 lock. 죽은 pid(같은 호스트)·3시간 넘은 lock 회수(Windows는 `OpenProcess` 로 확인). 시간 초과는 단독 재실행 1회 → 통과면 `pass`(note 기록), 아니면 `timeout`. attempt에 `heavy`·`lock_wait_s`
- 3.2 DoD(`check --verify`)가 fast 실측으로 `doc/bootstrap/fast-budget.json` 작성(`max(60, ceil(실측×2))`). 예산 해석: `units[].fast_budget_sec` → 실측 → `verification.fast_budget_sec`. 연속 초과는 run 로그 `note(kind=fast_budget)` 만 — 사람 escalation 없음. 5회 연속이면 lead에게 관련 테스트 선택 확인 한 줄
- 3.3 gate-guard: heredoc 본문 제거(단 bash·sh·ssh·eval 등 셸에 넘기는 heredoc은 검사), `bin/gate-guard` 단독 호출만 건너뜀(`&&`·`;`·`|` 로 이으면 검사), 로컬 `git branch -D factory/*` 허용(`-r`·다른 브랜치 섞이면 차단)
- 테스트: `tests/unit/test_heavy_lock.py` 7건(두 프로세스 직렬화·슬롯 2개·stale 회수·단독 재실행 pass·flaky 유지·예산 해석), gate-guard 차단 8건·허용 6건 추가, 예산 escalation 없음 통합 테스트. WSL gate **539 passed**

### Phase 4 — UI 실기 확인을 증거로 (구현 완료)

- 4.1 `units[].run.apply`: 스키마는 `run` 을 start+health **또는** apply만으로 허용(TUI·데스크톱 앱). node 감지기가 `apply*`·`sync*`·`deploy:local*` 스크립트를 `apply_candidates` 로 내고, 분석 프롬프트·스키마에 `run.apply`, 결정 콘솔 B2에 "실제 앱 반영 명령" 카드, compose가 `run.apply` 로 반영. 프론트엔드 판정(app-drive·S4 권장)은 `run.start` 기준으로 좁힘
- 4.2 task `**Visual:** a; b`(또는 목록, `**Kind:** ui` 면 기본 항목) → 증거 `visual`. `bin/evidence human-check <slug> --task X --result pass|fail [--items …] [--note …]` → `human_checks[]`(확인 시점 시도 수·diff 지문 포함). `evidence.ui_check`: e2e · human · fail · stale(확인 뒤 새 green 또는 diff 변경) · none
  - L0': fail → 코드 1 `EXECUTE: human-check fail`, none·stale → 경고만(결정 3). 사람 pass는 S4 권장 미달 경고를 "사람 확인으로 대신함"으로 바꿈. 05-evidence에 "실기 확인" 표
  - `bin/evidence visual-batch <slug>`: 묶음 끝에 확인할 UI task 목록과 `run.apply` 명령을 한 번에 — execute 5b가 이것으로 `AskUserQuestion` 한 번만 묻고 task별 human-check를 기록. plan-decompose에 `**Visual:**` 줄, verification rule에 실기 확인 절
- 완료 조건 대응: "묶음 3개 task → 질문 1번"은 loop_sim 대신 `visual_batch` 단위 테스트로 확인(질문 생성 지점이 이 명령 하나이므로)
- 테스트: `tests/unit/test_human_check.py` 8건. WSL gate **546 passed**

### Phase 6 — 쓰이지 않는 장치를 opt-in으로 (구현 완료)

- 결정 콘솔 F에 "추가 장치(opt-in)" 다중 선택 카드(docs-sync·differential·xreview(codex 있을 때만)·nightly-maintenance·ci-triage, 기본 모두 끔). compose: 고른 loop만 `enabled`, `verification.differential` 은 고르면 `auto` 아니면 `off`, `models.wrappers.xreview` 는 고르고 codex 하네스가 켜졌을 때만. `LOOP_DEFAULTS["docs-sync"]` 기본 false
- render: `.j2` 가 아닌 파일의 조건부 생성 `PATH_WHEN`(doc-update skill ← `loops["docs-sync"].enabled`, `bin/xreview`·`schemas/verdict.schema.json` ← `models.wrappers.xreview is defined`). nightly·ci-triage에 `when` 헤더(비활성이면 생성 안 함), app-drive는 `run.start` 가 있는 unit이 있을 때만(계획의 "E2E 도구 있음" 조건은 이식 중 lolesports가 E2E 도구 없이 app-drive를 쓰는 것을 확인해 완화 — context `drive_units`)
- 참조 정리: settings의 `Bash(bin/xreview:*)`, feedback-resolve의 `/doc-update` 안내, loops 그래프의 `[docs-sync]`, intake의 differential 안내를 조건부로. `factory-check` 는 활성 loop의 skill만 요구하므로 그대로 통과
- 테스트: 기본값(opt-in 모두 끔) 렌더에 위 파일이 없음, `test_optin_matrix`(조건 5개 각각 켜면 생성). WSL gate **547 passed**

### Phase 5 — 교훈을 대상 레포의 규칙으로 (구현 완료)

- 5.1 feedback-resolve Step 7b 고정 순서 **테스트 > 정적 규칙(static) > rule > hook**. 정적 규칙은 대상 레포 worktree의 lint·의존성 규칙에 추가하고 같은 PR에, 오류 메시지에 이유·근본 수정법. 횡단 관심사(다크모드 등)는 정적 규칙을 먼저 제안. `bin/run-log lesson` 이 kind(`test|static|rule|hook|note`)를 검사하고, 05-evidence "고정된 교훈"에 한글 종류명
- 5.2 감지기 `boundary_tools`: node(eslint-plugin-boundaries·dependency-cruiser·eslint `no-restricted-paths|imports`), python(import-linter), jvm(ArchUnit) → compose가 `units[].boundary_tools` 로. 분석 스키마·프롬프트에 `structure.boundary_machine[{boundary, enforceable, how}]`. architecture 경계 규칙을 "기계 규칙?" 열이 있는 표로, 경계가 있는데 도구가 없는 unit은 CLAUDE.md에 "첫 작업 후보: 경계 lint 규칙 도입" 한 줄
- 테스트: `tests/unit/test_boundary_rules.py` 2건(감지 있음·없음, 렌더 열·첫 작업 후보), lesson 순서·kind 검사 1건. WSL gate **550 passed**

## 12. 결정 (2026-12-09)

| # | 질문 | 결정 |
|---|---|---|
| 1 | fast lane 전달 방식 | **draft PR** — 직접 push 옵션은 만들지 않음 |
| 2 | L1 judge 처리 | **지금 삭제** |
| 3 | UI 실기 확인 | **경고** — 통과를 막지 않음 |
| 4 | 착수 범위 | **전체**(Phase 0~6) |
| 5 | `20261208` 계획 | **이 계획으로 대체** — 그 문서 상태 줄에 표시 |

## 13. 출처

- Gergely Orosz, *What's a "software factory" anyway?* — https://newsletter.pragmaticengineer.com/p/what-is-a-software-factory (Hitachi·SDC 사례, Dex Horthy의 dark factory, Lauren Tan의 검증 피라미드, Adam Tornhill의 불확실성 모델, Will Larson의 개발 루프 최적화)
- 실사용 데이터: `anchors-intranet-factory`·`factory-herdr-custom-ui`·`lolesports-manager-factory` 의 `logs/runs/*.jsonl`, `logs/evidence/`, Claude Code 세션 transcript(`~/.claude/projects/`), intranet 팩토리의 로컬 변경(`issue-run`·`bin/issue-push`·`factory.yaml` 수정)
- 이전 계획: `doc/specs/20261208-성과-피드백-자기개선-하네스/00-plan.md`
