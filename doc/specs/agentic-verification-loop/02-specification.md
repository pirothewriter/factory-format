# 에이전트 검증 루프 개선 (Agentic Verification)

**Status:** Implemented (MVP + P2 + P3, 2026-10-15)
**Author:** Claude Code
**Date:** 2026-10-15
**Branch:** preflight/agentic-verification-loop
**Related:**
- `doc/specs/agentic-verification-loop/01-brainstorm.md` (§4 공백 G1~G10, §5 개선안 1~11)
- `doc/specs/software-factory-bootstrapper/02-specification.md` (기존 판정 cascade·loop 설계)
- Addy Osmani, [*Agentic Verification*](https://addyo.substack.com/p/agentic-verification)

---

## Overview

생성되는 팩토리의 검증 방식을 **"완료 주장을 판정"하는 구조에서 "실행 가능한 증거를 판정"하는 구조**로 바꿉니다.

| 바꾸는 것 | 내용 |
|---|---|
| 검증 기준을 먼저 정함 | task마다 실행 가능한 check를 먼저 정합니다 |
| red → green 기록 | 구현 전에 check가 실패하고 구현 후에 통과한 기록을 남깁니다 |
| 테스트 유효성 확인 | 구현만 되돌려 테스트가 실제로 실패하는지 확인합니다(red-check) |
| 빠른 루프 | fast tier는 짧은 출력, 고정된 실행 환경, 60초 예산으로 돌립니다 |
| flaky 격리 | 결과가 흔들리는 테스트는 통과로 치지 않고 격리 목록에 올립니다 |
| 증거 묶음 | 사람이 diff 대신 읽을 증거를 HTML로 남기고 PR 본문에 요약합니다 |

나머지 장치는 이 기반 위에 얹습니다.
- **교훈 고정:** 같은 실수를 반복하지 않도록 테스트·rule·hook으로 남깁니다.
- **추가 oracle:** property 테스트, differential 테스트, E2E·실행 하네스를 둡니다.
- **루프 건강도:** 검증 루프가 빠르고 안정적인지 지표로 봅니다.

판정 cascade의 골격(L0 → L1 → L2 → L3 → 사람)과 escalation 규칙(2회 실패 시 L3, 3회 실패 시 사람)은 그대로 유지합니다.

## Background/Problem Statement

현재 팩토리의 verify loop에는 다음 공백이 있습니다(`01-brainstorm.md` §4).

- **G1 — 주장 판정:** 수용 기준이 산문 체크리스트입니다. L1(Jev)은 "체크리스트가 diff 요약으로 충족됐는가"를 텍스트로만 판정합니다. 검증 대상이 증거가 아니라 에이전트의 서술입니다.
- **G2 — 테스트 유효성 미확인:** 구현과 같은 오해를 공유하는 테스트, 무엇을 넣어도 통과하는 테스트가 그대로 green이 됩니다.
- **G3 — retry-as-fix:** 재검증 때 우연히 통과하면 통과로 처리합니다. flaky 테스트가 에이전트에게 "고치지 말고 다시 돌려라"를 가르칩니다.
- **G4·G5 — 느리고 시끄러운 L0:** 매 검증마다 unit의 verify 명령 전체를 돌리고, 출력 원문 꼬리를 넘깁니다. 이 때문에 변경을 몰아서 돌리게 되고 원인을 특정하기 어려워지며, 컨텍스트도 낭비됩니다.
- **G6·G7 — 약한 oracle:** E2E·실행 하네스가 없고, property·differential 테스트를 안내하지 않습니다.
- **G8 — 증거 부재:** 사람이 검토할 "무엇을 실행해 무엇이 통과했는가" 묶음이 없습니다.
- **G9·G10 — 학습·측정 부재:** 교훈이 쌓이지 않고, 루프 건강도를 측정하지 않습니다.

## Goals

- 모든 task에 **실행 가능한 check**를 둡니다. 실행할 수 없는 task는 `n/a` 사유를 적습니다. 구현 전에 red, 구현 후에 green이었다는 증거가 없으면 통과시키지 않습니다(D3).
- **red-check**로 새 테스트가 구현 없이 실패하는지 기계적으로 확인합니다(D4).
- verify를 **fast**(매 사이클)와 **gate**(PR 전) 2단계로 나눕니다(D2). fast는 60초 예산 안에서, 실패만 짧게 보고합니다(D12).
- **flaky를 판별**해 통과로 치지 않고, `doc/quarantine.md`에 등록하고 사람에게 알립니다(D5).
- L1 `task-done`을 **증거 JSON의 결정적 판정**으로 대체합니다. Jev는 `criteria-coverage`와 `scope-drift`에 씁니다(D6).
- 증거를 `doc/specs/<slug>/05-evidence.md`와 `.html`로 남기고, PR 본문에 요약을 넣습니다(D7).
- 리뷰어는 작성자의 추론 없이 **수용 기준·증거·diff만** 받습니다. 리뷰어는 "그럴듯한 오답을 구별하는 테스트인가"를 묻습니다(개선안 11).
- property는 평문으로 제안합니다(D9). differential은 migration 요청에서 자동으로 켭니다(D10). 교훈은 의무적으로 고정합니다(D11).
- 루프 건강도 지표를 런 요약에 넣습니다(개선안 9).
- `units[].run`·feature map·`app-drive` 자리를 만듭니다. bootstrap 분석이 이를 제안하는 기능은 Phase 3에서 구현합니다(D8).

## Non-Goals

- 형식 검증(Lean·TLA+) 통합. 참고 메모로만 남깁니다.
- mutation testing 도구 통합. D4에서 red-check만 채택했습니다.
- 실서비스 트래픽 샘플링·녹화 인프라. differential 입력은 생성하거나 저장된 샘플을 씁니다.
- 대상 레포 CI 설정 변경, 러너 설정 자동 수정. flaky 격리는 목록과 알림까지만 합니다.
- 이미 생성된 팩토리로의 전파(기존 결정 #22).
- 러너별 "관련 테스트만 실행" 기능의 완전한 자동 생성. 기본값은 스택별 템플릿이고, 사용자가 수정합니다.

## Technical Dependencies

| 항목 | 용도 | 비고 |
|---|---|---|
| Python 3.10+ (팩토리 `.factory/venv`) | `bin/verify`, `bin/evidence` | 기존 런타임 재사용, 신규 의존성 없음 |
| git 2.30+ | red-check용 임시 worktree(`git worktree add --detach`) | 기존 `bin/wt`와 같은 요구 |
| JUnit XML reporter (선택) | 실패 요약 정밀 파싱 | vitest·jest `--reporter=junit`, pytest `--junitxml`, Gradle·Maven 기본 출력. 없으면 휴리스틱 |
| fast-check / Hypothesis / jqwik·kotest-property (선택) | property 테스트 | 감지만 합니다. 없으면 task로 의존성 추가를 제안합니다 |
| Playwright MCP / CLI (선택) | `app-drive` | 기존 `.mcp.json.example`의 playwright 항목 재사용 |
| TypeSafe Jev | `criteria-coverage`·`scope-drift`·`intake-type` | 기존 provider |

## Detailed Design

### 1. 개념 흐름

```
plan-decompose ── task마다 Check(+Property) 정의, Criteria→Check 표
      │
execute ── engineer: ① check 작성 → bin/verify --expect red (red 증거)
      │                ② 구현 → bin/verify --tier fast (green 증거)
      │
verify (task 단위)
  L0  bin/verify <unit> <slug> --task X --tier fast --red-check
        ├─ 고정 실행 환경, 실패만 요약, 시간 측정
        ├─ 실패 시 1회 재실행 → 결과가 다르면 flaky (통과 아님)
        └─ red-check: 구현만 base로 되돌린 임시 사본에서 새 테스트가 실패해야 함
  L0' bin/evidence check <slug> X   ← 결정적 task-done (모델 없음)
  L1  bin/judge criteria-coverage · scope-drift   (n/a task는 task-done)
  L2  reviewer  (수용 기준 + 증거 + diff만, 작성자 서술 없음)
  L3  senior-reviewer (+ xreview)
  사람
      │
execute 종료 → unit별 bin/verify --tier gate (전체·E2E·differential)
      │
pr ── gate 증거가 없거나 실패면 거부. 05-evidence 요약을 PR 본문에 넣음
      │
feedback-resolve ── 지적·escalation마다 교훈 고정 (테스트 > rule > hook, 불가 시 doc/lessons.md)
```

### 2. `factory.yaml` 스키마 변경

#### 2.1 `units[].verify`: 2단계

```yaml
units:
  - id: api
    verify:
      fast:                      # 매 사이클. 60초 예산
        lint: "pnpm lint"
        typecheck: "pnpm tsc --noEmit"
        test: "pnpm vitest related $CHANGED_FILES --run"
      gate:                      # PR 전. 시간 제한 없음
        build: "pnpm build"
        test: "pnpm vitest run"
        e2e: "pnpm playwright test"      # 있으면
    tests:
      globs: ["**/*.test.ts", "**/*.spec.ts", "**/__tests__/**"]   # red-check의 테스트/구현 구분
      junit: "reports/junit.xml"          # 선택. 실패 요약 정밀 파싱
      property_tool: fast-check           # 선택. detectors가 감지
      e2e_tool: playwright                # 선택
    run: null                             # §8. Phase 1은 자리만
```

`fast`와 `gate`는 이름 → 명령 맵입니다. 이름은 자유이지만 `test`는 red-check에 쓰므로 특별히 다룹니다.

**`$CHANGED_FILES`:**
- `bin/verify`가 base_sha 대비 변경 파일을 공백으로 구분해 환경변수로 주입합니다.
- 비어 있으면 명령에서 `$CHANGED_FILES`를 빼고 전체를 실행합니다(`fast.test_all` 대체 키가 있으면 그 명령을 씁니다).

**하위 호환 정규화(compose):**
- 기존 평면 키 `build|test|lint|typecheck`를 받으면 다음과 같이 바꿉니다.
  - fast = `{lint, typecheck, test}`
  - gate = `{build, test}`
- `factory.yaml` 출력은 항상 2단계 형식입니다.

**스택별 fast.test 기본 템플릿** (detectors가 제안하고 결정 콘솔에서 수정):

| 스택 | fast.test | gate.test |
|---|---|---|
| vitest | `<pm> vitest related $CHANGED_FILES --run` | `<pm> vitest run` |
| jest | `<pm> jest --findRelatedTests $CHANGED_FILES` | `<pm> jest` |
| pytest | `python3 -m pytest -q -x --lf $CHANGED_TESTS` (변경된 테스트 파일만, 없으면 `-q -x`) | `python3 -m pytest -q` |
| Gradle | `./gradlew :<proj>:test` (변경 클래스 기반 필터는 2차) | `./gradlew :<proj>:check` |
| Maven | `mvn -q -pl <mod> -am test` (기존 Known Issue인 `-am` 누락 함께 수정) | `mvn -q -pl <mod> -am verify` |

`$CHANGED_TESTS`는 `$CHANGED_FILES` 중 `tests.globs`에 맞는 파일만 담습니다.

#### 2.2 `verification` (신설, 최상위)

```yaml
verification:
  check_first: required        # required | risk_only | advisory   (D3=required)
  red_check: true              # D4
  flaky:
    reruns: 1                  # 실패 명령 재실행 횟수
    action: quarantine         # quarantine | block | record     (D5=quarantine)
  fast_budget_sec: 60          # D12
  fast_budget_alert_after: 2   # OQ6: unit별 연속 초과 횟수 → 사람 알림
  output:
    max_lines_per_failure: 40
    max_bytes_per_command: 4096
  evidence_doc: true           # D7: 05-evidence
  lessons: required            # D11: required | optional
  differential: auto           # D10: auto(migration intake에서 활성) | template | off
  property: suggest            # D9: suggest | required_risk | off
```

- compose가 위 값을 기본값으로 채웁니다. 결정 콘솔에는 노출하지 않고 `factory.yaml`에서 수정합니다.
- 다만 `fast_budget_sec`와 `check_first`는 개요 HTML에 표시합니다.

#### 2.3 스키마 반영

- `schemas/factory.schema.json`: `$defs.unit.verify`를 `{fast: cmdMap, gate: cmdMap}`으로 바꾸고, `tests`와 `run`(nullable)을 추가하고, 최상위 `verification`을 추가합니다.
- `validate_semantics`:
  - `fast`에 명령이 하나 이상 있어야 합니다. 기존 DoD 요건을 fast로 옮긴 것입니다.
  - `check_first=required`인데 `fast.test`가 없는 unit은 오류입니다. 메시지: "check를 실행할 테스트 명령이 없습니다".
  - `tests.globs`가 비면 스택 기본값으로 채웁니다.
- 팩토리 측 `.factory/schemas/evidence.schema.json`을 신설합니다(§4).

### 3. `bin/verify` (신규 래퍼)

```
bin/verify <unit> <slug> --tier fast|gate [--task X.Y] [--expect red|green] [--red-check] [--only <name>]
```

**실행 단계:**

1. **경로 결정**
   - `bin/wt path <unit> <slug>`로 작업 경로를 얻고, wt 상태의 `base_sha`를 읽습니다.
   - `CHANGED_FILES`에는 `git diff --name-only <base_sha>` 결과와 untracked 파일을 넣습니다.
2. **고정 실행 환경**
   - 명령마다 다음 환경변수를 주입합니다: `CI=1`, `TZ=UTC`, `LANG=C.UTF-8`, `PYTHONHASHSEED=0`, `FACTORY_SEED=<slug+task 해시>`, `NO_COLOR=1`, `FORCE_COLOR=0`.
   - 대상 레포 쪽의 시계 고정·네트워크 차단은 `doc/standards/testing.md`의 권장 사항으로 둡니다.
3. **명령 실행**
   - tier의 명령을 정의 순서대로 실행합니다. process group으로 실행하고, 타임아웃 시 killpg합니다(check.py의 `run_cmd` 재사용).
   - 기본 타임아웃은 fast 300초, gate 1800초입니다.
4. **실패 요약**
   - `tests.junit`이 있으면 XML에서 실패한 테스트 이름과 메시지 첫 줄을 뽑습니다.
   - 없으면 휴리스틱을 씁니다.
     - `FAIL|Error|error:|assert|Expected|✗|×|FAILED|BUILD FAILED` 줄과 그 뒤 3줄만 남깁니다.
     - 각 실패는 `max_lines_per_failure`, 명령 전체는 `max_bytes_per_command`로 자릅니다.
   - 통과한 명령은 이름·시간·`ok`만 남기고 출력 본문은 버립니다.
5. **flaky 판별**
   - 실패한 명령은 **코드 변경 없이** `flaky.reruns`회 재실행합니다.
   - 재실행이 한 번이라도 통과하면 그 명령의 status는 `flaky`입니다. **pass가 아닙니다.**
   - 실패 요약에 있던 테스트 이름을 flaky 후보로 기록합니다.
6. **`--expect red`** (execute ①에서 사용)
   - `fast.test`만 실행해 **실패를 기대**합니다.
   - 실패하면 `red: ok`로 기록합니다. 통과하면 `red: unexpected-pass`로 기록하고 종료 코드 1로 끝냅니다. 통과했다면 check가 아직 아무것도 검증하지 못한다는 뜻입니다.
7. **`--red-check`** (verify L0에서 사용, D4)
   1. `CHANGED_FILES`를 테스트 파일(`tests.globs`와 일치)과 구현 파일로 나눕니다.
   2. **대상은 이번 task에서 변경·추가된 테스트 파일만입니다(OQ7).** 테스트 파일 변경이 없으면 `red_check: no-tests`입니다. check_first=required이고 Check가 n/a가 아니면 실패로 처리합니다.
   3. `git worktree add --detach <scratch> HEAD`로 임시 사본을 만듭니다. 사본에서 구현 파일만 원래 상태로 되돌립니다.
      - 수정된 파일은 `git checkout <base_sha> -- <files>`로 되돌립니다.
      - 새로 추가된 파일은 삭제합니다.
      - 의존성 디렉토리(node_modules, .venv)는 원본 worktree를 심볼릭 링크로 연결합니다.
   4. 사본에서 `fast.test`를 실행합니다(`CHANGED_FILES`는 테스트 파일만).
      - **실패하면** `red_check: ok`입니다. 실패 종류(`assertion` | `compile` | `other`)를 함께 기록합니다. compile 실패도 red로 인정합니다.
      - **통과하면** `red_check: non-discriminating`입니다. 테스트가 구현 유무를 구별하지 못한다는 뜻이며, 실패로 처리합니다.
   5. 임시 worktree를 제거합니다(`git worktree remove --force`, trap으로 보장).
   6. **불가:** 테스트와 구현이 같은 파일에 있는 경우(변경 파일이 tests.globs와 구현 양쪽에 걸치거나 스택이 inline 테스트 — Rust `#[cfg(test)]`, doctest)는 `red_check: unsupported`로 기록합니다(OQ1). 판정은 §5 참고
   7. **면제:** task의 `**Check:**`가 `refactor`(green→green 기대)나 `n/a`이면 `red_check: exempt`입니다. 면제 사유는 L1과 L2에서 검토합니다.
8. **예산 확인**: fast 총 소요 시간이 `fast_budget_sec`를 넘으면 `budget_exceeded: true`로 표시합니다. 판정에는 영향이 없고, 지표와 개선 task 제안에 씁니다.
9. **증거 기록**: `logs/evidence/<slug>/<task>.json`(task가 없으면 `<unit>-<tier>.json`)에 실행 시도를 **append**합니다. 마지막 결과만 덮어쓰지 않고 전체 이력을 보존합니다.
10. **출력**: 사람과 에이전트용으로 짧은 표를 stdout에 출력합니다. 통과한 명령은 한 줄, 실패는 요약입니다.

**종료 코드:**

| 코드 | 의미 |
|---|---|
| `0` | 모두 pass(그리고 요청한 red-check가 ok 또는 exempt). `unsupported`는 0으로 끝나되 L0'에서 escalate |
| `1` | fail, non-discriminating, unexpected-pass |
| `5` | flaky(다른 실패 없음) |
| `2` | 사용 오류 |
| `4` | 환경 오류(wt 없음, git 실패) |

### 4. 증거 JSON (`.factory/schemas/evidence.schema.json`)

```json
{
  "slug": "cart-total", "task": "2.1", "unit": "api",
  "check": {"kind": "unit|e2e|property|differential|refactor|n/a", "ref": "tests/cart.test.ts › total equals sum", "reason": null},
  "criteria": [{"id": "AC1", "text": "…", "check_ref": "tests/cart.test.ts › …"}],
  "attempts": [
    {"at": "2026-10-15T10:00:00Z", "tier": "fast", "expect": "red",
     "commands": [{"name": "test", "cmd": "…", "status": "fail", "duration_s": 3.1, "failures": [{"test": "…", "msg": "…"}]}],
     "red": "ok"},
    {"at": "…", "tier": "fast", "expect": "green", "base_sha": "…", "head_sha": "…",
     "commands": [{"name": "lint", "status": "pass", "duration_s": 2.0}, {"name": "test", "status": "pass", "duration_s": 4.2}],
     "red_check": {"result": "ok", "failure_kind": "assertion", "impl_files": ["src/cart.ts"], "test_files": ["tests/cart.test.ts"]},
     "flaky": [], "budget_exceeded": false}
  ],
  "judgments": [{"level": "L1", "question": "criteria-coverage", "answer": "yes", "p": 0.93}],
  "e2e": [{"flow": "checkout", "screenshots": ["…png"], "trace": "…zip", "api": [{"req": "POST /orders", "status": 201}]}],
  "differential": {"mismatches": 0, "approved": 2, "ref": "doc/specs/<slug>/differential.md"}
}
```

- `criteria`와 `check`는 `bin/evidence init <slug> <task>`가 `03-tasks.md`에서 파싱해 채웁니다.
- `judgments`는 `bin/judge`와 verify skill이 `bin/evidence add-judgment`로 덧붙입니다.

### 5. `bin/evidence` (신규)

```
bin/evidence init <slug> <task>          # 03-tasks.md에서 Check·Criteria를 읽어 증거 파일 초기화
bin/evidence check <slug> <task>         # 결정적 task-done 판정 (L0')
bin/evidence add-judgment <slug> <task> '<json>'
bin/evidence render <slug>               # 05-evidence.md + .html
bin/evidence quarantine add|list|resolve …
bin/evidence health [--slug s] [--since 7d]   # 루프 건강도 (§11)
```

**`check` 판정 규칙 (D6):** 마지막 `expect=green` 시도를 기준으로 판정합니다.

| 조건 | 결과 | 종료 코드 |
|---|---|---|
| fast 명령 중 fail이 있음 | fail | 1 |
| flaky만 있고 fail은 없음 | flaky → 격리 절차(§7) | 5 |
| check.kind ∉ {n/a, refactor}이고 `expect=red`의 `red: ok` 기록이 없음 | fail(check-first 위반) | 1 |
| check.kind ∉ {n/a, refactor}이고 red_check ≠ ok | fail(non-discriminating·no-tests) | 1 |
| red_check = unsupported | escalate → L1 생략, **L2 리뷰어 질문 1 필수**(OQ1) | 3 |
| check.kind = refactor이고 base에서도 fast.test가 통과하는 기록이 없음 | escalate | 3 |
| check.kind = n/a | escalate → L1 `task-done`(기존 텍스트 판정) | 3 |
| 그 밖 | pass 후보 → L1 `criteria-coverage`·`scope-drift` | 0 |

- 위에서부터 순서대로 확인합니다.
- `check`는 모델을 호출하지 않으며, `bin/run-log verify`에 `level: "L0'"`로 기록합니다.

### 6. 판정 질문 변경 (L1)

- **신규 `prompts/judge/criteria-coverage.md`:** `type: yesno`, `pass_on: yes`
  - state: `criteria`(수용 기준 목록), `checks`(기준별 check 참조), `test_names`(green 시도에서 실행된 테스트 이름), `diff_summary`
  - 질문: "모든 수용 기준에 그 기준을 실제로 검사하는 실행된 check가 대응합니까?"
  - `unclear`: 대응 관계를 state만으로 확인할 수 없음
- **`task-done.md`:** 유지하되 **`n/a` check task에서만** 사용합니다.
- **`intake-type.md`:** 선택지에 `migration`을 추가합니다. 설명: "기존 시스템·모듈·API를 동일 동작으로 교체·재작성·이전합니다". D10의 트리거입니다.
- **`judge.routes` 기본값:**
  - `criteria-coverage`는 Jev로 시작합니다.
  - 회귀 측정에서 일치율이 85% 미만이거나 확신 오판이 1건 이상이면 Haiku route로 바꿉니다. P1 회귀 task에서 측정하고 확정합니다.

### 7. flaky 처리 (D5)

1. `bin/verify` 종료 코드 5 또는 `bin/evidence check` 종료 코드 5가 나오면, verify skill은 다음을 실행합니다.
   ```
   bin/evidence quarantine add --unit <unit> --test "<이름 또는 명령>" --slug <slug> --task <X.Y> --evidence <path>
   ```
2. `doc/quarantine.md`의 표에 한 행이 추가됩니다: 테스트, unit, 발견일, slug·task, 재현 증거 경로, 상태(`open`).
3. 해당 task는 **`⛔ blocked (flaky)`** 상태가 되고, 실패 카운트는 올리지 않습니다. 코드 결함이 아니기 때문입니다.
4. 🛑 **사람 알림:** lead가 즉시 사용자에게 보고합니다. 사용자의 선택지는 셋입니다.
   - (a) flaky 수정 task를 추가합니다.
   - (b) 대상 레포 러너에서 skip하고 통과를 인정합니다. `bin/evidence quarantine propose-skip <id>`가 **스택별 skip 패치를 제안 diff로 생성**합니다(OQ3, `logs/evidence/<slug>/quarantine-<id>.patch`). 사람이 diff를 확인·승인한 뒤에만 worktree에 적용하고 `quarantine resolve --accepted`로 기록합니다.
     - vitest·jest: `it(`/`test(` → `it.skip(` + `// quarantined: doc/quarantine.md#<id>`
     - pytest: `@pytest.mark.skip(reason="quarantined: doc/quarantine.md#<id>")`
     - JUnit 5: `@Disabled("quarantined: …")`, Kotest: `xtest`/`config(enabled = false)`
     - 테스트 위치를 특정할 수 없으면 패치 대신 수동 안내 문구를 생성합니다
   - (c) 재조사합니다.
5. 나머지 독립 task는 계속 진행합니다.
6. **rule(`judge-cascade.md`):** "재실행으로 통과시키지 않는다. 같은 코드에서 결과가 달라지면 그것은 결함이다."
7. 격리 목록에 `open`으로 남은 테스트가 다른 task의 fast에서 실패하면, 그 실패는 `quarantined`로 표시합니다. 판정에서는 fail로 보지 않지만 증거에는 남습니다. 사람이 (b)를 선택하기 전까지는 해당 unit의 gate를 통과시키지 않습니다.

### 8. 실행 하네스·E2E (D8)

**Phase 1 (자리 만들기):**
- 스키마에 `units[].run`을 추가합니다: `{start, health, stop?, env?, ready_timeout_s?}`. 기본값은 `null`입니다.
- 스키마에 `units[].verify.gate.e2e`(선택)와 `tests.e2e_tool`을 추가합니다.
- 템플릿 `doc/feature-map.md`를 추가합니다. 열은 기능, 도달 경로(URL·메뉴·단축키), selector·API, 기대 결과, 주의점입니다. 행이 없을 때는 "아직 작성되지 않았습니다 — plan loop에서 채웁니다" 문장을 넣어 placeholder 검사를 통과하게 합니다.
- **`app-drive` skill**(어떤 unit에든 `run`이 있을 때만 렌더):
  1. `run.start`를 실행하고 `run.health` 통과를 기다립니다.
  2. feature map의 흐름을 Playwright(MCP 또는 CLI)나 API 하네스(curl)로 조작합니다.
  3. 스크린샷, trace, **흐름 중 발생한 API 요청·응답 상태**를 `logs/evidence/<slug>/e2e/`에 저장하고 증거 JSON의 `e2e`에 기록합니다. UI가 성공으로 보여도 API가 실패했을 수 있다는 기사 댓글의 지적을 반영한 것입니다.
  4. `run.stop`으로 종료합니다.
- plan-decompose는 사용자에게 보이는 기능 task의 Check로 feature map 흐름을 지정할 수 있습니다(`kind: e2e`).

**Phase 3 (bootstrap 제안):** §13 P3에서 다룹니다.
- scan이 `playwright.config.*`, `cypress.config.*`, package.json의 `dev`·`start` 스크립트, `docker-compose.yml`, Spring Boot·FastAPI 진입점을 감지합니다.
- analyze 프롬프트가 `run` 명령과 주요 흐름 5개의 feature map 초안을 제안하고, 결정 콘솔 카드로 확정합니다.

### 9. property·differential (D9, D10)

**property:**
- detectors가 의존성 목록에서 property 도구를 감지해 `tests.property_tool`에 넣습니다.
  - TS: `fast-check`
  - Python: `hypothesis`
  - JVM: `net.jqwik`, `io.kotest:kotest-property`
- plan-decompose 규칙:
  - 대상이 **순수 함수**(파서, 포매터, 계산, 직렬화)이거나 **risk_paths 안의 계산 로직**이면 `**Property:**`를 평문으로 제안합니다.
  - property 유형은 round-trip, invariant, idempotency, equivalence 중에서 고릅니다.
  - property 도구가 없으면 "개발 의존성 추가" 선행 task를 제안합니다.
- execute dispatch 계약: property가 찾아낸 최소 실패 사례(shrunk)는 **예시 기반 회귀 테스트로 추가 저장**합니다.

**differential:**
- intake가 `migration`으로 분류하면 plan-spec이 `## Differential` 절을 필수로 만듭니다.
  - **oracle:** 옛 시스템 실행 방법(명령·엔드포인트·함수)
  - **입력 원천:** 생성기 또는 저장된 샘플 경로
  - **정규화 규칙:** 순서, 타임스탬프, ID 등
  - **승인된 차이 목록:** `doc/specs/<slug>/differential.md`에 둡니다. 행마다 **사유가 필수**입니다.
  - **옛 시스템 제거 task:** 마지막 task로 둡니다.
- **`differential` skill** (`verification.differential: auto`면 렌더):
  1. 두 시스템에 같은 입력을 넣습니다.
  2. 정규화한 뒤 비교합니다.
  3. 불일치를 증거의 `differential`에 기록합니다.
- 해당 slug의 gate tier에 `differential` 단계를 추가합니다. 승인 목록에 없는 불일치가 있으면 gate는 fail입니다.

### 10. 교훈 고정 (D11)

**트리거:**
- (a) verify에서 사람에게 escalate된 task가 해결됐을 때
- (b) feedback loop에서 리뷰 지적을 해결했을 때
- (c) flaky가 수정됐을 때

**feedback-resolve 마지막 단계(신규 "교훈 고정"):**

1. 지적이나 실패의 **재발 조건**을 한 문장으로 적습니다.
2. 고정 수단을 다음 우선순위로 고릅니다.
   1. **테스트:** 대상 레포 worktree에 회귀 테스트를 추가합니다. 같은 PR에 포함하고 red-check를 적용합니다.
   2. **rule:** `.claude/rules/domain-<rule>.md`에 항목을 추가하거나 `domain-lessons.md`를 만듭니다.
   3. **hook:** `.claude/settings.json` hook을 **제안만** 합니다. 실행 동작을 바꾸므로 🚧 사람 승인을 받은 뒤 적용합니다.
3. 셋 다 맞지 않으면 `doc/lessons.md`에 다음을 기록합니다: 날짜, slug, 재발 조건, 고정하지 못한 사유, 재검토 시점.
4. `bin/run-log lesson '{"slug","kind":"test|rule|hook|note","ref"}'`로 기록합니다.

PR 본문 증거 요약에 "고정된 교훈" 행을 넣습니다.

### 11. 루프 건강도 (개선안 9)

`bin/evidence health`는 증거 파일과 `logs/runs/*.jsonl`을 집계합니다.

| 지표 | 정의 | 경고 기준 |
|---|---|---|
| fast p50 / p95 | unit별 fast tier 총 소요 시간 | p95가 `fast_budget_sec` 초과. **같은 unit에서 연속 `fast_budget_alert_after`(2)회 초과하면 🛑 사람에게 알림**(OQ6, 차단하지 않음) |
| flaky open | `doc/quarantine.md`의 open 수 | ≥ 1 |
| red-check 실패율 | non-discriminating·no-tests ÷ red-check 시도 | > 20% |
| 재dispatch 수 | task당 verify fail 후 재dispatch 평균 | > 1.5 |
| 판정 단계 분포 | L0'/L1/L2/L3/사람 비율 | 사람 비율 > 10% |
| check n/a 비율 | n/a ÷ 전체 task | > 30% |

- `bin/console --runs` 런 요약 HTML에 "루프 건강도" 절을 추가합니다.
- 경고가 있으면 개선 task를 제안합니다(예: "api fast.test p95 142초 — 관련 테스트 필터 도입"). `nightly-maintenance`(비활성 템플릿)도 이 경고를 입력으로 씁니다.

### 12. 리뷰어 독립성 (개선안 11)

**`doc/dispatch-contract.md`에 "리뷰 dispatch" 절을 신설합니다.**
- **입력:** 수용 기준, `bin/evidence render --task`가 만든 증거 요약, `git diff <base_sha>`
- **금지:** engineer의 보고 서술, 이전 대화, 구현 의도 설명은 넣지 않습니다(**새 컨텍스트**).
- **질문 항목:**
  1. 이 테스트들은 **그럴듯하지만 틀린 구현**을 구별합니까? 구별하지 못하는 변형 예를 하나 드세요.
  2. 수용 기준 중 check가 실제로 검사하지 않는 것이 있습니까?
  3. check 면제(n/a·refactor) 사유가 타당합니까?

reviewer·senior-reviewer 에이전트 정의(`_macros/agent.j2`)에 같은 질문을 반영합니다.

### 13. skill·rule 변경 요약

| 파일 | 변경 |
|---|---|
| `skills/plan-decompose` | task 형식에 `**Check:**`(kind + ref, 또는 `n/a — 사유` / `refactor`), `**Criteria→Check:**` 표, `**Property:**`(선택) 추가. check_first=required면 Check 누락 task를 만들지 않습니다 |
| `skills/plan-spec` | Testing Strategy에 check 종류 지정. migration이면 `## Differential` 필수 |
| `skills/execute` | dispatch 계약을 ① check 작성 → `bin/verify --expect red` → ② 구현 → `bin/verify --tier fast` 순서로 바꿉니다. execute 종료 시 unit별 `bin/verify --tier gate`. `bin/evidence init` 호출 |
| `skills/verify` | L0 = `bin/verify --red-check`, L0' = `bin/evidence check`, L1 질문 교체, flaky 분기(§7), 리뷰 dispatch 계약(§12), 끝에 `bin/evidence render` |
| `skills/pr` | gate 증거가 없거나 실패하면 PR 생성을 거부합니다. 본문에 증거 요약 표(task·check·red→green·red-check·gate·판정 단계·flaky·교훈)와 팩토리 경로 `doc/specs/<slug>/05-evidence.html`을 넣습니다 |
| `skills/intake` | `migration` 분류 시 spec에 differential 요구 표시 |
| `skills/feedback-resolve` | §10 교훈 고정 단계 |
| `skills/app-drive` (신규, 조건부) | §8 |
| `skills/differential` (신규, 조건부) | §9 |
| `rules/judge-cascade` | L0' 추가, 재실행 금지 규칙, criteria-coverage, red-check |
| `rules/loops` | verify·execute 순서도 갱신 |
| `doc/standards/testing.md` (신규) | 결정성(시드·시계·네트워크·격리 상태), 짧은 출력(reporter 설정), E2E는 소수의 고가치 흐름, property 작성법, 생성된 테스트 검토 |
| `doc/quarantine.md`·`doc/lessons.md`·`doc/feature-map.md` (신규) | 빈 상태 문장을 포함한 초기 파일 |

### 14. 시드(bootstrap) 측 변경

| 모듈 | 변경 |
|---|---|
| `detectors/*` | `tests.globs`, junit 경로 제안, property·e2e 도구 감지, fast/gate 명령 템플릿(§2.1 표), Maven `-am` 수정 |
| `compose.py` | verify 2단계 정규화, `verification` 기본값, `tests` 기본값, `run: null` |
| `decide.py` / 콘솔 | verify 카드를 unit별 fast/gate 2열로 바꿉니다. 직접 입력 형식은 `fast: …; gate: …`. `parse_verify_text`를 확장합니다 |
| `check.py` (DoD) | fast와 gate를 모두 실제로 실행합니다. fast 시간이 예산을 넘으면 STATUS에 경고를 남깁니다(실패는 아님). `$CHANGED_FILES`가 빈 상태에서 전체 실행 경로를 검증합니다. 새 skill·doc 구조를 검사합니다 |
| `render.py` | `bin/verify`·`bin/evidence` 설치, 조건부 skill 렌더 |
| `reports.py` | 개요 HTML에 verify tier·예산·check_first를 표시하고, 런 요약에 건강도 절을 추가합니다 |
| `models.LOOP_DEFAULTS` 등 | 변경 없음 |

## User Experience

- **bootstrap 사용자:**
  - 결정 콘솔의 verify 카드가 fast/gate 2열로 바뀝니다.
  - DoD 단계는 fast와 gate를 차례로 실행하고, fast 소요 시간을 보여줍니다.
  - 그 밖의 흐름은 같습니다.
- **팩토리 사용자(사람):**
  - task 완료 보고 대신 **증거 표**를 봅니다. 표에는 check, red→green, red-check, fast 시간, 판정 단계가 들어 있습니다.
  - flaky가 생기면 즉시 3지선다 질문을 받습니다.
  - PR 본문에서 증거 요약을 보고 merge를 판단합니다.
- **에이전트:**
  - fast 출력이 짧아져 실패 위치가 명확해집니다.
  - "완료"를 주장하는 것만으로는 통과할 수 없습니다.
  - 테스트를 먼저 쓰지 않으면 verify에서 거부됩니다.

## Testing Strategy

### Unit Tests (pytest)

- **`bin/verify`:** 가짜 명령으로 확인합니다.
  - pass / fail / 타임아웃
  - flaky: 카운터 파일로 1회째 실패, 2회째 통과
  - 출력 절단(줄 수·바이트)
  - JUnit XML 파싱과 휴리스틱 파싱
  - 고정 환경변수 주입
  - `$CHANGED_FILES`가 비었을 때의 처리
  - 예산 초과 표시
  - 각 테스트는 실패할 수 있도록 작성합니다. 예: flaky 판별을 끄면 테스트가 실패해야 합니다.
- **red-check:** 임시 git 레포 fixture로 확인합니다.
  - 구별하는 테스트 → ok
  - 항상 통과하는 테스트 → non-discriminating
  - 테스트 변경 없음 → no-tests
  - 새 파일만 추가된 구현 → 삭제 후 compile 실패, 즉 ok(compile)
  - refactor 면제
  - 임시 worktree 정리. 예외가 발생한 경우도 포함합니다.
- **`bin/evidence check`:** §5 판정 표의 모든 행을 케이스로 만듭니다(표 기반 매개변수화). `init`의 03-tasks 파싱, `render`의 HTML(guard·placeholder), `quarantine`의 상태 전이, `health`의 지표 계산도 확인합니다.
- **compose:** 평문 verify를 2단계로 바꾸는 정규화, `verification` 기본값, 스키마 위반 케이스(fast 없음, check_first인데 test 없음).
- **detectors:** fixture 레포별 `tests.globs`·도구 감지, Maven `-am`.
- **템플릿 렌더:** 조건부 skill(app-drive는 run이 있을 때만, differential은 auto일 때만), Codex 미러 동일성.

### Integration / E2E

- fixture 4종의 E2E 기대값을 갱신합니다. 갱신 대상은 `factory.yaml`의 2단계 verify, 새 bin·doc, DoD의 fast·gate 실행입니다.
- **신규 시나리오 `loop-sim`:**
  1. 생성된 팩토리 안에서 ts fixture에 대한 가상 task를 대상으로 `bin/wt create`부터 시작합니다.
  2. 테스트를 추가하고 `--expect red`를 실행합니다.
  3. 구현을 추가하고 `--tier fast --red-check`를 실행합니다.
  4. `bin/evidence check`를 실행합니다.
  5. `--tier gate`를 실행합니다.
  6. `bin/evidence render`를 실행합니다.
  - LLM 없이 결정적으로 돕니다. 같은 흐름에 "항상 통과 테스트"를 넣으면 반드시 실패해야 합니다.

### Judge 회귀

- `tests/judge/cases/criteria-coverage.yaml`을 신설합니다(약 16건).
  - 모든 기준 대응(yes)
  - 기준 1개 누락(no)
  - check가 다른 것을 검사(no)
  - 대응 관계 불명(unclear)
- `intake-type.yaml`에 migration 케이스를 4건 이상 추가합니다.
- Jev와 Haiku를 실측해 `judge.routes` 기본값을 확정하고, 기준선 리포트를 갱신합니다.

## Performance Considerations

- **red-check 비용:**
  - 임시 worktree를 만들고 fast.test를 1회 더 실행합니다. 대략 fast.test 시간 + 1~2초입니다.
  - 의존성 디렉토리는 심볼릭 링크로 재사용해 설치 비용을 없앱니다.
  - JVM은 Gradle 데몬과 빌드 캐시로 완화합니다.
- **flaky 재실행:** 실패한 명령만 재실행하므로 정상 경로에는 비용이 없습니다.
- **L1 비용 감소:** task-done 판정이 대부분 L0'(모델 없음)로 옮겨갑니다. Jev 호출은 task당 2회(coverage·scope-drift)로 이전과 같은 수준이고, Haiku로 escalate되는 경로는 줄어듭니다.
- **fast 예산 60초:** 넘어도 차단하지 않습니다. 경고와 개선 task를 제안하고, 같은 unit에서 2회 연속 넘으면 사람에게 알립니다(OQ6). 연속 횟수는 `bin/verify`가 `logs/evidence/_budget.json`에 unit별로 관리합니다.

## Security Considerations

- 고정 실행 환경은 기존 환경을 **보존한 채 덮어쓰기만** 합니다. 비밀 변수를 지우거나 새로 주입하지 않습니다.
- 증거 JSON과 05-evidence에는 실패 메시지 일부가 들어갑니다. 출력 절단 전에 기존 redaction 패턴(`*_KEY`·`*_TOKEN`·`Bearer …`)으로 마스킹합니다.
- Jev로는 기준·check 참조·테스트 이름·diff 요약만 보냅니다. 기존 원칙과 같고, 소스 원문은 보내지 않습니다.
- red-check 임시 worktree는 `<factory>/.worktrees/.redcheck-*`에 만들고, 종료 trap으로 제거합니다. 경로가 팩토리 밖으로 나가지 않는지 검증합니다.
- `app-drive`는 로컬 기동만 허용합니다. 운영 URL에 대한 E2E는 🚧 gate 대상입니다.
- 교훈 고정의 hook 적용은 🚧 사람 승인을 거칩니다.

## Documentation

- 시드 README:
  - §1 개념에 "검증 루프(check-first, red-check, fast/gate, flaky 격리, 증거)"를 추가합니다.
  - §5 구조도에 `bin/verify`·`bin/evidence`와 새 doc을 추가합니다.
- 생성물: `doc/standards/testing.md`, `rules/judge-cascade.md`, `doc/dispatch-contract.md`를 갱신합니다.
- `tests/judge/README.md`의 기준선 표를 갱신합니다.
- 모든 md 산출물에 HTML을 함께 만듭니다(프로젝트 규칙).

## Implementation Phases

### Phase 1: 증거 기반 verify 핵심 (개선안 1·2·3·4·7·10·11)

1. 스키마와 compose: verify 2단계, `tests`, `verification`, `run: null`, 정규화. detectors는 globs와 fast/gate 템플릿, Maven `-am`
2. `bin/verify`: 실행, 요약, 고정 환경, flaky, `--expect red`, 예산, 증거 append
3. red-check
4. `bin/evidence`: init, check, add-judgment, render, quarantine
5. 판정 질문: criteria-coverage 신설, intake-type에 migration 추가, 회귀 케이스와 실측, routes 확정
6. skill·rule: decompose, execute, verify, pr, judge-cascade, dispatch-contract(리뷰), testing standard, quarantine doc
7. DoD(check.py)·결정 콘솔 verify 카드·개요 HTML
8. fixture E2E 갱신과 `loop-sim` 시나리오

### Phase 2: oracle 확장과 학습 (개선안 5 자리·6·8·9)

1. property: 도구 감지, decompose 규칙, 최소 실패 사례 저장 계약
2. differential: plan-spec 절, `differential` skill, gate 단계, 승인 차이 문서
3. 교훈 고정: feedback-resolve, `doc/lessons.md`, run-log `lesson`, PR 행
4. 루프 건강도: `bin/evidence health`, 런 요약 절, nightly 입력
5. `app-drive` skill과 `doc/feature-map.md` 템플릿. 수동으로 채운 `run`으로 동작합니다

### Phase 3: bootstrap 제안 (D8 2차)

1. scan: E2E 설정, dev·start 스크립트, compose 파일, 프레임워크 진입점 감지
2. analyze 프롬프트·스키마: `run`과 feature map 초안 제안
3. 결정 콘솔: run 명령과 feature map 확정 카드
4. fixture에 E2E와 run을 갖춘 시나리오를 추가하고, README와 문서를 마무리합니다

## Open Questions

### Resolved (2026-10-15, `02-specification.html` 결정 콘솔)

| # | 결정 | 반영 위치 |
|---|---|---|
| OQ1 | 같은 파일 스택은 `red_check: unsupported` → L0' escalate + L2 리뷰어 질문 1 필수 | §3-7, §5 |
| OQ2 | gate는 execute 종료 시 unit별, pr이 증거 확인 | §1, §13 |
| OQ3 | 격리 테스트의 스택별 skip 패치를 **제안 diff로 생성**(사람 승인 후 적용) | §7 |
| OQ4 | 교훈 고정 hook은 제안만, 🚧 승인 후 적용 | §10 |
| OQ5 | criteria-coverage는 Jev 일치율 85% 미만 또는 확신 오판 ≥1이면 Haiku | §6 |
| OQ6 | fast 예산 2회 연속 초과 시 사람 알림(차단 없음) | §2.2, §11 |
| OQ7 | red-check는 이번 task에서 변경·추가된 테스트 파일만 | §3-7 |

## References

- Addy Osmani, *Agentic Verification* — https://addyo.substack.com/p/agentic-verification
- Addy Osmani, *Loop Engineering*, *Software Factories, Light and Dark*
- fast-check, Hypothesis, jqwik (property-based testing)
- Playwright MCP (`@playwright/mcp`)
- 기존 설계: `doc/specs/software-factory-bootstrapper/02-specification.md` §판정 cascade, `tests/judge/README.md`

## Changelog

### 2026-10-15 — 초안 (01-brainstorm 결정 D1~D12 반영)

- D1: 개선안 1~11을 전부 이 사양에 포함합니다. D8과 충돌하지 않도록 bootstrap 분석 제안만 Phase 3으로 분리했습니다.
- D2~D12: 각 절에 반영했습니다(§2 스키마, §3 bin/verify, §5 판정, §7 flaky, §9 property·differential, §10 교훈).

### 2026-10-15 — Open Questions 결정 반영

- OQ3·OQ6은 추천안과 다르게 결정되었습니다: 격리 skip 패치 제안 diff 생성(`quarantine propose-skip`), fast 예산 2회 연속 초과 시 사람 알림(`fast_budget_alert_after`).
- 나머지(OQ1·2·4·5·7)는 추천안대로 확정했습니다.

### 2026-10-15 — MVP 구현 중 확정·변경

- **task_base 추가(§3·§4):** 변경 파일과 red-check의 기준은 worktree 생성 시점이 아니라 task 시작 시점입니다. 이 시점은 `bin/evidence init` 이 기록한 worktree HEAD이고, 없으면 첫 `--expect red` 시도의 HEAD를 씁니다. 같은 worktree에서 앞 task를 커밋한 뒤 뒤 task의 non-discriminating 테스트를 놓치던 결함을 막기 위한 변경입니다(loop-sim에서 발견)
- **refactor 기준선(§5):** "변경 전 기준선 green"은 task_base 대비 변경 파일이 없는 fast tier 통과 기록으로 정의합니다
- **판정 라우팅(§6, OQ5):** criteria-coverage는 Jev 75~88%로 기준에 못 미쳐 Haiku로 보냅니다. 같은 기준으로 task-done(n/a 전용, Jev 75~92%)도 Haiku로 보냅니다. criteria-coverage 문구는 판단 절차(짝 대조 → 핵심 조건 → 실행 여부)를 명시하도록 개정했습니다
- **증거 스키마 위치(§2.3):** 시드 `schemas/evidence.schema.json` 에 둡니다. 팩토리에는 `.factory/schemas/` 로 설치됩니다
- **DoD 예산 경고(§14):** 경고는 STATUS가 아니라 verify 리포트와 터미널 출력에 남깁니다. STATUS는 한 단어로 유지합니다
- **결정 콘솔 직접 입력(§14):** `fast: lint=…, test=…; gate: build=…` 블록 형식과 평면 형식을 모두 받습니다. 선택지 위에 덮어쓸 때 평면 `test` 는 fast·gate를 모두 대체하고 `test_all` 대체 명령은 버립니다

### 2026-10-15 — P2·P3 구현 반영

- **differential CLI(§9):** `add-differential` 대신 `bin/evidence differential approve`(사유 필수)와 `record`(하네스 결과 대조 → `<unit>-gate` 증거, 미승인 불일치 = gate 실패)로 나눴습니다
- **E2E gate(§8):** 결정 콘솔 E2E 카드의 추천은 "추가 안 함"입니다. DoD가 gate를 실제로 실행하기 때문입니다
- **feature map(§8):** 채택한 초안은 `doc/feature-map.md` 에만 렌더합니다(`factory.yaml` 에 넣지 않음)
- **plan-decompose·feedback-resolve:** 설정에 따라 지시가 달라지도록 `.j2` 템플릿으로 전환했습니다(property 모드, lessons 모드)
