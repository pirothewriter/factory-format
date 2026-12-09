# factory-format — 소프트웨어 팩토리 부트스트래퍼

여러 프로젝트에 적용할 **소프트웨어 자동공장(software factory)** 의 시드 저장소입니다.
clone한 뒤 `./bootstrap.sh` 를 실행하면 대상 레포를 분석하고, 그 프로젝트 전용 팩토리 디렉토리(Claude Code 에이전트 세팅)를 만들어 줍니다.

```bash
git clone <this-repo> factory-format && cd factory-format
./bootstrap.sh
cd <생성한-팩토리-경로> && claude
```

## 1. 개념

[Addy Osmani, *Loop Engineering*](https://addyo.substack.com/p/loop-engineering) · [*Software Factories, Light and Dark*](https://addyo.substack.com/p/software-factories-light-and-dark) · [*Agentic Verification*](https://addyo.substack.com/p/agentic-verification)을 바탕으로 합니다.

- **loop** — 프롬프트를 직접 치는 대신, 에이전트를 반복 구동하는 루프를 설계합니다: intake → plan → execute → verify → pr → feedback / docs-sync
- **harness** — 루프가 도는 환경: 역할별 에이전트, 규칙, 🚧 gate, 상태 파일(`doc/specs/<slug>/`)
- **factory** — 여러 대상 레포를 아우르는 harness + loop 묶음
- **dark / lit** — loop마다 사람이 볼지(lit) 자동으로 넘길지(dark)를 정합니다. 계획 승인(plan)과 merge(pr)는 항상 lit입니다
- **검증** — 품질은 리뷰가 아니라 에이전트가 **스스로 돌리는 검증 루프**에서 나오고, 사람은 diff가 아니라 **증거**를 보고 출하를 결정합니다. 세 가지를 구분합니다: **검증**(실행 가능한 oracle이 증거를 만듦) · **판정**(증거가 충분한지 결정 — 결정적 규칙 먼저) · **리뷰**(새 컨텍스트의 비평). 별도 판정 모델은 쓰지 않습니다 — 범위 이탈도 diff와 task 경로로 기계가 셉니다

  | 단계 | 언제 | 하는 일 |
  |---|---|---|
  | V0 성공 정의 | plan | task마다 Criteria→Check·요구 강도·check 작성자. **사람이 검증 설계를 승인**(`bin/evidence design`) |
  | V1 내부 루프 | execute | check 먼저(red) → 구현(green), `bin/verify --tier fast` 반복. 위험한 task는 qa-engineer가 check를 쓰고 engineer는 구현만 |
  | V2 증거 감사 | verify | L0 `bin/verify --red-check` → L0' `bin/evidence check`(실행 증거·강도·범위 이탈) → L2 → L3 → 사람 |
  | V3 통합 gate | PR 전 | `bin/verify --tier gate`(전체·E2E·differential) |
  | V4 출하 판단 | PR | 사람이 `05-evidence.html`·PR 요약을 보고 merge |

- **oracle 강도** — S4 E2E·differential > S3 property·model(상태 머신)·실제 경계 integration > S2 구별하는 unit(red-check ok) > S1 구별 미확인 > S0 정적 검사만. 요구 강도(일반 S2 · risk_paths S3 · 상태머신/결제/인증 gate S3)보다 낮으면 dark로 통과하지 못하고 리뷰를 거치며, 2단계 이상 낮으면 사람이 증거를 확인합니다. 화면 변경은 S4 권장
- **검증 장치**
  - **check-first · red-check:** 구현 전 실패 기록 필수, 구현만 되돌린 사본에서 새 테스트가 실패해야 함(아니면 아무것도 검사하지 않는 테스트)
  - **fast / gate:** 매 사이클은 관련 테스트만(예산 60초), PR 전에는 전체·E2E. 출력은 실패만 짧게, 실행 환경은 고정
  - **flaky 격리:** 재실행으로 결과가 바뀌면 통과가 아니라 `doc/quarantine.md` 로 — 사람이 결정
  - **강한 oracle:** property(평문 불변식), differential(옛 시스템 = oracle, 승인 차이는 사유 필수), E2E(`app-drive` 가 UI와 API 응답을 함께 기록)
  - **교훈 고정:** 리뷰 지적·사람에게 넘어간 실패는 회귀 테스트 > 정적 규칙 > rule > hook 순서로 고정(`feedback-resolve`)
  - **루프 건강도:** fast 시간·flaky·red-check 실패율·재dispatch·판정 단계, 런 결과(success·flawed·blocked·manual)·성공 변경당 dispatch/시도·사람 개입 간격을 런 요약에(`bin/evidence health`)
  - **테스트 약화 감지:** 기존 테스트 삭제·assertion 감소·skip/only 추가는 dark로 통과하지 못합니다(L0' test-integrity)
  - **예산·진전 없음:** task당 fast 시도 상한(`**Budget:**`, 기본 8)과 "같은 diff·같은 실패" 반복에서 멈춥니다(`🛑 BUDGET_STOP`·`🛑 NO_PROGRESS`). 리뷰가 3번 통과하지 못하면 고치지 않고 rework(`bin/evidence rework`)
  - **zone 지도:** red(`risk_paths`) · yellow(바꾸기 전 현재 동작을 테스트로 고정) · green
- **기계적 gate** — 🚧 gate는 지시문만이 아니라 PreToolUse hook(`bin/gate-guard`)과 deny로 막습니다: 직접 push·force push·merge·외부 전송·publish·대상 레포 원본 수정
- **V2 판정 라우팅** — 싼 판정부터, 모자라면 올립니다

  | 단계 | 판정자 | 언제 |
  |---|---|---|
  | L0 | `bin/verify` — fast tier + red-check(engineer가 같은 코드로 통과한 결과가 있으면 재사용) | 항상 먼저 |
  | L0' | `bin/evidence check` — 실행 증거 무결성·강도·task 경로 밖 변경(모델 없음) | L0 직후 |
  | L2 | reviewer (Sonnet) | 강도 부족 · 범위 이탈 · n/a task · 테스트 약화 |
  | L3 | senior-reviewer (Opus) + Codex 교차 리뷰 | 같은 실패 2회 · red zone 변경(L2 대신) |
  | 사람 | 사용자 | 같은 실패 3회 · 강도 2단계 이상 부족 · flaky |

- **역할별 모델** — lead는 Opus(`opusplan`), 구현은 Sonnet, 탐색·문서는 Haiku처럼 단계마다 다른 모델을 씁니다. 모두 `factory.yaml` 한 곳에서 바꿉니다
- **사용 지표** — `bin/factory-stats` 가 run 로그와 Claude Code 세션 기록을 사후 집계합니다(경로별 소요·사람 escalation·장부성 호출/verify·리드 토큰 비중·압축 횟수)

## 2. 요구사항

| 구분 | 항목 |
|---|---|
| 필수 | bash (Windows는 Git Bash), [Claude Code CLI](https://code.claude.com) (헤드리스 플래그 지원 버전 — `bootstrap.sh` 가 기능 감지로 확인), Python 3.10+, git, jq |
| 선택 | `gh` (draft PR 자동 생성), Codex CLI (교차 리뷰·Codex 하네스) |

Python 의존성(PyYAML·Jinja2·jsonschema)은 첫 실행 때 `.venv` 에 자동 설치됩니다(`uv` 가 있으면 `uv` 사용).

## 3. 빠른 시작

```bash
./bootstrap.sh
```

1. **환경 확인** — 필수 도구와 선택 도구를 감지합니다
2. **프로젝트 정보** — 이름, 목적 한 줄, 대상 레포 경로(여러 개·모노레포 가능), 팩토리를 만들 경로(직접 입력, 이미 있으면 거부)
3. **스캔** — TS/JS(npm·pnpm·yarn·bun), Python(uv·poetry·pip), JVM(Gradle·Maven, 멀티 프로젝트)의 스택·verify 명령(fast/gate)·테스트 위치·property/E2E 도구·앱 실행 진입점(dev 스크립트·FastAPI·Spring Boot·compose)·모노레포·CI를 LLM 없이 감지합니다(그 밖의 스택은 LLM 분석)
4. **분석** — `claude -p` (Sonnet, 읽기 전용 도구)로 레이어·경계·계약·위험 경로를 분석하고 역할 구성, 앱 실행 방법(run), 사용자 흐름 초안(feature map, 최대 5개)을 제안합니다
5. **결정** — 브라우저로 **결정 콘솔 HTML**이 열립니다(아래 4절)
6. **생성** — `factory.yaml` 을 확정하고 팩토리를 렌더합니다
7. **DoD 검사** — placeholder 0개, 구조 일치, **verify 명령을 실제로 실행해 통과**하는지 확인합니다(실행 전 확인을 받습니다)
8. **마무리** — git init과 첫 커밋(선택), 다음 단계 안내

옵션: `./bootstrap.sh --help` (비대화형 `--answers/--analysis-fixture/--decisions/--yes`, `--dry-run`, `--check <factory>`)

## 4. 결정 콘솔

분석 결과(위험 등급, unit, verify 명령 fast/gate, 앱 실행 방법·E2E·feature map, 역할·모델, 도메인 규칙·gate, loop 모드 등)를 카드로 보여주고 추천안을 표시합니다.

- 핵심 항목을 고르면 하단 버튼이 켜집니다
- **[JSON 다운로드]** → 터미널이 `~/Downloads/factory-decisions-<runId>.json` 을 자동 감지합니다
- 또는 **[JSON 복사]** → 터미널에 붙여넣기(끝에 `---END---` 가 포함되어 자동 종료)
- 고르지 않은 비핵심 항목은 추천안으로 채워집니다

같은 콘솔은 생성된 팩토리 안에서도 계획 승인용으로 쓰입니다(`bin/console`).

## 5. 생성되는 팩토리

```
<factory>/
├─ CLAUDE.md                 # 프로젝트·unit·역할·loop·gate 요약 (항상 로드)
├─ AGENTS.md / .codex/       # Codex 하네스 (선택, 같은 출처에서 렌더)
├─ factory.yaml              # 단일 출처: 모델·provider·loop·gate
├─ .claude/
│  ├─ settings.json          # lead 모델, 모델 pin, 권한(verify 명령·draft PR·bin/*)
│  ├─ agents/<role>.md       # 역할별 subagent (model·effort frontmatter)
│  ├─ rules/                 # 언어·작업 순서·git gate·dispatch·판정 cascade·loop·도메인 규칙
│  └─ skills/                # intake·quick·plan·plan-*·spec-*·execute·verify·pr·feedback·status·cr (+ opt-in)
├─ bin/                      # verify · evidence · gate-guard · wt · run-log · console · factory-check · factory-sync · factory-stats (+ xreview opt-in)
├─ doc/                      # architecture · dispatch-contract · rubrics · standards(code·testing) · quarantine
│  ├─ bootstrap/             # 부트스트랩 이력(분석·결정·사용량·verify 리포트·STATUS)
│  ├─ reports/               # 사람용 HTML
│  └─ specs/<slug>/          # 작업 산출물 00~05 (md + HTML), 05-evidence = 검증 증거. slug = <intake 연월일>-<한글 요약> (예: 20261016-채팅-스크롤-버그-수정)
└─ logs/
   ├─ runs/                  # 판정·dispatch·loop 런 로그 (jsonl)
   └─ evidence/<slug>/       # task별 증거 JSON(red·green·red-check·판정)
```

대상 레포는 직접 수정하지 않고, `bin/wt create <unit> <slug>` 로 만든 worktree(`<factory>/.worktrees/`)에서만 작업합니다.

**opt-in 장치** — 기본 렌더에는 없고 부트스트랩 결정 콘솔 F "추가 장치"에서 고르거나 `factory.yaml` 에 설정한 뒤 렌더할 때 생성됩니다(`bin/factory-sync` 는 모델 설정만 동기화하므로, 이미 만든 팩토리에 켜려면 시드 템플릿에서 파일을 가져옵니다).

| 장치 | 켜는 조건 |
|---|---|
| `bin/xreview`(L3 Codex 교차 리뷰) | `models.wrappers.xreview` 지정(+ Codex 하네스). 없으면 L3는 senior-reviewer 단독 |
| `differential` skill | `verification.differential: auto` |
| `doc-update` skill(docs-sync loop) | `loops.docs-sync.enabled: true` |
| `nightly-maintenance`·`ci-triage` skill | 해당 loop `enabled: true` |
| `app-drive` skill | unit에 `run.start`(앱 기동 명령)가 있음 |

작은 변경은 `/quick`(fast lane — 결과는 draft PR), 범위가 열린 요청은 `/plan` 으로 갑니다. 진행 상황은 `bin/evidence status [<slug>]`, 화면 변경의 사람 확인은 `bin/evidence visual-batch <slug>` → `bin/evidence human-check` 입니다.

## 6. 모델 바꾸기

`factory.yaml` 에서:

- `models.roles.<role>.model` — subagent 역할. Claude Code 안에서 실행되므로 **Claude 모델만** 씁니다(`haiku`·`sonnet`·`opus`·`fable`·`opusplan`·`claude-*` 전체 ID)
- `models.wrappers.xreview` — (opt-in) `bin/xreview`(Codex 교차 리뷰) 래퍼. provider는 `kind: codex-cli`, `threshold`(기본 0.8) 이상 확신일 때만 pass/fail로 받습니다

고친 뒤 `bin/factory-sync` 로 에이전트 정의와 settings에 반영합니다(Phase 2).

검증 설정도 `factory.yaml` 에 있습니다.

- `units[].verify.fast` / `.gate` — fast는 매 검증 사이클, gate는 PR 전. `$CHANGED_FILES`·`$CHANGED_TESTS` 를 쓰면 변경 파일 관련 테스트만 돌고, 비면 `fast.test_all` 로 대체합니다
- `units[].tests.globs` — 테스트 파일 판별(red-check가 테스트와 구현을 나누는 기준), `tests.junit` — JUnit XML 경로(실패 요약 정밀화)
- `verification` — `check_first`(required·risk_only·advisory), `red_check`, `flaky.reruns`·`action`, `fast_budget_sec`(기본 60 — unit별 `units[].fast_budget_sec` 나 DoD 실측 `doc/bootstrap/fast-budget.json` 이 우선)·`fast_budget_alert_after`(기본 2회, 사람에게 올리지 않고 런 로그에만), `lessons`, `differential`, `property`, `escalation`(같은 task 실패 몇 회에 L3·사람으로 올릴지, 기본 2·3)
- `execution.heavy_concurrency` — gate tier·`test_all` 대체·실패 재실행을 머신 lock(`logs/.locks/heavy-N`)으로 묶는 동시 상한(기본 1)
- `fast_lane` — `/quick` 사용 여부와 diff 상한(기본 켬, 400줄)
- `units[].run.apply` — UI 작업을 실제 앱에 반영하는 명령(사람 실기 확인 전에 묶음당 한 번)

## 7. 비용·보안 주의

- **토큰·금액 예산 상한은 없습니다.** task당 fast 시도 상한(`verification.attempt_budget`, 기본 8)만 있습니다. 사용량은 `doc/bootstrap/usage.jsonl`, `logs/runs/*.jsonl` 에 기록됩니다
- **병렬 dispatch 상한이 없습니다**(`execution.parallel_max: null`). 구독 한도를 보며 조정하세요
- 외부로 보내는 것은 Codex 교차 리뷰(켠 경우)의 diff뿐입니다
- **draft PR 생성만 자동**입니다. merge·ready 전환·이슈·코멘트·force push는 사람 승인 gate이며 `bin/gate-guard` hook이 실행 전에 막습니다(사람은 `! <명령>` 으로 직접 실행)
- 분석 단계의 `claude -p` 는 Read/Grep/Glob만 허용하고 `.env*`·`*.pem`·`*.key` 읽기를 막습니다
- DoD의 verify 명령은 **원본 레포 경로에서** 실행됩니다(실행 전 확인). 빌드 산출물이 생길 수 있습니다

## 8. 기존 팩토리와 업그레이드

- 이미 존재하는 팩토리 경로는 **거부**합니다(덮어쓰지 않음)
- 시드를 업데이트해도 **기존 팩토리에는 전파되지 않습니다**. 생성된 팩토리는 독립적으로 진화합니다
- 팩토리 상태 재검사: 팩토리 안에서 `bin/factory-check`, 또는 시드에서 `./bootstrap.sh --check <factory>`

## 9. 시드 개발

- 루트 `.claude/` 는 **이 시드 저장소를 개발하기 위한 설정**(claudeflow 워크플로)입니다. 생성물 템플릿은 `templates/factory/` 에 있습니다
- 설계 문서: `doc/specs/software-factory-bootstrapper/`(부트스트래퍼), `doc/specs/agentic-verification-loop/`(증거 기반 검증 루프) — brainstorm · spec · tasks · implementation, 각 HTML 포함

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest                    # fast tier: 단위·통합, 병렬, slow(E2E) 제외 — 매 사이클
.venv/bin/python -m pytest -m ""              # gate: slow(E2E) 포함 전부 — PR 전·CI
tests/e2e/bootstrap_e2e.sh                    # fixture 5종으로 bootstrap 전체 흐름 (LLM·네트워크 없음)
tests/e2e/loop_sim.sh                         # 생성된 팩토리 안에서 검증 루프 한 바퀴(정상 1·부정 3)
```

CI: `.github/workflows/ci.yml` — ubuntu·macOS에서 pytest와 E2E(bootstrap·loop-sim)를 돌립니다.

```
```

| 경로 | 내용 |
|---|---|
| `bootstrap.sh` | 진입점 (단계 진행·입출력) |
| `lib/factory_bootstrap/` | preflight · intake · scan(+detectors) · analyze · decide · compose · render · check · console |
| `schemas/` | 단계 간 계약 JSON Schema |
| `prompts/` | 헤드리스 분석 프롬프트 |
| `console/` | 결정 콘솔/문서 HTML 템플릿 (오프라인 동작) |
| `templates/factory/` | 생성물 Jinja2 템플릿 |

## 10. 라이선스·고지

생성되는 팩토리의 plan·spec 계열 skill 일부는 [claudeflow](https://github.com/kennyjpowers/claude-flow)(`@33strategies/claudeflow` v2.0.0, MIT, © 2025 Kenneth Priester)를 한국어로 옮기고 수정한 것입니다. 전문은 `templates/factory/THIRD_PARTY_NOTICES.md` 에 있습니다.
