# Software Factory Bootstrapper (factory-format)

**Slug:** software-factory-bootstrapper
**Author:** Claude Code
**Date:** 2026-10-13
**Branch:** preflight/software-factory-bootstrapper
**Related:**
- https://addyo.substack.com/p/loop-engineering
- https://addyo.substack.com/p/software-factories-light-and-dark
- `../claude-default-settings` (사용자 기존 하네스 시드)
- `./.claude` (claudeflow — `@33strategies/claudeflow` npm 패키지)

---

## 1) Intent & Assumptions

- **Task brief:**
  `factory-format`은 여러 프로젝트에 재사용할 "소프트웨어 자동공장(software factory)"의 **시드(골조) 저장소**입니다. 사용자가 이 저장소를 git clone한 뒤 쉘 스크립트를 실행하면 다음 순서로 진행됩니다.
  1. 프로젝트 목적을 묻습니다.
  2. 대상 프로젝트 디렉토리들(N개)을 입력받습니다.
  3. 대상들을 분석하고, 그 프로젝트들을 아우르는 **별도의 팩토리 디렉토리**를 생성해 에이전트 세팅을 주입합니다.
  4. 사용자는 그 디렉토리로 이동해 `claude`를 실행하는 것만으로 팩토리를 가동합니다.

  추가 요구사항은 다음과 같습니다.
  - 사람이 읽고 결정해야 하는 산출물은 md 외에 **HTML(결정 콘솔)** 로도 제공합니다.
  - 모든 단계를 Claude(특히 Opus)로 돌리지 않습니다. **프로세스/에이전트별로 모델을 다르게 배정**합니다.
  - **판단 전용 모델(Jev 등)** 을 도입해 속도와 비용을 함께 최적화합니다.

