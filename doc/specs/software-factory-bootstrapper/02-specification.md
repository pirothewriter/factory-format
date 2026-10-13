# Software Factory Bootstrapper (factory-format)

**Status:** Implemented (MVP + P2 + P3)
**Author:** Claude Code
**Date:** 2026-10-13
**Branch:** preflight/software-factory-bootstrapper
**Related:**
- `doc/specs/software-factory-bootstrapper/01-brainstorm.md` (§6.1 확정 결정)
- `doc/specs/software-factory-bootstrapper/01-decisions.html`
- `../claude-default-settings` (재사용 원천: init.sh, dispatch contract, gate 목록, plan HTML 빌더)
- claudeflow (`@33strategies/claudeflow`, 현 `.claude/`)
- Osmani, *Loop Engineering* / *Software Factories, Light and Dark*

---

## Overview

`factory-format`은 git으로 배포하는 **소프트웨어 자동공장 시드 저장소**입니다.

사용자는 clone한 뒤 `./bootstrap.sh`를 실행하고 다음 순서로 진행합니다.
1. 프로젝트 목적을 한 줄로 입력합니다.
2. 대상 레포 경로(N개, 모노레포 포함)와 팩토리 생성 경로를 입력합니다.
3. 스크립트가 결정론적 스캔과 `claude -p` 헤드리스 분석을 거쳐 **결정 콘솔 HTML**을 띄웁니다.
4. 사용자가 결정을 확정하면 `factory.yaml`이 확정되고, 템플릿이 렌더되어 팩토리 디렉토리가 생성됩니다.
5. 사용자는 `cd <factory> && claude`로 팩토리를 가동합니다.

생성된 팩토리는 Osmani의 loop/harness/factory 모델을 따릅니다.
- intake → plan → build → verify → PR → feedback/docs 순서로 loop가 이어집니다.
- loop마다 dark/lit 모드를 지정합니다.
- 역할마다 다른 모델을 배정합니다.
- 판정은 **L0 결정적 gate → L1 Jev(판단 전용 모델) → L2 Sonnet → L3 Opus/Codex → 사람** 순서의 cascade로 처리합니다.

## Background/Problem Statement

- **기존 시드 하네스(`claude-default-settings`)의 한계**
  - 레포 입력이 BE/FE 2슬롯으로 고정되어 있습니다.
  - 셸 단계에서 분석을 하지 않아 placeholder가 대량으로 남습니다.
  - roster가 정적입니다.
  - **모든 에이전트가 같은 모델**을 씁니다.
  - Codex 미러가 방치되어 있습니다.
  - 그 결과 프로젝트마다 사람이 수작업으로 하네스를 완성해야 했습니다. kbo-manager와 auto-stocker 사례가 그렇습니다.
- **비용 구조의 문제**: 모든 판단을 Opus/Sonnet 에이전트가 수행합니다. 완료 여부, 분류, 라우팅 같은 **typed 판정**까지 생성형 모델로 처리하고 있습니다.
- **검증 병목**: Osmani는 "병목은 생성이 아니라 검증"이라고 지적합니다. 싸고 빠른 판정 계층이 없으면 loop를 늘릴수록 리뷰 비용과 comprehension debt가 커집니다.

## Goals

- `git clone` → `./bootstrap.sh` → `cd <factory> && claude` 세 단계로 **어떤 프로젝트에든** 팩토리를 세웁니다(TS/JS, Python, JVM은 결정론적으로 감지하고, 그 밖의 스택은 LLM이 추론합니다).
- N개 polyrepo와 모노레포를 모두 지원합니다. "경계 단위(boundary)"를 레포 또는 디렉토리로 추상화합니다.
- 분석 결과로 roster와 도메인 rule/gate/skill 초안을 생성합니다. 사람은 **결정 콘솔 HTML**에서 확정합니다.
- `factory.yaml` 하나를 단일 출처로 삼아 **역할별 provider와 model을 자유롭게 지정**할 수 있게 합니다. 기본값은 권장 배정입니다.
- Jev(OpenRouter) 기반 L1 판정과 escalation 규칙(P≥0.8, 2회 실패 시 L3, 3회 실패 시 사람)을 제공합니다.
- Claude(`.claude/`)와 Codex(`AGENTS.md`, `.codex/`) **듀얼 하네스**를 같은 출처에서 렌더합니다.
- 부트스트랩 DoD로 **placeholder 0개와 verify 명령의 실제 실행·통과**를 기계적으로 검사합니다.
- 사람이 읽는 산출물(분석 리포트, 구조·loop 다이어그램, 비용 추정, 런 요약, 계획서, 스펙)을 md 원본 + HTML로 제공합니다.

## Non-Goals

