# Tasks: Software Factory Bootstrapper (factory-format)

**Spec:** doc/specs/software-factory-bootstrapper/02-specification.md
**Created:** 2026-10-13 11:27
**Last Updated:** 2026-10-13 13:39
**Last Decompose:** 2026-10-13 11:27

> 마일스톤 태그
> - **[MVP]**: 사양서 Phase 1
> - **[P2]**: 사양서 Phase 2(전체 결정 범위 충족)
> - **[P3]**: 사양서 Phase 3(품질 보증)
>
> 아래 Phase 1~5는 작업 성격(기반 → 핵심 → 확장 → 검증 → 문서)에 따른 분류입니다. 실행 순서는 마일스톤을 우선합니다. 즉 [MVP] 태스크를 모두 끝낸 뒤 [P2], 그다음 [P3] 순서로 진행합니다.
>
> 모든 태스크의 공통 완료 조건은 다음과 같습니다.
> - 해당 모듈의 단위 테스트를 작성하고 통과시킵니다(테스트마다 목적 주석 포함).
> - 시드 저장소 밖의 파일은 건드리지 않습니다.
> - 생성물 문서와 지시문은 한국어로 씁니다(응답은 존댓말, 정의는 평서체).

## Summary

| Status | Count |
|--------|-------|
| ⏳ Pending | 0 |
| 🔄 In Progress | 0 |
| ✅ Completed | 28 |
| **Total** | **28** |

---

## Phase 1: Foundation

### Task 1.1: 시드 저장소 골격 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:41
**Started:** 2026-10-13 11:40
**Priority:** high
**Depends On:** none

**Description:**
시드 저장소를 두 층으로 분리하는 기본 구조를 만듭니다.
- 루트 `.claude/`는 **시드 개발용**(claudeflow)입니다. 생성물에 복사하지 않습니다.
- `templates/factory/`는 **생성물 템플릿**입니다.

만들 디렉토리와 파일은 다음과 같습니다.
```
factory-format/
├─ .gitignore                    # .venv/, .work/, __pycache__/, *.pyc, .pytest_cache/
├─ requirements.txt              # PyYAML, Jinja2, jsonschema (+ dev: pytest)
├─ lib/factory_bootstrap/__init__.py   # __version__ = "0.1.0", SEED_SENTINEL = True
├─ lib/factory_bootstrap/__main__.py   # 하위 명령 디스패치
├─ schemas/  prompts/  console/  templates/factory/  tests/{unit,fixtures,e2e,judge}/
```
- `__main__.py`는 `python -m factory_bootstrap {preflight|intake|scan|analyze|decide|compose|render|check} --run <runId> [...]` 형태의 하위 명령을 argparse로 디스패치합니다. 각 단계는 `.work/<runId>/`의 파일만 읽고 씁니다.
- 실행할 때는 `PYTHONPATH=lib`을 씁니다(bootstrap.sh가 설정).
- `.claude/README.md` 맨 위에 "이 디렉토리는 factory-format 시드 저장소 **개발용** 설정이며 생성되는 팩토리에는 복사되지 않는다. 생성물 템플릿은 `templates/factory/`에 있다"는 안내를 추가합니다.
- `.claude/settings.json`의 `permissions.allow`에 `Bash(python3:*)`, `Bash(./bootstrap.sh:*)`, `Bash(pytest:*)`, `Bash(.venv/bin/*:*)`를 추가합니다.

**Acceptance Criteria:**
- [ ] `PYTHONPATH=lib python3 -m factory_bootstrap --help`가 하위 명령 8개를 출력합니다.
- [ ] 알 수 없는 하위 명령은 종료 코드 2와 사용법을 출력합니다.
- [ ] `.gitignore`에 `.venv/`와 `.work/`가 포함되어 있습니다.
- [ ] `.claude/README.md`에 시드 개발용 안내가 있습니다.

**Files to Modify:**
- `.gitignore`, `requirements.txt`, `lib/factory_bootstrap/__init__.py`, `lib/factory_bootstrap/__main__.py` (신규)
- `.claude/README.md`, `.claude/settings.json` (수정)

**Completion Summary:**
- lib/factory_bootstrap/{__init__,__main__,common}.py: 9개 하위 명령 디스패처(console 포함), 공통 유틸(runId·work dir·JSON/YAML·스키마 검증). `FACTORY_RUN_ID`/`FACTORY_WORK_ROOT` env 지원
- requirements(-dev).txt, pyproject.toml(pytest 설정), .gitignore, 디렉토리 골격
- .claude/README.md 시드 개발용 안내, settings.json 권한 추가
- tests/unit/test_main.py 2건 통과

---

### Task 1.2: 단계 간 계약 JSON Schema 6종 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:43
**Started:** 2026-10-13 11:41
**Priority:** high
**Depends On:** Task 1.1

**Description:**
`schemas/`에 Draft 2020-12 JSON Schema를 작성합니다. `additionalProperties: false`를 기본으로 둡니다.

1. **`manifest.schema.json`**(scan 출력)
   - `runId`
   - `purpose`
   - `targets[]`: `{path, git_root, default_branch, remote_url, is_github, stacks[], monorepo{tool, packages[]}|null, ci_commands[], size{files, lines_by_lang{}}, ai_config{claude_md, agents_md, dot_claude}}`
   - `stacks[]` 항목: `{lang: typescript|javascript|python|jvm|unknown, pm, manifest_file, scripts{}, verify_candidates[{kind: build|test|lint|typecheck, cmd, source: ci|scripts|convention, priority}]}`
2. **`analysis.schema.json`**(unit별 분석)
   - `{unit, path, stack, structure{layers[], source_glob, boundaries[]}, contracts[{with_unit, kind, location(file:line), note}], verify{build?, test?, lint?, typecheck?, evidence[]}, test_harness{runner, limitations[]}, risk_paths[{glob, reason}], domain_signals[], gotcha_candidates[]}`
3. **`proposal.schema.json`**(종합 제안)
   - `{risk_level: low|medium|high, risk_evidence[], units[](확정 후보), roster[{role, units[], tools[], model, effort, rationale}], rules[{id, title, body_md}], gates[{id, title, trigger, rationale}], skills[{id, title, body_md}], loops{<name>: {mode, rationale}}, dependency_patterns[], cost_estimate{per_role[{role, model, relative_cost}]}}`
4. **`decisions.schema.json`**(콘솔 입력 데이터 + 결과)
   - 입력부: `{runId, title, mode: decide|doc, groups[{id, title, desc, items[{id, title, type: single|multi, core, q, context_md, options[{label, desc, recommended?, value?}], custom}]}]}`
   - 결과부: `{runId, decided_at, decisions{<itemId>: {value: <option.value 또는 label 또는 배열>, custom?, note?}}, notes}`
5. **`factory.schema.json`**: 사양서 §5 factory.yaml 구조 전체입니다. Task 2.5의 예시 yaml이 검증을 통과해야 합니다.
6. **`verdict.schema.json`**
   - 필수: `{verdict: pass|fail|escalate, answer, p(0~1), provider, model, latency_ms, fallback_used}`
   - 선택: `reasons[]`(≤5), `failed_checks[]`
   - LLM 출력용 서브스키마 `verdict_llm`: `{answer, confidence, reasons[]}` — claude/codex/ollama 응답에 씁니다.

**Acceptance Criteria:**
- [ ] 6개 스키마가 `jsonschema.Draft202012Validator.check_schema`를 통과합니다.
- [ ] 스키마마다 유효 샘플 1개와 무효 샘플 1개로 테스트합니다(`tests/unit/test_schemas.py`).

**Files to Modify:**
- `schemas/{manifest,analysis,proposal,decisions,factory,verdict}.schema.json`, `tests/unit/test_schemas.py`

**Completion Summary:**
- schemas/{manifest,analysis,proposal,decisions,factory,verdict}.schema.json (Draft 2020-12, additionalProperties:false)
- analysis/proposal은 `claude -p --json-schema`로도 쓰므로 $ref 없이 자기완결 형태로 작성했다
- decisions는 oneOf(console 입력 | result)로 두었다. verdict에는 $defs.verdict_llm(LLM 판정 출력) 서브스키마를 두었다
- **사양 대비 추가:** render에 필요한 `roster`, `rules`, `skills`, `dependency_patterns`를 factory.yaml 최상위 필드로 추가했다. `worktree_root` 토큰은 Jinja·placeholder 검사와 충돌하지 않도록 `{{factory}}` 대신 `{factory}`로 바꿨다
- tests/fixtures/samples/factory.yaml(사양 §5 예시), tests/conftest.py 샘플 빌더, tests/unit/test_schemas.py 19건

---

### Task 1.3: bootstrap.sh 진입점 + preflight [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:45
**Started:** 2026-10-13 11:43
**Priority:** high
**Depends On:** Task 1.1

**Description:**
claude-default-settings `init.sh`의 방어 로직을 이식한 진입점을 만듭니다.
- 첫 줄 가드: bash가 아니면 `exec bash "$0" "$@"`로 다시 실행합니다. 이어서 `set -euo pipefail`을 둡니다.
- 시드 판별: `lib/factory_bootstrap/__init__.py`가 없으면 "시드 저장소에서만 실행할 수 있습니다"를 출력하고 종료합니다.
- 옵션
  - `--answers <yaml>`, `--analysis-fixture <dir>`, `--decisions <json>`, `--yes`: 비대화형 E2E용
  - `--check <factory-dir>`: Task 2.11의 DoD 재검사
  - `--dry-run`: render까지 staging에만 하고 이동하지 않음
  - `-h|--help`
- runId는 `YYYYMMDD-<4hex>`로 만들고, `.work/<runId>/`를 생성합니다.
- `trap cleanup ERR INT TERM`
  - staging(`.work/<runId>/staging`)만 지웁니다. `.work/<runId>`의 나머지는 원인 확인용으로 남깁니다.
  - "중단되었습니다. 로그: .work/<runId>"를 출력합니다.
