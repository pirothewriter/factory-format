# Tasks: 에이전트 검증 루프 개선 (Agentic Verification)

**Spec:** doc/specs/agentic-verification-loop/02-specification.md
**Created:** 2026-10-15 07:49
**Last Updated:** 2026-10-15 09:06
**Last Decompose:** 2026-10-15 07:49

> 마일스톤 태그
> - **[MVP]**: 사양서 Phase 1 (증거 기반 verify 핵심)
> - **[P2]**: 사양서 Phase 2 (oracle 확장과 학습)
> - **[P3]**: 사양서 Phase 3 (bootstrap 제안)
>
> 아래 Phase 1~5는 작업 성격(기반 → 핵심 → 확장 → 검증 → 문서)에 따른 분류입니다. 실행은 [MVP] → [P2] → [P3] 순서로 합니다.
>
> 모든 태스크에 공통으로 적용하는 완료 조건이 있습니다.
> - **실패할 수 있는 테스트를 먼저 씁니다.** 이번 사양의 원칙을 시드 개발에도 적용합니다. 새 테스트는 구현 없이 돌리면 실패해야 하고, 각 태스크의 Completion Summary에 그 확인 결과를 적습니다.
> - 기존 테스트 전체와 fixture E2E 4종이 계속 통과합니다.
> - 생성물 템플릿을 바꿨으면 Codex 미러가 같은지 확인하는 테스트도 통과합니다.
> - md 산출물을 바꾸면 HTML도 다시 생성합니다.

## Summary

| Status | Count |
|--------|-------|
| ⏳ Pending | 0 |
| 🔄 In Progress | 0 |
| ✅ Completed | 23 |
| **Total** | **23** |

---

## Phase 1: Foundation

### Task 1.1: factory 스키마·compose — verify 2단계, tests, run, verification [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 07:56
**Priority:** high
**Depends On:** none

**Description:**
사양서 §2를 구현합니다.
- `schemas/factory.schema.json`
  - `$defs.unit.verify`를 `{fast: cmdMap, gate: cmdMap}`으로 바꿉니다. cmdMap은 이름 패턴이 `^[a-z][a-z0-9_-]*$`이고 값이 문자열인 맵입니다.
  - `$defs.unit`에 `tests`(`globs`, `junit`, `property_tool`, `e2e_tool`)와 `run`(nullable: `start`, `health`, `stop`, `env`, `ready_timeout_s`)을 추가합니다.
  - 최상위에 `verification`을 추가합니다. 키는 §2.2의 `check_first`, `red_check`, `flaky.reruns|action`, `fast_budget_sec`, `fast_budget_alert_after`, `output.*`, `evidence_doc`, `lessons`, `differential`, `property`입니다.
- `compose.py`
  - 평면 verify(`build|test|lint|typecheck`)를 2단계로 정규화합니다. fast = `{lint, typecheck, test}`, gate = `{build, test}`입니다.
  - `verification` 기본값(D2~D12, OQ6), 스택별 `tests.globs` 기본값, `run: null`을 채웁니다.
- `validate_semantics` 규칙을 추가합니다.
  - fast에 명령이 하나 이상 있어야 합니다(DoD).
  - `check_first=required`인데 `fast.test`가 없으면 오류입니다.
- `tests/fixtures/samples/factory.yaml`과 fixture별 기대값을 새 형식으로 바꿉니다.

**Acceptance Criteria:**
- [ ] 평면 verify를 넣으면 2단계 출력이 나옵니다(단위 테스트).
- [ ] 2단계 입력은 그대로 통과합니다.
- [ ] `verification` 기본값이 사양서 §2.2·OQ6과 일치합니다.
- [ ] fast가 비었거나, check_first=required인데 `fast.test`가 없으면 각각 오류 메시지가 나옵니다.
- [ ] 스키마 위반 케이스(cmdMap 키 패턴, `flaky.action` enum)를 거부합니다.

**Files to Modify:**
- `schemas/factory.schema.json`, `lib/factory_bootstrap/compose.py`, `tests/fixtures/samples/factory.yaml`, `tests/unit/test_compose*.py`

**Completion Summary:**
schemas/factory.schema.json: cmdMap·verify{fast,gate}·tests·run(nullable)·verification(required). compose: tier_verify(평면·점표기·2단계 정규화, fast_test 템플릿+test_all 대체), commands_for, VERIFICATION_DEFAULTS, default_test_globs, 의미검증(fast 필수·check_first면 fast.test 필수). check.py DoD: verify_plan(fast→gate, 중복 제거, test_all 대체), budget_warnings(리포트 경고, STATUS 영향 없음). render: verify_permission_prefixes($ 변수 앞까지). CLAUDE.md·agent·verify·nightly·reports를 tier 형식으로. red 확인: test_verify_tiers.py 11건 중 10건이 구현 전 실패. 전체 243 passed

---

### Task 1.2: detectors — tests.globs·도구 감지·fast/gate 명령 템플릿·Maven -am [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:00
**Priority:** high
**Depends On:** 1.1

**Description:**
사양서 §2.1 표와 §9 감지를 구현합니다.
- **node**
  - vitest와 jest를 구분해 fast/gate 명령을 만듭니다(`vitest related $CHANGED_FILES --run`, `jest --findRelatedTests $CHANGED_FILES`).
  - 기본 globs는 `**/*.test.*`, `**/*.spec.*`, `**/__tests__/**`입니다.
  - 의존성에서 `fast-check`, `@playwright/test`, `cypress`를 감지합니다.
  - junit reporter 설정이 있으면 그 경로를 씁니다.
- **python**
  - fast = `python3 -m pytest -q -x $CHANGED_TESTS`, gate = `python3 -m pytest -q`입니다.
  - 기본 globs는 `tests/**`, `**/test_*.py`, `**/*_test.py`입니다.
  - `hypothesis`를 감지합니다.
- **jvm**
  - Gradle: fast = `:<proj>:test`, gate = `:<proj>:check`입니다.
  - Maven: `-pl <mod> -am`을 넣어 기존 Known Issue를 수정합니다.
  - 기본 globs는 `src/test/**`입니다.
  - `net.jqwik`와 `kotest-property`를 감지합니다.
- `$CHANGED_FILES`/`$CHANGED_TESTS`가 빈 경우의 대체 명령 `fast.test_all`을 같이 제안합니다.
- check.py의 placeholder 검사에서 `$CHANGED_FILES`/`$CHANGED_TESTS`가 오탐되지 않는지 확인합니다.

**Acceptance Criteria:**
- [ ] fixture 레포 5종 각각에서 기대한 fast/gate/globs/도구가 나옵니다(단위 테스트).
- [ ] Maven 멀티 모듈 fixture의 명령에 `-am`이 들어갑니다.
- [ ] placeholder 검사가 `$CHANGED_FILES`를 오류로 보지 않습니다.

**Files to Modify:**
- `lib/factory_bootstrap/detectors/{node,python,jvm,__init__}.py`, `lib/factory_bootstrap/check.py`, `tests/unit/test_detectors*.py`, `tests/fixtures/repos/*` (필요 시 의존성 표기 추가)