- Claude Code 메인 루프를 비-Claude 모델로 라우팅하는 것(claude-code-router, LiteLLM 프록시)
- 자체 라우터나 judge 모델의 학습·호스팅
- 시드 → 기존 팩토리 업그레이드 전파(#22). 이미 존재하는 팩토리 경로는 **거부만** 합니다(#5b).
- hook 기반 기계적 강제와 deny 목록 기본 주입(#15). 관측용 로그 hook도 기본 off(`logging.hooks: false`)이며 옵션으로만 제공합니다(OQ5).
- 예산 상한 강제(#17). usage 로그만 남깁니다.
- 자동 merge. PR은 draft 생성까지만 자동이고 merge는 사람이 합니다(#19).
- 스케줄 자동화(cron/RemoteTrigger) 생성. 트리거는 대화 지시와 `/loop`뿐입니다(#10). 야간 유지보수와 CI triage loop는 비활성 템플릿으로만 둡니다.
- Go/Swift 등의 결정론적 감지(LLM 분석으로 대체)
- Ruflo(ruvnet/claude-flow) 연동

## Technical Dependencies

| 의존성 | 용도 | 필수 여부 |
|---|---|---|
| bash ≥ 3.2 (macOS 기본) | `bootstrap.sh` 진입점 | 필수 |
| Claude Code CLI ≥ `MIN_CLAUDE_VERSION`(구현 시 확정, subagent `model`/`effort` frontmatter와 `--json-schema` 지원 버전) | 헤드리스 분석, 생성된 팩토리 실행 | 필수 |
| Python ≥ 3.10 + `PyYAML`, `Jinja2`, `jsonschema` | 스캔, 렌더, 검사, HTML 빌드 (시드 로컬 `.venv`에 설치) | 필수 |
| git | 팩토리 저장소, 대상 레포 worktree | 필수 |
| jq | `bin/*` 래퍼의 JSON 처리 | 필수 |
| `OPENROUTER_API_KEY` | Jev L1 판정 | 선택 (없으면 Haiku 폴백) |
| gh CLI (인증됨) | draft PR 자동 생성 | 선택 (없으면 PR 단계에서 사람에게 안내) |
| Codex CLI | L3 교차 리뷰, Codex 하네스 | 선택 |
| Ollama | 로컬 분류·판정 provider | 선택 |
| node | 불필요 (HTML 빌더를 Python으로 통일) | — |

참고 문서
- https://code.claude.com/docs/en/sub-agents
- https://code.claude.com/docs/en/cli-reference
- https://code.claude.com/docs/en/hooks
- https://code.claude.com/docs/en/model-config
- https://openrouter.ai/typesafe/jev-1.13
- https://developers.openai.com/codex/noninteractive
- https://docs.ollama.com/api

## Detailed Design

### Architecture Changes

시드 저장소는 **두 층**으로 분리합니다(#3).

```
factory-format/                 ← git 배포 단위 (시드)
├─ .claude/                     ← 시드 "개발용" 설정 (claudeflow). 생성물에 복사하지 않음
├─ bootstrap.sh                 ← 진입점
├─ lib/factory_bootstrap/       ← Python 패키지 (scan/analyze/decide/compose/render/check/console)
├─ templates/factory/           ← 생성될 팩토리의 Jinja2 템플릿 트리
├─ schemas/                     ← JSON Schema (analysis, proposal, decisions, factory, verdict)
├─ prompts/                     ← 헤드리스 분석·판정 프롬프트
├─ console/console-template.html← 결정 콘솔/문서 뷰어 공용 템플릿
├─ tests/                       ← pytest, fixture 레포, E2E, promptfoo
├─ requirements.txt
└─ README.md
```

부트스트랩 파이프라인은 다음과 같습니다.

```
bootstrap.sh
 ├─ [0] preflight      도구 버전, .venv 준비, 선택 도구 감지 → env.json
 ├─ [1] intake         프로젝트명, 목적 한 줄, 대상 경로 N개, 팩토리 경로(직접 입력, 존재 시 거부)
 ├─ [2] scan           결정론적 감지 → manifest.json                (LLM 0)
 ├─ [3] analyze        경계 단위별 claude -p (Sonnet, read-only)    → analysis/<unit>.json
 │                     종합 claude -p (Sonnet)                       → proposal.json
 ├─ [4] decide         proposal → bootstrap-decisions.html + analysis-report.html, 브라우저 열기
 │                     결정 회수: 터미널 붙여넣기 | ~/Downloads/factory-decisions-<runId>.json 감시
 ├─ [5] compose        proposal + decisions → factory.yaml (schema 검증)
 ├─ [6] render         templates + factory.yaml → staging → 원자적 이동(trap 롤백)
 ├─ [7] check          placeholder 0 + verify 명령 실제 실행·통과 → DoD
 └─ [8] finish         git init/첫 커밋(질의) + 다음 단계 안내
```

작업 디렉토리는 `factory-format/.work/<runId>/`입니다(gitignore). 중간 산출물(manifest, analysis, proposal, decisions, usage 로그)을 보관하고, 생성 완료 시 팩토리의 `doc/bootstrap/`으로 복사해 결정 이력을 남깁니다.

생성된 팩토리의 런타임 구조는 다음과 같습니다.

```
사용자 ↔ lead (메인 세션, Opus 5.5 / opusplan)
           │  skill: /intake /plan /execute /verify /pr /feedback /docs-sync
           ├─ L1 판정 ─ bin/judge (Jev → Haiku 폴백 / 역할별 provider 교체 가능)
           ├─ subagents ─ explorer(Haiku) · <domain>-engineer(Sonnet) · qa(Sonnet)
           │              reviewer(L2, Sonnet) · senior-reviewer(L3, Opus)
           ├─ L3 교차 ─ bin/xreview (Codex CLI)
           ├─ worktree ─ bin/wt (대상 레포별 git worktree)
           └─ 기록 ─ doc/specs/<slug>/0N-*.md, logs/runs/*.jsonl, doc/reports/*.html
```

### Implementation Approach

#### 1. `bootstrap.sh` (진입점)

- claude-default-settings `init.sh`의 방어 로직을 이식합니다.
  - bash re-exec 가드, `set -euo pipefail`, BSD/GNU 차이 흡수
  - 시드 sentinel(`lib/factory_bootstrap/__init__.py` 존재)로 "시드에서만 실행" 강제
  - `trap`으로 staging 정리
- 사용법
  ```
  ./bootstrap.sh                       # 대화형
  ./bootstrap.sh --answers answers.yaml --analysis-fixture <dir> --decisions decisions.json --yes
                                       # 비대화형 (E2E 테스트용)
  ./bootstrap.sh --check <factory-dir> # 생성된 팩토리 DoD 재검사
  ./bootstrap.sh --dry-run             # render까지 staging에만, 이동하지 않음
  ```
- 셸은 입출력과 단계 진행만 담당합니다. 로직은 `python -m factory_bootstrap <step> --run <runId>` 하위 명령으로 위임합니다.
- **[0] preflight**
  - 필수 도구(`claude --version` ≥ 최소 버전, python ≥ 3.10, git, jq)를 확인합니다.
  - 시드 `.venv`가 없으면 `uv`가 있을 때 `uv venv && uv pip install -r requirements.txt`, 없으면 `python3 -m venv`와 pip로 설치합니다.
  - 선택 도구(gh 인증 상태, codex, ollama, `OPENROUTER_API_KEY`)를 감지해 `env.json`에 기록합니다. 없는 도구는 경고만 하고 해당 기능의 기본값을 끕니다(예: Jev 키가 없으면 judge 기본 provider는 Haiku).
- **[1] intake**
  - 질의 항목: 프로젝트명(slug 자동 생성), 목적 한 줄(#7), 대상 경로를 한 줄에 하나씩(빈 줄이면 종료, 존재·디렉토리 여부 검증), 팩토리 경로(#5).
  - 팩토리 경로는 **기본값 없이 직접 입력**합니다. 이미 존재하면 다음 메시지를 출력하고 다시 입력받습니다(#5b).
    `이미 존재하는 경로입니다. 다른 경로를 입력하거나 기존 디렉토리를 직접 정리한 뒤 다시 실행해주세요.`
  - 대상 경로가 팩토리 경로의 상위이거나 하위이면 거부합니다.

#### 2. 결정론적 스캔 (`scan.py`, LLM 미사용)

- 대상 경로마다 다음을 감지합니다.
  - **VCS**: git 루트, 기본 브랜치, remote(github 여부 → PR 가능성)
  - **스택 감지기**(#6b)
    | 스택 | 감지 파일 | 추출 |
    |---|---|---|
    | TS/JS | `package.json`, lockfile(`pnpm-lock.yaml`/`yarn.lock`/`package-lock.json`/`bun.lockb`) | 패키지 매니저, `scripts`(build/test/lint/typecheck), workspaces |
    | Python | `pyproject.toml`, `uv.lock`, `poetry.lock`, `requirements*.txt` | 도구(uv/poetry/pip), pytest/ruff/mypy 설정 |
    | JVM | `build.gradle(.kts)`, `settings.gradle(.kts)`, `pom.xml`, `gradlew` | 빌드 도구, 모듈 목록, test 태스크 |
    | 기타 | — | `unknown`으로 표시하고 LLM 분석에 위임 |
  - **모노레포 감지**: `pnpm-workspace.yaml`, package.json `workspaces`, `turbo.json`, `nx.json`, Gradle multi-project, uv workspace. 감지되면 하위 패키지를 **경계 단위 후보**로 나열합니다.
  - **CI**: `.github/workflows/*.yml`, `.gitlab-ci.yml` 등에서 실행 명령 후보를 추출합니다.
  - **규모**: 파일 수와 언어별 라인 수(`git ls-files` 기반). 분석 분할 기준으로 씁니다.
  - **기존 AI 설정**: `CLAUDE.md`, `AGENTS.md`, `.claude/` 존재 여부. 분석 시 참고 자료로 넘깁니다.
- 출력은 `manifest.json`(schema `schemas/manifest.schema.json`)입니다. verify 명령 **후보**는 우선순위(CI > scripts > 관례) 순으로 정렬합니다.

#### 3. 헤드리스 분석 (`analyze.py`)

- **경계 단위별 분석**(병렬 프로세스, 최대 동시 4개)
  ```
  claude -p --model <factory 기본: sonnet> \
    --add-dir <unit-path> --tools "Read,Grep,Glob" --permission-prompts none \
    --json-schema schemas/analysis.schema.json --output-format json \
    --max-turns 40 --no-session-persistence \
    < prompts/analyze-unit.md(+ manifest 발췌, 목적 한 줄)
  ```
  - 도구는 읽기 전용(Read/Grep/Glob)으로 제한합니다. 대상 레포를 수정할 수 없습니다.
  - 출력 필드
    - `unit`, `stack`, `structure`(레이어·디렉토리 경계, 소스 glob)
    - `contracts`(다른 단위와의 API/타입 공유 지점, file:line)
    - `verify`(build/test/lint/typecheck 확정 명령과 근거)
    - `test_harness`(러너, 한계)
    - `risk_paths`(auth/결제/마이그레이션/인프라 등 glob과 근거)
    - `domain_signals`(도메인 용어, 외부 연동)
    - `gotcha_candidates`
  - 실패(스키마 불일치, 타임아웃)하면 1회 재시도합니다. 그래도 실패하면 해당 단위를 `analysis_failed`로 표시하고 결정 콘솔에 노출합니다(사람이 직접 입력).
- **종합 제안**(1회): 모든 analysis와 manifest를 입력으로 `schemas/proposal.schema.json` 형식의 결과를 만듭니다.
  - `risk_level`(목적 한 줄 + 신호로 추론, 근거 포함) — 목적 질의가 한 줄뿐이므로(#7) 위험 등급은 여기서 추론하고 결정 콘솔에서 확인받습니다.
  - `roster[]`(역할명, 담당 경계, 도구, 기본 모델, 근거) — 분석 기반 생성(#23)
  - `rules[]`(도메인 rule 초안), `gates[]`(🚧 도메인 gate 초안), `skills[]`(도메인 skill 초안)
  - `loops`(각 loop의 dark/lit 제안과 근거)
  - `dependency_patterns`(경계 간 순서 제약)
  - `cost_estimate`(역할별 모델 배정 기준 상대 비용)
- 모든 `claude -p` 호출의 `usage`와 `total_cost_usd`를 `.work/<runId>/usage.jsonl`에 기록합니다(#17: 상한 없이 로그만).

#### 4. 결정 콘솔 (`console.py` + `console/console-template.html`)

- claude-default-settings의 `build-plan-html.py`와 `plan-template.html`을 **Python 단일 빌더로 일반화**합니다.
  - 모드 `doc`: md 본문 렌더만 합니다(리포트, 스펙, 계획서 뷰).
  - 모드 `decide`: md 본문과 결정 카드를 함께 렌더합니다(이번 `01-decisions.html` UX 계승).
    - 그룹, 핵심/택1/복수 태그, 추천 배지, 직접 입력, 메모, 필터, 진행률
    - "미결정 항목에 추천안 채우기"
    - localStorage 임시 저장(try/catch)
  - 쓰기 전 무결성 검증을 계승합니다: 데이터 블록 유일성, 스키마 검증, 인라인 스크립트 파싱(Python에서는 `</script>` 금지 + 정적 검사), 필수 id 존재.
- 결정 데이터 스키마(`schemas/decisions.schema.json`)
  ```json
  {"runId":"20261013-ab12","title":"...","groups":[{"id":"A","title":"...","items":[
    {"id":"roster","title":"역할 구성","type":"multi","core":true,
     "context_md":"...","options":[{"label":"...","desc":"...","recommended":true,"value":{}}],
     "custom":true}]}]}
  ```
  - `option.value`는 선택 시 factory.yaml에 병합할 구조화 값입니다. label 문자열에 의존하지 않습니다.
- **결과 회수**(#20b)
  - [프롬프트로 복사]: 런타임 plan 승인용입니다. Claude 채팅에 붙여넣습니다.
  - [JSON 복사]: 부트스트랩용입니다. 터미널에 붙여넣습니다.
  - [JSON 다운로드]: `factory-decisions-<runId>.json` 파일로 저장합니다.
  - `bootstrap.sh [4]`는 두 경로를 동시에 대기합니다.
    - 터미널 붙여넣기: `---END---` 줄 또는 Ctrl-D로 종료합니다.
    - `~/Downloads/factory-decisions-<runId>.json` 생성을 1초 간격으로 폴링합니다.
    - 먼저 도착한 쪽을 쓰고, `runId`가 다르면 거부합니다.
- 부트스트랩 결정 항목(proposal에서 동적 생성)
  - 위험 등급 확인
  - 경계 단위 확정(모노레포 하위 패키지 포함/제외)
  - 경계별 verify 명령 확정
  - roster(복수)
  - 역할별 모델(기본 권장 배정, 드롭다운 대신 옵션과 직접 입력)
  - 도메인 rule/gate/skill 초안 채택(복수)
  - loop별 dark/lit
  - Codex 하네스 생성 여부(기본 on, codex 미설치면 추천 off)
  - 선택 MCP(`.mcp.json` 항목)
  - Artifact 게시 옵션
- 함께 생성하는 문서 HTML(#21): `analysis-report.html`(경계별 구조·스택·위험), `factory-overview.html`(roster, loop 그래프 다이어그램(인라인 SVG), 모델 배정표, 비용 추정).
- Artifact 게시(#20c)는 기본 off입니다. 켜면 생성된 팩토리 CLAUDE.md에 "사람용 HTML을 claude.ai Artifact로도 게시할 수 있음" 지침을 넣습니다. 부트스트랩 셸이 직접 게시하지는 않습니다.

#### 5. `factory.yaml` (단일 출처, #14)

```yaml
version: 1
project:
  name: acme-shop
  slug: acme-shop
  purpose: "B2C 쇼핑몰 주문·결제 서비스"
  risk_level: high            # proposal 추론 → 결정 콘솔 확인
  language: ko                # #25
units:                        # 경계 단위 (polyrepo 레포 또는 모노레포 패키지)
  - id: api
    path: /abs/path/acme-api
    repo: /abs/path/acme-api  # git 루트 (모노레포면 여러 unit이 같은 repo 공유)
    stack: { lang: typescript, pm: pnpm }
    source_glob: "src/**/*.ts"
    verify: { build: "pnpm build", test: "pnpm test", lint: "pnpm lint", typecheck: "pnpm tsc --noEmit" }
    risk_paths: ["src/payments/**", "src/auth/**", "migrations/**"]
  - id: web
    path: /abs/path/acme-web
    repo: /abs/path/acme-web
    stack: { lang: typescript, pm: pnpm }
    verify: { test: "pnpm test", typecheck: "pnpm typecheck" }
providers:                    # #12a: 역할별 자유 지정의 기반
  claude:     { kind: claude-code }
  openrouter: { kind: openai-compatible, base_url: https://openrouter.ai/api/v1, key_env: OPENROUTER_API_KEY }
  codex:      { kind: codex-cli, model: null }          # null = codex 기본 모델
  ollama:     { kind: ollama, base_url: http://localhost:11434, model: qwen3:8b }
models:
  pins:                       # alias → 전체 ID (재현성)
    opus: claude-opus-5-5
    sonnet: claude-sonnet-5-5
    haiku: claude-haiku-5-5
  lead: { model: opusplan }
  roles:                      # subagent 역할 → Claude 모델만 허용 (Claude Code 제약)
    explorer:        { model: haiku,  effort: low }
    api-engineer:    { model: sonnet, effort: medium }
    web-engineer:    { model: sonnet, effort: medium }
    qa-engineer:     { model: sonnet, effort: medium }
    reviewer:        { model: sonnet, effort: high }    # L2
    senior-reviewer: { model: opus,   effort: high }    # L3
    doc-writer:      { model: haiku,  effort: low }
  wrappers:                   # bin/* 역할 → 모든 provider 허용
    judge:     { provider: openrouter, model: typesafe/jev-latest,
                 fallback: { provider: claude, model: haiku } }
    classify:  { provider: openrouter, model: typesafe/jev-latest }
    xreview:   { provider: codex }
  codex_roles: {}             # Codex 하네스 역할별 model 오버라이드 (비우면 codex 기본)
judge:                        # #16
  accept_threshold: 0.8
  escalation: { l3_after_failures: 2, human_after_failures: 3 }
loops:                        # #8, #9, #10
  intake:    { enabled: true,  mode: dark }
  plan:      { enabled: true,  mode: lit }   # plan 승인 = 사람
  execute:   { enabled: true,  mode: lit }
  verify:    { enabled: true,  mode: dark }
  pr:        { enabled: true,  mode: lit }   # draft 자동 생성, merge 사람
  feedback:  { enabled: true,  mode: lit }
  docs-sync: { enabled: true,  mode: dark }
  nightly-maintenance: { enabled: false, mode: dark }
  ci-triage:           { enabled: false, mode: dark }
dark_policy:                  # dark loop라도 다음이면 lit로 승격
  promote_to_lit_if: { touches_risk_paths: true, judge_unclear: true, diff_lines_over: 400 }
execution:
  unit: subagent              # #28 (agent-teams 옵션)
  parallel_max: null          # #19 무제한
  worktree_root: "{{factory}}/.worktrees"
pr:
  auto_create: draft          # #19
  merge: human
gates: []                     # proposal의 도메인 gate 채택분 + 공통 🚧 목록
harness: { claude: true, codex: true }   # #12b
mcp: { optional: [] }         # #24 → .mcp.json.example
logging: { usage: true, hooks: false, runs_dir: logs/runs }   # hooks: 관측용 SubagentStop 로그 hook (OQ5: 기본 off)
artifacts: { publish_option: false }      # #20c
```

- **검증 규칙**(`schemas/factory.schema.json` + `compose.py`의 의미 검증)
  - `models.roles.*.model`은 Claude alias, `pins` 키, `claude-` 전체 ID, `inherit` 중 하나여야 합니다. subagent는 Claude Code 안에서 돌기 때문에 비-Claude 모델을 넣으면 **오류**로 처리하고, 이유와 함께 "wrappers 역할로 옮기라"고 안내합니다.
  - `models.wrappers.*.provider`는 `providers`에 정의되어 있어야 합니다.
  - `loops.<x>.mode`는 `dark` 또는 `lit`이어야 합니다. `plan`과 `pr`은 dark로 설정해도 경고하고 lit을 유지합니다(사람 승인 지점 보호).
  - `units[].verify`는 하나 이상 있어야 합니다(DoD 요건).

#### 6. 템플릿 렌더 (`render.py`, `templates/factory/`)

- Jinja2를 쓰고 `StrictUndefined`를 켭니다. 변수가 누락되면 렌더가 실패합니다. 기존 sed 치환의 placeholder 잔존 문제를 원천 차단하기 위해서입니다.
- staging(`.work/<runId>/staging/`)에 렌더한 뒤 check [7]의 placeholder 검사를 거쳐 대상 경로로 `mv`합니다. 실패하면 staging만 남기고 대상 경로는 만들지 않습니다.
- 생성물 트리
  ```
  <factory>/
  ├─ CLAUDE.md                     # 프로젝트 개요, 경계 표, roster 표, loop 표(dark/lit), 🚧 gate 요약, 문서 인덱스
  ├─ AGENTS.md                     # Codex용 (같은 템플릿, 경로·도구명 변수만 다름)  [harness.codex]
  ├─ factory.yaml
  ├─ .claude/
  │  ├─ settings.json              # env(ANTHROPIC_DEFAULT_*_MODEL=pins), model(lead), permissions.allow(경계별 verify·git·gh·bin/*), 로그 hook(logging.hooks=true일 때만)
  │  ├─ agents/<role>.md           # frontmatter: name, description, tools, model, effort / 본문: 경계·계약·verify·금지사항
  │  ├─ rules/                     # language.md, work-discipline.md, git-workflow.md(🚧 + draft PR 예외), dispatch-protocol.md,
  │  │                             # judge-cascade.md, loops.md, <domain>.md(채택분)
  │  └─ skills/                    # intake, plan, execute, verify, pr, feedback, docs-sync, status, wt + 도메인 skill
  │                                # (+ nightly-maintenance, ci-triage: disabled 표시)
  ├─ .codex/config.toml, .codex/agents/<role>.toml, .agents/skills/*   [harness.codex]
  ├─ bin/
  │  ├─ judge          # L1 판정 래퍼
  │  ├─ xreview        # L3 Codex 교차 리뷰 래퍼
  │  ├─ wt             # 대상 레포 worktree 관리
  │  ├─ run-log        # 런 로그 append
  │  ├─ console        # HTML 빌더 (시드 console.py 사본)
  │  ├─ factory-sync   # factory.yaml의 models.* 변경을 agents/settings/codex에 반영
  │  └─ factory-check  # DoD 재검사 (placeholder + verify)
  ├─ schemas/verdict.schema.json, decisions.schema.json
  ├─ prompts/judge/*.md            # 판정 질문 템플릿
  ├─ doc/
  │  ├─ bootstrap/                 # manifest, analysis, proposal, decisions, usage (부트스트랩 이력)
  │  ├─ reports/                   # analysis-report.html, factory-overview.html, runs/<date>-<slug>.html
  │  ├─ architecture.md            # 분석 결과 기반 경계·계약·의존 패턴
  │  ├─ dispatch-contract.md, rubrics/review.md, standards/code.md
  │  └─ specs/                     # 런타임 산출물 (#18a)
  ├─ logs/runs/                    # *.jsonl (커밋 대상, #18b)
  ├─ .mcp.json.example             # #24
  └─ .gitignore                    # .worktrees/, .env*, logs/raw/
  ```
- **`bin/factory-sync`**(#12a 자유 지정 지원): 사용자가 `factory.yaml`의 `models`/`providers`를 수정한 뒤 실행합니다.
  - 덮어쓰는 범위는 agent frontmatter의 `model`/`effort`, settings.json의 `env`와 `model`, codex toml의 `model`, `bin/*`가 읽는 설정뿐입니다.
  - 본문(사용자가 다듬은 지시문)은 건드리지 않습니다. 시드 업그레이드 전파(#22)와는 무관하며, 팩토리 내부에서만 동작합니다.
  - 실행 전후 diff를 출력합니다.

#### 7. 런타임 loop 설계 (생성된 팩토리)

loop는 skill로 구현하고, 상태는 `doc/specs/<slug>/`에 둡니다(claudeflow 번호 체계 계승, #18a). 그래프는 다음과 같습니다.

```
[intake] ─classify(Jev)─▶ type/risk/unit 태깅 ─▶ 00-intake.md
   │ risk=high or unclear → lit 승격
   ▼
[plan]  brainstorm → (결정 콘솔 HTML: 01-decisions.html) → spec → tasks          ◀── 사람 승인 (lit)
   ▼
[execute] task별: bin/wt create → <unit>-engineer(Sonnet) 구현 → 04-implementation.md
   ▼
[verify] L0 unit.verify 실행 ─fail→ execute로 (실패 카운트+1)
         L1 bin/judge "완료 조건 충족?" ─ P≥0.8 → 통과
                                       └ P<0.8/unclear → L2 reviewer(Sonnet)
         실패 카운트 2 → L3 senior-reviewer(Opus) 또는 bin/xreview(Codex, risk_paths 접촉 시 둘 다)
         실패 카운트 3 → 사람에게 보고 후 중단
   ▼
[pr]    gh pr create --draft (unit별) → PR 링크 기록                               ◀── merge는 사람
   ▼
[feedback] 05-feedback.md → 필요 시 plan/execute 재진입
[docs-sync] 변경 경계의 doc/architecture.md·README 갱신 제안 (dark: 별도 draft PR)
```

- **claudeflow 흡수**
  - 다음 명령을 `templates/factory/.claude/skills/`로 이식합니다: brainstorm(start/clarify/spec), spec(decompose/execute/refine/doc-update), feedback(add/resolve), skill(spec-create/spec-validate).
  - 변경점은 세 가지입니다.
    - clarify 단계에 **결정 콘솔 HTML 경로**를 추가합니다(AskUserQuestion과 병행).
    - execute 단계에 worktree, 경계 담당 subagent dispatch, verify cascade를 연결합니다.
    - 출력을 한국어로 바꿉니다.
  - claudeflow는 MIT 라이선스입니다(2026-10-13, v2.0.0 확인). 이식하고, 원 저작권 고지를 `templates/factory/THIRD_PARTY_NOTICES.md`에 유지합니다(OQ2).
- **dark/lit 적용**
  - `rules/loops.md`에 loop별 모드 표와 `dark_policy` 승격 조건을 렌더합니다.
  - dark loop는 사람 확인 없이 다음 노드로 진행하되, 런 요약 HTML에 반드시 포함됩니다(comprehension debt 방지).
  - lit 지점은 plan 승인, PR merge, feedback 반영 결정입니다.
- **병렬**(#19)
  - `parallel_max: null`이면 독립 task를 한 메시지에서 동시에 dispatch합니다.
  - 같은 unit의 같은 경로를 동시에 쓰는 task는 dependency-patterns 규칙에 따라 순차로 실행합니다(정확성 제약이며 상한과는 무관합니다).
- **실행 단위**(#28)
  - 기본은 subagent입니다.
  - `execution.unit: agent-teams`이면 settings에 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`과 `teammateMode: "in-process"`(시드 오타 수정)를 렌더합니다.
- **강제 수준**(#15)
  - cascade, gate, 병렬 규칙은 rules/skills **지시문**으로만 표현합니다.
  - 이행 여부는 `bin/run-log` 기록과 런 요약 HTML로 사후 검증합니다.

#### 8. 대상 레포 worktree (`bin/wt`)

- Claude Code subagent의 `isolation: worktree`는 **세션 저장소(팩토리 디렉토리)** 의 worktree를 만듭니다. 팩토리 밖에 있는 대상 레포에는 적용되지 않습니다. 그래서 별도 도구를 둡니다.
- 명령
  - `bin/wt create <unit> <slug>`: `git -C <repo> worktree add <factory>/.worktrees/<unit>/<slug> -b factory/<slug>`를 실행합니다. 모노레포는 repo 단위로 1개를 만들고 unit은 하위 경로로 매핑합니다.
  - `bin/wt path <unit> <slug>`: subagent dispatch 프롬프트의 작업 경로로 씁니다.
  - `bin/wt list`, `bin/wt remove <unit> <slug>`(merge 확인 후, 미merge면 거부)
- 동일 레포에서 이미 사용 중인 브랜치 이름이면 `-2`, `-3` 접미사를 붙입니다.
- `.worktrees/`는 팩토리 `.gitignore`에 넣습니다.

#### 9. L1 판정 래퍼 (`bin/judge`)

- 인터페이스
  ```
  bin/judge --question <prompts/judge/<name>.md | inline> \
            --type yesno|choice|score --options "a,b,unclear" \
            --state <state.json> [--role judge|classify] [--provider X --model Y]
  ```
- `factory.yaml`의 `models.wrappers.<role>`에서 provider를 읽습니다. CLI 인자로 덮어쓸 수 있습니다.
- **provider 어댑터**
  - `openrouter`(Jev 포함): OpenRouter HTTP 호출입니다. Jev는 typed 질문 형식을 쓰므로 **요청과 응답 형식은 구현 시 공식 문서로 확정**합니다(Open Questions #1). `choice` 타입은 항상 `unclear` 선택지를 자동으로 추가합니다.
  - `claude`: `claude --bare -p --model <m> --json-schema schemas/verdict.schema.json --max-turns 1 --tools "" --no-session-persistence --output-format json`
  - `ollama`: `/api/chat` + `format: <json schema>`
  - `openai-compatible`: 일반 chat completions + `response_format` JSON schema
- **정규화 출력**(stdout JSON, `schemas/verdict.schema.json`)
  ```json
  {"verdict":"pass|fail|escalate","answer":"yes|<choice>|<score>","p":0.91,
   "provider":"openrouter","model":"typesafe/jev-latest","latency_ms":160,"fallback_used":false}
  ```
  - `p ≥ accept_threshold`이면 해당 답을 채택합니다. 그렇지 않거나 답이 `unclear`이면 `verdict: escalate`입니다.
  - 확률을 주지 않는 provider(claude, ollama)는 스키마의 `confidence` 필드를 `p`로 씁니다.
- 종료 코드는 `0` pass, `1` fail, `3` escalate, `2` 사용 오류, `4` provider 오류(폴백까지 실패)입니다.
- provider 오류나 타임아웃(기본 15초)이 나면 `fallback`으로 1회 재시도하고 `fallback_used: true`를 기록합니다.
- 모든 호출을 `bin/run-log`로 `logs/runs/<date>.jsonl`에 남깁니다(질문 id, 답, p, 지연, provider, 비용 추정).
- **사용처 제한**(`rules/judge-cascade.md`에 명시)
  - judge는 **텍스트에서 판정이 읽히는** 질문에만 씁니다: 완료 체크리스트 충족, 분류, 위험 태깅, 범위 이탈 여부.
  - 코드 정확성은 L0 테스트와 타입이 oracle입니다. judge 입력은 diff 요약, 테스트 결과, 체크리스트로 한정합니다(32k 컨텍스트 제약).
- 기본 판정 질문 템플릿(`prompts/judge/`)
  | 파일 | 타입 | 선택지 |
  |---|---|---|
  | `intake-type.md` | choice | feature/bugfix/refactor/chore/unclear |
  | `intake-risk.md` | choice | low/medium/high/unclear |
  | `task-done.md` | yesno | 완료 조건 충족 |
  | `scope-drift.md` | yesno | 요청 범위 밖 변경 존재 |
  | `review-needed.md` | choice | none/l2/l3/human |

#### 10. L3 교차 리뷰 (`bin/xreview`)

- `codex exec --skip-git-repo-check --output-schema schemas/verdict.schema.json -o <out.json> "<리뷰 프롬프트 + diff + 체크리스트>"`를 실행합니다. worktree 경로에서 실행합니다.
- codex가 미설치되었거나 비활성이면 senior-reviewer(Opus) subagent만 씁니다. `risk_paths`를 건드린 경우 두 리뷰어를 모두 실행하고, 둘 중 하나라도 fail이면 fail입니다.

#### 11. 듀얼 하네스 (#12b)

- `CLAUDE.md`와 `AGENTS.md`는 같은 Jinja 매크로로 렌더합니다. 차이는 변수로만 처리합니다(`agent_dir`, 도구명, `.claude` ↔ `.codex`).
- `.codex/agents/<role>.toml`에는 `name`, `description`, `developer_instructions`(agent 본문 동일), `model`(`codex_roles`에 오버라이드가 있으면 그 값, 없으면 생략)을 둡니다. reviewer 계열은 `sandbox_mode = "read-only"`로 둡니다.
- `.codex/config.toml`에서는 무의미한 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` env를 제거합니다.
- `factory-check`는 `*.toml`도 스캔합니다(기존 시드 결함 수정).

#### 12. PR 자동화 (#19)

- `rules/git-workflow.md`의 🚧 외부 전송 gate에 **"`gh pr create --draft`만 예외"** 를 명시합니다. merge, ready-for-review 전환, 이슈·코멘트, force push는 계속 사람 승인 대상입니다.
- PR 본문에는 spec/tasks 링크, verify 결과(L0~L3 판정 요약), 미처리 항목을 넣습니다.
- remote가 github가 아니거나 gh가 미인증이면 브랜치 push 여부를 사람에게 묻고 PR 단계는 건너뜁니다.

#### 13. 관측: 런 로그와 런 요약 (#17, #21)

- `bin/run-log <event> <json>`은 `logs/runs/<YYYYMMDD>.jsonl`에 append합니다. 이벤트는 loop 시작·종료, dispatch, verify 결과, judge 호출, escalation, PR 생성입니다.
- 대화형 세션의 사용량은 기본적으로 lead가 loop 종료 시 `bin/run-log`로 남기는 기록(지시문)에 의존합니다(#15, OQ5).
- `logging.hooks: true`로 바꾸면 settings.json에 **관측용 command hook**(SubagentStop, `async: true`, 비차단)을 렌더해 subagent 종료마다 자동 기록합니다. 판정과 차단은 하지 않습니다.
- loop가 끝나면 lead가 `bin/console doc`으로 `doc/reports/runs/<date>-<slug>.html`을 생성합니다. 내용은 무엇이 바뀌었는지, dark로 통과한 변경, escalation 내역, 모델별 호출 수와 추정 비용입니다(comprehension debt 대응용 "필수 읽기").

#### 14. check / DoD (`check.py`, `bin/factory-check`, #26)

- **placeholder 검사**: `*.md *.json *.toml *.yaml *.html`에서 `__[A-Z][A-Z0-9_]*__`와 `{{ }}` 잔존을 검사합니다. 하나라도 있으면 실패합니다.
- **구조 검사**: frontmatter 파싱, 모든 agent `model` 값의 허용 여부, CLAUDE.md roster 표 ↔ `.claude/agents/` ↔ `.codex/agents/` ↔ dispatch 매핑 일치, 활성 loop ↔ skill 존재.
- **verify 실행**: 각 unit의 verify 명령을 unit 경로에서 실제로 실행합니다.
  - 실행 전에 명령 목록을 보여주고 `[Y/n]`으로 확인합니다(`--yes`로 생략). 의존성 설치가 필요하면(`node_modules` 부재 등) 설치 명령을 제안하고 확인 후 실행합니다.
  - 결과(종료 코드, 소요 시간, 실패 시 마지막 50줄)를 `doc/bootstrap/verify-report.md`에 기록합니다.
- **판정**
  - 전부 통과하면 `doc/bootstrap/STATUS` = `ready`입니다.
  - 하나라도 실패하면 `incomplete`이고 실패 명령을 출력하며 종료 코드 1을 반환합니다. 팩토리 디렉토리는 유지합니다(사용자가 수정한 뒤 `bin/factory-check`로 재검사).
  - CLAUDE.md는 STATUS가 `incomplete`이면 첫 세션에서 "verify 실패 항목부터 해결하라"고 안내하도록 렌더합니다.

### Code Structure

**신규 파일**(시드 저장소)

```
bootstrap.sh
requirements.txt
README.md                                   # 사용법, 요구사항, 결정 사항 요약
.gitignore                                  # .venv/, .work/
lib/factory_bootstrap/__init__.py           # sentinel + version
lib/factory_bootstrap/__main__.py           # 하위 명령 디스패치
lib/factory_bootstrap/{preflight,intake,scan,analyze,decide,compose,render,check,console,usage}.py
lib/factory_bootstrap/detectors/{node,python,jvm,monorepo,ci}.py
schemas/{manifest,analysis,proposal,decisions,factory,verdict}.schema.json
prompts/{analyze-unit,synthesize}.md
console/console-template.html
templates/factory/**                        # §6 생성물 트리 (Jinja2, *.j2)
templates/factory/THIRD_PARTY_NOTICES.md    # claudeflow MIT 고지
tests/unit/test_{scan,detectors,compose,render,check,console,judge_normalize}.py
tests/fixtures/repos/{ts-polyrepo-api,ts-polyrepo-web,py-uv-mono,jvm-gradle-multi}/
tests/fixtures/analysis/<fixture>/          # 녹화된 analysis/proposal JSON (LLM 없이 E2E)
tests/e2e/bootstrap_e2e.sh
tests/judge/promptfooconfig.yaml + cases/*.yaml
```

**수정 파일**
- `.claude/README.md`: 시드 개발용임을 명시합니다(생성물 템플릿과 구분).
- `.claude/settings.json`: 시드 개발에 필요한 `python`, `pytest`, `./bootstrap.sh` 권한을 추가합니다.

### API Changes

외부 API는 없습니다. 내부 계약은 다음과 같습니다.
- `python -m factory_bootstrap {preflight|scan|analyze|decide|compose|render|check} --run <runId> [...]`: 각 단계는 `.work/<runId>/`의 파일만 읽고 씁니다(단계 간 계약은 schemas/*.json).
- `bin/judge`, `bin/xreview`, `bin/wt`, `bin/run-log`, `bin/console`, `bin/factory-sync`, `bin/factory-check`의 인터페이스와 종료 코드는 위 §8~§14에 정의되어 있습니다.

### Data Model Changes

DB는 없습니다. 파일 계약은 다음과 같습니다.

| 파일 | 스키마 | 생산자 → 소비자 |
|---|---|---|
| `manifest.json` | manifest.schema.json | scan → analyze, compose |
| `analysis/<unit>.json` | analysis.schema.json | analyze → synthesize, report |
| `proposal.json` | proposal.schema.json | synthesize → decide |
| `decisions.json` | decisions.schema.json(결과부) | 콘솔 → compose |
| `factory.yaml` | factory.schema.json | compose → render, factory-sync, bin/* |
| `verdict` | verdict.schema.json | bin/judge·xreview → lead, run-log |
| `logs/runs/*.jsonl` | 이벤트별 필드(`ts, event, loop, slug, unit, model, provider, p, verdict, cost_est`) | bin/* → 런 요약 |

## User Experience

```
$ git clone <factory-format> && cd factory-format && ./bootstrap.sh
[0/8] 환경 확인… claude 2.x ✓ python 3.12 ✓ git ✓ jq ✓ | gh ✓ codex ✗ ollama ✗ OPENROUTER_API_KEY ✓
[1/8] 프로젝트 이름: acme-shop
      목적 한 줄: B2C 쇼핑몰 주문·결제 서비스
      대상 경로 (한 줄에 하나, 빈 줄로 종료):
        > ~/work/acme-api
        > ~/work/acme-web
        >
      팩토리 생성 경로: ~/work/acme-factory
[2/8] 스캔… acme-api: TS/pnpm, acme-web: TS/pnpm (monorepo 아님)
[3/8] 분석 중 (claude -p, sonnet)… api ✓ web ✓ 종합 ✓  (사용량 기록: $0.84 상당)
[4/8] 결정 콘솔을 브라우저로 열었습니다: .work/20261013-ab12/bootstrap-decisions.html
      결정 후 [JSON 복사]를 여기에 붙여넣거나(---END--- 로 종료), [JSON 다운로드]를 눌러주세요…
      ✓ ~/Downloads/factory-decisions-20261013-ab12.json 수신
[5/8] factory.yaml 확정 ✓
[6/8] 생성… 42개 파일 ✓ (Claude + Codex 하네스)
[7/8] DoD 검사… placeholder 0 ✓
      다음 verify 명령을 실행합니다. 계속할까요? [Y/n]
      api: pnpm build ✓ pnpm test ✓ pnpm lint ✓ | web: pnpm test ✓ pnpm typecheck ✓
[8/8] git init 후 첫 커밋을 만들까요? [Y/n] ✓

완료. 다음 단계:
  cd ~/work/acme-factory && claude
  사람용 개요: doc/reports/factory-overview.html
  모델 변경: factory.yaml 수정 → bin/factory-sync
```

- 첫 `claude` 세션에서 CLAUDE.md는 상태, 활성 loop, 시작 방법(예: "기능 요청을 말하거나 `/intake`")을 요약합니다.
- 오류 UX
  - 분석이 실패한 unit은 결정 콘솔에 "직접 입력 필요" 카드로 표시됩니다.
  - 결정 JSON의 runId가 불일치하면 거부하고 다시 대기합니다.
  - Ctrl-C를 누르면 staging을 정리하고, `.work/<runId>`는 남겨 원인을 확인할 수 있게 합니다.

## Testing Strategy

### Unit Tests (pytest)

- `test_detectors`
  - fixture 파일 조합별로 스택, 패키지 매니저, verify 후보 우선순위(CI > scripts > 관례)를 검증합니다.
  - 모노레포 감지(pnpm workspace, Gradle multi-project, uv workspace)를 검증합니다.
  - 목적: 결정론적 감지가 LLM 없이도 안정적인지 보장합니다.
- `test_compose`
  - subagent 역할에 비-Claude 모델을 지정하면 오류가 나는지 검증합니다.
  - 정의되지 않은 provider를 참조하면 오류가 나는지 검증합니다.
  - plan/pr를 dark로 지정하면 경고 후 lit이 유지되는지 검증합니다.
  - decisions의 `option.value` 병합을 검증합니다.
  - 목적: factory.yaml 의미 규칙을 보호합니다.
- `test_render`
  - `StrictUndefined`에서 변수가 누락되면 실패하는지 검증합니다.
  - harness.codex 토글에 따라 파일 생성 여부가 달라지는지 검증합니다.
  - roster 표, agents, codex agents가 일치하는지 검증합니다.
- `test_check`: placeholder 잔존(md/toml/html) 감지, verify 실패 시 STATUS=incomplete와 종료 코드 1을 검증합니다.
- `test_console`: 데이터 스키마 오류 시 쓰기를 거부하는지, `</script>` 포함 입력을 거부하는지, 결과 JSON 파싱과 runId 검증을 확인합니다.
- `test_judge_normalize`: provider별 응답을 정규화하는지, 임계값 경계(0.79/0.8), `unclear`가 escalate로 처리되는지, 폴백 경로와 종료 코드를 검증합니다(HTTP와 CLI는 mock).

### Integration Tests

- `factory-sync`: factory.yaml의 모델을 변경하면 agent frontmatter, settings env, codex toml만 바뀌고 본문은 그대로인지 검증합니다(파일 diff 단언).
- `bin/wt`: 임시 git 레포에서 create, path, remove를 수행합니다. 미merge 브랜치 remove 거부와 모노레포 단일 worktree 매핑을 검증합니다.
- `analyze`(선택, `RUN_LLM_TESTS=1`): 작은 fixture에 실제 `claude -p`를 1회 호출해 스키마 적합성만 확인합니다.

### E2E Tests (#27)

- `tests/e2e/bootstrap_e2e.sh`: fixture 4종 각각에 대해 다음 명령을 실행합니다.
  ```
  ./bootstrap.sh --answers <a>.yaml --analysis-fixture tests/fixtures/analysis/<f> --decisions <d>.json --yes
  ```
  - LLM 호출 없이 녹화된 analysis/proposal을 씁니다.
  - 검증 항목: 생성 성공, `bin/factory-check` 통과(fixture의 verify 명령은 `true`/간단한 스크립트), 기존 경로 재실행 시 거부.
- `bin/judge` 스모크(선택, 키가 있을 때만): 실제 Jev와 Haiku로 판정 질문 템플릿 5종을 1회씩 호출합니다.

### Judge 프롬프트 회귀 (#27)

- `tests/judge/promptfooconfig.yaml`: `prompts/judge/*.md`마다 라벨링된 사례(각 10개 이상, `unclear`가 정답인 사례 포함)로 Jev와 Haiku 일치율을 측정합니다. 임계값 미달(기본 85%)이면 실패합니다. API 키가 필요하므로 수동 실행 또는 별도 CI job으로 돌립니다.

각 테스트에는 목적 주석(왜 존재하는가)을 붙입니다.

## Performance Considerations

- **분석 시간**: unit별로 병렬 실행(동시 4개)하고 `--max-turns 40`을 둡니다. 대형 레포는 scan의 규모 정보로 디렉토리를 분할해 분석 대상을 제한합니다.
- **판정 지연**: Jev는 중앙값 약 0.15초로 loop 지연에 거의 영향이 없습니다. 폴백(Haiku 헤드리스)은 수 초가 걸리므로 timeout을 15초로 둡니다.
- **캐시**: 단계별로 별도 프로세스(`claude -p`)를 써서 세션 중 모델 전환으로 캐시가 무효화되는 일을 피합니다. Haiku 판정 입력은 100k 토큰 미만으로 제한합니다(그 이상이면 단가가 5배).
- **비용**: 상한은 없지만(#17) `usage.jsonl`과 런 요약에 모델별 호출 수와 추정 비용을 표시해 사후 관측합니다. 병렬 무제한(#19)이 기본이므로 런 요약 상단에 동시 dispatch 최대치를 표시합니다.

## Security Considerations

- **대상 레포 보호**: 분석은 `--tools "Read,Grep,Glob"`만 허용합니다. 부트스트랩은 대상 레포에 쓰지 않습니다. verify 실행은 사용자 확인 후에만 합니다.
- **시크릿**
  - `OPENROUTER_API_KEY` 등은 env로만 참조하고, factory.yaml에는 `key_env` 이름만 둡니다.
  - 분석 프롬프트에는 `.env*`, `*.pem`, `*.key`를 읽지 말라는 지시를 넣습니다. deny 목록은 #15에 따라 기본 미주입이지만 **분석용 `claude -p` 호출에는 `--disallowedTools`/설정으로 해당 경로 Read를 차단**합니다(부트스트랩 내부 안전장치이며 생성물 정책과는 별개).
- **외부 전송**: Jev와 OpenRouter에는 diff 요약, 테스트 결과, 체크리스트만 전송합니다. 원문 소스 전체를 보내지 않습니다. 이 점을 `rules/judge-cascade.md`와 README에 명시합니다. 위험 등급이 high이면 결정 콘솔에서 "judge provider를 claude로 제한" 옵션을 추천으로 표시합니다.
- **PR 자동화**: draft만 생성합니다. merge와 force push는 🚧 gate입니다.
- **결정 JSON 입력**: 스키마 검증 후에만 compose에 사용합니다. 셸에서 eval하지 않습니다.

## Documentation

- 시드 `README.md`: 개념(loop/harness/factory, dark/lit, cascade), 요구사항, 사용법, 생성물 구조, 모델 변경 방법, 비용·보안 주의사항, 시드 개발 방법(테스트 실행)
- 생성물 `CLAUDE.md`/`AGENTS.md`, `doc/architecture.md`, `rules/judge-cascade.md`, `rules/loops.md`
- `doc/reports/factory-overview.html`: 사람용 개요
- `.claude/README.md`(시드): 시드 개발용 설정임을 명시

## Implementation Phases

### Phase 1: MVP — 단일 경로가 끝까지 동작

- 시드 골격(`bootstrap.sh`, Python 패키지, `.venv` 준비, `.gitignore`, README 초안)
- preflight, intake(N개 경로, 팩토리 경로 직접 지정, 존재 시 거부)
- scan: TS/JS, Python 감지기, 모노레포 감지(pnpm/npm/yarn workspaces, uv workspace), CI 명령 추출
- analyze: unit별 + 종합 `claude -p`, schemas, usage 로그
- console: 일반화 빌더(decide/doc), 부트스트랩 결정 콘솔, 결과 회수(붙여넣기 + 다운로드 감시)
- compose: factory.yaml + 의미 검증
- render: Claude 하네스(CLAUDE.md, settings, agents, rules, 핵심 skills: plan(claudeflow 이식)/execute/verify/status/wt)
- `bin/judge`(openrouter/Jev + claude/Haiku 폴백), `bin/wt`, `bin/run-log`, `bin/factory-check`
- check: placeholder + 구조 + verify 실행 DoD
- fixture 2종(TS polyrepo, Python uv mono) E2E와 단위 테스트

### Phase 2: 전체 결정 범위 충족

- JVM 감지기(Gradle/Maven, multi-project)와 fixture
- 듀얼 하네스(AGENTS.md, `.codex/`, `.agents/skills`) 렌더와 toml 검사
- 나머지 활성 loop skill: intake(Jev classify), pr(draft 자동), feedback, docs-sync
- `bin/xreview`(Codex), ollama/openai-compatible provider 어댑터, `bin/factory-sync`
- 문서 HTML: analysis-report, factory-overview(loop 그래프 SVG, 비용 추정), 런 요약, 계획서·스펙 뷰
- 관측용 SubagentStop 로그 hook 옵션(`logging.hooks`, 기본 off), Artifact 게시 옵션 지침, `.mcp.json.example` 선택 항목
- 비활성 템플릿 loop(nightly-maintenance, ci-triage), Agent Teams 옵션 렌더

### Phase 3: 품질 보증

- promptfoo judge 회귀 스위트와 라벨 사례
- fixture 4종 전체 E2E, (선택) GitHub Actions에서 E2E와 단위 테스트 실행
- 실패 UX 다듬기(분석 실패 unit 수동 입력 흐름, verify 의존성 설치 안내)

## Open Questions

구현 시 확인할 항목(사용자 결정 불필요)입니다.

1. ~~**Jev 요청/응답 형식**~~ → **해결(2026-10-13, 실측)**
   - TypeSafe 직결 `POST https://api.typesafe.ai/v1/systemone` 을 쓰고, 인증은 `Authorization: Bearer $TYPESAFE_API_KEY` 입니다
   - 요청: `{state, model: "jev-latest", questions: {id: {type: noul|choice|score, instructions, criteria}}}`
   - 응답 필드
     - `noul`: P(yes)
     - `choice`: `choice`, `probabilities`, `confidence`
     - `score`: `score`, `legend`, `probabilities`, `confidence`
   - provider kind `typesafe` 를 추가했습니다. 기본 judge 우선순위는 TypeSafe 직결 > OpenRouter(chat 호환 경로) > Claude Haiku입니다
   - 실측 결과: task-done 통과 사례 pass(0.88) / 실패 사례 fail(0.94), intake-risk high(0.96), 0.2~0.26초. 같은 판정을 Haiku로 하면 4~6초입니다
2. ~~**`MIN_CLAUDE_VERSION`**~~ → **해결**
   - 최소 버전은 2.1.251로 둡니다. 이 버전부터 subagent frontmatter의 `model` 이 `CLAUDE_CODE_SUBAGENT_MODEL` 보다 우선합니다
   - 버전 비교만으로는 플래그 지원을 보장할 수 없어서, preflight가 `claude --help` 로 필수 플래그(`--json-schema`·`--tools`·`--add-dir`·`--no-session-persistence`·`--output-format`·`--setting-sources`·`--permission-prompts`·`--model`)를 기능 감지합니다
   - 2.1.293에서 실측했습니다. `--bare` 는 구독 OAuth와 호환되지 않아 쓰지 않습니다

> 남은 Open Question이 없습니다(2026-10-13).

### Resolved (2026-10-13, `02-specification.html` 결정 콘솔)

| # | 항목 | 결정 |
|---|---|---|
| OQ2 | claudeflow 이식 | **이식** (MIT 확인 완료, `THIRD_PARTY_NOTICES.md`에 고지 유지) |
| OQ4 | Codex·Ollama 기본 모델 | **codex: CLI 기본(null) / ollama: `qwen3:8b`** |
| OQ5 | 관측용 로그 hook | **기본 off** (`logging.hooks: false`, 옵션으로 on) |
| OQ6 | high 위험 judge provider | **Jev 유지** + 결정 콘솔에서 "judge provider를 claude로 제한" 옵션을 추천으로 표시 |
| SCOPE | Phase 1 범위 | **이대로 진행** |

## References

- `doc/specs/software-factory-bootstrapper/01-brainstorm.md`, `01-decisions.html`
- `../claude-default-settings/{init.sh, docs/bootstrap.md, docs/dispatch-contract.md, docs/dependency-patterns.md, scripts/build-plan-html.py, docs/plan-template.html, .claude/rules/*.md}`
- `./.claude/commands/**`, `./.claude/skills/spec-*.md` (claudeflow)
- https://addyo.substack.com/p/loop-engineering
- https://addyo.substack.com/p/software-factories-light-and-dark
- https://code.claude.com/docs/en/sub-agents · /hooks · /cli-reference · /model-config · /skills · /llm-gateway
- https://platform.claude.com/docs/en/about-claude/pricing
- https://openrouter.ai/typesafe/jev-1.13 · https://arxiv.org/abs/2609.26550 (JEV-as-a-Judge)
- https://developers.openai.com/codex/noninteractive · https://github.com/openai/codex-plugin-cc
- https://docs.ollama.com/api/anthropic-compatibility
- https://github.com/kennyjpowers/claude-flow

## Changelog

### 2026-10-13 — Open Questions 결정 반영
- **Changes:** Status, Non-Goals, §5 factory.yaml `logging.hooks`, §6 생성물 트리, §7 claudeflow 흡수, §13 관측, Code Structure, Phase 2, Open Questions
- **New Requirements:**
  - `logging.hooks`(기본 false) 필드와 조건부 SubagentStop 로그 hook 렌더
  - `templates/factory/THIRD_PARTY_NOTICES.md`(claudeflow MIT 고지)

### 2026-10-13 — 구현 중 확정·변경 (MVP)
- **Changes:** Open Question 1 해결, Technical Dependencies(`TYPESAFE_API_KEY`), §5 providers(`typesafe`), §9 `bin/judge` 어댑터, §8 `bin/wt`(push·잠금·기본 브랜치 분기·squash merge 감지), §6 settings 권한 정책
- **New Requirements:**
  - provider kind `typesafe`(직결)와 기본 judge 우선순위
  - `bin/wt push <unit> <slug>`: draft PR용 push 경로. `git push` 직접 허용은 제거했습니다
  - settings 권한
    - 대상 레포는 `Read(//repo/**)` 만 허용합니다. 쓰기는 권한 확인 대상입니다
    - `git -C`·`git branch` 전체 허용은 제거했습니다
    - PR 규칙은 `pr.auto_create: draft` 일 때만 넣습니다
  - 헤드리스 호출은 `--bare` 대신 `--setting-sources ""` 로 격리합니다(구독 OAuth 호환). LLM용 스키마에서 `$schema` 를 제거합니다
  - 팩토리 런타임 venv(`.factory/venv`)를 만들고, bin/* 이 그 venv로 다시 실행되게 합니다

### 2026-10-13 — P2 구현 반영
- **Changes:** Open Question 2 해결, 문서 HTML을 시드 빌더(오프라인)로 생성
- **구현 중 결정:**
  - Codex 하네스는 `_macros/agent.j2`·`AGENTS.md.j2`(CLAUDE.md include)·`.agents/skills` 미러로 같은 출처에서 생성합니다
  - feedback-resolve는 즉시 수정을 `03-tasks.md` 의 `Phase F / Task F.N` 으로 등록합니다
  - 활성 loop의 skill 누락은 구조 오류로 처리합니다
  - Maven 모듈 명령에는 `-am` 을 넣지 않았습니다(알려진 한계)

### 2026-10-13 — P3 구현 반영 (실측 기반 판정 라우팅)
- **Changes:** §9 `bin/judge`, §5 factory.yaml `judge.routes`, Testing Strategy(judge 회귀), CI
- **New Requirements:**
  - `judge.routes`: 질문 id별로 provider를 라우팅합니다. 기본값은 `review-needed → claude/haiku`입니다
    - 회귀 실측: 다단계 정책 판단은 Jev 45% / Haiku 100%였습니다
  - Jev에서는 yes/no 질문을 `choice{yes, no, unclear}` 로 보냅니다
    - noul은 이진이라 '판단 불가'를 표현하지 못해 근거 없는 입력에서 확신 오판이 났습니다
  - judge 회귀는 promptfoo 대신 자체 실행기 `tests/judge/run_regression.py` 를 씁니다(사양의 "promptfoo 등" 범위)
    - 이유: TypeSafe provider가 없고, `bin/judge` 실경로를 그대로 검증해야 합니다
    - 게이트: 일치율 80% 미만 또는 확신 오판 1건 이상
  - 기준선(routed): 전 질문 통과, 확신 오판 0. Jev 판정 약 0.25초, Haiku 약 5초
  - CI: GitHub Actions(ubuntu·macOS)로 pytest와 fixture 4종 E2E를 돌리고, 수동 judge 회귀 job을 둡니다