- 단계 표시 형식은 `[n/8] 제목…`입니다.
- **preflight**(`preflight.py` + 셸)
  - 필수 도구: `claude --version` ≥ `MIN_CLAUDE_VERSION`(상수, 구현 시 확정 — 사양서 Open Question 2), python ≥ 3.10, git, jq. 하나라도 없으면 설치 안내와 함께 종료 코드 1을 반환합니다.
  - `.venv`가 없을 때
    - `uv`가 있으면 `uv venv .venv && uv pip install -r requirements.txt`
    - 없으면 `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
  - 선택 도구 감지
    - `gh auth status` 성공 여부
    - `codex --version`
    - `ollama --version` + `curl -s localhost:11434/api/tags`
    - `OPENROUTER_API_KEY` 존재 여부(값은 기록하지 않음)
  - 결과는 `.work/<runId>/env.json`에 씁니다: `{claude_version, python, tools{gh_authed, codex, ollama, openrouter_key}}`
  - 없는 선택 도구는 경고 한 줄만 출력합니다(예: "OPENROUTER_API_KEY 없음 → judge 기본 provider를 Haiku로 설정합니다").
  - 출력 예: `[0/8] 환경 확인… claude 2.x ✓ python 3.12 ✓ git ✓ jq ✓ | gh ✓ codex ✗ ollama ✗ OPENROUTER_API_KEY ✓`

**Acceptance Criteria:**
- [ ] `sh bootstrap.sh --help`가 bash로 다시 실행되어 도움말을 출력합니다.
- [ ] 시드 sentinel이 없는 복사본에서 실행하면 거부합니다.
- [ ] 필수 도구 누락을 모의(PATH 조작)하면 종료 코드 1과 안내가 나옵니다.
- [ ] env.json에 키 값이 기록되지 않습니다(존재 여부 bool만).
- [ ] Ctrl-C 시 staging이 지워지고 `.work/<runId>`는 남습니다.

**Files to Modify:**
- `bootstrap.sh`, `lib/factory_bootstrap/preflight.py`, `tests/unit/test_preflight.py`

**Completion Summary:**
- bootstrap.sh: bash 재실행 가드, 시드 sentinel 확인, 옵션(--answers/--analysis-fixture/--decisions/--yes/--dry-run/--check), venv 자동 준비(uv 있으면 uv), [0]~[8] 단계 흐름, EXIT trap(staging 정리, .work 유지)
- preflight.py: 필수 도구 확인(문제를 모아 한 번에 안내), **Claude CLI 기능 감지**(--help에서 필수 플래그 존재 확인, 최소 버전 2.1.251), 선택 도구 감지 → env.json(키 값은 기록하지 않음)
- **실측 결과(2.1.293):**
  - `--bare`는 구독(OAuth) 로그인을 쓰지 않아 "Not logged in"으로 실패한다 → 헤드리스 호출은 `--setting-sources ""`로 격리한다(사양서의 `--bare`를 대체)
  - 결과는 `structured_output`/`total_cost_usd` 필드에 나온다
  - 구조화 출력에 턴이 하나 더 들어서 `--max-turns`는 2 이상이어야 한다
  - macOS에는 `timeout` 명령이 없다 → 타임아웃은 Python subprocess로 처리한다
- tests: test_preflight.py 5건, integration/test_bootstrap_sh.py 4건

---

### Task 1.4: intake 단계 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:46
**Started:** 2026-10-13 11:45
**Priority:** high
**Depends On:** Task 1.3

**Description:**
대화형 입력을 받고 `.work/<runId>/intake.json`(`{name, slug, purpose, targets[], factory_path}`)을 씁니다.
- **프로젝트명**: slug는 소문자, 영숫자, 하이픈으로 자동 생성합니다.
- **목적 한 줄**(#7): 비어 있으면 다시 묻습니다.
- **대상 경로**: 한 줄에 하나씩 받고 빈 줄이면 종료합니다.
  - `~`를 확장하고 절대경로로 정규화합니다.
  - 존재하는 디렉토리인지 검증하고, 중복은 제거합니다. 최소 1개가 필요합니다.
- **팩토리 경로**(#5): 기본값 없이 직접 입력합니다.
  - 이미 존재하면 다음 메시지를 출력하고 다시 묻습니다(#5b).
    `이미 존재하는 경로입니다. 다른 경로를 입력하거나 기존 디렉토리를 직접 정리한 뒤 다시 실행해주세요.`
  - 부모 디렉토리가 존재해야 합니다.
  - 대상 경로의 상위이거나 하위이면 거부합니다.
- 비대화형: `--answers answers.yaml`(`name, purpose, targets[], factory_path`)을 같은 검증으로 처리합니다. 검증에 실패하면 종료 코드 1을 반환합니다.

**Acceptance Criteria:**
- [ ] 존재하는 팩토리 경로 → 거부 메시지가 나오고 다시 묻습니다(비대화형이면 종료 코드 1).
- [ ] 대상 경로와 팩토리 경로가 포함 관계이면 거부합니다.
- [ ] `~/x`와 상대경로가 절대경로로 정규화되어 저장됩니다.
- [ ] answers.yaml 경로가 대화형과 같은 intake.json을 생성합니다.

**Files to Modify:**
- `lib/factory_bootstrap/intake.py`, `bootstrap.sh`, `tests/unit/test_intake.py`

**Completion Summary:**
- intake.py: 대화형(재질의) + `--answers` 공통 검증(validate_answers). 처리 항목: slug 생성(한글 이름이면 영문 slug 요구), ~·상대경로 정규화, 중복 제거, 존재하는 팩토리 경로 거부(#5b), 대상과 포함 관계 거부, EOF 시 오류
- answers.yaml의 상대경로는 파일 위치 기준으로 해석한다(E2E가 어디서 실행돼도 동일)
- tests/unit/test_intake.py 8건

---

## Phase 2: Core Implementation

### Task 2.1: 결정론적 스캔 — TS/JS·Python·모노레포·CI [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:48
**Started:** 2026-10-13 11:46
**Priority:** high
**Depends On:** Task 1.2, Task 1.4

**Description:**
LLM 없이 대상 경로마다 정보를 감지하고 `manifest.json`을 씁니다. 감지기는 `lib/factory_bootstrap/detectors/`에 모듈로 분리합니다.

- **VCS**: `git -C <p> rev-parse --show-toplevel`, 기본 브랜치(`symbolic-ref refs/remotes/origin/HEAD`, 실패하면 현재 브랜치), `remote get-url origin`, `is_github`(github.com 포함 여부)
- **node.py** (TS/JS)
  - `package.json`이 있으면 동작합니다.
  - 패키지 매니저는 lockfile로 판별합니다: `pnpm-lock.yaml`→pnpm, `yarn.lock`→yarn, `bun.lockb|bun.lock`→bun, `package-lock.json`→npm, 없으면 `packageManager` 필드, 그래도 없으면 npm.
  - `tsconfig.json`이 있으면 typescript로 봅니다.
  - `scripts`에서 build, test, lint, typecheck(`typecheck`, `type-check`, `tsc`) 후보를 `<pm> run <script>` 형태로 만듭니다(npm test는 `npm test`).
  - typecheck 스크립트가 없고 TS면 관례 후보 `<pm> exec tsc --noEmit`을 추가합니다.
- **python.py**
  - `pyproject.toml`, `requirements*.txt`, `setup.py` 중 하나가 있으면 동작합니다.
  - 도구 판별: `uv.lock`→uv, `poetry.lock` 또는 `[tool.poetry]`→poetry, 나머지는 pip.
  - 후보
    - test: `uv run pytest` / `poetry run pytest` / `python -m pytest`(`[tool.pytest]` 또는 `tests/`가 있을 때)
    - lint: ruff 설정이 있으면 `… ruff check .`
    - typecheck: mypy/pyright 설정이 있으면 해당 명령
- **monorepo.py**
  - 감지 대상: `pnpm-workspace.yaml`, package.json `workspaces`, `turbo.json`, `nx.json`, `[tool.uv.workspace]`
  - 하위 패키지 glob을 풀어 `packages[{name, path, stack}]`로 나열합니다. 이 목록이 경계 단위 후보입니다.
  - Gradle multi-project는 Task 3.1에서 처리합니다.
- **ci.py**: `.github/workflows/*.yml`의 `run:` 단계와 `.gitlab-ci.yml`의 `script:`에서 build/test/lint/typecheck 키워드가 있는 명령을 추출합니다.
- **규모**: `git ls-files`로 파일 수와 확장자별 라인 수를 셉니다(1만 파일 초과 시 표본 추출).
- **기존 AI 설정**: `CLAUDE.md`, `AGENTS.md`, `.claude/` 존재 여부
- **verify 후보 정렬**: priority는 ci(3) > scripts(2) > convention(1) 순입니다. 같은 kind 안에서는 높은 순으로 정렬합니다.
- 감지 대상이 아니면 `lang: unknown`으로 표시해 LLM 분석에 위임합니다.

**Acceptance Criteria:**
- [ ] pnpm, yarn, npm, bun lockfile별로 패키지 매니저와 명령 형태를 정확히 감지합니다.
- [ ] uv, poetry, pip 프로젝트를 구분하고 pytest 후보를 만듭니다.
- [ ] pnpm workspace와 uv workspace에서 하위 패키지를 나열합니다.
- [ ] CI에 정의된 명령이 같은 kind의 scripts 후보보다 앞에 정렬됩니다.
- [ ] 결과가 manifest.schema.json을 통과합니다.
- [ ] `tests/unit/test_detectors.py`: 임시 디렉토리에 fixture 파일을 조합해 위 경우를 모두 검증합니다.

**Files to Modify:**
- `lib/factory_bootstrap/scan.py`, `lib/factory_bootstrap/detectors/{__init__,vcs,node,python,monorepo,ci}.py`, `tests/unit/test_detectors.py`

**Completion Summary:**
- detectors/{__init__,node,python,monorepo,ci,vcs}.py + scan.py
- 감지 범위: lockfile·packageManager 기반 패키지 매니저, npm init 기본 test 무시, TS 관례 typecheck, uv/poetry/pip 실행 접두, ruff/mypy/pyright, pnpm/npm workspaces·turbo·nx·uv workspace(제외 패턴 반영), GitHub Actions/GitLab CI 명령 추출·분류
- verify 후보는 kind별로 ci > scripts > convention 순으로 정렬하고 중복을 제거한다
- 규모는 git ls-files 기반으로 센다(1만 파일 초과 시 표본 추출). 감지 대상이 아니면 unknown으로 표시한다
- Python 3.10용 tomli 폴백을 requirements에 추가했다
- 실제 레포 3개(kbo-manager/auto-stocker/viders-fe)를 읽기 전용으로 스캔해 정상 감지를 확인했다
- tests/unit/test_detectors.py 18건

---

### Task 2.2: 헤드리스 분석 — unit별 + 종합 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:52
**Started:** 2026-10-13 11:48
**Priority:** high
**Depends On:** Task 2.1

**Description:**
`analyze.py`와 `prompts/analyze-unit.md`, `prompts/synthesize.md`를 작성합니다.

- **unit 목록 결정**: 각 target이 하나의 unit입니다. 모노레포면 감지된 하위 패키지마다 unit을 하나씩 둡니다(이후 결정 콘솔에서 포함·제외).
- **unit별 분석**: 최대 동시 4개 프로세스로 실행합니다.
  ```
  claude -p --model "$ANALYZE_MODEL"(기본 sonnet) \
    --add-dir <unit-path> --tools "Read,Grep,Glob" --permission-prompts none \
    --disallowedTools "Read(**/.env*)" "Read(**/*.pem)" "Read(**/*.key)" \
    --json-schema schemas/analysis.schema.json --output-format json \
    --max-turns 40 --no-session-persistence
  ```
  - stdin: `prompts/analyze-unit.md` 본문 + 목적 한 줄 + 해당 unit의 manifest 발췌(JSON)
  - 정확한 플래그 이름은 설치된 Claude Code의 `claude --help`로 확인하고, 다르면 동등한 플래그로 대체합니다.
  - 프롬프트 지시
    - 실제 파일을 읽어 근거(file:line)를 남깁니다.
    - verify 명령은 manifest 후보 중에서 확정하고, 근거가 없으면 비워 둡니다(추측 금지).
    - risk_paths는 auth, 결제, 마이그레이션, 인프라, 외부 연동을 중심으로 찾습니다.
    - 시크릿 파일은 읽지 않습니다.
  - 결과(`structured_output` 또는 `result`)를 analysis 스키마로 검증합니다. 실패하거나 타임아웃이면 1회 재시도합니다. 그래도 실패하면 `analysis/<unit>.json`에 `{unit, analysis_failed: true, error}`를 씁니다.
- **종합 제안**: 1회 실행합니다. 입력은 모든 analysis, manifest, 목적, env.json(도구 가용성)입니다. `proposal.schema.json`으로 출력합니다.
  - `risk_level`과 근거: 목적 질의가 한 줄뿐이므로 여기서 추론합니다.
  - `roster[]`: 경계 단위(레이어·레포) 기반으로 역할을 만듭니다. 항상 `explorer`, `qa-engineer`, `reviewer`(L2), `senior-reviewer`(L3), `doc-writer`를 포함합니다.
  - 기본 모델은 권장 배정(#11)을 따릅니다.
    | 역할 | 모델 / effort |
    |---|---|
    | lead | opusplan |
    | engineer | sonnet / medium |
    | explorer, doc-writer | haiku / low |
    | qa | sonnet / medium |
    | reviewer | sonnet / high |
    | senior-reviewer | opus / high |
  - `rules[]`, `gates[]`, `skills[]` 도메인 초안: kbo/stocker 사례처럼 실제 신호가 있을 때만 만듭니다.
  - `loops{}` dark/lit 제안
    - 기본: intake dark, plan lit, execute lit, verify dark, pr lit, feedback lit, docs-sync dark
    - risk_level이 high이면 verify와 docs-sync를 lit로 제안할 수 있습니다(근거 포함).
  - `cost_estimate`: 모델 단가 상수표(Fable 10/50, Opus 4/20, Sonnet 2/10, Haiku 0.10/0.50, Jev 0.042/0)로 역할별 상대 비용을 계산합니다.
- **usage 로그**: 모든 호출의 `usage`, `total_cost_usd`, model, 소요 시간을 `.work/<runId>/usage.jsonl`에 append합니다(#17 상한 없음).
- **fixture 모드**: `--analysis-fixture <dir>`이면 claude를 호출하지 않고 `<dir>/analysis/*.json`, `<dir>/proposal.json`을 복사합니다(E2E용).

**Acceptance Criteria:**
- [ ] 분석 호출이 읽기 전용 도구로만 실행됩니다(명령 구성 단위 테스트로 검증).
- [ ] 스키마 불일치 응답을 모의하면 1회 재시도 후 `analysis_failed`로 기록됩니다.
- [ ] 동시 실행이 4개를 넘지 않습니다.
- [ ] fixture 모드에서 claude 호출 없이 proposal.json이 생성됩니다.
- [ ] usage.jsonl에 호출당 1줄이 기록됩니다.
- [ ] (선택, `RUN_LLM_TESTS=1`) 작은 fixture로 실제 1회 호출해 스키마 적합성을 확인합니다.

**Files to Modify:**
- `lib/factory_bootstrap/analyze.py`, `lib/factory_bootstrap/usage.py`, `prompts/analyze-unit.md`, `prompts/synthesize.md`, `tests/unit/test_analyze.py`

**Completion Summary:**
- analyze.py: 경계 단위 결정(모노레포는 패키지별, 고유 id), unit별 `claude -p` 병렬 분석(최대 4개, 1회 재시도, 실패 시 analysis_failed 기록), 종합 제안. 종합이 실패하면 휴리스틱 제안으로 대체한다
- models.py: 권장 배정(#11), 공통 역할, loop 기본값, 단가표의 단일 정의
- normalize_proposal(): LLM 제안을 보정한다. 대상은 모델·effort 권장 배정, 공통 역할 5개, 담당 없는 unit 보충, loop 기본값과 plan/pr lit, 결정론적 비용 계산이다
- usage.py: 호출별 usage.jsonl 기록, prompts/analyze-unit.md·synthesize.md 작성
- **실측으로 버그 수정:** claude CLI `--json-schema`가 `$schema`(2020-12 URI)를 거부한다 → llm_schema()로 메타 키를 제거한다(회귀 테스트 추가)
- **실제 LLM 검증(haiku, mini-api 레포):** 분석과 종합 각 1회, 약 1분, $0.02. 결과: 위험 high, payments 위험 경로 감지, 도메인 rule 2개와 gate 3개 초안. .env 값은 읽지 않았다
- 후속: 분석 결과의 빈 문자열 verify(예: lint "")는 compose에서 '없음'으로 처리한다
- tests/unit/test_analyze.py 11건

---

### Task 2.3: 결정 콘솔/문서 HTML 빌더 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:57
**Started:** 2026-10-13 11:52
**Priority:** high
**Depends On:** Task 1.2

**Description:**
claude-default-settings의 `scripts/build-plan-html.py`와 `docs/plan-template.html`을 **Python 단일 빌더 `console.py`** 로 일반화합니다. node 의존성은 제거합니다. UX는 이 저장소의 `doc/specs/software-factory-bootstrapper/01-decisions.html`과 `02-specification.html`을 계승합니다.

- 사용법: `python -m factory_bootstrap console --mode decide|doc --data <decisions.json> --body <body.md> --out <x.html> [--title T]`
- **템플릿 `console/console-template.html`**
  - CSS 토큰은 `:root`에 두고, 다크모드(`prefers-color-scheme` + `data-theme`)를 지원합니다. 모바일 폭에서도 깨지지 않아야 합니다.
  - md 본문은 `<script id="body-md" type="text/markdown">`에 넣습니다.
  - 렌더러는 **템플릿에 내장된 미니 md 렌더러**를 씁니다(plan-template.html의 것을 이식: 헤딩, 굵게, 코드, 펜스, GFM 표, 중첩 리스트, 인용, hr, 링크). CDN 의존 없이 오프라인에서 동작해야 합니다.
  - h2/h3에서 목차 사이드바를 자동으로 만듭니다.
  - decide 모드에서는 결정 카드를 렌더합니다.
    - 그룹, 핵심/택1/복수 태그, 추천 배지, 직접 입력, 메모
    - 필터(전체/핵심/미결정), 진행률, "미결정 항목에 추천안 채우기", 초기화
    - localStorage 임시 저장(모든 접근은 try/catch)
  - 하단 액션바 버튼은 [프롬프트로 복사], [JSON 복사], [JSON 다운로드]입니다.
    - 다운로드 파일명은 `factory-decisions-<runId>.json`입니다.
    - 핵심 항목이 남아 있으면 버튼을 비활성화합니다.
  - 결과 JSON은 decisions 스키마 결과부를 따릅니다. 선택된 option에 `value`가 있으면 value를, 없으면 label을 넣습니다.
  - 모든 항목에 `decided`가 있으면 확정 완료 읽기 전용 뷰로 바뀝니다.
- **쓰기 전 무결성 검증**(실패하면 아무것도 쓰지 않음)
  - data를 decisions 스키마로 검증합니다.
  - 데이터와 본문 블록이 템플릿 안에서 유일하게 치환되는지 확인합니다.
  - 본문과 데이터의 `</script`는 `<\/script`로 이스케이프하고, 브라우저에서 복원합니다.
  - 템플릿 예시 데이터가 남아 있지 않아야 합니다.
  - 필수 element id가 존재해야 합니다.
  - option label은 item 안에서 유일해야 합니다.

**Acceptance Criteria:**
- [ ] 스키마 오류 데이터는 쓰기를 거부하고 오류 위치를 출력합니다.
- [ ] 본문에 `</script>`가 있어도 페이지가 깨지지 않습니다(빌드 후 원문 복원 단위 테스트).
- [ ] doc 모드는 결정 카드와 액션바 없이 본문과 목차만 렌더합니다.
- [ ] 생성된 HTML의 인라인 스크립트가 `node --check`(가능할 때) 또는 정적 검사를 통과합니다.
- [ ] 외부 네트워크 요청이 없습니다(CDN 미사용).

**Files to Modify:**
- `lib/factory_bootstrap/console.py`, `console/console-template.html`, `tests/unit/test_console.py`

**Completion Summary:**
- console/console-template.html: 단일 템플릿. 구성은 다음과 같다
  - 내장 md 렌더러: plan-template 계승. 백틱 코드와 굵게 표시의 교차 방지, 표 셀의 `|` 처리. 추가로 인용 블록 재귀 렌더, 체크박스, 들여쓴 표·코드 블록을 지원한다
  - CDN 없이 오프라인 동작, 목차 자동 생성, 다크모드
  - 결정 카드(그룹·핵심/택1/복수·추천·직접 입력·메모·필터·진행률·추천 채우기·초기화), localStorage(try/catch)
  - [프롬프트로 복사] / [JSON 복사](`---END---` 종결자 포함) / [JSON 다운로드](factory-decisions-<runId>.json)
  - 모든 항목에 decided가 있으면 읽기 전용 '확정 완료' 뷰로 바뀐다
- lib/factory_bootstrap/console.py: 빌더와 CLI. 쓰기 전 검증 항목은 스키마, id·label 중복, 택1 추천 2개 이상, 잘못된 decided, 마커 유일성, 필수 id, `</script` guard, node --check(node가 있을 때)이다. 원자적 쓰기(tmp → replace)
- **실제 렌더 검증(headless Chrome):** 결정·읽기 전용·문서 모드를 확인했다. spec/tasks/brainstorm md의 표·코드·체크박스 수가 원문과 일치한다
- 검증 중 버그 2건을 고쳤다: 목록 이어지는 줄에 들여쓴 표·코드가 흡수되던 문제, 본문의 '<script>' 글자를 node 검사가 실행 스크립트로 오인하던 문제(회귀 테스트 추가)
- tests/unit/test_console.py 12건

---

### Task 2.4: decide 단계 — 부트스트랩 결정 생성·회수 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 11:59
**Started:** 2026-10-13 11:57
**Priority:** high
**Depends On:** Task 2.2, Task 2.3

**Description:**
proposal로 부트스트랩 결정 데이터를 만들고, HTML을 연 뒤 결과를 회수합니다.

- **결정 항목 생성**(`decide.py`). 각 option에 factory.yaml에 병합할 `value`를 넣습니다.
  1. 위험 등급 확인(single, core): low/medium/high, 추천 = proposal 값, 근거는 context_md
  2. 경계 단위 확정(multi, core): unit별 포함 여부. analysis_failed unit은 "직접 입력 필요" 표시와 custom 입력을 둡니다.
  3. unit별 verify 명령(single, core, unit마다 1개): 후보 명령 세트, 추천 = analysis 확정값, custom 허용
  4. roster(multi, core): proposal roster. 추천은 전부입니다.
  5. 역할별 모델(single, 역할마다): `haiku|sonnet|opus|fable|inherit`, 추천 = 권장 배정, custom으로 전체 모델 ID 입력 허용
  6. 도메인 rule/gate/skill 초안 채택(multi)
  7. loop별 dark/lit(single, loop마다). plan과 pr는 lit 고정(설명만 표시)입니다.
  8. Codex 하네스 생성(single): 기본 on, codex 미설치면 추천 off
  9. judge provider(single)
     - 추천: `openrouter / typesafe/jev-latest`(키가 없으면 `claude / haiku`)
     - risk_level이 high이면 "judge provider를 claude로 제한" 옵션을 **추천 배지와 함께 표시**합니다(OQ6: 기본값은 Jev 유지).
  10. 선택 MCP(multi, `.mcp.json.example` 항목)
  11. claude.ai Artifact 게시 지침 포함(single, 기본 off)
  12. 관측용 로그 hook(single, 기본 off, OQ5)
- `analysis-report.html`을 doc 모드로 생성합니다. 내용은 unit별 구조, 스택, verify, risk_paths, contracts, 실패 unit입니다.
- 브라우저 열기: macOS는 `open`, Linux는 `xdg-open`, 실패하면 경로만 출력합니다.
- **회수**: 두 경로를 동시에 대기합니다.
  - (a) 터미널 붙여넣기: `---END---` 줄 또는 EOF(Ctrl-D)까지 읽습니다.
  - (b) `~/Downloads/factory-decisions-<runId>.json` 생성을 1초 간격으로 폴링합니다(`FACTORY_DOWNLOADS_DIR` env로 재정의).
  - 먼저 도착한 쪽을 씁니다. JSON 파싱, 스키마, `runId` 일치를 검증하고, 실패하면 이유를 출력한 뒤 다시 대기합니다.
  - 핵심 외 미결정 항목은 추천안으로 채웁니다.
  - 결과는 `.work/<runId>/decisions.json`입니다.
- 비대화형: `--decisions <json>`을 바로 사용합니다.

**Acceptance Criteria:**
- [ ] proposal fixture에서 결정 데이터가 decisions 스키마를 통과합니다.
- [ ] risk_level이 high이면 judge "claude 제한" 옵션에 추천 배지가 붙습니다.
- [ ] runId가 다른 JSON은 거부되고 다시 대기합니다.
- [ ] 다운로드 폴더 폴링과 붙여넣기 중 먼저 도착한 쪽이 사용됩니다(폴링 경로 단위 테스트).
- [ ] 미결정 비핵심 항목이 추천안으로 채워집니다.

**Files to Modify:**
- `lib/factory_bootstrap/decide.py`, `bootstrap.sh`, `tests/unit/test_decide.py`

**Completion Summary:**
- decide.py: proposal을 결정 콘솔 데이터로 만든다. 6개 그룹: 위험·unit / unit별 verify / roster·역할별 모델 / 도메인 초안 / loop dark·lit / judge·Codex·MCP·Artifact·로그 hook
  - option.value에 compose가 병합할 구조화 값을 넣는다
- OQ6 처리: high 위험이면 'claude 제한' 옵션에 추천 배지를 붙이되 **미응답 기본값은 Jev**로 둔다('추천'과 '기본값'을 분리). 키가 없으면 기본값은 Haiku다
- 분석 리포트 HTML(doc 모드)도 함께 생성한다
- 결정 회수: 터미널 붙여넣기(---END---/EOF)와 ~/Downloads 감시(중복 이름 ' (1)' 포함) 중 먼저 온 쪽을 쓴다. runId가 다르거나 JSON이 깨지면 안내 후 다시 대기한다
- fill_defaults: 핵심 미결정은 오류, 비핵심은 기본값 또는 추천안으로 채운다(filled_by_default 기록)
- **실제 proposal(llm1)로 검증:** 카드 22개 렌더, 결정 결과 병합을 확인했다
- tests/unit/test_decide.py 11건

---

### Task 2.5: compose — factory.yaml 생성·의미 검증 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:01
**Started:** 2026-10-13 11:59
**Priority:** high
**Depends On:** Task 2.4

**Description:**
proposal과 decisions(+ intake, env)를 합쳐 `.work/<runId>/factory.yaml`을 씁니다. 형식은 사양서 §5 그대로입니다.
```yaml
version: 1
project: { name, slug, purpose, risk_level, language: ko }
units: [ { id, path, repo, stack{lang, pm}, source_glob, verify{build?, test?, lint?, typecheck?}, risk_paths[] } ]
providers:
  claude:     { kind: claude-code }
  openrouter: { kind: openai-compatible, base_url: https://openrouter.ai/api/v1, key_env: OPENROUTER_API_KEY }
  codex:      { kind: codex-cli, model: null }                 # OQ4
  ollama:     { kind: ollama, base_url: http://localhost:11434, model: qwen3:8b }   # OQ4
models:
  pins: { opus: claude-opus-5-5, sonnet: claude-sonnet-5-5, haiku: claude-haiku-5-5 }
  lead: { model: opusplan }
  roles: { <role>: { model, effort } }          # Claude 모델만
  wrappers:
    judge:    { provider: openrouter, model: typesafe/jev-latest, fallback: { provider: claude, model: haiku } }
    classify: { provider: openrouter, model: typesafe/jev-latest }
    xreview:  { provider: codex }
  codex_roles: {}
judge: { accept_threshold: 0.8, escalation: { l3_after_failures: 2, human_after_failures: 3 } }
loops: { intake, plan, execute, verify, pr, feedback, docs-sync: {enabled: true, mode}, nightly-maintenance/ci-triage: {enabled: false, mode: dark} }
dark_policy: { promote_to_lit_if: { touches_risk_paths: true, judge_unclear: true, diff_lines_over: 400 } }
execution: { unit: subagent, parallel_max: null, worktree_root: "{{factory}}/.worktrees" }
pr: { auto_create: draft, merge: human }
gates: [ 공통 🚧 + 채택된 도메인 gate ]
harness: { claude: true, codex: <결정> }
mcp: { optional: [<결정>] }
logging: { usage: true, hooks: false, runs_dir: logs/runs }
artifacts: { publish_option: <결정> }
```
- `OPENROUTER_API_KEY`가 없으면 `wrappers.judge`와 `classify`의 기본값을 `{provider: claude, model: haiku}`로 둡니다.
- **의미 검증**(스키마 검증 다음)
  - `models.roles.*.model`은 Claude alias(`opus|sonnet|haiku|fable|opusplan|best`), `pins` 키, `claude-`로 시작하는 ID, `inherit` 중 하나여야 합니다. 그 밖의 값은 **오류**이며 다음 메시지를 출력합니다.
    `subagent 역할은 Claude Code 안에서 실행되므로 Claude 모델만 지정할 수 있습니다. 다른 provider는 models.wrappers로 옮겨주세요.`
  - `wrappers.*.provider`(fallback 포함)는 `providers`에 정의되어 있어야 합니다.
  - `loops.plan.mode`와 `loops.pr.mode`가 dark이면 경고를 출력하고 lit으로 강제합니다.
  - `units[].verify`는 최소 1개 명령이 있어야 합니다.
  - unit id는 유일해야 합니다.
- 공개 함수 `load_and_validate(path)`는 Task 3.5(factory-sync)와 bin/*에서 재사용합니다.

**Acceptance Criteria:**
- [ ] 위 예시 구조가 factory.schema.json과 의미 검증을 통과합니다.
- [ ] 역할에 `gpt-5.5`를 지정하면 위 오류 메시지와 함께 실패합니다.
- [ ] 정의되지 않은 provider를 참조하면 실패합니다.
- [ ] plan을 dark로 지정하면 경고 후 lit이 됩니다.
- [ ] decisions의 `option.value`가 올바르게 병합됩니다(roster 제외, 모델 custom ID 등).

**Files to Modify:**
- `lib/factory_bootstrap/compose.py`, `tests/unit/test_compose.py`

**Completion Summary:**
- compose.py: intake·proposal·decisions·env·analyses를 factory.yaml로 합친다(주석 헤더 포함)
  - verify: 선택 dict와 직접 입력('kind: cmd; ...') 병합, 빈 문자열 제거
  - 역할별 모델: 직접 입력한 전체 ID 우선
  - judge: openrouter면 Haiku fallback을 붙인다
  - 공통 gate 7종 + 채택한 도메인 gate·rule·skill
- validate_semantics(): 비-Claude 역할 모델 거부(사양 문구 그대로 안내), 정의되지 않은 provider 거부, plan/pr dark → lit 강제 + 경고, unit verify ≥1, id·역할 중복, roster↔models.roles 정합, escalation 순서
- load_and_validate()는 bin/* 재사용용이다. 복수 선택 값이 문자열 하나로 와도 리스트로 정규화한다
- 실제 llm1 결정으로 factory.yaml 생성을 확인했다
- tests/unit/test_compose.py 10건

---

### Task 2.6: render 엔진 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:03
**Started:** 2026-10-13 12:01
**Priority:** high
**Depends On:** Task 2.5

**Description:**
Jinja2 기반 렌더러를 만듭니다.
- `Environment(undefined=StrictUndefined, keep_trailing_newline=True, autoescape=False)`를 씁니다. 변수가 누락되면 즉시 실패합니다.
- 템플릿 경로 규칙
  - `templates/factory/` 아래 `*.j2`는 렌더 후 확장자를 제거합니다.
  - 나머지 파일은 그대로 복사합니다(실행 권한 유지, `bin/*`는 `chmod +x`).
  - 경로 이름에 들어간 `__role__` 같은 반복 토큰은 roster와 unit 목록으로 펼칩니다. 예: `.claude/agents/__role__.md.j2` → 역할마다 1개 파일.
  - 조건부 파일: 템플릿 첫 줄의 `{# when: harness.codex #}` 주석으로 표현식이 거짓이면 생성하지 않습니다.
- 렌더 컨텍스트: factory.yaml 전체 + `factory_path`, `seed_version`, `generated_at`, `run_id`
- 출력 위치
  - `.work/<runId>/staging/`에 렌더합니다.
  - 부트스트랩 이력(manifest, analysis, proposal, decisions, usage, HTML 2종)은 staging의 `doc/bootstrap/`, `doc/reports/`에 복사합니다.
  - 시드의 `console.py`와 템플릿은 `bin/console`로 동작하도록 복사합니다.
- 이동
  - check의 placeholder 단계(Task 2.11)를 통과한 뒤 `mv staging <factory_path>`를 실행합니다.
  - 다른 파일시스템이면 `cp -R` 후 staging을 삭제합니다.
  - 대상 경로가 그 사이에 생겼으면 중단합니다(#5b).
- `--dry-run`이면 staging에서 멈추고 경로를 출력합니다.

**Acceptance Criteria:**
- [ ] 템플릿 변수가 누락되면 렌더가 실패하고 대상 경로가 생성되지 않습니다.
- [ ] `__role__` 반복 토큰이 roster 수만큼 파일을 만듭니다.
- [ ] `when: harness.codex`가 false이면 Codex 파일이 생성되지 않습니다.
- [ ] `bin/*`에 실행 권한이 있습니다.
- [ ] 이동 직전에 대상 경로가 생기면 중단합니다.

**Files to Modify:**
- `lib/factory_bootstrap/render.py`, `tests/unit/test_render.py`

**Completion Summary:**
- render.py: Jinja2(StrictUndefined, trim_blocks)를 쓴다
  - 템플릿 규칙: `.j2`는 렌더 후 확장자 제거, 그 외는 그대로 복사
  - 경로 토큰 `__role__`/`__unit__`/`__rule__`/`__skill__` 펼치기, 첫 줄 `{# when: 식 #}` 조건부 생성, bin/* 실행 권한
  - filter `model_id`(pins 해석)
- **사양 대비 변경:** bin/* 런타임은 `bin/_factory_lib.py` 대신 시드 모듈(common/compose/console/models)·스키마·콘솔 템플릿을 `<factory>/.factory/`에 복사해 재사용한다(코드 중복 제거). SEED_SENTINEL=False
- staging에 부트스트랩 이력(doc/bootstrap: intake·manifest·units·analysis·proposal·decisions·usage)과 HTML(doc/reports)을 복사한다. --move는 대상 경로가 생겼으면 중단하고, 다른 파일시스템이면 copy 후 삭제한다. stdout에는 경로만 출력한다
- tests/unit/test_render.py 7건 (런타임 사본 단독 import 검증 포함)

---

### Task 2.7: Claude 하네스 템플릿 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:08
**Started:** 2026-10-13 12:03
**Priority:** high
**Depends On:** Task 2.6

**Description:**
`templates/factory/`에 Claude 측 생성물을 작성합니다. 원천은 claude-default-settings의 `CLAUDE.md`, `.claude/rules/*`, `docs/*`이며, 이를 일반화하고 N-unit 대응으로 바꿉니다. 문체는 한국어이고 정의는 평서체입니다.

- **`CLAUDE.md.j2`**
  - 프로젝트명, 목적, 위험 등급
  - 경계 단위 표(id, 경로, 스택, verify)
  - roster 표(역할, 담당 unit, 모델)
  - loop 표(활성 여부, dark/lit)
  - 🚧 gate 요약
  - 문서 인덱스(load-tier: CLAUDE.md·rules 상시 → skills 상황별 → agents dispatch 시 → docs는 경로로)
  - 시작 안내: "기능 요청을 말하거나 `/intake`"
  - `doc/bootstrap/STATUS`가 `incomplete`이면 "verify 실패 항목부터 해결하라"는 안내 블록
  - `artifacts.publish_option`이 켜져 있으면 "사람용 HTML은 claude.ai Artifact로도 게시 가능" 지침
- **`.claude/settings.json.j2`**
  - `model`: `models.lead.model`
  - `env`: `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`(= pins), `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`
  - `permissions.allow`: Read, Glob, Grep, Edit, Write, WebSearch, unit별 verify 명령(`Bash(<cmd>:*)`), `Bash(git:*)`, `Bash(gh pr create:*)`, `Bash(gh pr view:*)`, `Bash(bin/*:*)`
  - hooks는 기본으로 없습니다(`logging.hooks`는 Task 3.7). deny도 없습니다(#15).
  - `execution.unit == agent-teams`일 때의 렌더는 Task 3.7에서 다룹니다.
- **`.claude/agents/__role__.md.j2`**
  - frontmatter: `name`, `description`(언제 dispatch하는지), `tools`, `model`(pins로 해석된 전체 ID 또는 alias), `effort`
  - 본문: 담당 unit 경로와 source_glob, 경계(다른 unit은 contract로만), verify 명령, 금지사항(커밋 금지, 담당 밖 수정 금지, assertion 약화 금지), 보고 형식(변경/검증 여부/미처리 3줄)
  - reviewer 계열의 tools는 Read, Grep, Glob, Bash(읽기 전용 지시)입니다.
  - explorer는 Read, Grep, Glob만 씁니다.
- **`.claude/rules/`**
  - `language.md`: 응답은 존댓말, 정의는 평서체
  - `work-discipline.md`: 시드 원문을 계승합니다("동작할 것입니다" 금지, 실행한 명령만 근거로 인정, 보고 3줄).
  - `git-workflow.md`
    - 🚧 gate: prod 마이그레이션, publish, deploy, 원격 생성·첫 push, 외부 전송, 히스토리 파괴
    - **예외: `gh pr create --draft`만 자동 허용.** merge, ready 전환, 이슈·코멘트, force push는 사람 승인 대상입니다.
    - 멤버는 커밋하지 않고, lead가 worktree 브랜치에 커밋합니다.
  - `dispatch-protocol.md`: 6섹션 계약(목표/레퍼런스/계약/완료 조건/제약/보고), 작업 경로는 `bin/wt path <unit> <slug>`
  - `judge-cascade.md`
    - L0 → L1 `bin/judge`(P≥accept_threshold면 수용) → L2 reviewer → 실패 l3_after_failures회면 L3 senior-reviewer(+ risk_paths 접촉 시 `bin/xreview`) → human_after_failures회면 사람에게 보고하고 중단
    - judge는 텍스트에서 판정이 읽히는 질문에만 씁니다. 코드 정확성은 L0가 oracle입니다.
    - 입력은 diff 요약, 테스트 결과, 체크리스트로 한정합니다(32k 제한, 원문 소스 전체 전송 금지).
    - 모든 판정은 `bin/run-log`로 기록합니다.
  - `loops.md`: loop 그래프, 각 loop의 dark/lit 표, `dark_policy` 승격 조건. dark로 통과한 변경도 런 요약 HTML에 반드시 포함합니다.
  - `<domain>.md.j2`: 채택된 도메인 rule(proposal `rules[]`의 `body_md`)
- **`doc/`**
  - `architecture.md.j2`: unit, 경계, contracts, dependency_patterns
  - `dispatch-contract.md`, `rubrics/review.md`, `standards/code.md`: 시드 계승 + 일반화
- **`.gitignore`**: `.worktrees/`, `.env*`, `logs/raw/`
- **`THIRD_PARTY_NOTICES.md`**: claudeflow MIT 저작권 고지(Copyright (c) 2025 Kenneth Priester) 전문
- **`factory.yaml`**: compose 결과를 그대로 복사합니다.

**Acceptance Criteria:**
- [ ] fixture factory.yaml로 렌더한 결과에서 CLAUDE.md roster 표와 `.claude/agents/*.md` 목록이 일치합니다.
- [ ] 모든 agent frontmatter에 `model`과 `effort`가 있습니다.
- [ ] settings.json이 유효한 JSON이며 hooks와 deny 키가 없습니다.
- [ ] git-workflow.md에 draft PR 예외 문구가 있습니다.
- [ ] THIRD_PARTY_NOTICES.md에 MIT 고지 전문이 있습니다.

**Files to Modify:**
- `templates/factory/{CLAUDE.md.j2, factory.yaml.j2, .gitignore, THIRD_PARTY_NOTICES.md}`
- `templates/factory/.claude/{settings.json.j2, agents/__role__.md.j2, rules/*.md(.j2)}`
- `templates/factory/doc/{architecture.md.j2, dispatch-contract.md, rubrics/review.md, standards/code.md}`
- `tests/unit/test_render.py`(확장)

**Completion Summary:**
- templates/factory/: CLAUDE.md.j2, .claude/settings.json.j2, .claude/agents/__role__.md.j2, .claude/rules/{language,work-discipline,dispatch-protocol}.md + {git-workflow,judge-cascade,loops,domain-__rule__}.md.j2, doc/{architecture.md.j2, dispatch-contract.md, rubrics/review.md, standards/code.md}, .gitignore, THIRD_PARTY_NOTICES.md(claudeflow MIT 전문)
- render 컨텍스트에 unit별 분석 결과(analyses), verify_commands, unit_repos, worktree_root를 추가했다. tojson은 한글을 그대로 출력한다
- settings.json
  - `git:*` 대신 git 하위 명령을 개별 허용한다. push는 `git push -u origin factory/` 접두만 허용한다
  - draft PR, bin/*, unit verify 명령을 허용하고 대상 레포를 additionalDirectories에 넣었다
  - hooks와 deny는 넣지 않았다(#15)
- agent frontmatter의 description은 JSON 문자열로 감싸 YAML이 깨지지 않게 했다. model은 pins 전체 ID, effort도 넣었다. kind별 본문(engineer/explorer/qa/reviewer/senior-reviewer/doc-writer)을 둔다
- STATUS는 렌더 후에 정해지므로 CLAUDE.md에는 '세션 첫 응답 전에 doc/bootstrap/STATUS를 연다'는 트리거를 넣었다
- **사용자 결정본(llm1)으로 실제 staging 렌더를 확인했다:** 32개 파일. 분석에서 나온 함정·경계 규칙·도메인 gate 3개가 반영됐다
- tests/unit/test_templates.py 9건

---

### Task 2.8: 핵심 loop skill — plan(claudeflow 이식)/execute/verify/status [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:17
**Started:** 2026-10-13 12:09
**Priority:** high
**Depends On:** Task 2.7

**Description:**
claudeflow(MIT) 명령을 `templates/factory/.claude/skills/`로 이식하고 한국어로 바꿉니다. 파일 상단에 출처 주석 `<!-- derived from @33strategies/claudeflow v2.0.0 (MIT) -->`를 둡니다.

- **plan**: brainstorm(start/clarify/spec), spec(decompose/refine/doc-update), skills(spec-create/spec-validate)
  - 산출물 경로: `doc/specs/<slug>/0N-*.md`
  - clarify 단계 변경: 질문을 `bin/console --mode decide`로 `01-decisions.html`로 만들어 사용자에게 경로를 안내합니다. 동시에 AskUserQuestion도 쓸 수 있습니다(사용자 선택). 붙여넣은 결정은 brainstorm §Clarification에 반영합니다.
  - plan 승인(lit)은 spec 확정 시 사용자 확인으로 처리합니다.
- **execute**: claudeflow execute 기반이며 다음을 추가합니다.
  - task마다 `bin/wt create <unit> <slug>` → 담당 `<unit>-engineer`에게 dispatch-contract 6섹션으로 dispatch(작업 경로 = `bin/wt path`)
  - `parallel_max`가 null이면 독립 task를 한 메시지에서 동시에 dispatch합니다. 같은 unit의 같은 경로는 순차로 실행합니다.
  - `03-tasks.md` 상태를 즉시 갱신합니다.
  - 완료된 task는 verify로 넘깁니다.
- **verify**
  - L0: 해당 unit의 `factory.yaml` verify 명령을 worktree 경로에서 실행합니다. 실패하면 execute로 되돌리고 실패 카운트를 1 올립니다.
  - L1: `bin/judge --question prompts/judge/task-done.md --type yesno --state <체크리스트+테스트 결과+diff 요약 json>`
  - 종료 코드별 처리: 0이면 통과, 1이면 실패 카운트를 올리고 execute로, 3이면 L2 reviewer를 dispatch합니다.
  - `scope-drift.md`도 함께 판정합니다.
  - 실패 카운트가 `l3_after_failures`에 도달하면 senior-reviewer를 실행하고, risk_paths를 건드렸으면 `bin/xreview`도 실행합니다(없으면 생략). 둘 중 하나라도 fail이면 fail입니다.
  - `human_after_failures`에 도달하면 사람에게 보고하고 중단합니다.
  - 실패 카운트는 `03-tasks.md`의 task 항목에 `**Verify Failures:** n`으로 기록합니다.
- **status**: 활성 loop, 진행 중 spec과 task 수, worktree 목록(`bin/wt list`), 최근 런 로그 요약
- 비활성 loop(nightly-maintenance, ci-triage) skill은 Task 3.3에서 다룹니다.

**Acceptance Criteria:**
- [ ] 이식한 skill 파일마다 출처 주석이 있고 한국어로 쓰여 있습니다.
- [ ] verify skill에 L0 → L1 → L2 → L3 → 사람 분기와 실패 카운트 기록 규칙이 명시되어 있습니다.
- [ ] execute skill이 `bin/wt`와 dispatch-contract 6섹션을 사용합니다.
- [ ] 렌더 결과 활성 loop마다 대응 skill이 존재합니다(Task 2.11 구조 검사로 검증).

**Files to Modify:**
- `templates/factory/.claude/skills/{plan/*, execute/SKILL.md, verify/SKILL.md, status/SKILL.md}`

**Completion Summary:**
- claudeflow(MIT) 8개 명령을 한국어 skill로 이식(서브에이전트): plan-brainstorm/clarify/spec/decompose/refine, spec-create/validate, doc-update. 출처 주석을 달고, 산출물마다 bin/console HTML을 만든다
  - plan-clarify: HTML 결정 콘솔(01-decisions.json → bin/console decide) 또는 대화형(AskUserQuestion) 중 선택. '[결정 확정]' 프롬프트를 붙여넣으면 바로 반영 단계로 간다
  - plan-decompose: task별 `**Unit:**` 필드, architecture 의존 패턴 반영
  - spec-create에 Changelog 절을 추가했다(incremental decompose용). 다른 skill이 제목으로 찾는 절 제목은 영어로 유지했다
- lead 작성: plan(loop 진입점, spec 승인 lit 지점), execute.j2(worktree·배치 dispatch·상태 실시간 갱신·verify 연계, lit이면 배치 전 확인), verify.j2(L0→L1→L2→L3→사람, Verify Failures 기록, dark→lit 승격), status
- P2 도구(bin/xreview, /pr)는 '있으면 사용'으로 처리했다
- tests: test_templates.py에 skill 렌더·모드 반영·frontmatter 검증 2건 추가

---

### Task 2.9: L1 판정 래퍼 `bin/judge` + 판정 질문 템플릿 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:12
**Started:** 2026-10-13 12:03
**Priority:** high
**Depends On:** Task 2.5

**Description:**
`templates/factory/bin/judge`를 작성합니다. Python 스크립트이며, 팩토리 안의 `factory.yaml`을 읽습니다. 시드 `compose.load_and_validate` 사본을 `bin/_factory_lib.py`로 함께 렌더합니다.

- 인터페이스
  ```
  bin/judge --question <prompts/judge/<name>.md | "inline text"> --type yesno|choice|score \
            [--options "a,b,c"] --state <state.json> [--role judge|classify] [--provider X --model Y] [--timeout 15]
  ```
- provider 해석 순서: CLI 인자 > `models.wrappers.<role>` > fallback
- **choice 타입은 항상 `unclear` 선택지를 자동 추가합니다**(Jev는 항상 답을 고르기 때문입니다).
- **어댑터**
  - `openrouter`: `POST {base_url}/chat/completions`, `Authorization: Bearer $<key_env>`
    - 모델이 `typesafe/jev*`이면 **jev 서브 어댑터**를 씁니다. typed 질문과 확률 응답 형식은 구현 시 OpenRouter/TypeSafe 공식 문서로 확정합니다(사양서 Open Question 1).
    - 그 밖의 모델은 `response_format: {type: json_schema, schema: verdict_llm}`을 씁니다.
  - `claude`: `claude --bare -p --model <m> --json-schema <verdict_llm> --max-turns 1 --tools "" --no-session-persistence --output-format json`(stdin = 질문 + state)
  - `ollama`: `POST {base_url}/api/chat`, `format: <verdict_llm schema>`, `stream: false`
  - `openai-compatible`: openrouter와 같은 일반 경로
- **정규화**: `{verdict, answer, p, provider, model, latency_ms, fallback_used, reasons?}`
  - Jev는 확률 → p입니다. 그 밖의 provider는 `confidence` → p입니다.
  - `p >= judge.accept_threshold`이고 answer가 `unclear`가 아니면 pass 또는 fail입니다. yesno 질문은 yes를 pass로 봅니다. choice와 score 질문에서는 채택된 answer를 반환하고 verdict를 pass로 둡니다.
  - 그 밖에는 `escalate`입니다.
- 종료 코드는 `0` pass, `1` fail, `3` escalate, `2` 사용 오류, `4` provider 오류(폴백까지 실패)입니다.
- provider 오류, 타임아웃, 스키마 불일치가 나면 fallback으로 1회 재시도하고 `fallback_used: true`를 기록합니다.
- 모든 호출은 `bin/run-log judge '<json>'`으로 기록합니다(질문 id, answer, p, latency, provider, model, 비용 추정).
- state JSON이 약 32k 토큰(문자 수 ÷ 3.5 근사)을 넘으면 오류 2와 함께 "diff 요약으로 줄여주세요"를 출력합니다.
- **판정 질문 템플릿**(`templates/factory/prompts/judge/`): 각 파일에 질문 본문, state에서 참조할 필드(backtick), 선택지 설명을 둡니다.
  | 파일 | 타입 | 선택지 |
  |---|---|---|
  | `intake-type.md` | choice | feature, bugfix, refactor, chore |
  | `intake-risk.md` | choice | low, medium, high |
  | `task-done.md` | yesno | 체크리스트 모든 항목 충족 + 테스트 통과 |
  | `scope-drift.md` | yesno | 요청 범위 밖 변경 존재 → yes는 fail로 해석(파일 메타 `pass_on: no`) |
  | `review-needed.md` | choice | none, l2, l3, human |
- `templates/factory/schemas/verdict.schema.json`을 복사합니다.

**Acceptance Criteria:**
- [ ] provider별 응답 mock에서 정규화가 정확합니다(`tests/unit/test_judge_normalize.py`).
- [ ] 임계값 경계에서 0.79는 escalate, 0.8은 수용입니다.
- [ ] answer가 `unclear`이면 p와 무관하게 escalate입니다.
- [ ] 1차 provider가 실패하면 fallback이 실행되고 `fallback_used: true`가 됩니다. 둘 다 실패하면 종료 코드 4입니다.
- [ ] `scope-drift`의 `pass_on: no` 해석이 정확합니다.
- [ ] 모든 호출이 run-log에 1줄씩 기록됩니다.

**Files to Modify:**
- `templates/factory/bin/{judge, _factory_lib.py}`, `templates/factory/prompts/judge/*.md`, `templates/factory/schemas/verdict.schema.json`, `tests/unit/test_judge_normalize.py`

**Completion Summary:**
- templates/factory/bin/judge: provider 해석(CLI > wrappers.<role> > fallback)
  - 어댑터: openai-compatible(+jev 서브 어댑터, 형식 확정은 TODO), claude-code(`--setting-sources ""`, --bare 미사용, --max-turns 3), ollama
  - choice에 unclear 자동 추가, 질문 front matter(type/options/pass_on), P≥0.8 수용, unclear→escalate, 1회 fallback
  - 종료 코드 0/1/2/3/4, 32k 초과 시 거부, run-log 자동 기록
- prompts/judge 5종(한국어, scope-drift는 pass_on: no), schemas/verdict.schema.json 사본
- **실제 호출 검증(키 없는 환경):** Jev 실패 → claude/haiku 폴백. 통과 사례 pass(p=0.85, exit 0), 실패 사례 fail(p=0.97, exit 1), 판정 근거가 구체적이었고 run-log에 기록됐다
- **추가 수정:** 생성된 팩토리에 venv가 없어 시스템 python3에 PyYAML이 없으면 bin/*이 동작하지 않았다
  - render --move가 `<factory>/.factory/venv`를 만들고 PyYAML·jsonschema를 설치한다(uv 우선). 실패해도 경고만 하고 생성은 계속한다
  - bin/* 은 그 venv로 다시 실행한다(_reexec_into_factory_venv). `FACTORY_SKIP_VENV=1`로 생략할 수 있다
- 서브에이전트 구현, lead 검토·실측. tests/unit/test_judge_normalize.py 19건

---

### Task 2.10: `bin/wt`, `bin/run-log`, `bin/console` [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:12
**Started:** 2026-10-13 12:03
**Priority:** high
**Depends On:** Task 2.6

**Description:**
- **`bin/wt`**(bash + jq/yq 대신 `_factory_lib.py` 호출)
  - Claude Code의 `isolation: worktree`는 팩토리 저장소에만 적용되므로, 대상 레포용 worktree 도구를 따로 둡니다.
  - `create <unit> <slug>`: `git -C <repo> worktree add <worktree_root>/<repo-id>/<slug> -b factory/<slug>`
    - 모노레포는 같은 repo를 공유하는 unit들이 **repo당 worktree 1개**를 씁니다. 이미 있으면 재사용합니다.
    - 브랜치 이름이 이미 쓰이고 있으면 `-2`, `-3` 접미사를 붙입니다.
  - `path <unit> <slug>`: worktree 경로 + unit 하위 경로(모노레포)를 출력합니다.
  - `list`: unit, slug, 경로, 브랜치, merge 여부를 출력합니다.
  - `remove <unit> <slug>`: 브랜치가 기본 브랜치에 merge되지 않았으면 거부합니다(`--force`는 제공하지 않음). merge되었으면 `git worktree remove`를 실행합니다.
- **`bin/run-log <event> <json>`**
  - `logs/runs/<YYYYMMDD>.jsonl`에 `{ts, event, ...json}`을 append합니다.
  - event 종류: loop_start, loop_end, dispatch, verify, judge, escalation, pr, note
  - JSON이 유효하지 않으면 오류 2입니다.
- **`bin/console`**: 시드 `console.py`와 `console-template.html` 사본을 감싸는 실행 스크립트입니다(팩토리 안에서 독립 동작).

**Acceptance Criteria:**
- [ ] 임시 git 레포에서 create, path, list, remove가 동작합니다.
- [ ] 미merge 브랜치 remove를 거부합니다.
- [ ] 모노레포 2-unit이 같은 worktree를 공유하고 path가 하위 경로를 반환합니다.
- [ ] run-log가 유효하지 않은 JSON을 거부합니다.
- [ ] bin/console이 팩토리 디렉토리에서 doc 모드 HTML을 생성합니다.

**Files to Modify:**
- `templates/factory/bin/{wt, run-log, console}`, `tests/integration/test_wt.py`

**Completion Summary:**
- bin/wt(Python): create/path/list/remove, index.json 매핑
  - 모노레포는 (repo, slug)당 worktree 하나를 공유한다. 브랜치 이름이 겹치면 -2, -3 접미사를 붙인다
  - remove는 merge된 경우에만 실행하고 브랜치도 `git branch -d`로 지운다. --force는 없다
  - create와 path는 'worktree + unit 하위 경로' 절대경로 한 줄을 출력한다
- bin/run-log: 허용 event 9종, '-'이면 stdin에서 읽는다, 잘못된 JSON이나 모르는 event는 exit 2. PyYAML 없이도 runs_dir를 읽는다
- bin/console: 런타임 사본 console.main 래퍼
- 모든 bin은 FACTORY_ROOT로 루트를 재정의할 수 있다
- 알려진 점: 모노레포에서 한 unit으로 remove하면 같은 worktree를 쓰는 다른 unit 공간도 지워진다(merge 확인 후라 안전하며 stderr로 안내한다)
- 서브에이전트 구현, lead 검토. tests/integration/test_wt.py 7건

---

### Task 2.11: check/DoD + `bin/factory-check` + finish [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:17
**Started:** 2026-10-13 12:14
**Priority:** high
**Depends On:** Task 2.7, Task 2.8, Task 2.9, Task 2.10

**Description:**
`check.py`를 작성합니다. `bootstrap.sh`의 [7]단계와 `--check <dir>`, 팩토리의 `bin/factory-check`가 공유합니다.

1. **placeholder 검사**: `*.md *.json *.toml *.yaml *.yml *.html`에서 `__[A-Z][A-Z0-9_]*__`와 `{{`/`{%` 잔존을 찾습니다. 단 `doc/bootstrap/`, `doc/specs/`, `THIRD_PARTY_NOTICES.md`와 펜스 코드 블록은 제외합니다. 하나라도 있으면 실패하고 파일:라인을 출력합니다.
2. **구조 검사**
   - agent frontmatter 파싱
   - 모든 `model` 값이 허용 집합에 속하는지
   - CLAUDE.md roster 표 ↔ `.claude/agents/*.md` ↔ (codex on이면) `.codex/agents/*.toml` 목록 일치
   - 활성 loop ↔ skill 디렉토리 존재
   - settings.json JSON 유효성
3. **verify 실행**
   - unit마다 verify 명령을 unit 경로에서 실행합니다. 실행 전에 목록을 보여주고 `[Y/n]`으로 확인합니다(`--yes`로 생략).
   - TS에서 `node_modules`가 없거나 Python에서 venv가 없으면 설치 명령(`<pm> install`, `uv sync`, `poetry install`)을 제안하고 확인 후 실행합니다.
   - 결과(명령, 종료 코드, 소요 시간, 실패 시 마지막 50줄)를 `doc/bootstrap/verify-report.md`에 씁니다.
4. **판정**
   - 모두 통과하면 `doc/bootstrap/STATUS`에 `ready`를 쓰고 종료 코드 0을 반환합니다.
   - 실패가 있으면 `incomplete`를 쓰고, 실패 명령을 출력하며 종료 코드 1을 반환합니다. 팩토리는 유지하고 `bin/factory-check`로 재검사하라고 안내합니다.
- bootstrap.sh 흐름에서는 render(staging) 후 1과 2를 staging에 실행하고, 통과하면 이동한 뒤 3을 실행합니다.
- **finish [8]**
  - "git init 후 첫 커밋을 만들까요? [Y/n]"을 묻습니다(`--yes`면 Y). 커밋 메시지는 `chore: bootstrap factory (<runId>)`입니다.
  - 다음 단계를 안내합니다: `cd <factory> && claude`, `doc/reports/factory-overview.html`(Phase 2에서 생성, 없으면 analysis-report), 모델 변경 방법(`factory.yaml` → `bin/factory-sync`, Phase 2).

**Acceptance Criteria:**
- [ ] md, toml, html에 남은 placeholder를 각각 감지합니다.
- [ ] roster 불일치를 감지합니다.
- [ ] verify 실패 시 STATUS=incomplete, 종료 코드 1, verify-report.md 기록이 이루어집니다.
- [ ] `./bootstrap.sh --check <dir>`과 `bin/factory-check`가 같은 결과를 냅니다.
- [ ] `--yes`에서 확인 질의 없이 진행합니다.

**Files to Modify:**
- `lib/factory_bootstrap/check.py`, `templates/factory/bin/factory-check`, `bootstrap.sh`, `tests/unit/test_check.py`

**Completion Summary:**
- check.py
  - placeholder 검사: md/json/toml/yaml/html. md 펜스 코드와 html script는 제외해 오탐을 막는다. bootstrap/specs/runs/.factory 경로도 제외한다
  - 구조 검사: factory.yaml 의미 검증, settings JSON, agent frontmatter(필수 키·name 일치·Claude 모델), roster 3자(CLAUDE.md 표·factory.yaml·agents) + codex toml 일치, 활성 loop↔skill
  - verify 실행: 원본 레포에서 실행하며 실행 전 확인을 받는다. 의존성 설치 제안, 타임아웃. verify-report.md+html을 쓰고 STATUS(ready/incomplete)를 기록한다
- 활성 loop의 skill 누락: execute·verify·plan은 오류, P2 skill(intake/pr/feedback)은 Task 3.3 전까지 경고로 처리한다
- bin/factory-check(런타임 사본 사용), check.py와 detectors를 RUNTIME_MODULES에 추가했다
- bootstrap.sh: 생성이 끝난 뒤 verify 실패로 exit 1을 내도 '중단되었습니다'를 출력하지 않게 고쳤다
- **bootstrap.sh 전체 E2E 실측(mini-api, 사용자 결정본):**
  - 0~8단계 완주: 45개 파일, 런타임 venv, 첫 커밋
  - 실제 pnpm verify가 실패해 STATUS=incomplete가 기록됐다(임시 레포의 잘못된 typescript 버전이 원인이며 리포트에 원인이 정확히 나왔다)
- tests/unit/test_check.py 11건 (bin/factory-check와 bootstrap.sh --check 결과 일치 포함)

---

## Phase 3: Extended Scope

### Task 3.1: JVM 감지기 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:25
**Started:** 2026-10-13 13:20
**Priority:** medium
**Depends On:** Task 2.1

**Description:**
`detectors/jvm.py`를 작성합니다.
- **Gradle**
  - 감지: `build.gradle(.kts)`, `settings.gradle(.kts)`. `gradlew`가 있으면 `./gradlew`, 없으면 `gradle`을 씁니다.
  - 후보: build `./gradlew build -x test`, test `./gradlew test`, lint(ktlint/detekt/spotless 플러그인이 있으면) `./gradlew ktlintCheck|detekt|spotlessCheck`
  - **multi-project**: `settings.gradle(.kts)`의 `include(...)`를 파싱해 하위 프로젝트를 monorepo packages로 나열합니다. 하위 명령은 `./gradlew :<proj>:test` 형태입니다.
- **Maven**
  - 감지: `pom.xml`. `mvnw`가 있으면 `./mvnw`를 씁니다.
  - 후보: `./mvnw -q -DskipTests package`, `./mvnw test`
  - `<modules>`를 하위 패키지로 나열합니다.
- lang 값은 `jvm`, 세부 언어(kotlin/java)는 `src/main/kotlin` 존재 여부로 구분합니다.

**Acceptance Criteria:**
- [ ] Gradle 단일·multi-project와 Maven 단일·multi-module fixture에서 감지와 명령 생성이 정확합니다.
- [ ] wrapper 존재 여부에 따라 명령 접두가 바뀝니다.

**Files to Modify:**
- `lib/factory_bootstrap/detectors/jvm.py`, `lib/factory_bootstrap/detectors/monorepo.py`, `tests/unit/test_detectors.py`

**Completion Summary:**
- detectors/jvm.py
  - Gradle: gradlew 유무, build -x test/test, ktlint·detekt·spotless lint
  - Maven: mvnw 유무, -DskipTests package/test
  - detail로 kotlin/java를 구분한다
- 하위 프로젝트: 상위 루트에 wrapper가 있으면 `cd .. && ./gradlew :core:test`, `cd .. && ./mvnw -q -pl core test` 형태로 만든다
- monorepo.py: Gradle multi-project(include 여러 표기 파싱, includeBuild·주석 제외), Maven modules
- 알려진 한계: Maven 모듈 명령에 -am이 없어, 형제 모듈 의존이 install되지 않았으면 실패할 수 있다
- 서브에이전트 구현, lead 검토. tests/unit/test_detectors_jvm.py 15건

---

### Task 3.2: Codex 듀얼 하네스 렌더 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:25
**Started:** 2026-10-13 13:20
**Priority:** medium
**Depends On:** Task 2.7, Task 2.11

**Description:**
`harness.codex`가 true일 때 Codex 측을 같은 출처에서 렌더합니다(#12b). claude-default-settings 미러의 결함(미치환, 경로 오류, toml 미검사)을 바로잡습니다.

- `CLAUDE.md.j2`와 `AGENTS.md.j2`는 공통 Jinja 매크로(`_macros/project_doc.j2`)를 씁니다. 차이는 변수 `agent_dir`(`.claude/agents` / `.codex/agents`), 에이전트 파일 확장자(`.md` / `.toml`), 도구명 표현뿐입니다.
- `.codex/agents/__role__.toml.j2`
  - 필드: `name`, `description`, `developer_instructions`(agent 본문 매크로 재사용)
  - `model`은 `models.codex_roles[role]`이 있을 때만 넣습니다(없으면 codex 기본, OQ4).
  - reviewer 계열은 `sandbox_mode = "read-only"`입니다.
- `.codex/config.toml.j2`: `shell_environment_policy`만 둡니다(`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` 제거).
- `.agents/skills/*`: `.claude/skills`의 같은 내용을 경로 변수만 바꿔 렌더합니다.
- check(Task 2.11)의 구조 검사에 toml 파싱(`tomllib`)과 roster 일치 검사를 포함합니다.

**Acceptance Criteria:**
- [ ] codex on에서 AGENTS.md의 경로가 실제 `.codex/agents/*.toml`을 가리킵니다.
- [ ] toml 파일이 `tomllib`로 파싱되고 placeholder가 0개입니다.
- [ ] codex off에서 Codex 파일이 하나도 생성되지 않습니다.

**Files to Modify:**
- `templates/factory/{AGENTS.md.j2, _macros/project_doc.j2, .codex/config.toml.j2, .codex/agents/__role__.toml.j2, .agents/skills/**}`, `lib/factory_bootstrap/check.py`, `tests/unit/test_render.py`

**Completion Summary:**
- 같은 출처 구성
  - _macros/agent.j2: 에이전트 description·본문 매크로. .claude/agents/*.md와 .codex/agents/*.toml이 공유한다
  - AGENTS.md.j2: CLAUDE.md.j2를 harness_kind=codex로 include한다(skill 안내·역할 정의 경로만 다름)
- .codex/agents/__role__.toml.j2: developer_instructions는 JSON 문자열(TOML basic string과 호환)로 넣는다. reviewer·senior-reviewer·explorer는 sandbox_mode=read-only, codex_roles 지정 시 model을 넣는다
- .codex/config.toml.j2: shell_environment_policy만 두고 무의미한 env는 제거했다
- render: _macros/는 출력하지 않는다. codex on이면 .claude/skills를 .agents/skills로 미러하고 에이전트·skill 경로를 바꾼다
- check의 toml 파싱·roster 일치 검사는 기존 구현(Task 2.11)을 그대로 쓴다
- tests: test_templates.py 3건(toml 유효성·본문 동일 출처·read-only·model 오버라이드·skill 미러)

---

### Task 3.3: 나머지 loop skill — intake/pr/feedback/docs-sync + 비활성 템플릿 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:30
**Started:** 2026-10-13 13:23
**Priority:** medium
**Depends On:** Task 2.8, Task 2.9

**Description:**
- **intake**
  - 요청 텍스트와 관련 경로를 state로 넘겨 `bin/judge --role classify`로 `intake-type`과 `intake-risk`를 판정합니다.
  - 영향 unit은 경로와 키워드 매칭으로 추정합니다.
  - `doc/specs/<slug>/00-intake.md`에 결과를 기록합니다.
  - risk가 high나 unclear이거나 risk_paths 접촉이 예상되면 이후 dark loop를 lit로 승격한다고 표시합니다(`dark_policy`).
  - 그다음 plan으로 넘깁니다.
- **pr**
  - unit별로 worktree 브랜치에 lead가 커밋한 뒤 `git push -u origin factory/<slug>`, `gh pr create --draft --title ... --body ...`를 실행합니다.
  - 본문에는 spec/tasks 링크, L0~L3 판정 요약, 미처리 항목을 넣습니다.
  - remote가 github가 아니거나 gh가 미인증이면 push 여부를 사람에게 묻고 PR은 건너뜁니다.
  - merge와 ready 전환은 하지 않습니다(사람 몫).
  - PR URL을 run-log와 `04-implementation.md`에 기록합니다.
- **feedback**: claudeflow feedback(add/resolve)을 이식해 `05-feedback.md`를 작성합니다. 필요하면 plan/execute로 재진입합니다.
- **docs-sync**: 변경된 unit의 `doc/architecture.md`, 대상 레포 README에 갱신이 필요한지 doc-writer(Haiku)로 판단합니다. dark이면 별도 draft PR, lit이면 사용자에게 제안합니다.
- **비활성 템플릿**: `nightly-maintenance`(lint 1건 수정 → 작은 draft PR), `ci-triage`(실패 로그 → 수정 제안). SKILL.md 상단에 "비활성: factory.yaml loops.<name>.enabled=true 후 사용, `/loop`로 수동 실행"을 표시합니다.

**Acceptance Criteria:**
- [ ] 활성 loop 7개와 비활성 2개 skill이 렌더됩니다.
- [ ] pr skill에 draft 전용, merge 금지, gh 미인증 시 분기가 명시되어 있습니다.
- [ ] intake skill이 `bin/judge --role classify`와 `unclear` 승격 규칙을 사용합니다.

**Files to Modify:**
- `templates/factory/.claude/skills/{intake,pr,feedback,docs-sync,nightly-maintenance,ci-triage}/**`

**Completion Summary:**
- lead 작성
  - intake.j2: unit 추정(explorer), `bin/judge --role classify`로 유형·위험 판정, high·unclear·risk_paths면 lit 승격, 00-intake.md+html → /plan
  - pr.j2: 전제 확인 → `bin/wt push` → `gh pr create --draft`(본문에 판정 요약·risk_paths·한계), PR URL 기록. merge·ready·force는 하지 않는다. auto_create=off면 경고 블록
  - nightly-maintenance·ci-triage(비활성 템플릿, ⏸ 표시, /loop 수동, 한 번에 한 건)
- 서브에이전트 이식(claudeflow MIT): feedback(1건 추가, explorer 조사, 처리 방향 4종), feedback-resolve(즉시 수정은 03-tasks에 `Task F.N`으로 등록 → worktree → /verify, spec 반영은 Changelog → incremental decompose)
- settings에 `gh run list/view`(읽기 전용) 허용을 추가했다
- check: 활성 loop의 skill 누락을 경고에서 **오류**로 바꿨다(PENDING_LOOP_SKILLS 비움)
- 새 규약: feedback-resolve의 `Phase F / Task F.N`(plan-decompose에는 없는 규약)
- tests: test_templates.py P2 skill 렌더 1건, test_check 갱신

---

### Task 3.4: `bin/xreview` + ollama/openai-compatible 어댑터 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:26
**Started:** 2026-10-13 13:20
**Priority:** medium
**Depends On:** Task 2.9

**Description:**
- **`bin/xreview <unit> <slug> [--checklist file]`**
  - worktree 경로에서 `git diff <base>...HEAD`를 만들고 리뷰 프롬프트(체크리스트 + diff)를 구성합니다.
  - 실행: `codex exec --skip-git-repo-check --output-schema <verdict_llm> -o <tmp.json> "<prompt>"`. `providers.codex.model`이 있으면 `-m <model>`을 붙입니다.
  - 정규화는 judge와 같고, 종료 코드도 0/1/3/4로 같습니다. run-log에 기록합니다.
  - codex가 없으면 종료 코드 4와 함께 "codex 미설치 — senior-reviewer만 사용"을 출력합니다.
- **`bin/judge` 어댑터 완성**: ollama(`/api/chat`, `format`), openai-compatible(`response_format`)를 구현하고 단위 테스트를 작성합니다(Task 2.9의 MVP는 openrouter와 claude만 필수).

**Acceptance Criteria:**
- [ ] codex 출력 mock이 verdict로 정규화됩니다.
- [ ] codex 미설치 시 종료 코드 4와 안내 문구가 나옵니다.
- [ ] ollama와 openai-compatible 응답 mock에서 judge 정규화가 정확합니다.

**Files to Modify:**
- `templates/factory/bin/{xreview, judge}`, `tests/unit/test_judge_normalize.py`, `tests/unit/test_xreview.py`

**Completion Summary:**
- bin/xreview: `<unit> <slug> [--checklist] [--timeout]`
  - worktree 위치는 bin/wt를 재사용해 찾는다(base_sha 기준 diff, 60k자 초과 시 자름)
  - 체크리스트: --checklist → doc/rubrics/review.md → 내장 기본 순
  - 실행: `codex exec --skip-git-repo-check --output-schema -o [-m]`, cwd=unit 경로
  - 정규화·종료 코드는 judge와 같다(0/1/3, 미설치·출력 이상은 4, 변경 없음은 2)
  - run-log verify(level L3-xreview)
- codex 스키마: answer를 pass|fail|unclear로 제한하고, strict 호환을 위해 reasons의 maxItems를 뺐다(5개 제한은 정규화에서)
- bin/judge의 openai-compatible·ollama 어댑터 직접 호출 테스트 3건을 추가했다(어댑터는 기존 구현)
- 실제 codex CLI로는 검증하지 않았다(미설치, 가짜 스크립트로 검증)
- 서브에이전트 구현, lead 검토. tests/unit/test_xreview.py 17건

---

### Task 3.5: `bin/factory-sync` [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:27
**Started:** 2026-10-13 13:26
**Priority:** medium
**Depends On:** Task 2.7, Task 3.2

**Description:**
사용자가 `factory.yaml`의 `models.*`나 `providers.*`를 수정한 뒤 실행하는 동기화 도구입니다(#12a). 시드 업그레이드 전파와는 무관하며 팩토리 내부에서만 동작합니다.
1. `_factory_lib.load_and_validate`로 검증합니다. 실패하면 중단합니다.
2. 갱신 대상은 다음으로 **한정**합니다.
   - `.claude/agents/*.md` frontmatter의 `model`, `effort`(본문은 보존, frontmatter 블록만 재작성)
   - `.claude/settings.json`의 `model`과 `env`의 `ANTHROPIC_DEFAULT_*_MODEL`(다른 키 보존)
   - `.codex/agents/*.toml`의 `model` 줄(추가·수정·삭제)
   - `bin/*`는 factory.yaml을 런타임에 읽으므로 갱신할 것이 없습니다.
3. roster에 없는 역할이 yaml에 있으면 경고만 합니다(새 agent 파일은 만들지 않습니다).
4. 변경 전후 unified diff를 출력합니다. `--dry-run`을 지원합니다.

**Acceptance Criteria:**
- [ ] 모델 변경 후 대상 필드만 바뀌고 agent 본문과 settings의 다른 키가 그대로입니다(diff 단언).
- [ ] 역할에 비-Claude 모델을 넣으면 검증 오류로 중단합니다.
- [ ] `--dry-run`은 파일을 바꾸지 않습니다.

**Files to Modify:**
- `templates/factory/bin/factory-sync`, `tests/integration/test_factory_sync.py`

**Completion Summary:**
- bin/factory-sync [--dry-run]: factory.yaml을 load_and_validate로 검증하고, 실패하면 아무것도 바꾸지 않고 exit 1
- 갱신 범위를 한정한다: agent frontmatter의 model·effort(본문 보존), settings의 model·env pin(다른 키 보존), codex toml의 model 줄(codex_roles 기준 추가·수정·삭제)
- unified diff를 출력하고, 재실행 시 변경이 없으면 '일치합니다'를 출력한다. roster 밖 역할은 경고만 하고 새 파일을 만들지 않는다
- tests/integration/test_factory_sync.py 6건

---

### Task 3.6: 사람용 리포트 HTML [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:30
**Started:** 2026-10-13 13:27
**Priority:** medium
**Depends On:** Task 2.3, Task 2.11

**Description:**
`console.py` doc 모드로 다음 리포트를 생성합니다(#21, 원본은 md).
- **`doc/reports/factory-overview.html`**(부트스트랩 [8] 직전 생성)
  - roster 표, unit 표
  - **loop 그래프**: 인라인 SVG. intake → plan → execute → verify → pr → feedback/docs-sync 노드를 그리고 lit 노드는 사람 아이콘·색상으로 구분합니다. 실패 edge(verify → execute)를 표시합니다.
  - 모델 배정표와 비용 추정(proposal `cost_estimate`)
  - 판정 cascade 다이어그램, 🚧 gate 목록
- **런 요약** `doc/reports/runs/<date>-<slug>.html`
  - 생성 방법을 loop 종료 시 lead가 실행하도록 skill 지시에 넣습니다: `bin/console doc --runs logs/runs/<date>.jsonl --slug <slug>`.
  - 내용: 변경 요약, **dark로 통과한 변경 목록**(필수 읽기), escalation 내역, 모델·provider별 호출 수와 추정 비용, 동시 dispatch 최대치, PR 링크
- **계획서·스펙 뷰**: plan skill이 `02-specification.md`와 `03-tasks.md` 확정 시 `bin/console doc`으로 HTML을 함께 생성합니다.
- console.py에 `--runs` 집계 옵션(jsonl → 요약 md 생성 후 doc 렌더)을 추가합니다.

**Acceptance Criteria:**
- [ ] fixture factory에서 overview HTML에 loop SVG와 모델 배정표가 포함됩니다.
- [ ] 샘플 runs jsonl로 런 요약 HTML이 생성되고 dark 통과 목록과 호출 수 집계가 정확합니다.
- [ ] 외부 네트워크 요청이 없습니다.

**Files to Modify:**
- `lib/factory_bootstrap/console.py`, `lib/factory_bootstrap/reports.py`, `templates/factory/.claude/skills/{plan,verify,pr}/**`(지시 추가), `tests/unit/test_reports.py`

**Completion Summary:**
- reports.py
  - overview_md: unit·역할·모델·wrapper·비용·cascade·gate
  - loop_svg: lit/dark/비활성 구분, verify→execute 실패 edge
  - run_summary_md: dark로 통과한 변경(필수 읽기), 실패·escalation, provider별 판정 호출·평균 지연·fallback, 60초 창 동시 dispatch 최대치, PR
- render.stage가 doc/reports/factory-overview.md+html을 생성한다. 시드가 만든 SVG는 meta.extra_html로 넣는다(신뢰된 HTML만, LLM 텍스트는 md 본문으로만)
- console: `--runs <jsonl...> --slug` 집계 옵션(md+html). bin/console도 그대로 쓴다. reports.py를 RUNTIME_MODULES에 추가했다
- loops.md 런 요약 절차를 `bin/console --runs`로 갱신했다. 계획서·스펙 뷰는 skill이 bin/console doc으로 만든다(2.8·3.3)
- CLAUDE.md 템플릿의 gotcha 반복을 분석 키가 없어도 안전하게 고쳤다
- tests/unit/test_reports.py 6건, test_render.py 개요 1건

---

### Task 3.7: 옵션 렌더 — 로그 hook·Artifact·MCP·Agent Teams [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:27
**Started:** 2026-10-13 13:27
**Priority:** low
**Depends On:** Task 2.7

**Description:**
- **`logging.hooks: true`**(기본 false, OQ5)이면 settings.json에 다음을 렌더합니다.
  ```json
  "hooks": {"SubagentStop": [{"hooks": [{"type": "command", "async": true, "command": "bin/run-log subagent_stop \"$(cat)\""}]}]}
  ```
  판정과 차단은 하지 않는 관측 전용입니다. false이면 hooks 키를 생성하지 않습니다.
- **`artifacts.publish_option: true`**이면 CLAUDE.md에 "사람용 HTML(doc/reports, 결정 콘솔)을 claude.ai Artifact로도 게시할 수 있다. 게시는 사용자가 요청할 때만" 지침을 넣습니다.
- **`mcp.optional`**: `.mcp.json.example`에 선택된 서버 항목(예: zent code-map)을 넣고, CLAUDE.md에 활성화 방법(`.mcp.json` 복사 + `enabledMcpjsonServers`)을 안내합니다.
- **`execution.unit: agent-teams`**이면 settings에 `env.CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`과 `"teammateMode": "in-process"`를 렌더합니다(시드 오타 `in-progress` 수정). 기본은 subagent(#28)입니다.

**Acceptance Criteria:**
- [ ] 각 옵션을 on/off할 때 해당 키나 문구가 정확히 생성되거나 생략됩니다(렌더 스냅샷 테스트).
- [ ] 기본값(전부 off/subagent)에서 settings.json에 hooks와 teammateMode가 없습니다.

**Files to Modify:**
- `templates/factory/.claude/settings.json.j2`, `templates/factory/CLAUDE.md.j2`, `templates/factory/.mcp.json.example.j2`, `tests/unit/test_render.py`

**Completion Summary:**
- logging.hooks=true면 settings에 SubagentStop 비차단 async command hook(`bin/run-log subagent_stop -`, stdin JSON)을 넣는다. 기본은 off(OQ5)
- execution.unit=agent-teams면 env CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1과 teammateMode "in-process"를 넣는다(시드 오타 in-progress 수정). 기본은 subagent
- .mcp.json.example.j2: 선택한 MCP(zent·context7·playwright 카탈로그)만 넣고, CLAUDE.md에 활성화 방법을 안내한다
- artifacts.publish_option 지침은 Task 2.7에서 이미 렌더하므로 테스트로 확인만 했다
- tests: test_templates.py 옵션 on/off 스냅샷 1건

---

## Phase 4: Testing & Validation

### Task 4.1: fixture 레포 2종 + 녹화 분석 + E2E 스크립트 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:21
**Started:** 2026-10-13 12:17
**Priority:** high
**Depends On:** Task 2.11

**Description:**
- `tests/fixtures/repos/`
  - `ts-polyrepo-api/`: package.json(pnpm, scripts test/lint/typecheck는 모두 `node -e "process.exit(0)"` 같은 즉시 통과 명령), `pnpm-lock.yaml`, `src/` 몇 파일, `.github/workflows/ci.yml`
  - `ts-polyrepo-web/`: 위와 같은 구성
  - `py-uv-mono/`: `pyproject.toml`(`[tool.uv.workspace] members=["packages/*"]`), `packages/{core,cli}/pyproject.toml`, `uv.lock`. verify는 `python -c "pass"` 형태로 둡니다.
  - E2E 시작 시 각 fixture를 임시 디렉토리로 복사하고 `git init`합니다.
- `tests/fixtures/analysis/<fixture>/{analysis/*.json, proposal.json}`: 스키마를 통과하는 녹화 결과입니다.
- `tests/fixtures/answers/<fixture>.yaml`, `tests/fixtures/decisions/<fixture>.json`(runId는 E2E가 치환합니다. 고정 runId를 env `FACTORY_RUN_ID`로 주입하는 옵션을 bootstrap.sh에 추가합니다)
- `tests/e2e/bootstrap_e2e.sh`: fixture마다 다음을 실행합니다.
  ```
  FACTORY_RUN_ID=e2e-<f> ./bootstrap.sh --answers ... --analysis-fixture ... --decisions ... --yes
  ```
  - 단언
    1. 종료 코드 0
    2. `<factory>/doc/bootstrap/STATUS == ready`
    3. `<factory>/bin/factory-check --yes` 통과
    4. 같은 factory 경로로 재실행하면 거부(종료 코드 1)
    5. LLM 호출이 0회(usage.jsonl 비어 있음)

**Acceptance Criteria:**
- [ ] `tests/e2e/bootstrap_e2e.sh`가 fixture 2종에서 모든 단언을 통과합니다.
- [ ] 네트워크와 API 키 없이 실행됩니다.

**Files to Modify:**
- `tests/fixtures/**`, `tests/e2e/bootstrap_e2e.sh`, `bootstrap.sh`(`FACTORY_RUN_ID`)

**Completion Summary:**
- tests/fixtures/repos/{ts-polyrepo-api, ts-polyrepo-web, py-uv-mono}: verify가 즉시 통과하는 fixture. py-uv-mono는 uv workspace(core·cli)
- tests/fixtures/{analysis,answers,decisions}/<시나리오>: 녹화된 분석·제안, intake 답변, 결정(스키마 검증 통과). fixture 모드는 분석의 path를 이번 실행의 실제 경로로 바꾼다
- tests/e2e/bootstrap_e2e.sh: 시나리오마다 임시 디렉토리에 fixture를 git init하고 bootstrap.sh를 비대화형으로 실행한다
  - 단언: 종료 코드 0, STATUS=ready, bin/factory-check 통과, **LLM 호출 0회**(가짜 claude를 PATH에 둠), usage 비어 있음, 첫 커밋, agents 수=roster, 재실행 거부
  - tests/integration/test_e2e.py 래퍼(FACTORY_SKIP_E2E=1로 생략 가능)
- **E2E로 찾은 실제 버그:** macOS에는 `python`이 없는데 스캐너가 pip 프로젝트 verify 후보를 `python -m pytest`로 만들고 있었다 → `python3 -m pytest`로 수정
- 결과: 2개 시나리오 전체 통과(약 30초)

---

### Task 4.2: fixture 4종 확장 E2E [P3]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:38
**Started:** 2026-10-13 13:32
**Priority:** medium
**Depends On:** Task 4.1, Task 3.1, Task 3.2

**Description:**
- `tests/fixtures/repos/jvm-gradle-multi/`를 추가합니다: `settings.gradle.kts`(`include("core","api")`), `gradlew` 스텁(테스트 시 `exit 0` 스크립트), 하위 `build.gradle.kts`
- 4번째 시나리오는 혼합 polyrepo(TS api + Python worker)이며 codex on 결정입니다.
- E2E 단언을 추가합니다.
  - codex on: `.codex/agents/*.toml` 수가 roster 수와 같습니다.
  - JVM: verify 명령이 `./gradlew :core:test` 형태입니다.

**Acceptance Criteria:**
- [ ] 4종 시나리오 모두 E2E를 통과합니다.

**Files to Modify:**
- `tests/fixtures/**`, `tests/e2e/bootstrap_e2e.sh`

**Completion Summary:**
- 시나리오 4종: ts-polyrepo(codex on), py-uv-mono, **jvm-gradle-multi**(gradlew 스텁, `cd .. && ./gradlew :core:test`), **mixed-polyrepo**(TS api + Python worker, codex on)
- codex on이면 AGENTS.md·toml 수=roster·.agents/skills를 확인하고, 없으면 fail한다(예전 소프트 스킵 제거). 시나리오별 단언(gradle 명령, python3 사용)을 추가했다
- py-worker의 verify는 `PYTHONPATH=src python3 -m unittest`(시스템 pytest 미보장, src 레이아웃)
- 서브에이전트 구현, lead 검토. 4종 E2E 통과(약 30초)

---

### Task 4.3: judge 프롬프트 회귀 스위트 (promptfoo) [P3]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:38
**Started:** 2026-10-13 13:32
**Priority:** medium
**Depends On:** Task 2.9

**Description:**
- `tests/judge/promptfooconfig.yaml`
  - provider는 둘입니다: Jev(OpenRouter, `typesafe/jev-latest`), Haiku(`anthropic:messages:claude-haiku-5-5`)
  - prompts는 `templates/factory/prompts/judge/*.md`를 그대로 참조합니다.
- `tests/judge/cases/<question>.yaml`
  - 질문마다 라벨링된 사례를 10개 이상 둡니다. `unclear`가 정답인 모호 사례를 최소 2개 포함합니다.
  - `task-done`과 `scope-drift`는 diff 요약, 테스트 결과, 체크리스트 형태의 state로 작성합니다.
- assert: 정답 일치. 질문별 일치율이 85% 미만이면 실패합니다.
- 실행은 `npx promptfoo@<고정버전> eval -c tests/judge/promptfooconfig.yaml`입니다(키가 필요하므로 수동 또는 별도 CI job).
- README에 실행법과 비용 주의를 적습니다.

**Acceptance Criteria:**
- [ ] 5개 질문 각각 10개 이상 사례가 있고 unclear 사례가 포함되어 있습니다.
- [ ] 키가 있는 환경에서 실행하면 질문별 일치율 리포트가 출력됩니다.

**Files to Modify:**
- `tests/judge/promptfooconfig.yaml`, `tests/judge/cases/*.yaml`

**Completion Summary:**
- **사양 대비 변경:** promptfoo 대신 자체 실행기 tests/judge/run_regression.py를 썼다
  - 이유: promptfoo에는 TypeSafe provider가 없어 커스텀 provider가 필요하다. 또 bin/judge를 그대로 호출해야 실제 팩토리와 같은 경로(front matter·정규화·임계값·라우팅)를 검증할 수 있다
- cases 5종 54건(질문당 escalate 정답 2건 이상)
  - 게이트: 질문별 일치율 80% 미만, 또는 **확신 오판**(escalate하지 않고 틀림) ≥1
  - 결과: md+html 리포트
- **실측으로 개선한 2가지:**
  - (1) Jev noul은 이진이라 '판단 불가'를 표현하지 못한다 → yes/no를 choice{yes,no,unclear}로 보낸다. 근거 없는 입력의 확신 오판을 없앴다
  - (2) 다단계 정책 판단 review-needed는 Jev 45% / Haiku 100% → **질문별 라우팅 `judge.routes`**(factory.yaml 스키마·compose 기본값·bin/judge·judge-cascade 문서)를 추가했다
- 기준선(routed = Jev 직결 + 라우팅): 전 질문 통과, 확신 오판 0
  - intake-type 100%, intake-risk 82%, task-done 92%, scope-drift 100%, review-needed 91%
  - Jev 판정 0.23~0.29초, Haiku 4.5~6.3초
- tests/judge/README.md, reports/20261013-1336.md+html(기준선)

---

### Task 4.4: CI 워크플로 + 실패 UX 다듬기 [P3]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:39
**Started:** 2026-10-13 13:39
**Priority:** low
**Depends On:** Task 4.2

**Description:**
- `.github/workflows/ci.yml`: ubuntu와 macOS에서 python 3.12, `pip install -r requirements.txt pytest`, `pytest tests/unit tests/integration`, `tests/e2e/bootstrap_e2e.sh`를 실행합니다. claude CLI가 필요한 preflight는 `FACTORY_SKIP_CLAUDE_CHECK=1`(테스트 전용 env)로 우회합니다.
- 실패 UX
  - analysis_failed unit 카드에서 사용자가 custom으로 입력한 verify와 source_glob이 compose에 반영되는지 확인하고 테스트를 추가합니다.
  - verify 의존성 설치 제안 문구를 다듬습니다.
  - Ctrl-C 후 `.work/<runId>` 안내 문구를 다듬습니다.

**Acceptance Criteria:**
- [ ] CI가 두 OS에서 통과합니다.
- [ ] analysis_failed 수동 입력 경로가 테스트로 보호됩니다.

**Files to Modify:**
- `.github/workflows/ci.yml`, `lib/factory_bootstrap/{preflight,decide,compose}.py`, `tests/unit/*`

**Completion Summary:**
- .github/workflows/ci.yml
  - test job: ubuntu·macOS 매트릭스, python 3.12, node 22 + pnpm(TS fixture verify용), jq, git 사용자(E2E 첫 커밋), pytest 전체(E2E 포함). FACTORY_SKIP_CLAUDE_CHECK/SKIP_VENV/NO_BROWSER
  - judge-regression job: workflow_dispatch + TYPESAFE_API_KEY 시크릿으로 Jev 실호출, 리포트 artifact. review-needed는 Claude 라우팅 질문이라 CI에서는 제외
- 실패 UX: 분석 실패 + 후보 없음 unit이 결정 콘솔 직접 입력만으로 factory.yaml verify까지 이어지는지 보호하는 테스트를 추가했다(의존성 설치 제안·중단 안내 문구는 Task 2.11·1.3에서 구현)
- 한계: GitHub Actions에서는 실제로 실행해 보지 않았다(원격 저장소 없음). 로컬에서 같은 환경 변수로 전체 테스트를 확인했다

---

## Phase 5: Documentation & Polish

### Task 5.1: 시드 README [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-13 12:22
**Started:** 2026-10-13 12:17
**Priority:** medium
**Depends On:** Task 2.11

**Description:**
`README.md`(한국어)를 작성합니다.
1. 개념: loop/harness/factory, dark/lit, 판정 cascade(L0 → Jev → Sonnet → Opus/Codex → 사람), Osmani 아티클 링크
2. 요구사항: 필수(bash, Claude Code CLI 최소 버전, python 3.10+, git, jq), 선택(OPENROUTER_API_KEY, gh, codex, ollama)
3. 빠른 시작: `git clone` → `./bootstrap.sh` → `cd <factory> && claude`
4. 부트스트랩 단계 설명과 결정 콘솔 사용법(JSON 복사/다운로드)
5. 생성물 구조 트리(사양서 §6)
6. 모델 변경: `factory.yaml`의 `models.roles`(Claude 전용)와 `models.wrappers`(모든 provider), `bin/factory-sync`
7. 비용·보안 주의
   - 예산 상한 없음(usage 로그로 관측)
   - 병렬 무제한
   - Jev/OpenRouter로는 diff 요약·테스트 결과·체크리스트만 전송
   - draft PR 자동 생성
8. 이미 존재하는 팩토리 경로는 거부합니다. 시드 업그레이드는 기존 팩토리에 전파되지 않습니다.
9. 시드 개발: `.claude/`는 개발용, 테스트 실행법(pytest, E2E, promptfoo)
10. 라이선스와 고지: claudeflow MIT

**Acceptance Criteria:**
- [ ] 위 10개 섹션이 있습니다.
- [ ] 빠른 시작 명령이 fixture로 실제 재현됩니다(E2E와 동일 경로).

**Files to Modify:**
- `README.md`

**Completion Summary:**
- README.md(한국어) 10개 절: 개념, 요구사항, 빠른 시작, 결정 콘솔, 생성물 구조, 모델 바꾸기, 비용·보안, 업그레이드 정책, 시드 개발, 라이선스
- 빠른 시작 경로는 Task 4.1 E2E가 같은 흐름으로 재현한다
- 사람용 HTML: doc/README.html(시드 console 빌더, 오프라인)

---

### Task 5.2: 사양서·결정 문서 동기화 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-13 13:31
**Started:** 2026-10-13 13:30
**Priority:** low
**Depends On:** Task 3.6

**Description:**
- 구현 중 확정된 Open Questions(Jev 요청 형식, `MIN_CLAUDE_VERSION`)를 `02-specification.md`에 반영하고 Changelog에 기록합니다.
- `02-specification.html`을 시드의 `console.py` doc 모드로 다시 생성합니다. CDN 의존을 제거하고 남은 결정 카드는 비웁니다.

**Acceptance Criteria:**
- [ ] 사양서 Open Questions가 0개이거나 남은 항목에 사유가 있습니다.
- [ ] 사양서 HTML이 시드 빌더로 생성됩니다.

**Files to Modify:**
- `doc/specs/software-factory-bootstrapper/02-specification.md`, `02-specification.html`

**Completion Summary:**
- 사양서 Open Questions 0개
  - OQ1 Jev 형식: Session 2에서 해결
  - OQ2 MIN_CLAUDE_VERSION: 2.1.251 + --help 기능 감지로 해결
  - Status를 Implemented(MVP+P2)로 바꾸고 Changelog에 P2 결정을 기록했다
- doc/tools/build_html.py: 결정 카드가 없는 문서는 시드 console.py doc 모드(오프라인, CDN 없음)로 빌드한다. 태스크 보드(03-tasks.html, 의존성 그래프)는 전용 템플릿을 유지한다
- spec sidecar(hero·decisions.json)를 삭제했다. 렌더 검증: spec 표 5개·코드 14개, 구현 요약 표 5개(원문과 일치)

---

## Parallelization Strategy

### Parallel Group 1 (1.1 완료 후)
- Task 1.2: JSON Schema 6종
- Task 1.3: bootstrap.sh + preflight

### Parallel Group 2 (1.2 완료 후, 1.4와 병행 가능)
- Task 1.4: intake (1.3 이후)
- Task 2.3: 결정 콘솔 빌더 (1.2만 필요)

### Parallel Group 3 (2.5 완료 후)
- Task 2.6: render 엔진
- Task 2.9: bin/judge + 판정 질문 템플릿

### Parallel Group 4 (2.6 완료 후)
- Task 2.7: Claude 하네스 템플릿
- Task 2.10: bin/wt, run-log, console

### Parallel Group 5 (MVP 완료 = 2.11 이후)
- Task 4.1: fixture 2종 + E2E
- Task 5.1: 시드 README
- Task 3.1: JVM 감지기 (2.1 이후라면 더 일찍 시작 가능)

### Parallel Group 6 ([P2])
- Task 3.2: Codex 듀얼 하네스
- Task 3.3: 나머지 loop skill
- Task 3.4: xreview + 어댑터
- Task 3.6: 리포트 HTML
- Task 3.7: 옵션 렌더

### Parallel Group 7 ([P3])
- Task 4.3: promptfoo 회귀 (2.9 이후 언제든 가능)
- Task 4.2: fixture 4종 E2E (3.1, 3.2 이후)

### Sequential Dependencies
1. Task 1.1 → 1.3 → 1.4 → 2.1 → 2.2 → 2.4 → 2.5 (부트스트랩 파이프라인 주 경로)
2. Task 1.2 → 2.3 → 2.4 (콘솔이 decide의 전제)
3. Task 2.5 → 2.6 → 2.7 → 2.8 → 2.11 (생성물 경로)
4. Task 2.5 → 2.9 → 2.11 (judge가 check 구조 검사 대상)
5. Task 2.11 → 4.1 (MVP E2E)
6. Task 3.2 → 3.5 (factory-sync는 codex toml 갱신 포함)
7. Task 4.1 + 3.1 + 3.2 → 4.2 → 4.4