**Completion Summary:**
detectors: stack.tests{globs, fast_test, property_tool, e2e_tool}. node: vitest/jest 감지 시 related 명령(pm별 실행기), fast-check·playwright·cypress(설정 파일 포함). python: pytest -q -x $CHANGED_TESTS, hypothesis·pytest-playwright. jvm: jqwik·kotest-property, src/test/**. Maven 하위 모듈 -am(+surefire.failIfNoSpecifiedTests=false). manifest 스키마 stack.tests. junit 경로 자동 감지는 하지 않음(설정 다양 — factory.yaml에서 수동). red 확인: 신규 11건 구현 전 전부 실패. 전체 257 passed

---

### Task 1.3: 증거 스키마와 bin/evidence 기반(init·add-judgment) [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:03
**Priority:** high
**Depends On:** 1.1

**Description:**
사양서 §4·§5의 기반을 만듭니다.
- `templates/factory/.factory/schemas/evidence.schema.json`을 신설합니다. 필드는 §4 예시를 따릅니다: check, criteria, attempts[], judgments[], e2e[], differential.
- `templates/factory/bin/evidence`를 신설합니다. 다른 bin 스크립트와 같은 방식으로 venv re-exec하고 argparse 하위 명령을 둡니다.
  - **`init <slug> <task>`**
    - `doc/specs/<slug>/03-tasks.md`에서 task 블록을 찾습니다.
    - `**Check:**`를 파싱합니다. 형식은 `<kind>: <ref>`, `n/a — 사유`, `refactor — 사유` 중 하나입니다.
    - `**Criteria→Check:**` 표 또는 Acceptance Criteria 체크박스를 파싱합니다.
    - 결과를 `logs/evidence/<slug>/<task>.json`에 씁니다. 파일이 이미 있으면 check와 criteria만 갱신하고 attempts는 보존합니다.
  - **`add-judgment <slug> <task> '<json>'`**: judgments에 append하고 스키마로 검증합니다.
- 공통 저장 함수(원자적 쓰기, 스키마 검증)는 `.factory/lib/factory_bootstrap/evidence.py`에 둡니다. `bin/verify`와 공유합니다.
- 파일 경로는 slug·task 패턴으로 검증해 경로 탈출을 막습니다.

**Acceptance Criteria:**
- [ ] 세 가지 Check 형식과 Check 누락이 각각 의도대로 파싱됩니다. 누락이면 `check.kind = missing`입니다.
- [ ] init을 다시 실행해도 attempts가 보존됩니다.
- [ ] 스키마를 위반하는 judgment는 종료 코드 2로 거부됩니다.
- [ ] `../` 같은 slug·task는 거부됩니다.

**Files to Modify:**
- `templates/factory/bin/evidence` (신규), `templates/factory/.factory/schemas/evidence.schema.json` (신규), `lib/factory_bootstrap/evidence.py` (신규, 런타임 설치 대상), `lib/factory_bootstrap/render.py` (install_runtime 목록), `tests/unit/test_evidence_init.py`

**Completion Summary:**
schemas/evidence.schema.json(시드 schemas/ — install_runtime이 .factory/schemas로 복사하므로 사양의 templates 경로 대신 여기 둠): check·criteria·attempts(command·red·red_check·flaky·budget)·judgments·e2e·differential. lib/factory_bootstrap/evidence.py(런타임 모듈): evidence_path(slug·key 검증·탈출 방지), parse_task(Check 3형식+missing, Criteria→Check 표 우선·체크박스 폴백), load/save(스키마 검증+원자적 쓰기), init(attempts 보존), add_judgment, append_attempt. bin/evidence init·add-judgment(종료 코드 0/2, venv re-exec). red 확인: 테스트 수집 단계에서 import 실패. 전체 264 passed

---

## Phase 2: Core Implementation

### Task 2.1: bin/verify — 실행·요약·고정 환경·flaky·expect red·예산·증거 기록 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:09
**Priority:** high
**Depends On:** 1.1, 1.3

**Description:**
사양서 §3의 1~6, 8~10을 구현합니다. red-check는 Task 2.2에서 합니다.
- **경로 준비**
  - 인터페이스: `bin/verify <unit> <slug> --tier fast|gate [--task X.Y] [--expect red|green] [--only name]`
  - `bin/wt` 상태에서 작업 경로와 `base_sha`를 얻습니다.
  - `CHANGED_FILES`는 diff 결과와 untracked 파일, `CHANGED_TESTS`는 그중 `tests.globs`에 맞는 파일입니다.
- **명령 실행**
  - 기존 환경을 보존하면서 고정 환경변수를 덮어씁니다: `CI`, `TZ`, `LANG`, `PYTHONHASHSEED`, `FACTORY_SEED`, `NO_COLOR`, `FORCE_COLOR`.
  - process group으로 실행합니다. 타임아웃(fast 300초, gate 1800초)이 지나면 killpg합니다. 기존 `run_cmd`를 재사용합니다.
  - 변수가 비어 있으면 `fast.test_all`을 쓰고, 없으면 변수만 제거해 실행합니다.
- **출력 요약**
  - `tests.junit`이 있으면 JUnit XML을 파싱합니다. 없으면 휴리스틱 패턴으로 실패 줄과 그 뒤 3줄을 뽑습니다.
  - 실패 하나당 40줄, 명령 하나당 4KB로 자릅니다.
  - 자르기 전에 비밀 값을 마스킹합니다(`*_KEY=`, `*_TOKEN=`, `Bearer …`).
- **flaky 판별**: 실패한 명령만 `reruns`회 재실행합니다. 한 번이라도 통과하면 status는 `flaky`입니다.
- **red 기대 실행**: `--expect red`는 `fast.test`만 실행합니다. 실패하면 `red: ok`, 통과하면 `unexpected-pass`이고 종료 코드는 1입니다.
- **시간 예산(OQ6)**
  - fast 총 시간이 `fast_budget_sec`를 넘으면 `budget_exceeded`로 표시합니다.
  - unit별 연속 초과 횟수를 `logs/evidence/_budget.json`에 기록합니다. 예산 안으로 들어오면 0으로 되돌립니다.
  - 연속 횟수가 `fast_budget_alert_after`에 닿으면 stdout에 `🛑 BUDGET_ALERT` 줄을 출력하고 run-log `escalation`을 남깁니다.
- **기록과 종료 코드**
  - attempt를 증거 JSON에 append합니다(Task 1.3의 저장 함수).
  - stdout에는 짧은 표를 출력합니다.
  - 종료 코드는 0/1/5/2/4입니다.

**Acceptance Criteria:**
- [ ] 가짜 명령 fixture로 pass, fail, timeout, flaky를 판별합니다. flaky는 카운터 파일로 1회째 실패, 2회째 통과하게 만듭니다.
- [ ] `reruns: 0`이면 flaky 케이스가 fail이 됩니다. 판별 로직이 실제로 작동한다는 증거입니다.
- [ ] JUnit XML과 휴리스틱 모두 실패 이름과 메시지를 뽑습니다. 출력 상한을 지키고, 비밀 값이 마스킹됩니다.
- [ ] 고정 환경변수가 하위 프로세스에 전달됩니다.
- [ ] `$CHANGED_FILES`가 빈 경로에서 `fast.test_all`을 우선 사용합니다.
- [ ] 연속 2회 초과하면 알림 줄이 나오고, 예산 안이면 카운터가 0이 됩니다.
- [ ] `--expect red`에서 통과하면 종료 코드 1이 나옵니다.

**Files to Modify:**
- `templates/factory/bin/verify` (신규), `lib/factory_bootstrap/verify_runtime.py` (신규, 런타임 설치 대상), `lib/factory_bootstrap/check.py` (run_cmd 공유), `tests/unit/test_verify_runner.py`, `tests/integration/test_verify_cli.py`

**Completion Summary:**
lib/factory_bootstrap/verify_runtime.py + bin/verify. worktree는 .worktrees/index.json에서 해석(--workdir/--base로 직접 지정 가능). 고정 환경(CI·TZ·LANG·LC_ALL·PYTHONHASHSEED·NO_COLOR·FORCE_COLOR·FACTORY_SEED), CHANGED_FILES/CHANGED_TESTS 주입, 변수별로 비면 test_all 대체(compose.commands_for를 변수별 dict 지원으로 확장). 실패 요약: JUnit 우선·휴리스틱(실패 신호 줄+3줄, 줄·바이트 상한), 비밀 마스킹, 실패 테스트 이름 추출(pytest·vitest/jest·gradle·surefire). flaky=코드 변경 없이 재실행 통과(종료 5), 격리 목록 open 테스트만 실패하면 quarantined. --expect red(fast.test만, 재실행 없음). 예산: _budget.json 연속 카운터, 2회 연속이면 BUDGET_ALERT+run-log escalation. 증거 append, run-log verify. check.run_cmd에 env 인자·전체 output(256KB) 추가. 절차 메모: 이 태스크는 구현을 먼저 쓰고 테스트를 뒤에 써서, 대신 변이 3종(마스킹 제거·flaky→pass·TZ 제거)으로 테스트가 실제로 실패하는지 확인함. 전체 283 passed

---

### Task 2.2: red-check — 구현만 되돌린 임시 사본에서 새 테스트 실행 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:12
**Priority:** high
**Depends On:** 2.1

**Description:**
사양서 §3-7을 구현합니다(OQ1, OQ7 반영).
- `bin/verify ... --red-check`
  1. 변경 파일을 테스트 파일과 구현 파일로 나눕니다. **대상은 이번 task에서 변경·추가된 테스트 파일만**입니다.
  2. 테스트 파일이 없으면 `no-tests`입니다.
  3. inline 테스트 스택이거나 같은 파일에 테스트와 구현이 섞여 있으면 `unsupported`입니다. 판별 기준은 Rust `#[cfg(test)]`, Python doctest(`>>>`가 있는 변경 함수), 구현과 테스트 양쪽 glob에 걸린 파일입니다.
  4. 임시 사본을 준비합니다.
     - `git worktree add --detach <factory>/.worktrees/.redcheck-<rand> HEAD`로 만듭니다.
     - 수정된 구현 파일은 `git checkout <base_sha> -- …`로 되돌리고, 새로 추가된 구현 파일은 삭제합니다.
     - `node_modules`, `.venv`, `build`, `.gradle`은 원본을 symlink로 연결합니다.
  5. `CHANGED_FILES`/`CHANGED_TESTS`에 테스트 파일만 넣고 `fast.test`를 실행합니다.
     - 실패하면 `ok`입니다. 실패 종류(assertion, compile, other)를 분류해 기록합니다.
     - 통과하면 `non-discriminating`입니다.
  6. try/finally와 signal trap으로 `git worktree remove --force`와 `prune`을 보장합니다. 사본 경로는 팩토리 안에 있어야 합니다.
- Check의 kind가 `refactor`나 `n/a`이면 `exempt`입니다. `bin/evidence init`이 만든 증거 파일에서 kind를 읽습니다.
- 결과는 attempt의 `red_check` 필드에 기록합니다.

**Acceptance Criteria:**
- [ ] 임시 git 레포 fixture로 다음 결과가 나옵니다.
  - 구별하는 테스트 → ok(assertion)
  - 항상 통과하는 테스트 → non-discriminating
  - 테스트 변경 없음 → no-tests
  - 새 구현 파일만 추가 → ok(compile)
  - refactor → exempt
  - 같은 파일 혼재 → unsupported
- [ ] 실행 중 예외가 나도 임시 worktree가 남지 않습니다(`git worktree list`로 확인).
- [ ] 사본 경로가 팩토리 밖으로 나가면 거부합니다.
- [ ] 기존 테스트 파일은 red-check 실행 대상에 들어가지 않습니다(OQ7).

**Files to Modify:**
- `lib/factory_bootstrap/verify_runtime.py`, `templates/factory/bin/verify`, `tests/integration/test_red_check.py`

**Completion Summary:**
lib/factory_bootstrap/red_check.py. 사본 = <factory>/.worktrees/.redcheck-<rand>에 base 커밋으로 detach worktree를 만들고 이번 task의 테스트 파일만 현재 상태로 복사(구현은 base 그대로, 새 구현 파일은 없음 — 커밋 안 된 변경도 정확히 반영). 의존성 디렉토리 symlink(모노레포는 루트도). CHANGED_TESTS=이번 task 테스트만(OQ7). 결과: ok(assertion|compile|other)/non-discriminating/no-tests/unsupported(doctest·Rust inline, OQ1)/exempt(refactor·n/a)/error(base 없음·타임아웃). finally로 worktree remove+prune, 팩토리 밖 경로 거부. bin/verify --red-check가 증거의 check 종류를 읽어 실행. red 확인: 신규 11건 구현 전 전부 실패

---

### Task 2.3: bin/evidence check — 결정적 task-done 판정 (L0') [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:14
**Priority:** high
**Depends On:** 1.3, 2.1, 2.2

**Description:**
사양서 §5의 판정 표를 순서대로 구현합니다.
- **판정 대상**: 마지막 `expect=green` 시도입니다.
- **판정 행**
  - fail → 1
  - flaky만 → 5
  - check-first 위반(red 기록 없음) → 1
  - red_check가 non-discriminating이나 no-tests → 1
  - unsupported → 3, 출력에 `L2_REQUIRED: reviewer-q1` 표시(OQ1)
  - refactor인데 base green 기록 없음 → 3
  - n/a → 3, 출력에 `L1: task-done` 표시
  - 그 밖 → 0, 출력에 `L1: criteria-coverage, scope-drift` 표시
  - `check.kind = missing`이고 `check_first=required`이면 → 1
- **격리 처리**: 격리 목록의 open 테스트만 실패한 경우는 `quarantined`로 보고 fail로 치지 않습니다(§7-7).
- **출력과 기록**
  - 결과를 사람이 읽을 한 줄과 JSON(`--json`)으로 출력합니다.
  - `bin/run-log verify '{…"level":"L0\'"}'`로 기록합니다.

**Acceptance Criteria:**
- [ ] 판정 표의 모든 행을 표 기반 매개변수화 테스트로 확인합니다. 행 순서를 바꾸면 실패하는 케이스도 넣습니다.
- [ ] quarantined 실패가 fail로 처리되지 않습니다.
- [ ] 모델·네트워크 호출이 없습니다. 네트워크를 막은 상태에서 테스트합니다.

**Files to Modify:**
- `templates/factory/bin/evidence`, `lib/factory_bootstrap/evidence.py`, `tests/unit/test_evidence_check.py`

**Completion Summary:**
evidence.decide(): 마지막 fast green 기준 판정 표 — 기록 없음·fail/timeout(1) → flaky(5) → Check 누락(required면 1) → n/a(3, L1 task-done) → refactor(기준선 green=변경 없는 fast 통과 기록 있으면 0+L1 scope-drift, 없으면 3) → red 기록 없음(1) → red-check unsupported(3, L2_REQUIRED: reviewer-q1) → red-check 없음/≠ok(1) → 0(L1 criteria-coverage, scope-drift). quarantined 실패는 제외하고 사유에 표시. advisory·red_check=false 설정 반영. bin/evidence check [--json]: judgments에 L0' 기록, run-log verify. 네트워크 차단(sitecustomize) 상태로 CLI 테스트. red 확인: 신규 19건 구현 전 전부 실패

---

### Task 2.4: bin/evidence render — 05-evidence.md·HTML과 PR 요약 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:17
**Priority:** medium
**Depends On:** 2.3

**Description:**
사양서 §1·§13(pr)·D7을 구현합니다.
- **`render <slug>`**: `doc/specs/<slug>/05-evidence.md`를 생성하고 `bin/console --mode doc`으로 HTML을 만듭니다. 문서 구성은 다음과 같습니다.
  - task별 요약 표: check, red→green, red-check, fast 시간, 판정 단계, flaky
  - unit별 gate 결과
  - 격리 목록 변화
  - 고정된 교훈. Task 3.3 이후 채워지며, 그 전에는 "없음"으로 표시합니다.
  - 실패 요약 발췌
- **`render <slug> --task X.Y --brief`**: 리뷰 dispatch(§12)용 짧은 증거 요약을 stdout에 출력합니다.
- **`render <slug> --pr-body`**: PR 본문용 markdown 요약 표와 팩토리 경로 안내를 출력합니다.
- 생성된 md와 HTML 모두 placeholder 검사와 `</script` guard를 통과해야 합니다.

**Acceptance Criteria:**
- [ ] 증거 fixture(통과·실패·flaky 혼합)에서 기대한 표가 나옵니다(스냅샷 테스트).
- [ ] `--brief` 출력에 engineer 서술 필드가 들어가지 않습니다.
- [ ] HTML이 오프라인에서 열립니다. 외부 리소스가 0개입니다.

**Files to Modify:**
- `templates/factory/bin/evidence`, `lib/factory_bootstrap/evidence.py`, `lib/factory_bootstrap/reports.py`, `tests/unit/test_evidence_render.py`

**Completion Summary:**
evidence.render_md/render/brief/pr_body + bin/evidence render [--task --brief | --pr-body]. 05-evidence: task별 요약(Check·red→green·red-check·fast 시간·최고 판정 단계·flaky), unit gate 표, 격리 open, 고정된 교훈(run-log lesson — 3.3 전엔 없음), 실패 발췌(코드 펜스). 데이터 텍스트는 _cell로 {{·|·줄바꿈 무력화하고 인라인 코드로 감싸 placeholder 검사 통과. HTML은 console doc 모드(오프라인, </script guard). brief는 기준→check·증거·변경 파일·L0'/L1 판정만. red 확인: 4건 구현 전 실패

---

### Task 2.5: 격리 — quarantine add/list/resolve/propose-skip, doc/quarantine.md [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:20
**Priority:** medium
**Depends On:** 2.1

**Description:**
사양서 §7을 구현합니다(OQ3 반영).
- **`quarantine add`**: `doc/quarantine.md` 표에 행을 추가합니다. id는 `Q-YYYYMMDD-n`이고, 열은 테스트·unit·발견일·slug/task·증거·상태입니다.
- **`list`**: `--open` 필터를 지원합니다.
- **`resolve <id> --fixed|--accepted [--note]`**: 상태를 갱신합니다.
- **`propose-skip <id>`**: 스택별 skip 패치를 **제안 diff**로 만들어 `logs/evidence/<slug>/quarantine-<id>.patch`에 저장하고, 경로를 출력합니다. 적용하지는 않습니다.
  - vitest/jest: `it(`/`test(` → `.skip(`
  - pytest: `@pytest.mark.skip(reason=…)`
  - JUnit 5: `@Disabled`
  - Kotest: `xtest`
  - 테스트 위치를 특정하지 못하면 수동 안내 문구를 출력하고 종료 코드 3으로 끝냅니다.
- 템플릿 `doc/quarantine.md`를 추가합니다. 빈 상태 문장을 넣어 placeholder 검사를 통과하게 합니다.

**Acceptance Criteria:**
- [ ] add → list → resolve 상태 전이가 동작합니다.
- [ ] propose-skip이 스택 4종 fixture 파일에 `git apply --check`로 적용 가능한 diff를 만듭니다.
- [ ] 패치를 만들어도 대상 파일은 바뀌지 않습니다.
- [ ] 위치를 특정할 수 없으면 종료 코드 3과 안내가 나옵니다.

**Files to Modify:**
- `templates/factory/bin/evidence`, `lib/factory_bootstrap/evidence.py`, `templates/factory/doc/quarantine.md` (신규), `tests/unit/test_quarantine.py`

**Completion Summary:**
templates/factory/doc/quarantine.md(처리 절차 + 빈 상태 문장). evidence: quarantine_add(Q-YYYYMMDD-n, open 중복은 기존 id), resolve(fixed|accepted), _write_quarantine(빈 상태 문장 토글), propose_skip: pytest(@pytest.mark.skip + import 보강), vitest/jest(it|test → .skip + 주석), JUnit5(@Disabled + import), Kotest(xtest) — difflib 제안 diff를 logs/evidence/<slug>/quarantine-<id>.patch에 저장, 대상 파일 미변경, 위치 불명이면 종료 3. bin/evidence quarantine add(run-log escalation 기록)/list/resolve/propose-skip(--workdir 또는 wt). red 확인: 7건 구현 전 실패

---

### Task 2.6: 판정 질문 — criteria-coverage 신설, intake-type migration, task-done 범위 축소 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 07:57
**Priority:** high
**Depends On:** none

**Description:**
사양서 §6을 구현합니다.
- **`templates/factory/prompts/judge/criteria-coverage.md`** (yesno, pass_on: yes)
  - state 키: `criteria`, `checks`, `test_names`, `diff_summary`
  - unclear 기준을 명시합니다.
- **`intake-type.md`**: options에 `migration`을 추가하고 설명을 넣습니다.
- **`task-done.md`**: 머리말에 "Check가 n/a인 task에서만 사용"을 명시합니다.
- **`compose.JUDGE_ROUTES` 기본값**: `criteria-coverage`의 Jev route를 기본으로 둡니다. 확정은 Task 4.2에서 합니다.
- `bin/judge`가 새 질문 파일을 인식하는지 확인합니다. 질문 목록이 하드코딩된 곳이 있으면 고칩니다.

**Acceptance Criteria:**
- [ ] 새 프롬프트를 렌더하면 placeholder 0개입니다.
- [ ] `bin/judge --question prompts/judge/criteria-coverage.md`가 typesafe 요청을 `choice{yes,no,unclear}`로 만듭니다(단위 테스트, 네트워크 mock).
- [ ] intake-type 요청 선택지에 migration이 들어 있습니다.

**Files to Modify:**
- `templates/factory/prompts/judge/{criteria-coverage(신규),intake-type,task-done}.md`, `lib/factory_bootstrap/compose.py`, `tests/unit/test_judge*.py`

**Completion Summary:**
prompts/judge/criteria-coverage.md 신설(yesno, pass_on yes, state: criteria·checks·test_names·diff_summary, unclear 기준). intake-type에 migration(+refactor와 경계 문구), intake skill 유형 목록 갱신. task-done은 n/a check 전용 명시. bin/judge는 front matter 기반이라 하드코딩 수정 불필요. routes 기본값 확정은 4.2로(기본=Jev). red 확인: 새 테스트 3건이 구현 전 실패

---

### Task 2.7: 생성물 skill·rule·문서 갱신 (decompose·execute·verify·pr·cascade·리뷰 계약) [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:25
**Priority:** high
**Depends On:** 2.1, 2.2, 2.3, 2.4, 2.5, 2.6

**Description:**
사양서 §1·§7·§12·§13 표의 MVP 행을 반영합니다.
- **`plan-decompose`**
  - task 형식에 `**Check:**`, `**Criteria→Check:**` 표, `**Property:**`(선택, 3.1에서 확장)를 추가합니다.
  - check_first=required이면 Check 누락 task를 만들지 않습니다.
  - n/a와 refactor는 사유를 필수로 적습니다.
- **`plan-spec`**: Testing Strategy에 check 종류를 지정합니다.
- **`execute`**
  - dispatch 계약: ① check 작성 → `bin/verify --expect red` → ② 구현 → `bin/verify --tier fast`
  - task 시작 시 `bin/evidence init`을 실행합니다.
  - execute 종료 시 unit별로 `bin/verify --tier gate`를 실행합니다(OQ2).
- **`verify`**: 다음 순서로 다시 씁니다.
  1. L0: `bin/verify --tier fast --red-check`
  2. L0': `bin/evidence check`
  3. L1: 출력이 지시한 질문만 실행합니다. 결과는 `add-judgment`로 기록합니다.
  4. L2: 리뷰 계약을 따르고, unsupported이면 질문 1이 필수입니다.
  5. L3·사람
  - flaky 분기: 격리 → `⛔ blocked (flaky)` → 사람에게 3지선다 질문. (b)를 고르면 `propose-skip`이 만든 diff를 보여주고 🚧 승인을 받습니다.
  - `BUDGET_ALERT` 줄이 보이면 사람에게 알리되, 진행은 계속합니다.
  - 마지막에 `bin/evidence render`를 실행합니다.
- **`pr`**
  - gate 증거가 없거나 실패면 PR 생성을 거부합니다.
  - 본문에는 `bin/evidence render --pr-body` 출력을 넣습니다.
- **`intake`**: migration으로 분류하면 spec에 differential 요구를 표시합니다(skill 본체는 3.2).
- **`rules/judge-cascade.md.j2`·`rules/loops.md.j2`**
  - L0'와 재실행 금지 규칙을 넣습니다.
  - criteria-coverage와 라우팅 표를 넣습니다.
- **`doc/dispatch-contract.md`**
  - "리뷰 dispatch" 절을 신설합니다. 입력은 기준, `--brief`, diff로 제한하고, 서술은 금지하며, 질문 3개를 둡니다.
  - `_macros/agent.j2`의 reviewer·senior-reviewer에도 같은 질문을 반영합니다.
- **`doc/standards/testing.md`**를 신설합니다. 사양서 §13 표 내용을 담습니다.
- `.claude/settings.json.j2`의 permissions에 `bin/verify`·`bin/evidence`를 허용합니다.
- Codex 미러(`.agents/skills`, `.codex/agents`)에도 반영합니다.

**Acceptance Criteria:**
- [ ] fixture 4종으로 렌더하면 placeholder 0개이고 구조 검사를 통과합니다.
- [ ] verify skill 본문에 L0 → L0' → L1 → L2 → L3 순서와 종료 코드 분기가 모두 있습니다(문자열 검사 테스트).
- [ ] Claude와 Codex의 지시 본문이 같습니다(기존 동일성 테스트).
- [ ] settings 권한에 `bin/verify`·`bin/evidence`가 있고, 그 밖에 넓어진 권한이 없습니다(기존 권한 테스트 갱신).

**Files to Modify:**
- `templates/factory/.claude/skills/{plan-decompose,plan-spec,execute,verify,pr,intake}/…`, `templates/factory/.claude/rules/{judge-cascade,loops}.md.j2`, `templates/factory/doc/dispatch-contract.md`, `templates/factory/doc/standards/testing.md` (신규), `templates/factory/_macros/agent.j2`, `templates/factory/.claude/settings.json.j2`, `tests/unit/test_render*.py`

**Completion Summary:**
plan-decompose(check-first 원칙, **Check:**·**Criteria→Check:** 형식, n/a·refactor 사유), spec-create·plan-spec(Testing Strategy에 check 종류, migration이면 ## Differential), execute(evidence init, dispatch 완료 조건에 check-first 순서, 6절 gate tier + evidence render), verify(L0 --red-check → L0' evidence check → L1(지정 질문만·add-judgment) → L2 리뷰 계약 → L3, flaky 격리·3지선다·propose-skip 🚧, BUDGET_ALERT, 통과 시 render), pr(gate 증거 head 일치·open 격리 없을 때만, --pr-body), intake(검증 방식 줄), judge-cascade 재작성(L0', 원칙, 종료 코드 표, L1 질문, 리뷰), loops 그래프, dispatch-contract 리뷰 dispatch 절, agent 매크로(engineer check-first·flaky, reviewer 질문 3개·설명 요구 금지), doc/standards/testing.md 신설, settings에 bin/verify·bin/evidence. Codex 미러는 같은 템플릿에서 생성(동일성 테스트 통과). red 확인: 변경을 stash하면 신규 7건 중 6건 실패(나머지 1건은 새 파일이 untracked라 stash되지 않은 것). 전체 331 passed

---

### Task 2.8: 시드 측 — 결정 콘솔 verify 카드, DoD fast+gate, 런타임 설치, 개요 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:29
**Priority:** high
**Depends On:** 1.2, 2.1, 2.7

**Description:**
사양서 §14를 구현합니다.
- **`decide.py`**
  - verify 카드를 unit별 fast/gate 2열로 표시합니다.
  - 직접 입력은 `fast: lint=…, test=…; gate: build=…` 형식입니다. `parse_verify_text`를 확장하고, 기존 평면 입력도 받습니다.
- **`check.py` DoD**
  - fast와 gate를 차례로 실행합니다. fast 시간이 예산을 넘으면 STATUS에 경고를 남기되 실패로 보지 않습니다.
  - `$CHANGED_FILES`가 빈 상태의 실행 경로를 검증합니다.
  - 새 구조를 검사합니다: `bin/verify`, `bin/evidence`, `doc/quarantine.md`, `doc/standards/testing.md`, evidence 스키마.
- **`render.py`**: install_runtime 목록에 `evidence.py`, `verify_runtime.py`, evidence 스키마를 추가합니다.
- **`reports.overview_md`**: verify tier, 예산, check_first를 표시합니다.

**Acceptance Criteria:**
- [ ] 결정 콘솔 데이터에 fast/gate가 분리되어 있습니다.
- [ ] 직접 입력 파싱 케이스(2단계·평면·잘못된 형식)가 통과합니다.
- [ ] DoD가 fast와 gate를 실행하고, 예산 초과 시 STATUS에 경고 줄을 남깁니다.
- [ ] 생성된 팩토리에서 `bin/verify --help`와 `bin/evidence --help`가 venv로 동작합니다.

**Files to Modify:**
- `lib/factory_bootstrap/{decide,compose,check,render,reports}.py`, `console/console-template.html` (필요 시), `tests/unit/test_decide*.py`, `tests/unit/test_check*.py`

**Completion Summary:**
decide: verify 카드 선택지 값=2단계(감지 힌트 fast_test 반영), 설명·입력 안내를 fast/gate로. compose: parse_verify_text가 'fast: lint=…, test=…; gate: …' 블록 형식 지원(쉼표는 다음 이름= 앞에서만 분리), merge_verify(선택지 위 직접 입력 덮어쓰기 — 점 표기는 해당 tier, 평면 test는 fast·gate 모두 대체하고 test_all 제거). check: VERIFICATION_FILES 5종 누락 시 구조 오류. reports.overview_md에 검증 루프 절(check-first·red-check·flaky·fast 예산·판정 순서). 런타임 설치는 1.3·2.1·2.2에서 이미 반영 — bin/verify·bin/evidence --help 동작 확인. DoD fast→gate·예산 경고는 1.1에서 구현. red 확인: 신규 8건 중 6건 구현 전 실패(평면 파싱·--help는 기존 동작). 전체 339 passed

---

## Phase 3: Extended Scope

### Task 3.1: property 테스트 제안 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:44
**Priority:** medium
**Depends On:** 1.2, 2.7

**Description:**
사양서 §9 property(D9)를 구현합니다.
- **`plan-decompose` 규칙**
  - 대상이 순수 함수(파서·포매터·계산·직렬화)이거나 risk_paths 안의 계산 로직이면 `**Property:**`를 평문으로 제안합니다.
  - property 유형은 round-trip, invariant, idempotency, equivalence 중에서 고르고 각 예시를 둡니다.
  - Check kind로 `property`를 쓸 수 있습니다.
- **property 도구가 없을 때**: `tests.property_tool`이 없으면 "개발 의존성 추가" 선행 task를 제안합니다. 스택별 권장 도구는 fast-check, hypothesis, jqwik입니다.
- **execute 계약**: shrink된 최소 실패 사례를 예시 기반 회귀 테스트로 추가 저장합니다.
- **`doc/standards/testing.md`**: property 작성법 절을 추가합니다. 평문으로 먼저 쓰고, 작은 순수 함수부터 시작합니다.

**Acceptance Criteria:**
- [ ] `property_tool` 유무에 따라 decompose 지시문이 다르게 렌더됩니다(렌더 테스트).
- [ ] 템플릿 4종이 placeholder 0개입니다.

**Files to Modify:**
- `templates/factory/.claude/skills/{plan-decompose,execute}/…`, `templates/factory/doc/standards/testing.md`, `tests/unit/test_render*.py`

**Completion Summary:**
plan-decompose를 SKILL.md.j2로 전환: verification.property != off일 때 '### Property' 절(대상·평문 4유형·Check kind property), required_risk면 risk_paths 계산 로직에 property 필수, unit별 감지 도구 목록과 도구 없는 unit의 권장 도구(TS fast-check·Python hypothesis·JVM jqwik)+의존성 추가 선행 task. task 형식에 **Property:** 줄. engineer 정의·dispatch 계약에 최소 실패 사례를 예시 회귀 테스트로 저장. testing.md property 절은 2.7에서 작성. red 확인: 4건 중 3건 구현 전 실패(off 모드는 기존과 같음)

---

### Task 3.2: differential — migration intake → spec 절·skill·gate 단계 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:47
**Priority:** medium
**Depends On:** 2.6, 2.7

**Description:**
사양서 §9 differential(D10)을 구현합니다.
- **`plan-spec`**: Type이 migration이면 `## Differential` 절이 필수입니다. 절에는 oracle, 입력 원천, 정규화 규칙, 승인 차이 목록 경로, 옛 시스템 제거 task가 들어갑니다.
- **`skills/differential/SKILL.md.j2`** (`verification.differential != off`일 때 렌더)
  - 두 시스템에 같은 입력을 실행합니다.
  - 결과를 정규화한 뒤 비교합니다.
  - 불일치를 증거의 `differential`에 기록합니다. `bin/evidence add-differential` 하위 명령을 추가합니다.
  - `doc/specs/<slug>/differential.md`에는 승인 차이를 사유와 함께 적고, 사유가 없으면 거부합니다.
- **gate 단계**: 해당 slug의 gate에 differential 단계를 넣습니다(execute 종료 지시문). 승인되지 않은 불일치가 있으면 gate fail입니다.
- **판정**: `bin/evidence check`/`render`가 differential 필드를 반영합니다.

**Acceptance Criteria:**
- [ ] `differential: off`면 skill이 렌더되지 않고, `auto`면 렌더됩니다.
- [ ] 사유 없는 승인 차이는 `add-differential`이 거부합니다.
- [ ] 승인되지 않은 불일치가 있으면 render에서 gate가 fail로 표시됩니다.

**Files to Modify:**
- `templates/factory/.claude/skills/{plan-spec,execute,differential(신규)}/…`, `templates/factory/bin/evidence`, `lib/factory_bootstrap/{evidence,render,check}.py`, `tests/unit/test_differential.py`

**Completion Summary:**
skills/differential/SKILL.md.j2(when: differential != off): oracle·입력 원천·정규화·하네스 JSON 형식·record·불일치 처리(버그=check-first 수정 / 의도=사용자 확인 후 approve)·옛 시스템 제거 task. evidence: differential_approve(사유·입력 필수, doc/specs/<slug>/differential.md), differential_record(승인 대조 → <unit>-gate.json differential{total,mismatches,approved,unapproved,ref}), gate_status가 미승인 불일치를 gate 실패로 반영(05-evidence 표·PR 요약). CLI는 사양의 add-differential 대신 'differential approve|record' 두 하위 명령으로 구현(승인과 기록을 분리). execute gate·pr 전제에 differential 반영. plan-spec ## Differential은 2.7에서 반영. red 확인: 5건 중 4건 구현 전 실패(off 미렌더는 기존과 같음)

---

### Task 3.3: 교훈 고정 — feedback-resolve·doc/lessons.md·run-log lesson [P2]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:49
**Priority:** medium
**Depends On:** 2.4, 2.7

**Description:**
사양서 §10(D11, OQ4)을 구현합니다.
- **`feedback-resolve` 마지막 단계 "교훈 고정"**
  - 트리거는 세 가지입니다: 사람에게 escalate된 task가 해결됨, 리뷰 지적이 해결됨, flaky가 수정됨.
  - 재발 조건을 한 문장으로 적고 고정 수단을 고릅니다. 우선순위는 테스트 > rule > hook입니다.
  - hook은 **제안 diff만** 만들고, 🚧 사용자 승인 후 적용합니다.
  - 셋 다 맞지 않으면 `doc/lessons.md`에 기록합니다.
- **verify 연결**: verify skill의 사람 escalation 해결 경로에서 교훈 고정을 호출하도록 연결합니다.
- **기록과 표시**
  - `bin/run-log lesson '{…}'` 이벤트 타입을 추가합니다.
  - `bin/evidence render`의 "고정된 교훈" 행과 PR 본문 행을 채웁니다.
- 템플릿 `doc/lessons.md`를 추가합니다(빈 상태 문장 포함).

**Acceptance Criteria:**
- [ ] run-log가 `lesson` 이벤트를 받아 기록합니다.
- [ ] render가 lesson 이벤트를 표로 보여줍니다.
- [ ] feedback-resolve 렌더 결과에 우선순위와 hook 🚧 문구가 있습니다.

**Files to Modify:**
- `templates/factory/.claude/skills/{feedback-resolve,verify}/…`, `templates/factory/bin/run-log`, `templates/factory/doc/lessons.md` (신규), `lib/factory_bootstrap/evidence.py`, `tests/unit/test_lessons.py`

**Completion Summary:**
feedback-resolve를 SKILL.md.j2로 전환해 Step 7b '교훈 고정' 추가: 트리거(fixed 지적·사람 escalation 해결·flaky 수정), 재발 조건 한 문장, 회귀 테스트 > rule > hook(제안 diff만, 🚧 승인 후 적용), 불가 시 doc/lessons.md, bin/run-log lesson 기록. lessons=required면 '반드시', optional이면 '권장'. 요약 표에 교훈 행. run-log EVENTS에 lesson. doc/lessons.md 템플릿. 05-evidence·PR 요약 표시는 2.4에서 구현한 _lessons가 lesson 이벤트를 읽음(이번에 실제 이벤트로 검증). red 확인: 3건 구현 전 실패

---

### Task 3.4: 루프 건강도 — bin/evidence health·런 요약 절 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:53
**Priority:** medium
**Depends On:** 2.3, 2.5

**Description:**
사양서 §11을 구현합니다.
- **`bin/evidence health [--slug] [--since]`**: 다음 지표를 계산합니다.
  - fast p50·p95(unit별)
  - flaky open 수
  - red-check 실패율
  - 재dispatch 평균
  - 판정 단계 분포
  - n/a 비율
  - 예산 연속 초과 상태
- **경고와 개선 제안**: 경고 기준을 적용하고, 기준을 넘으면 개선 task 제안 문구를 만듭니다.
- **`bin/console --runs`**: 런 요약 HTML에 "루프 건강도" 절을 추가합니다(`reports.run_summary_md` 확장).
- **`nightly-maintenance`**: 템플릿이 health 경고를 입력으로 쓰도록 지시합니다.

**Acceptance Criteria:**
- [ ] 합성 증거와 run-log fixture로 각 지표 값과 경고가 기대대로 나옵니다.
- [ ] 증거가 하나도 없을 때 "데이터 없음"으로 표시되고 오류가 나지 않습니다.

**Files to Modify:**
- `templates/factory/bin/evidence`, `lib/factory_bootstrap/{evidence,reports}.py`, `templates/factory/bin/console`, `templates/factory/.claude/skills/nightly-maintenance/…`, `tests/unit/test_health.py`

**Completion Summary:**
evidence.health(): unit별 fast p50·p95(green 시도), flaky open, red-check 실패율(시도 단위·exempt 제외), task당 재dispatch(green 시도-1) 평균, task별 최고 판정 단계 분포, n/a 비율, 예산 연속 초과 상태, --since 필터. 경고 기준(사양 §11)과 개선 task 제안. health_md(데이터 없음 처리). bin/evidence health [--slug --since --json]. 런 요약(bin/console --runs)에 '루프 건강도' 절(팩토리 루트를 알 때). nightly-maintenance 0단계: health 경고가 있으면 그 개선 task를 이번 한 건으로. red 확인: 5건 구현 전 실패

---

### Task 3.5: 실행 하네스 — app-drive skill·feature-map 템플릿 [P2]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:56
**Priority:** medium
**Depends On:** 1.1, 2.7

**Description:**
사양서 §8 Phase 1 부분을 구현합니다. 이 태스크에서는 `run`을 수동으로 채웁니다.
- **`doc/feature-map.md` 템플릿**
  - 열은 기능, 도달 경로, selector·API, 기대 결과, 주의점입니다.
  - 빈 상태 문장을 넣습니다.
  - plan loop가 채우도록 plan-spec에 지시를 추가합니다.
- **`skills/app-drive/SKILL.md.j2`** (어떤 unit에든 `run`이 있을 때만 렌더)
  1. `run.start`로 앱을 띄우고 `run.health`를 기다립니다(`ready_timeout_s`).
  2. feature map 흐름을 Playwright(MCP 또는 CLI)나 curl로 조작합니다.
  3. 스크린샷, trace, **API 요청·응답 상태**를 `logs/evidence/<slug>/e2e/`에 저장합니다.
  4. `bin/evidence add-e2e`로 기록합니다(하위 명령 추가).
  5. `run.stop`으로 종료합니다.
  - 운영 URL은 🚧 gate입니다.
- **decompose**: 사용자에게 보이는 기능 task의 Check로 `e2e: <flow>`를 허용합니다.
- **gate.e2e**: 명령이 있으면 gate에서 실행합니다(2.1 경로 재사용).

**Acceptance Criteria:**
- [ ] `run`이 없으면 app-drive가 렌더되지 않습니다.
- [ ] `run`이 있는 샘플이면 렌더되고 placeholder 0개입니다.
- [ ] `add-e2e`가 스키마를 검증하고, API 필드가 없는 기록은 경고를 남깁니다.

**Files to Modify:**
- `templates/factory/doc/feature-map.md` (신규), `templates/factory/.claude/skills/{app-drive(신규),plan-spec,plan-decompose}/…`, `templates/factory/bin/evidence`, `lib/factory_bootstrap/{evidence,render,check}.py`, `tests/unit/test_app_drive.py`

**Completion Summary:**
doc/feature-map.md 템플릿(기능·unit·도달 경로·selector/API·기대 결과·주의점, 빈 상태 문장). skills/app-drive/SKILL.md.j2(when: run이 있는 unit이 하나라도): unit별 기동·health·종료·E2E 도구, 절차(지도 → 기동 → Playwright MCP/CLI/API 하네스 → 스크린샷·trace·API 요청·응답 → add-e2e → 종료), 운영 URL 🚧. bin/evidence add-e2e(스키마 검증, API·스크린샷 누락 경고), 05-evidence에 E2E 흐름 표. plan-spec이 사용자 기능 변경 시 feature map 갱신. decompose의 e2e Check는 2.7에서, gate.e2e 실행은 bin/verify gate 경로 그대로. red 확인: 3건 구현 전 실패

---

### Task 3.6: scan — E2E·실행 진입점 감지 [P3]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:59
**Priority:** low
**Depends On:** 1.2, 3.5

**Description:**
사양서 §8 Phase 3의 감지 부분을 구현합니다.
- **감지 대상**
  - `playwright.config.*`, `cypress.config.*`
  - package.json의 `dev`·`start`·`preview` 스크립트
  - `docker-compose.y*ml`
  - Spring Boot(`@SpringBootApplication`, `bootRun`)
  - FastAPI·Flask·Django 진입점
- **`run` 후보 제안**: 감지 결과로 `start`·`health` 후보를 만듭니다. health 기본값은 포트 추정 URL이거나 `curl -fsS`입니다.
- **`gate.e2e` 후보 제안**: E2E 설정이 있으면 `gate.e2e` 명령 후보를 만듭니다.
- 이 단계는 결정적으로 동작하며 LLM을 쓰지 않습니다.

**Acceptance Criteria:**
- [ ] fixture 레포별로 기대한 run·e2e 후보가 나옵니다.
- [ ] 감지 결과가 없으면 `run: null`이 유지됩니다.

**Files to Modify:**
- `lib/factory_bootstrap/detectors/*`, `lib/factory_bootstrap/scan.py`, `schemas/manifest.schema.json`, `tests/unit/test_detectors_run.py`, `tests/fixtures/repos/*`

**Completion Summary:**
detectors/runtime.py: node(dev→start→preview 스크립트, --port/-p 또는 vite 5173·next 3000·astro 4321 등 기본 포트), python(manage.py runserver, FastAPI/Flask 앱 객체 탐색 → uvicorn/flask 명령, src 레이아웃 --app-dir), jvm(Spring Boot bootRun/spring-boot:run, actuator면 /actuator/health), docker compose(첫 노출 포트). stack.run_candidates와 tests.e2e_cmd(playwright test·cypress run) — manifest 스키마 반영. 감지가 없으면 빈 목록(factory.yaml run은 null 유지, 채택은 3.7 결정 콘솔). red 확인: 7건 구현 전 실패. 전체 369 passed

---

### Task 3.7: analyze 제안·결정 콘솔 카드 — run·feature map 초안 [P3]
**Status:** ✅ completed
**Completed:** 2026-10-15 09:02
**Priority:** low
**Depends On:** 3.6

**Description:**
사양서 §8 Phase 3의 제안 부분을 구현합니다(D8 2차).
- **analyze**
  - 분석 프롬프트와 `schemas/proposal.schema.json`에 `run`(확인·보정)과 `feature_map`(주요 흐름 최대 5개: 기능·도달 경로·selector/API·기대 결과·주의점)을 추가합니다.
  - `llm_schema` 변환과 heuristic fallback을 유지합니다. fallback일 때는 feature_map이 빈 배열입니다.
- **결정 콘솔**
  - unit별 run 명령 카드를 둡니다. 직접 입력을 지원합니다.
  - feature map 초안 카드는 "채택 / 수정 후 채택 / 나중에(plan loop)" 중에서 고릅니다.
- **compose/render**: 채택한 초안을 `doc/feature-map.md`에 렌더합니다.

**Acceptance Criteria:**
- [ ] 분석 fixture(feature_map 포함·미포함)로 콘솔 데이터와 렌더 결과를 확인합니다.
- [ ] `llm_schema`에 `$schema`/`$id`가 없습니다(기존 회귀 테스트).
- [ ] "나중에"를 고르면 빈 상태 문장이 유지됩니다.

**Files to Modify:**
- `prompts/analyze*.md`, `schemas/{analysis,proposal,decisions}.schema.json`, `lib/factory_bootstrap/{analyze,decide,compose,render}.py`, `tests/fixtures/analysis/*`, `tests/unit/test_analyze*.py`

**Completion Summary:**
analysis 스키마에 run(object|null)·feature_map(최대 5), analyze-unit 프롬프트에 작성 지침(run_candidates 확인·보정, 로컬 불가면 null, 근거 있는 사용자 흐름만). 결정 콘솔 B2 그룹: unit별 run 카드(분석 제안 추천 → 감지 후보 → 없음, 직접 입력 start/health/stop), E2E gate 카드(기본 '추가 안 함' — DoD가 gate를 실제 실행하므로), feature map 채택/나중에 카드(표 미리보기). 신호가 없으면 카드 없음. compose: run·gate.e2e 반영, parse_run_text, feature_map_rows → work/feature_map.json. render: extra 컨텍스트·stage가 feature_map.json 전달, doc/feature-map.md.j2가 채택 흐름 표 또는 빈 상태. heuristic fallback은 analysis_failed면 제안 없음. red 확인: 5건 중 4건 구현 전 실패

---

## Phase 4: Testing & Validation

### Task 4.1: fixture E2E 갱신과 loop-sim 시나리오 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:33
**Priority:** high
**Depends On:** 2.8

**Description:**
- **기존 E2E 갱신**
  - `tests/e2e/bootstrap_e2e.sh` 4종의 기대값을 갱신합니다: 2단계 verify, 새 bin·doc, DoD의 fast+gate.
- **신규 `tests/e2e/loop_sim.sh`**
  - 시나리오: 생성된 ts 팩토리에서 다음을 실행합니다. LLM 없이 결정적으로 돕니다.
    1. `bin/wt create`
    2. 03-tasks fixture(Check 포함) 배치
    3. `bin/evidence init`
    4. 실패하는 테스트 추가, `bin/verify --expect red`
    5. 구현 추가, `bin/verify --tier fast --red-check`
    6. `bin/evidence check`(0)
    7. `--tier gate`
    8. `render`
  - 부정 시나리오:
    - 항상 통과하는 테스트 → `check`가 1
    - flaky 명령 → 5와 격리
    - red 기록 생략 → 1
- `tests/integration/test_e2e.py`에서 두 스크립트를 실행합니다. `FACTORY_SKIP_E2E` 존중합니다.
- CI 워크플로에 loop-sim을 포함합니다.

**Acceptance Criteria:**
- [ ] 정상 시나리오 1종과 부정 시나리오 3종이 기대한 종료 코드를 냅니다.
- [ ] ubuntu와 macOS 양쪽에서 통과합니다. 로컬은 macOS에서 확인합니다.

**Files to Modify:**
- `tests/e2e/bootstrap_e2e.sh`, `tests/e2e/loop_sim.sh` (신규), `tests/fixtures/loop_sim/*` (신규), `tests/integration/test_e2e.py`, `.github/workflows/ci.yml`

**Completion Summary:**
tests/e2e/loop_sim.sh(+test_e2e.py::test_loop_sim, CI는 pytest로 포함): ts-polyrepo 팩토리를 bootstrap으로 만든 뒤 셸 테스트 러너로 정상 1종(wt create → evidence init → red → 구현 → fast+red-check → L0' 0 → 커밋) + 부정 3종(항상 통과=unexpected-pass·non-discriminating·L0' 1 / flaky=5·격리 등록 / red 생략=L0' check-first 1) + gate·render·PR 요약, LLM 0회. bootstrap_e2e.sh에 2단계 verify·verification·검증 파일 5종·DoD fast tier 단언 추가. **설계 결함 발견·수정**: 같은 worktree에서 앞 task를 커밋하면 변경 파일 기준(worktree base)에 앞 task 테스트가 섞여 뒤 task의 항상 통과 테스트가 red-check ok로 새던 문제 → 증거에 task_base(evidence init 시 worktree HEAD, 없으면 첫 red 시도 HEAD) 기록, bin/verify가 task 기준으로 변경 파일 계산(회귀 테스트 test_sequential_tasks_use_task_base, 구현 전 실패 확인). 전체 341 passed

---

### Task 4.2: judge 회귀 — criteria-coverage·migration 케이스 실측, routes 확정 [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:40
**Priority:** high
**Depends On:** 2.6

**Description:**
사양서 §6과 OQ5를 구현합니다.
- **케이스 추가**
  - `tests/judge/cases/criteria-coverage.yaml`을 약 16건으로 만듭니다: yes 6, no 6(누락·엉뚱한 check), unclear 4.
  - `intake-type.yaml`에 migration 케이스를 4건 이상 추가합니다. refactor와 헷갈리는 경계 사례도 넣습니다.
- **실측**
  - `run_regression.py`로 Jev(TypeSafe 직결)와 Haiku를 실측합니다. 키는 `~/.config/factory/openrouter.env`를 subshell에서 source해 쓰고, 값은 출력하지 않습니다.
  - Jev 일치율이 85% 미만이거나 확신 오판이 1건 이상이면 criteria-coverage route를 Haiku로 바꿉니다.
- **결과 반영**
  - `compose.JUDGE_ROUTES` 기본값을 갱신합니다.
  - 리포트 `tests/judge/reports/<ts>`(md·HTML)를 남기고, `tests/judge/README.md` 기준선 표를 갱신합니다.

**Acceptance Criteria:**
- [ ] 기존 질문의 기준선이 떨어지지 않습니다(회귀 없음).
- [ ] criteria-coverage의 확신 오판이 최종 route에서 0건입니다.
- [ ] routes 기본값과 README 표가 실측과 일치합니다.

**Files to Modify:**
- `tests/judge/cases/{criteria-coverage(신규),intake-type}.yaml`, `tests/judge/README.md`, `tests/judge/reports/*`, `lib/factory_bootstrap/compose.py`

**Completion Summary:**
cases/criteria-coverage.yaml 16건(yes 6·no 6·escalate 4), intake-type에 migration 4건+refactor 경계 1건. 실측(TypeSafe 직결·Haiku): criteria-coverage 첫 문구는 Jev 44%·Haiku 75%(escalate 과다) → 판단 절차 명시 문구로 개정 후 Jev 75~88%(반복 측정 흔들림)·Haiku 88~100% → OQ5에 따라 Haiku 라우팅. task-done 본문의 'n/a 전용' 안내가 Jev를 흔듦(92→75%) → front matter 주석으로 이동, 그래도 75~92% 흔들려 같은 기준으로 Haiku 라우팅(사용자 결정 범위 밖의 확장 — 보고 필요). 최종 기준선 reports/20261015-0839: routed 6질문 모두 ≥82%, 확신 오판 0. README 기준선 갱신. run_regression.py --out 외부 경로 버그 수정

---

### Task 4.3: run·E2E 제안 fixture 시나리오 [P3]
**Status:** ✅ completed
**Completed:** 2026-10-15 09:05
**Priority:** low
**Depends On:** 3.7

**Description:**
- fixture 레포 하나에 `playwright.config.ts`와 `dev` 스크립트를 추가합니다. 또는 새 fixture를 만듭니다.
- 분석 fixture에는 feature_map을 넣습니다.
- 결정 fixture에는 "채택"을 넣습니다.
- `bootstrap_e2e.sh`에 5번째 시나리오를 추가합니다. 생성된 팩토리에 `run`, `app-drive` skill, 채워진 `doc/feature-map.md`가 있어야 합니다.

**Acceptance Criteria:**
- [ ] 5번째 시나리오가 통과합니다.
- [ ] 기존 4종에는 app-drive가 없습니다(run: null).

**Files to Modify:**
- `tests/fixtures/{repos,analysis,decisions,answers}/*`, `tests/e2e/bootstrap_e2e.sh`

**Completion Summary:**
새 fixture ts-web-app(vite dev --port 5180, @playwright/test, playwright.config.ts) + analysis(run·feature_map 2흐름)·proposal·answers·decisions(run 채택, E2E 추가 안 함, feature map 채택). bootstrap_e2e.sh 5번째 시나리오 ts-web-e2e: factory.yaml run, app-drive skill, feature-map 채택 흐름, E2E gate 미추가 단언. 기존 4종에는 'run 없음 → app-drive 없음' 단언 추가. 전체 통과

---

## Phase 5: Documentation & Polish

### Task 5.1: README·생성물 문서·구현 요약 (MVP 반영) [MVP]
**Status:** ✅ completed
**Completed:** 2026-10-15 08:41
**Priority:** medium
**Depends On:** 4.1, 4.2

**Description:**
- 시드 README를 갱신합니다.
  - §1 개념에 "검증 루프"를 추가합니다: check-first, red-check, fast/gate, flaky 격리, 증거, L0'.
  - 판정 cascade 표에 L0'를 넣습니다.
  - §5 구조도에 `bin/verify`·`bin/evidence`와 새 doc을 추가합니다.
  - §6에 verify 2단계와 `verification` 설정을 추가합니다.
  - 판정 라우팅 표를 실측 결과로 갱신합니다.
- `doc/specs/agentic-verification-loop/04-implementation.md`와 HTML을 작성합니다.
- 02-specification Changelog에 구현 중 변경 사항을 기록합니다.

**Acceptance Criteria:**
- [ ] README의 명령 예시가 실제 CLI(`--help`)와 일치합니다.
- [ ] 문서 HTML이 모두 재생성되었습니다.

**Files to Modify:**
- `README.md`, `doc/README.html`, `doc/specs/agentic-verification-loop/{02-specification,04-implementation}.md`(+HTML)

**Completion Summary:**
README(개념에 검증 루프·L0'·라우팅 표·구조도·verification 설정·loop-sim·설계 문서), doc/README.html, 04-implementation.md(+HTML), 02-specification Changelog(task_base·refactor 기준선·라우팅·스키마 위치·예산 경고·직접 입력)

---

### Task 5.2: P2·P3 문서 마무리 [P3]
**Status:** ✅ completed
**Completed:** 2026-10-15 09:06
**Priority:** low
**Depends On:** 3.1, 3.2, 3.3, 3.4, 3.5, 4.3

**Description:**
- README와 생성물 문서에 다음 내용을 반영합니다: property, differential, 교훈 고정, 건강도, app-drive, bootstrap run·feature map 제안.
- 04-implementation의 세션 기록, Known Issues, Next Steps를 갱신합니다.
- 사양서 Status를 `Implemented`로 바꾸고 Changelog를 정리합니다.
- 모든 HTML을 재생성합니다.

**Acceptance Criteria:**
- [ ] 사양서 Goals 항목마다 구현 위치가 04-implementation에 연결되어 있습니다.
- [ ] 전체 테스트와 E2E(5종 + loop-sim)가 통과합니다.

**Files to Modify:**
- `README.md`, `doc/README.html`, `doc/specs/agentic-verification-loop/*`

**Completion Summary:**
README(스캔·분석 단계 설명, 결정 콘솔 카드, 강한 oracle·교훈·건강도, fixture 5종), doc/README.html, 04-implementation Session 2·Goals↔구현 위치 표·Known Issues·Next Steps, 사양서 Status=Implemented·P2/P3 Changelog, HTML 전부 재생성. 전체 374 passed(E2E 5종 + loop-sim)

---

## Parallelization Strategy

### Parallel Group 1 (시작)
- Task 1.1: 스키마·compose
- Task 2.6: 판정 질문(독립)

### Parallel Group 2 (1.1 완료 후)
- Task 1.2: detectors
- Task 1.3: 증거 스키마·bin/evidence 기반
- Task 4.2: judge 회귀 실측(2.6 완료 후 언제든 가능)

### Parallel Group 3 (1.3 완료 후)
- Task 2.1: bin/verify
  - 2.1 완료 후 순서는 이렇습니다.
    - 2.2 red-check → 2.3 evidence check → 2.4 render
    - 2.5 quarantine은 2.2~2.4와 병행할 수 있습니다

### Sequential (MVP 마무리)
- Task 2.7 → Task 2.8 → Task 4.1 → Task 5.1

### Parallel Group 4 ([P2], MVP 완료 후)
- Task 3.1: property
- Task 3.2: differential
- Task 3.3: 교훈 고정
- Task 3.4: 건강도
- Task 3.5: app-drive·feature map
- 참고: 3.1·3.2·3.5는 같은 skill 파일(plan-decompose, plan-spec)을 고치므로 그 파일 수정은 순차로 병합합니다

### Sequential ([P3])
- Task 3.6 → Task 3.7 → Task 4.3 → Task 5.2
