# factory-format — 소프트웨어 팩토리 부트스트래퍼

여러 프로젝트에 적용할 **소프트웨어 자동공장(software factory)** 의 시드 저장소입니다.
clone한 뒤 `./bootstrap.sh` 를 실행하면 대상 레포를 분석하고, 그 프로젝트 전용 팩토리 디렉토리(Claude Code 에이전트 세팅)를 만들어 줍니다.

```bash
git clone <this-repo> factory-format && cd factory-format
./bootstrap.sh
cd <생성한-팩토리-경로> && claude
```

## 1. 개념

[Addy Osmani, *Loop Engineering*](https://addyo.substack.com/p/loop-engineering) · [*Software Factories, Light and Dark*](https://addyo.substack.com/p/software-factories-light-and-dark)를 바탕으로 합니다.

- **loop** — 프롬프트를 직접 치는 대신, 에이전트를 반복 구동하는 루프를 설계합니다: intake → plan → execute → verify → pr → feedback / docs-sync
- **harness** — 루프가 도는 환경: 역할별 에이전트, 규칙, 🚧 gate, 상태 파일(`doc/specs/<slug>/`)
- **factory** — 여러 대상 레포를 아우르는 harness + loop 묶음
- **dark / lit** — loop마다 사람이 볼지(lit) 자동으로 넘길지(dark)를 정합니다. 계획 승인(plan)과 merge(pr)는 항상 lit입니다
- **판정 cascade** — "완료"는 주장일 뿐 증거가 아닙니다. 싼 판정부터 쓰고 불확실할 때만 비싼 판정으로 올립니다

  | 단계 | 판정자 | 언제 |
  |---|---|---|
  | L0 | verify 명령(테스트·린트·타입) | 항상 먼저 |
  | L1 | `bin/judge` — 판단 전용 모델 [Jev](https://openrouter.ai/typesafe/jev-1.13) (없으면 Claude Haiku) | P ≥ 0.8이면 수용 |
  | L2 | reviewer (Sonnet) | L1이 확신 못 할 때 |
  | L3 | senior-reviewer (Opus) + Codex 교차 리뷰 | 같은 실패 2회 |
  | 사람 | 사용자 | 같은 실패 3회 |

- **역할별 모델** — lead는 Opus(`opusplan`), 구현은 Sonnet, 탐색·문서는 Haiku, 판정은 Jev처럼 단계마다 다른 모델을 씁니다. 모두 `factory.yaml` 한 곳에서 바꿉니다
- **질문별 판정 라우팅** — 판단 전용 모델이 약한 질문(다단계 정책 판단)은 `judge.routes` 로 LLM에 보냅니다. 실측 기준선은 `tests/judge/README.md`

  | 질문 | 판정자 | 일치율 | 시간 |
  |---|---|---|---|
  | 분류·완료·범위 이탈 | Jev | 82~100% | 약 0.25초 |
  | 리뷰 수준 | Haiku | 91% | 약 5초 |
  | (공통) | | 확신 오판 0 | |

## 2. 요구사항

| 구분 | 항목 |
|---|---|
| 필수 | bash, [Claude Code CLI](https://code.claude.com) (헤드리스 플래그 지원 버전 — `bootstrap.sh` 가 기능 감지로 확인), Python 3.10+, git, jq |
| 선택 | `TYPESAFE_API_KEY` (Jev 직결 판정, 권장) 또는 `OPENROUTER_API_KEY` (OpenRouter 경유), `gh` (draft PR 자동 생성), Codex CLI (교차 리뷰·Codex 하네스), Ollama (로컬 판정 provider) |

Python 의존성(PyYAML·Jinja2·jsonschema)은 첫 실행 때 `.venv` 에 자동 설치됩니다(`uv` 가 있으면 `uv` 사용).

## 3. 빠른 시작

```bash
./bootstrap.sh
```

1. **환경 확인** — 필수 도구와 선택 도구를 감지합니다
2. **프로젝트 정보** — 이름, 목적 한 줄, 대상 레포 경로(여러 개·모노레포 가능), 팩토리를 만들 경로(직접 입력, 이미 있으면 거부)
3. **스캔** — TS/JS(npm·pnpm·yarn·bun), Python(uv·poetry·pip), JVM(Gradle·Maven, 멀티 프로젝트)의 스택·verify 명령·모노레포·CI를 LLM 없이 감지합니다(그 밖의 스택은 LLM 분석)
4. **분석** — `claude -p` (Sonnet, 읽기 전용 도구)로 레이어·경계·계약·위험 경로를 분석하고 역할 구성을 제안합니다
5. **결정** — 브라우저로 **결정 콘솔 HTML**이 열립니다(아래 4절)
6. **생성** — `factory.yaml` 을 확정하고 팩토리를 렌더합니다
7. **DoD 검사** — placeholder 0개, 구조 일치, **verify 명령을 실제로 실행해 통과**하는지 확인합니다(실행 전 확인을 받습니다)
8. **마무리** — git init과 첫 커밋(선택), 다음 단계 안내

옵션: `./bootstrap.sh --help` (비대화형 `--answers/--analysis-fixture/--decisions/--yes`, `--dry-run`, `--check <factory>`)

## 4. 결정 콘솔

분석 결과(위험 등급, unit, verify 명령, 역할·모델, 도메인 규칙·gate, loop 모드, judge provider 등)를 카드로 보여주고 추천안을 표시합니다.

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
│  └─ skills/                # plan·plan-*·spec-*·execute·verify·status·doc-update
├─ bin/                      # judge · wt · run-log · console · factory-check
├─ prompts/judge/            # 판정 질문 템플릿
├─ doc/                      # architecture · dispatch-contract · rubrics · standards
│  ├─ bootstrap/             # 부트스트랩 이력(분석·결정·사용량·verify 리포트·STATUS)
│  ├─ reports/               # 사람용 HTML
│  └─ specs/<slug>/          # 작업 산출물 00~05 (md + HTML)
└─ logs/runs/                # 판정·dispatch·loop 런 로그 (jsonl)
```

대상 레포는 직접 수정하지 않고, `bin/wt create <unit> <slug>` 로 만든 worktree(`<factory>/.worktrees/`)에서만 작업합니다.

## 6. 모델 바꾸기

`factory.yaml` 에서:

- `models.roles.<role>.model` — subagent 역할. Claude Code 안에서 실행되므로 **Claude 모델만** 씁니다(`haiku`·`sonnet`·`opus`·`fable`·`opusplan`·`claude-*` 전체 ID)
- `models.wrappers.<role>` — `bin/judge`·`bin/xreview` 처럼 래퍼로 실행되는 역할. `providers` 에 정의한 **어떤 provider든** 씁니다(OpenRouter/Jev, Claude, Codex, Ollama)

고친 뒤 `bin/factory-sync` 로 에이전트 정의와 settings에 반영합니다(Phase 2).

## 7. 비용·보안 주의

- **예산 상한이 없습니다.** 사용량은 `doc/bootstrap/usage.jsonl`, `logs/runs/*.jsonl` 에 기록됩니다
- **병렬 dispatch 상한이 없습니다**(`execution.parallel_max: null`). 구독 한도를 보며 조정하세요
- Jev/OpenRouter로는 **diff 요약·테스트 결과·체크리스트만** 보냅니다. 원문 소스 전체는 보내지 않습니다. 위험 등급이 high면 결정 콘솔에서 judge를 Claude로 제한하는 옵션을 추천합니다
- **draft PR 생성만 자동**입니다. merge·ready 전환·이슈·코멘트·force push는 사람 승인 gate입니다
- 분석 단계의 `claude -p` 는 Read/Grep/Glob만 허용하고 `.env*`·`*.pem`·`*.key` 읽기를 막습니다
- DoD의 verify 명령은 **원본 레포 경로에서** 실행됩니다(실행 전 확인). 빌드 산출물이 생길 수 있습니다

## 8. 기존 팩토리와 업그레이드

- 이미 존재하는 팩토리 경로는 **거부**합니다(덮어쓰지 않음)
- 시드를 업데이트해도 **기존 팩토리에는 전파되지 않습니다**. 생성된 팩토리는 독립적으로 진화합니다
- 팩토리 상태 재검사: 팩토리 안에서 `bin/factory-check`, 또는 시드에서 `./bootstrap.sh --check <factory>`

## 9. 시드 개발

- 루트 `.claude/` 는 **이 시드 저장소를 개발하기 위한 설정**(claudeflow 워크플로)입니다. 생성물 템플릿은 `templates/factory/` 에 있습니다
- 설계 문서: `doc/specs/software-factory-bootstrapper/` (brainstorm · spec · tasks, 각 HTML 포함)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q                 # 단위·통합 + E2E (FACTORY_SKIP_E2E=1 로 E2E 생략)
tests/e2e/bootstrap_e2e.sh                    # fixture 4종으로 bootstrap 전체 흐름 (LLM·네트워크 없음)
.venv/bin/python tests/judge/run_regression.py  # judge 판정 회귀 (API 키 필요)
```

CI: `.github/workflows/ci.yml` — ubuntu·macOS에서 pytest와 E2E, 수동 실행(workflow_dispatch)으로 judge 회귀를 돌립니다.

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