- **Assumptions:**
  - "jev"는 TypeSafe AI의 비생성형 결정 모델 **Jev**입니다. 2026-09 출시, OpenRouter `typesafe/jev-1.13`, `jev-latest`, Jev Router로 제공됩니다(근거는 §5).
  - "claudeflow"는 이 디렉토리의 `.claude/`에 설치된 **`@33strategies/claudeflow`** 입니다. 내용은 brainstorm → spec → decompose → execute → feedback 워크플로입니다. ruvnet/claude-flow(현 Ruflo)는 아이디어 참고용으로만 봅니다(Clarification #1).
  - 팩토리의 메인 루프와 코드 편집 에이전트는 **Claude Code 위에서** 돕니다. 비-Claude 모델은 judge, 교차 리뷰어, 워커로 "옆에 붙이는" 형태입니다. Anthropic 공식 문서가 Claude Code 메인 루프를 비-Claude 모델로 라우팅하는 것을 지원하지 않기 때문입니다.
  - 팩토리 디렉토리는 대상 레포 바깥의 **형제 디렉토리**입니다(claude-default-settings 방식). 대상 레포는 경로로 참조만 합니다.
  - 실행 환경은 macOS/Linux와 bash입니다. 필수 의존성은 Claude Code CLI이고, 선택 의존성은 node/python3/jq입니다(Clarification #13).
  - 사용자는 1인 또는 소규모 팀이며, 팩토리 디렉토리는 git으로 관리될 수 있습니다.

- **Out of scope:**
  - 자체 LLM 라우터나 judge 모델의 학습·호스팅
  - Claude Code 메인 루프를 claude-code-router/LiteLLM으로 비-Claude 모델에 연결하는 것
  - 대상 프로젝트 코드의 수정(부트스트랩 단계는 대상 레포를 읽기만 합니다)
  - CI/CD 파이프라인 구축 자체(팩토리가 기존 CI를 "게이트"로 사용하는 것은 범위 안입니다)
  - 웹 대시보드나 서버형 UI(HTML은 정적 단일 파일로 한정합니다)
  - Ruflo급 swarm, 합의 프로토콜, 벡터 메모리

---

## 2) Pre-reading Log

### 2.1 이 저장소 (`factory-format`)

- `.claude/README.md`: claudeflow 명령 설명입니다. 산출물은 `doc/specs/<slug>/01-brainstorm → 02-specification → 03-tasks → 04-implementation → 05-feedback` 순서로 번호가 매겨집니다.
- `.claude/commands/spec/execute.md`: `03-tasks.md`의 상태(🔄/✅)를 실시간으로 갱신합니다. "Parallelization Strategy" 섹션을 기준으로 Task를 병렬 실행하고, 세션이 바뀌어도 이어서 진행합니다.
- `.claude/commands/brainstorm/clarify.md`: AskUserQuestion으로 한 번에 한 질문씩 확정합니다(재진입 가능). HTML 결정 콘솔을 대체하거나 보완할 수 있습니다.
- `.claude/skills/spec-validate.md`: WHY/WHAT/HOW와 과설계(overengineering)를 검증하는 단계입니다. 병렬 도메인 전문가 subagent로 수행합니다.
- `.claude/settings.json`: Bash 일부를 허용하고 **deny 목록**(`.env*`, `*.key`, `*.pem`, `secrets/**`, `.git/**`)을 둡니다. claude-default-settings에는 없는 요소입니다.
- agent, hook, model 설정은 없습니다. 아직 git 저장소도 아닙니다.

### 2.2 `../claude-default-settings` (사용자 시드 하네스)

- `init.sh`
  - bash re-exec 가드, `set -euo pipefail`, BSD/GNU sed 감지를 합니다.
  - 시드 판별용 sentinel 파일 `docs/bootstrap.md`가 있어야만 생성합니다.
  - 생성 대상 디렉토리가 이미 있으면 거부하고, `trap`으로 실패 시 롤백합니다.
  - 입력은 **이름, 한 줄 설명, BE·FE 레포 2슬롯**뿐입니다. `cp -R`로 복사한 뒤 sed로 토큰 7개만 치환합니다.
  - `--check`는 남은 `__PLACEHOLDER__`를 스캔합니다.
  - **분석은 하지 않습니다.** stack, verify 명령, 구조 파악은 이후 Claude 세션(`docs/bootstrap.md` 체크리스트)으로 넘깁니다.
- `docs/bootstrap.md`: 조사 → architecture/CLAUDE.md 작성 → roster 정리 → skill 선택 → gate·권한 설정 → gotcha 순서입니다.
  - DoD는 placeholder 0개, verify 명령이 **실제로 실행되어 통과**, 표·agent·dispatch 매핑 일치입니다.
- `.claude/agents/{be,fe,qa,reviewer}.md`
  - frontmatter는 `name`, `description`, `tools`뿐이고 **`model` 필드가 없습니다.**
  - reviewer는 도구 목록상 읽기 전용입니다.
- `.claude/rules/dispatch-protocol.md`, `docs/dispatch-contract.md`
  - dispatch 프롬프트는 목표/레퍼런스/계약/완료조건/제약/보고 6섹션입니다.
  - 에이전트가 자기 경계를 스스로 가지고 있어서 프롬프트가 짧습니다.
- `docs/dependency-patterns.md`: contract 확정 후 BE‖FE 병렬, 공유 패키지·DB 스키마는 순차+gate 등 6가지 패턴입니다.
- `.claude/rules/git-workflow.md`: 🚧 gate 목록(prod 마이그레이션, publish, deploy, 외부 전송, 히스토리 파괴)의 단일 출처입니다. 멤버 에이전트는 커밋하지 않습니다.
- `.claude/rules/work-discipline.md`
  - "동작할 것입니다" 같은 표현을 금지합니다. 보고는 변경/검증 여부/미처리 3줄을 필수로 합니다.
- `scripts/build-plan-html.py` + `docs/plan-template.html`
  - **결정 콘솔 HTML 빌더**입니다. `body.md`와 `plan-data.js`(PLAN 스키마: decisions[], options[], recommended, custom, decided)를 받아 단일 HTML을 만듭니다.
  - 쓰기 전에 구조 무결성을 검증합니다.
  - 사용자가 선택한 뒤 [프롬프트로 복사]한 내용을 채팅에 붙여넣으면, `decided`가 채워지고 "확정 완료" 읽기 전용 뷰로 바뀝니다.
  - node가 필수이고, 결과는 clipboard로만 돌아옵니다.
- `.codex/`, `AGENTS.md`, `.agents/skills`
  - Codex 미러이지만 기계적 rename 수준입니다. init.sh가 치환하지 않고 경로도 틀려서 사실상 방치 상태입니다.
- `.claude/settings.json`
  - Bash를 허용하지 않고, hooks와 deny가 없습니다. `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`을 설정합니다.
  - `"teammateMode": "in-progress"`는 `in-process`의 오타로 의심됩니다.
- README: "이 중 기계적으로 강제되는 것은 없다. 전부 지시문이다"라고 명시합니다.

### 2.3 시드에서 파생된 기존 프로젝트

- `../claude-kbo-manager`
  - 단일 레포여서 **디렉토리 트리 단위의 boundary**를 둡니다(`src/types/**`는 lead 전용 contract).
  - 도메인 gate(IndexedDB 버전, 밸런스 상수), 도메인 skill(`/scaffold`, `/balance`), md+html 쌍 계획서가 있습니다.
  - `archive-plans.sh`가 있고, `init.sh`는 생성 이후 설정용으로 재실행할 수 있습니다.
  - zent code-map MCP를 주입합니다.
- `../claude-auto-stoacker-teams`
  - 도메인 최우선 규칙 `risk-safety.md`(paper/dry-run 기본, `execution/`·`risk/` 변경 시 safety-review gate 필수)가 있습니다.
- 공통점: 프로젝트마다 실제로 주입되는 것은 **도메인 rule, 도메인 gate 표, 레이어 단위 roster(6~7명), 도메인 skill, 권위 있는 도메인 문서**입니다. 생성기는 이 다섯 가지를 만들어내야 합니다.
- 두 프로젝트 모두 시드와 구조가 이미 벌어져 있습니다. **시드를 업그레이드해도 전파할 방법이 없습니다.**

### 2.4 외부 자료

- Osmani, *Loop Engineering*: §5.1
- Osmani, *Software Factories, Light and Dark*: §5.1
- Claude Code 공식 문서(sub-agents, hooks, model-config, cli-reference, skills, llm-gateway), Claude pricing: §5.2
- Jev(TypeSafe AI), arXiv 2609.26550 "JEV-as-a-Judge": §5.3
- ruvnet/ruflo, AlphaSignal 감사 기사, kennyjpowers/claude-flow: §5.4

---

## 3) Codebase Map

이 저장소에는 아직 코드가 없습니다(그린필드). 아래는 **재사용 출처 → 신규 시드 구성요소** 매핑입니다.

- **Primary components/modules (제안):**
  | 신규 구성요소 | 역할 | 재사용 출처 |
  |---|---|---|
  | `bootstrap.sh` (루트) | 대화형 진입점: 목적, 레포 N개, 분석, 결정, 생성 | `claude-default-settings/init.sh`의 가드·롤백·sed 이식성 |
  | 결정론적 스캐너 (쉘) | `package.json`/`pyproject.toml`/`go.mod`/lockfile/CI 설정/테스트 러너를 감지해 manifest를 만듭니다 | 신규(시드에는 없음) |
  | 분석기 (`claude -p` 헤드리스) | 레포 구조, 경계, contract, verify 명령, 도메인 위험을 추론하고 구조화 JSON으로 출력합니다 | `docs/bootstrap.md` 1~6단계를 자동화한 것 |
  | 결정 콘솔 HTML | 분석 결과와 추천 roster/모델/gate/dark·lit 설정을 사람이 확정합니다 | `build-plan-html.py` + `plan-template.html` |
  | 템플릿 트리 `templates/` | CLAUDE.md, rules, agents, skills, hooks, settings, docs | claude-default-settings `.claude/`, claudeflow `commands/` |
  | `factory.yaml` / `models.yaml` | 단계·에이전트별 모델, gate, 예산, 위험 규칙의 단일 출처 | 신규 |
  | `bin/judge`, `bin/xreview` 래퍼 | Jev(OpenRouter) / `claude -p --model haiku` / `codex exec` 판정 호출 | 신규 |
  | 생성기 (render) | yaml → agent frontmatter(`model`, `effort`, `tools`, `isolation`), settings.json(hooks/env/deny) | 신규 |
  | `--check` / `--upgrade` | placeholder·drift 검사, 시드 버전 업그레이드 | init.sh `--check`를 확장 |
- **Shared dependencies:**
  - Claude Code CLI(최소 버전 검사가 필요합니다. 모델 해석 우선순위가 v2.1.251 전후로 다릅니다)
  - node(HTML 빌더), python3(빌더), jq(판정 JSON 파싱), 선택적으로 codex/gemini CLI
  - OpenRouter API 키(Jev)
- **Data flow:**
  ```
  사용자 입력(목적, 레포 경로들)
    → 결정론적 스캔(manifest.json, 비용 0)
    → LLM 분석(claude -p, Sonnet/Haiku, --json-schema → analysis.json)
    → 추천안 생성(roster, 모델 배정, gate, dark/lit) → decisions.html
    → 사용자 결정(HTML → 프롬프트/JSON 복사 → 붙여넣기, 또는 CLI 질의)
    → render(templates + factory.yaml) → ../<project>-factory/
    → --check(placeholder 0, verify 명령 실제 실행)
    → 사용자: cd ../<project>-factory && claude
  ```
- **Feature flags/config:** `factory.yaml`의 `stages.*.model`, `gates[]`, `loops.*.mode: dark|lit`, `budgets`, `risk_rules`, `providers`, `pins`(모델 ID 고정), `last_verified`. 생성된 `settings.json`의 `env`(`ANTHROPIC_DEFAULT_*_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`), `fallbackModel`, `hooks`, `permissions.deny`.
- **Potential blast radius:**
  - 시드 저장소: 기존 claudeflow `.claude/`와 충돌할 수 있습니다. 시드 자체의 개발용 `.claude`와 생성물 템플릿을 분리해야 합니다(Clarification #3).
  - 대상 레포: 읽기 전용이 원칙입니다. 다만 팩토리가 가동되면 worktree를 만들고 코드를 수정하므로 레포 쪽 `.gitignore`, worktree 위치 정책이 필요합니다.
  - 비용: 부트스트랩 분석 자체가 LLM 호출이므로 예산 상한(`--max-budget-usd`)이 필요합니다.

---

## 4) Root Cause Analysis

해당 없습니다. 버그 수정이 아닌 신규 기능입니다.

다만 **기존 시드(claude-default-settings)의 한계**는 설계의 출발점이므로 아래에 정리합니다.

1. BE/FE 2슬롯으로 고정되어 있어 N개 레포나 모노레포를 지원하지 않습니다.
2. 쉘 단계에서 분석을 하지 않아 placeholder가 대량으로 남습니다.
3. 목적과 도메인 위험을 묻지 않아 gate를 도메인화할 수 없습니다.
4. roster가 정적이라 손으로 지워야 합니다.
5. 모델, effort, hook, deny가 없어 **강제력이 0**입니다.
6. 결정 채널이 clipboard뿐입니다.
7. 시드를 업그레이드해도 전파되지 않습니다.
8. Codex 미러가 방치되어 있습니다.

---

## 5) Research

### 5.1 Osmani 두 아티클의 핵심 (설계 원칙으로 번역)

| 원칙 | 출처 문구 | 팩토리 설계에 반영할 내용 |
|---|---|---|
| 프롬프트하지 말고 루프를 설계합니다 | "designing loops that prompt your agents" | 팩토리의 1급 개념은 agent가 아니라 **loop**입니다(intake → plan → build → verify → act → record) |
| loop ⊂ harness ⊂ factory | "The loop is the atom. The factory is the loop at scale." | 생성물 구조를 `loops/`, `harness`(권한·gate·메모리), `queue`(작업 큐)로 나눕니다 |
| 병목은 생성이 아니라 검증입니다 | "verification, not generation" | 모델 비용 최적화의 핵심은 **검증 cascade**입니다(§5.3) |
| maker/checker 분리, 가능하면 다른 모델로 | "too nice grading its own homework" | 구현은 Sonnet, 판정은 Jev/Haiku, 교차 리뷰는 Codex처럼 **모델 다양성**을 둡니다 |
| 검증 가능한 종료 조건 | `/goal`, "Done is a claim, not proof" | 각 loop의 종료 조건을 명령으로 정의합니다(test/lint/typecheck). Stop 훅 judge를 둡니다 |
| dark/lit은 loop별로 정합니다 | "same pipeline with the lights in different places" | `loops.<name>.mode: dark|lit`. 기준은 blast radius, 가역성, 검증 용이성입니다 |
| back pressure | 자율성 ≤ 저렴하고 신뢰할 수 있는 검증 능력 | dark loop는 L0 결정적 oracle이 있는 경우에만 허용합니다 |
| 짧고 그래프형인 루프 | 3~10 step, 20 step 이상이면 이탈 | `maxTurns` 상한을 두고, edge(테스트 실패면 fix로, 승인되면 done으로)를 명시합니다 |
| 판단을 상류로 옮깁니다 | 수천 줄 diff 대신 200줄 계획 리뷰 | **plan 승인 gate(HTML)** 를 lit의 주된 지점으로 둡니다 |
| 내구성 있는 상태 | markdown state file, task board | `doc/specs/<slug>/03-tasks.md`(claudeflow)나 `queue/` 상태 파일을 둡니다 |
| 실패 모드 | comprehension debt, 오류 누적, 토큰 폭증, 충돌 | 필수 읽기 요약, worktree 격리, 예산 상한, 실행 기록을 둡니다 |
| 시작은 작게 | "nightly cron that fixes one lint issue" | 초기 생성물은 loop 1~2개만 활성화하고 나머지는 비활성 템플릿으로 둡니다 |

### 5.2 단계별 모델 배정: Claude Code 네이티브 기능 (공식 문서로 확인)

- **subagent frontmatter**: `model`(alias 또는 전체 ID 또는 `inherit`), `effort`, `tools`, `disallowedTools`, `maxTurns`, `isolation: worktree`, `hooks`, `skills`, `mcpServers`, `permissionMode`
  - 해석 순서는 호출 시 `model` 파라미터 > frontmatter > `CLAUDE_CODE_SUBAGENT_MODEL` > 메인 모델입니다.
  - `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`이면 강제됩니다.
- **skill frontmatter**: `model`, `effort`, `context: fork`, `agent`, `allowed-tools`. 단계별 모델을 skill 단위로도 지정할 수 있습니다.
- **hook `type: "prompt"`**: 단일 LLM 판정으로, `model` 지정이 가능하고 기본은 Haiku 계열입니다. 응답은 `{ok, reason, impossible}`입니다.
  - Stop/SubagentStop에서 `ok:false`이면 작업이 계속되고, PreToolUse에서는 차단됩니다.
  - `/goal`이 이것의 단축 기능입니다. **Claude 모델만 쓸 수 있습니다.** Jev는 `type: "command"` 훅으로 래퍼를 호출해야 합니다.
- **헤드리스 judge**: `claude --bare -p --model haiku --json-schema <schema> --max-turns 1 --tools "" --max-budget-usd 0.05 --no-session-persistence`
- **env 고정**: `ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU,FABLE}_MODEL`, `fallbackModel`
- **가격 (USD/1M tok, in/out)**
  | 모델 | input | output | 비고 |
  |---|---|---|---|
  | Fable 5.1 | $10 | $50 | |
  | Opus 5.5 | $4 | $20 | |
  | Sonnet 5.5 | $2 | $10 | |
  | Haiku 5.5 (≤100k) | $0.10 | $0.50 | 100k 초과 시 5배 |
  | Jev | $0.042 | 무료 | 32k 컨텍스트 |
  | GPT-5 mini (참고) | ≈$0.25 | ≈$2 | |
  | Gemini 3 Flash (참고) | ≈$0.50 | ≈$3 | |
  - 시사점: **Haiku 5.5만으로도 이미 매우 저렴합니다.** Jev의 차별점은 가격보다는 **속도(0.15s 중앙값), calibrated 확률, typed 출력**입니다.
- **비-Claude 모델 연결 방식 비교**
  | 방식 | 장점 | 단점 | 판단 |
  |---|---|---|---|
  | claude-code-router(~35k★) / LiteLLM / OpenRouter로 메인 루프 대체 | 가장 저렴하고 UX가 그대로입니다 | tool-calling 충실도가 낮고 caching이 깨지며, 업데이트마다 회귀하고 공식 지원이 없습니다 | ❌ 비추천 |
  | 외부 CLI 워커: `codex exec --output-schema`, `gemini -p --output-format json` | 구조화 출력, 종료 코드, 교차 모델 리뷰가 가능합니다 | 별도 인증·과금, 권한 allowlist가 필요합니다 | ✅ L3 교차 리뷰용 |
  | `openai/codex-plugin-cc`(`/codex:adversarial-review`) | 공식 플러그인이라 바로 쓸 수 있습니다 | Codex 한도를 소모합니다 | ✅ 선택 옵션 |
  | PAL MCP(~11.5k★, consensus/codereview/clink) | 다중 모델 합의를 제공합니다 | MCP 도구 설명이 상시 컨텍스트를 차지합니다 | △ 선택 옵션 |
  | OpenRouter HTTP 직접 호출(Jev) | 초저가·초고속 typed 판정입니다 | 판정 전용이라 생성은 하지 못합니다 | ✅ L1 judge |

### 5.3 판단 전용 모델 Jev와 검증 cascade

- **Jev (TypeSafe AI)**
  - 비생성형 "decision model"입니다. 입력은 JSON state와 typed 질문입니다.
    - Choice: 선택지 2~255개
    - Score: 2~10 레벨, 확률 가중
    - Yes/No: P(true)
  - 출력은 reasoning 텍스트 없이 **보정된 확률**만 돌려줍니다.
  - "항상 답을 고른다"는 특성이 있으므로 `unclear/other` 선택지를 반드시 둬야 합니다.
  - arXiv 2609.26550 결과
    - 텍스트에서 바로 판정이 읽히는 과제에서는 GPT-6 대비 3pt 이내 성능을 **0.36% 비용**, 0.15초로 냅니다.
    - **추론이 필요한 과제(수학·코드·논리)에서는 약합니다.**
    - "confident면 accept, 아니면 escalate" cascade로 GPT-6보다 +0.9pt 높은 성능을 41% 비용으로 얻었습니다.
    - 스타일 적대적 입력과 reference-free 산문에서는 라우팅 성능이 약해집니다.
  - 통합 사례: Langfuse(실험적), DeepEval JevEval, HoneyHive, Jev Router(요청별 모델과 effort 선택, 1M 컨텍스트)
  - **팩토리에서의 적합한 용도**
    - intake/triage 분류(feature/bugfix/refactor/chore, 영향 범위, 위험 태그)
    - dark/lit 라우팅
    - 종료 조건 충족 여부(테스트 로그 + 요구 체크리스트 → yes/no)
    - 루브릭 체크리스트 채점(이진 항목)
    - escalation 결정
    - 계획서·스펙 완결성 체크
  - **부적합한 용도**: 코드의 정확성 자체를 판정하는 것입니다. 이 경우 oracle은 테스트와 타입이어야 합니다.
- **권장 cascade (FrugalGPT/RouteLLM 계열, 규칙 기반에서 시작)**
  ```
  L0 결정적 gate     build/typecheck/lint/test/secret-scan/schema   비용 ≈0, 신뢰 최상
  L1 판정 모델       Jev (fallback: Haiku 5.5 via claude -p)         P≥θ → accept, 아니면 L2
  L2 중간 리뷰어     Sonnet 5.5 reviewer subagent                    L1 escalate 또는 risk 태그일 때만
  L3 교차/고가       Opus 5.5·Fable 또는 Codex adversarial review     high-risk/릴리스/반복 실패
  L4 사람            lit loop의 승인 지점(HTML 결정 콘솔/PR 리뷰)
  ```
- **judge 신뢰성 장치**
  - maker와 다른 계열 모델로 판정합니다.
  - 입력은 diff, 테스트 결과, 체크리스트로 한정합니다(전체 대화는 넣지 않습니다).
  - `escalate`/`unclear`를 명시적인 선택지로 둡니다.
  - 리커트 척도 대신 이진 체크리스트를 씁니다.
  - 정기적으로 사람 라벨과의 일치율을 측정합니다. promptfoo/DeepEval로 **judge 프롬프트 회귀 테스트**를 합니다.
  - Stop 훅 무한 루프를 막기 위해 `impossible`을 허용하고 `maxTurns`/예산 상한을 둡니다.

### 5.4 참고 프레임워크 평가

- **claudeflow (`@33strategies/claudeflow`, 34★)**: 소규모이지만 spec 주도 파이프라인과 재개 가능한 task 파일이 실용적입니다. 팩토리의 "plan → execute" loop 골격으로 그대로 차용할 가치가 있습니다.
- **Ruflo (구 ruvnet/claude-flow, ~74k★)**: 3-tier 라우팅(WASM 변환 → Haiku/Sonnet → Opus), hook 기반 백그라운드 워커, SPARC 같은 **아이디어 카탈로그**로는 유용합니다.
  - 다만 자체 ADR이 인정하듯 실행 계층이 과장되어 있습니다(agent_spawn은 JSON 기록만 남기고, 벤치마크는 합성이며, 성능 수치는 하드코딩).
  - 과거 preinstall 스크립트 보안 이슈와 컨텍스트 오염도 있었습니다. → **의존성으로 쓰지 않고 패턴만 참고**합니다.
- **claude-default-settings**
  - 재사용 1순위입니다: load-tier 설계, dispatch contract, gate 단일 출처, 결정 콘솔 HTML, init.sh 방어 로직, DoD.

### 5.5 Potential solutions (아키텍처 대안)

1. **A. "얇은 쉘 + 첫 세션 부트스트랩"** (claude-default-settings 방식을 확장)
   - `bootstrap.sh`는 목적, 레포 경로, 결정론적 스캔, 템플릿 복사까지만 합니다. 분석과 roster 결정은 생성된 팩토리에서 `claude` 첫 실행 시 `/factory:init` skill이 수행합니다.
   - 장점
     - 쉘이 단순합니다.
     - 분석이 대화형이라 사용자가 개입하기 쉽습니다.
     - API 키 없이 구독만으로도 됩니다.
   - 단점
     - 요구사항 3("분석 후 세팅 주입")이 쉘 단계에서 완결되지 않습니다.
     - 첫 세션이 길어지고, 미완성 상태의 팩토리가 생깁니다.
2. **B. "쉘 + 헤드리스 분석 + HTML 결정 + 렌더"** (권장)
   - `bootstrap.sh` 안에서 다음을 순서대로 수행합니다.
     - 결정론적 스캔
     - `claude -p` 헤드리스 분석(Sonnet, `--json-schema`, 예산 상한)
     - 추천안이 담긴 `decisions.html` 생성
     - 사용자 결정 수신(HTML에서 JSON 복사 → 터미널에 붙여넣기, 또는 CLI 질의로 폴백)
     - `factory.yaml` 확정 → 템플릿 렌더 → `--check`
   - 장점
     - 요구사항 1~4를 그대로 충족합니다.
     - 결정 이력(`factory.yaml`, `decisions.html`)이 남습니다.
     - 재렌더와 업그레이드가 가능합니다.
   - 단점
     - 쉘 스크립트가 복잡해집니다(→ 렌더러를 python/node로 분리하는 것을 고려합니다).
     - 분석 비용이 듭니다.
     - 브라우저와 터미널을 오가야 합니다.
3. **C. "Agent SDK 기반 오케스트레이터"** (TypeScript/Python)
   - 부트스트랩과 팩토리 런타임 모두 SDK 코드로 작성합니다. stage loop, cascade, 비용 추적을 코드로 강제합니다.
   - 장점
     - 강제력과 관측성이 가장 높습니다.
     - 단계별 모델과 예산을 정밀하게 제어할 수 있습니다.
   - 단점
     - "cd 후 `claude` 실행"이라는 UX에서 벗어납니다.
     - 유지보수 부담이 크고 Claude Code 생태계(skill, hook) 이점이 줄어듭니다.
4. **D. Ruflo / 기존 프레임워크 채택**
   - 장점: 즉시 많은 기능을 얻습니다.
   - 단점: 신뢰성·보안 이슈, 과도한 복잡도, 비용 폭증, 사용자 시드와의 불일치가 있습니다.

- **런타임(생성된 팩토리) 강제 수준 대안**
  - (i) 지시문만 사용(현행 시드)
  - (ii) **지시문 + frontmatter model/tools + hooks(L0 command 훅, L1 judge 훅, PreToolUse gate) + deny** (권장)
  - (iii) 외부 오케스트레이터(`claude -p` 체인/SDK)로 loop 전체를 강제

- **Recommendation:**
  **B안 + 런타임 (ii)** 를 권장합니다.
  - 쉘은 진입점과 결정론적 스캔만 맡습니다. 분석은 헤드리스 Claude(Sonnet), 결정은 HTML 결정 콘솔(기존 `build-plan-html.py` 재사용·일반화), 생성은 `factory.yaml` 단일 출처 → 템플릿 렌더로 처리합니다.
  - 생성된 팩토리의 기본 구성은 다음과 같습니다.
    - **lead(메인 세션)**: Opus 또는 `opusplan`
    - **구현 멤버**: Sonnet + `isolation: worktree`
    - **Explore/문서/분류**: Haiku
    - **L1 judge**: Jev(OpenRouter, command 훅 + `bin/judge`), Haiku 폴백
    - **L2 reviewer**: Sonnet
    - **L3**: 고위험 경로에서만 Opus 또는 Codex 교차 리뷰
  - loop는 claudeflow의 spec 파이프라인(brainstorm → spec → tasks → execute → feedback)을 "plan loop"로 흡수합니다. plan 승인(HTML)을 기본 lit 지점으로 두고, 저위험 loop(lint/문서/테스트 보강)만 dark를 허용합니다.
  - 다만 **분석 단계를 쉘(B)에서 할지 첫 세션(A)에서 할지**와 **Jev 도입 여부와 범위**는 사용자 결정 사항입니다(아래 Clarification).

---

## 6) Clarification

> 참고: 결정은 `01-decisions.html` 결정 콘솔로 수집했습니다. 확정 결과는 §6.1에 있습니다.

1. **"claudeflow" 지칭 대상**: 이 디렉토리에 설치된 `@33strategies/claudeflow`(spec 워크플로)가 맞는지, 아니면 ruvnet/claude-flow(Ruflo, swarm)를 의도하신 것인지 확인이 필요합니다. 권장안은 전자의 파이프라인을 차용하고 후자는 패턴만 참고하는 것입니다.
2. **"jev"**: TypeSafe AI의 Jev(OpenRouter `typesafe/jev-1.13`)가 맞는지 확인이 필요합니다. 맞다면 API 경로를 정해야 합니다: OpenRouter / TypeSafe 직결(waitlist) / Vercel AI Gateway.
3. **시드 저장소 구조**: 현재 `factory-format/.claude`(claudeflow)는 **시드 저장소 자체를 개발하기 위한 설정**인가요, 아니면 **생성물에 주입할 템플릿**인가요? 권장안은 템플릿을 `templates/`로 분리하고 루트 `.claude/`는 시드 개발용으로 두는 것입니다.
4. **분석 단계의 위치**
   - (A) 쉘은 복사만 하고, 첫 `claude` 세션의 `/factory:init`에서 분석합니다.
   - (B) 쉘 안에서 `claude -p` 헤드리스로 분석한 뒤 결정까지 마칩니다(권장).
   - (C) 둘 다: B를 기본으로 하고 첫 세션에서 보완합니다.
5. **팩토리 디렉토리 위치·이름 규칙**: 대상 레포들의 공통 부모 아래 `<project>-factory`(형제)로 할지, 사용자가 지정한 경로로 할지 정해야 합니다. 이미 존재하면 거부할지 업데이트할지도 정해야 합니다.
6. **대상 레포 형태 범위**: N개 polyrepo, 모노레포(디렉토리 경계), 혼합 중 1차 지원 범위를 정해야 합니다. 언어/스택도 TS/JS만인지, Python/Go/Java/Kotlin/Swift까지인지 정해야 합니다.
7. **프로젝트 목적 입력의 깊이**: 한 줄 목적만 받을지, 도메인 위험 등급(금전·개인정보·인증·실시간 등), 팀 규모, 배포 형태까지 질의할지 정해야 합니다. 위험 등급은 gate와 dark/lit 기본값을 결정합니다.
8. **팩토리 운영 모드 기본값**: lit 위주(plan 승인 + PR 리뷰 필수)로 시작할지, 저위험 loop에 한해 dark를 기본 허용할지 정해야 합니다. dark 허용 기준(테스트 커버리지 임계, 경로 패턴)도 정해야 합니다.
9. **활성화할 loop 목록(초기)**
   - 후보: intake/triage, plan(spec), build/execute, verify/review, PR/act, 야간 유지보수(lint/의존성/테스트 보강), CI 실패 triage, 문서 동기화, feedback 처리
   - 어떤 것을 기본 활성으로 할지 정해야 합니다.
10. **자동화 트리거**: 사용자가 대화로 지시하는 방식만 쓸지, `/loop`·cron(CronCreate)·RemoteTrigger 같은 스케줄 자동화까지 생성할지 정해야 합니다.
11. **모델 정책 기본안**: 아래 기본 배정에 동의하시는지, 구독(Max) 한도와 API 과금 중 어느 쪽을 최적화 대상으로 볼지 확인이 필요합니다.
    | 역할 | 기본 모델 |
    |---|---|
    | lead | Opus 5.5 / `opusplan` |
    | 구현 | Sonnet 5.5 |
    | Explore/분류/문서 | Haiku 5.5 |
    | L1 judge | Jev → Haiku 폴백 |
    | L2 reviewer | Sonnet |
    | L3 | Opus/Fable/Codex |
12. **비-Anthropic 모델 범위**: Jev 외에 Codex CLI(교차 리뷰), Gemini CLI, 로컬 Ollama 모델을 선택 옵션으로 포함할지 정해야 합니다. 각 CLI의 설치와 인증이 사용자 환경에 있는지도 확인이 필요합니다. 기존 시드의 Codex 미러(AGENTS.md, `.codex/`)를 유지·수리할지, 폐기할지도 정해야 합니다.
13. **의존성 허용 범위**
    - bash만 / + jq / + python3 / + node 중 어디까지 허용할지 정해야 합니다(현 HTML 빌더는 node와 python3가 둘 다 필요합니다).
    - 렌더러를 무엇으로 쓸지 정해야 합니다(bash sed / python / node).
14. **설정 단일 출처 형식**: `factory.yaml` 1개(모델+gate+loop+예산)로 할지, `models.yaml`/`gates.yaml`로 분리할지 정해야 합니다. yaml 파싱 의존성(yq/python)도 함께 고려해야 합니다.
15. **강제 수준**: 생성된 팩토리에 hook으로 기계적 강제(L0 결정적 gate를 PostToolUse/Stop에, PreToolUse로 🚧 gate 차단, deny 목록)를 넣을지, 기존 시드처럼 지시문 위주로 둘지 정해야 합니다.
16. **judge 임계값과 escalation 정책**: Jev 확률 임계값 θ(예: 0.8)를 정해야 합니다. 같은 실패가 n회 반복되면 상위 모델 또는 사람으로 올릴지, Stop 훅 judge의 최대 재시도 횟수도 정해야 합니다.
17. **예산 상한**: 부트스트랩 분석 1회 상한(예: $2)과 팩토리 런타임의 loop/stage별 상한(`--max-budget-usd`, `maxTurns`)을 둘지 정해야 합니다. 비용 로그를 남길지도 정해야 합니다(`--output-format json`의 usage 기록).
18. **상태·산출물 저장 규칙**
    - claudeflow의 `doc/specs/<slug>/0N-*.md`와 시드의 `plans/<type>/YYYYMMDD-*.html` 중 무엇을 표준으로 할지 정해야 합니다(또는 통합).
    - 산출물을 팩토리 디렉토리에 둘지, 대상 레포에 둘지, git 커밋할지 정해야 합니다(현 시드는 plans HTML을 gitignore합니다).
19. **worktree 정책**: 구현 에이전트의 `isolation: worktree`를 대상 레포마다 어디에 만들지 정해야 합니다. 병렬 상한(리뷰 대역폭 기준)과 PR 생성 자동화 여부(🚧 외부 전송 gate)도 정해야 합니다.
20. **HTML 결정 콘솔 범위**
    - 부트스트랩 결정용(roster/모델/gate/loop)과 런타임 plan 승인용 두 가지 모두에 쓸지 정해야 합니다.
    - 결과 회수 방식을 정해야 합니다.
      - clipboard 붙여넣기(현행)
      - HTML에서 JSON 파일 다운로드 → 쉘이 감시
      - 로컬 임시 서버로 POST
    - claude.ai Artifact로 게시하는 옵션도 원하시는지 확인이 필요합니다.
21. **사람이 읽는 문서 종류**: HTML로 제공할 대상을 정해야 합니다(분석 리포트, 팩토리 구조 개요, loop 다이어그램, 비용 추정, 실행 결과 요약 등). md와 HTML 중 무엇이 원본인지도 정해야 합니다.
22. **시드 업그레이드 전파**: 생성된 팩토리에 시드 버전(`.factory-version`)을 기록할지 정해야 합니다. `bootstrap.sh --upgrade`로 템플릿 변경분을 재렌더할지(사용자 수정분 보존 전략 포함)도 정해야 합니다.
23. **roster 생성 방식**: 고정 템플릿(be/fe/qa/reviewer)에서 가지치기할지, 분석 결과로 역할(레이어·레포 단위)을 생성할지 정해야 합니다. 도메인 rule/gate/skill(kbo·stocker 사례)을 자동 초안으로 만들지도 정해야 합니다.
24. **code-map/MCP 주입**: zent code-map MCP 같은 인덱싱 도구를 기본 주입할지, `.mcp.json` 선택 항목으로 둘지 정해야 합니다.
25. **언어 규칙**: 생성물의 에이전트 정의와 문서를 한국어/영어 중 무엇으로 쓸지 정해야 합니다(시드는 사용자 응답은 존댓말, 에이전트 정의는 평서체 한국어입니다).
26. **검증(DoD)**: 부트스트랩 완료 조건에 "각 레포의 verify 명령을 실제 실행해 통과"를 포함할지 정해야 합니다. 대상 레포에 의존성 설치가 필요한 경우의 처리도 정해야 합니다.
27. **시드 자체의 품질 보증**: 시드 저장소에 샘플 대상 레포(fixture)로 부트스트랩을 E2E 테스트하는 CI를 둘지, judge 프롬프트 회귀 테스트(promptfoo 등)를 둘지 정해야 합니다.
28. **`teammateMode` 등 실험 기능**: 기존 시드의 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, `teammateMode: "in-progress"`(오타 의심)를 계승할지 정해야 합니다. Agent Teams와 subagent 중 기본 실행 단위도 정해야 합니다.

---

### 6.1 Resolved Decisions (2026-10-13)

`01-decisions.html` 결정 콘솔에서 확정한 결과와, 충돌 해소를 위한 추가 질의(AskUserQuestion) 답변입니다. 위 1~28번 질문은 아래 결정으로 모두 해소되었습니다.

| # | 항목 | 결정 |
|---|---|---|
| 1 | claudeflow 대상 | **@33strategies/claudeflow** (Ruflo는 참고하지 않음) |
| 2 | jev 경로 | **OpenRouter `typesafe/jev-latest`** |
| 3 | 현재 `.claude/` 역할 | **분리**: 루트 `.claude` = 시드 개발용, `templates/` = 생성물 |
| 4 | 분석 위치 | **(B)** 셸 안에서 `claude -p` 헤드리스 분석 → 결정 → 생성 |
| 5 | 팩토리 위치 | **사용자가 경로 직접 지정** |
| 5b | 기존 팩토리 존재 시 | **거부만** (`--upgrade` 없음, 다른 경로를 쓰거나 직접 삭제하라고 안내) ← #22와의 충돌 해소 |
| 6a | 레포 형태 | **N개 polyrepo + 모노레포** 둘 다 |
| 6b | 지원 스택 | **TS/JS(npm·pnpm·yarn·bun), Python(uv·poetry·pip), JVM(Gradle·Maven)**, 그 외는 LLM 분석에 맡김 (Go·Swift 결정론적 감지 제외) |
| 7 | 목적 질의 깊이 | **목적 한 줄만** (위험 등급은 분석이 추론하고 결정 HTML에서 확인) |
| 13 | 의존성 | **제한 없음** (Claude Code CLI 필수, node/python3/jq 사용 가능) |
| 14 | 설정 형식 | **`factory.yaml` 1개** |
| 26 | DoD | **placeholder 0 + verify 명령 실제 실행·통과** |
| 11 | 모델 배정 | **권장 배정**: lead Opus 5.5 / `opusplan`, 구현 Sonnet 5.5, Explore·분류·문서 Haiku 5.5, L1 Jev→Haiku, L2 Sonnet, L3 Opus/Fable/Codex |
| 11b | 과금 기준 | **구독 메인 + API 보조** (Jev·헤드리스 분석·judge는 API) |
| 12a | 비-Anthropic 모델 | **Codex CLI(L3 교차 리뷰), 로컬 Ollama**. 추가로 **`factory.yaml`에서 역할별 provider·model을 자유롭게 지정**할 수 있어야 함(기본값은 권장 배정) |
| 12b | Codex 미러 | **수리 후 유지 (듀얼 하네스)**: `factory.yaml`에서 `.claude/`와 `AGENTS.md`/`.codex/`를 함께 렌더 |
| 16 | judge 임계값 | **P ≥ 0.8이면 수용, 아니면 L2 / 같은 실패 2회면 L3, 3회면 사람** |
| 17 | 예산 | **로그만 남기고 상한 없음** |
| 8 | dark/lit | **lit 기본 + 저위험 loop만 dark** |
| 9 | 초기 활성 loop | **plan, build/execute, verify/review, intake/triage, PR/act, feedback, 문서 동기화** (야간 유지보수·CI triage는 비활성 템플릿) |
| 10 | 트리거 | **대화 지시 + `/loop` 수동 실행** |
| 15 | 강제 수준 | **지시문 위주 (현행 시드)**: hook 기반 강제나 deny 목록은 기본으로 넣지 않음 |
| 18a | 산출물 형식 | **통합**: `doc/specs/<slug>/0N-*.md` + 결정 지점마다 HTML |
| 18b | 산출물 위치 | **팩토리 디렉토리에 두고 커밋** |
| 19 | worktree·병렬·PR | **worktree 격리, 병렬 무제한, PR 생성까지 자동(draft), merge는 사람** ← #8 및 외부 전송 gate와의 충돌 해소 |
| 23 | roster | **분석 결과로 생성 + 도메인 rule/gate/skill 초안** |
| 24 | MCP | **`.mcp.json` 선택 항목** |
| 25 | 언어 | **한국어** (응답은 존댓말, 정의는 평서체) |
| 28 | 실행 단위 | **subagent 기본, Agent Teams는 옵션** |
| 20a | HTML 콘솔 범위 | **부트스트랩 결정 + 런타임 plan 승인** 둘 다 |
| 20b | 결과 회수 | **clipboard 붙여넣기 + JSON 파일 다운로드** 둘 다 |
| 20c | Artifact 게시 | **옵션으로 제공** (기본은 로컬 파일) |
| 21 | HTML 문서 | **분석 리포트, 구조 개요·loop 다이어그램, 비용 추정, 실행 결과 요약, 계획서, 스펙** |
| 22 | 업그레이드 전파 | **전파 안 함** (생성 후 독립) |
| 27 | 시드 QA | **fixture 레포 E2E, `--check` 템플릿 lint, judge 프롬프트 회귀 테스트(promptfoo 등)** |

**결정 조합에서 생기는 리스크 (spec에서 완화책을 다룸):**
- **#15 지시문 위주 + #16 cascade**: judge cascade를 hook으로 강제하지 않습니다. 따라서 lead가 `bin/judge`를 호출하도록 하는 skill/rule 지시문과, 판정 결과를 기록하는 런 로그로 cascade 이행 여부를 추적해야 합니다.
- **#17 상한 없음 + #19 병렬 무제한**: 비용 폭증 위험이 있습니다. usage 로그와 실행 결과 요약 HTML(#21)로 사후 관측하는 것이 유일한 안전장치입니다.
- **#19 PR 자동 생성**: 기존 시드의 🚧 외부 전송 gate에서 "draft PR 생성"만 예외로 둡니다. merge, force push, 이슈·코멘트 전송은 계속 사람 승인 대상입니다.
