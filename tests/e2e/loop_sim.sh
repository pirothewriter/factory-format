#!/usr/bin/env bash
# 생성된 팩토리 안에서 검증 루프를 결정적으로 한 바퀴 돈다 (LLM·네트워크 없음).
#   worktree → 증거 초기화 → check 작성·red → 구현 → fast+red-check → L0' 판정 → gate → 05-evidence
# 부정 시나리오: 항상 통과하는 테스트(non-discriminating), flaky, red 기록 생략 — 각각 반드시 거부되어야 한다.
set -euo pipefail
SEED="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$SEED/.venv/bin/python"
FX="$SEED/tests/fixtures"
FAILS=0
fail() { printf '  ✗ %s\n' "$*"; FAILS=$((FAILS + 1)); }
ok()   { printf '  ✓ %s\n' "$*"; }
expect() {  # expect <기대 코드> <설명> <명령...>
  local want="$1" desc="$2"; shift 2
  set +e; "$@" > "$T/last.log" 2>&1; local got=$?; set -e
  if [ "$got" = "$want" ]; then ok "$desc (종료 $got)"; else fail "$desc — 기대 $want, 실제 $got"; sed 's/^/      /' "$T/last.log" | tail -15; fi
}

T="$(mktemp -d "${TMPDIR:-/tmp}/factory-loopsim.XXXXXX")"
mkdir -p "$T/repos" "$T/out" "$T/bin"
printf '#!/bin/sh\necho "claude called: $*" >> "%s/claude-calls.log"\nexit 99\n' "$T" > "$T/bin/claude"
chmod +x "$T/bin/claude"
for r in ts-polyrepo-api ts-polyrepo-web; do
  cp -R "$FX/repos/$r" "$T/repos/$r"
  git -C "$T/repos/$r" init -q -b main
  git -C "$T/repos/$r" -c user.email=e2e@test -c user.name=e2e add -A
  git -C "$T/repos/$r" -c user.email=e2e@test -c user.name=e2e commit -q -m init
  mkdir -p "$T/repos/$r/node_modules"
done
sed "s|__OUT__|$T/out|" "$FX/answers/ts-polyrepo.yaml" > "$T/repos/answers.yaml"

printf '\n== loop-sim: 팩토리 생성\n'
PATH="$T/bin:$PATH" FACTORY_RUN_ID="e2e-ts-polyrepo" FACTORY_WORK_ROOT="$T/work" FACTORY_NO_BROWSER=1 \
  FACTORY_SKIP_VENV=1 FACTORY_SKIP_CLAUDE_CHECK=1 \
  "$SEED/bootstrap.sh" --answers "$T/repos/answers.yaml" --analysis-fixture "$FX/analysis/ts-polyrepo" \
  --decisions "$FX/decisions/ts-polyrepo.json" --yes > "$T/bootstrap.log" 2>&1 || { tail -30 "$T/bootstrap.log"; exit 1; }
F="$T/out/factory"
REPO="$T/repos/ts-polyrepo-api"
ok "팩토리 생성: $F"

# api unit의 verify를 셸 기반 테스트 러너로 바꾼다(노드 러너 없이도 red/green이 갈리게)
"$PY" - "$F/factory.yaml" <<'PYEOF'
import sys, yaml
p = sys.argv[1]
cfg = yaml.safe_load(open(p, encoding="utf-8"))
u = next(u for u in cfg["units"] if u["id"] == "ts-polyrepo-api")
u["verify"] = {
    "fast": {"lint": "true",
             "test": 'for t in $CHANGED_TESTS; do sh "$t" || exit 1; done',
             "test_all": 'for t in tests/*.test.sh; do [ -e "$t" ] || continue; sh "$t" || exit 1; done'},
    "gate": {"test": 'for t in tests/*.test.sh; do [ -e "$t" ] || continue; sh "$t" || exit 1; done'},
}
u["tests"] = {"globs": ["tests/**"]}
open(p, "w", encoding="utf-8").write(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
PYEOF
mkdir -p "$F/doc/specs/cart"
cat > "$F/doc/specs/cart/03-tasks.md" <<'MD'
# Tasks: cart

## Phase 1: Core

### Task 1.1: 합계 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/sum.test.sh › add

**Criteria→Check:**
| 기준 | Check |
|---|---|
| add 1 2 = 3 | tests/sum.test.sh › add |

### Task 1.2: 곱 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/mul.test.sh

### Task 1.3: 가끔 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/flaky.test.sh

### Task 1.4: red 생략 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/neg.test.sh
MD
run() { FACTORY_ROOT="$F" "$PY" "$F/bin/$1" "${@:2}"; }
commit() { git -C "$WT" -c user.email=e2e@test -c user.name=e2e add -A; git -C "$WT" -c user.email=e2e@test -c user.name=e2e commit -q -m "$1"; }

printf '\n== 정상 경로 (task 1.1)\n'
expect 0 "bin/wt create" run wt create ts-polyrepo-api cart
WT="$(FACTORY_ROOT="$F" "$PY" "$F/bin/wt" path ts-polyrepo-api cart 2>/dev/null)"
expect 0 "evidence init 1.1" run evidence init cart 1.1
mkdir -p "$WT/src" "$WT/tests"
printf '. src/sum.sh || exit 1\n[ "$(add 1 2)" = 3 ] || { echo "AssertionError: expected 3 got $(add 1 2)"; exit 1; }\n' > "$WT/tests/sum.test.sh"
expect 0 "check 먼저 — red 확인" run verify ts-polyrepo-api cart --tier fast --task 1.1 --expect red
printf 'add() { echo $(($1 + $2)); }\n' > "$WT/src/sum.sh"
expect 0 "구현 후 fast + red-check" run verify ts-polyrepo-api cart --tier fast --task 1.1 --red-check
expect 0 "L0' 판정 통과 후보" run evidence check cart 1.1
grep -q "L1: criteria-coverage, scope-drift" "$T/last.log" && ok "다음 단계 = L1 criteria-coverage·scope-drift" || fail "L1 지시 없음"
commit "task 1.1"

printf '\n== 부정 1: 항상 통과하는 테스트 (task 1.2)\n'
expect 0 "evidence init 1.2 (task_base = 현재 HEAD)" run evidence init cart 1.2
printf 'exit 0\n' > "$WT/tests/mul.test.sh"
printf 'mul() { echo $(($1 * $2)); }\n' > "$WT/src/mul.sh"
expect 1 "red 기대인데 통과 → unexpected-pass" run verify ts-polyrepo-api cart --tier fast --task 1.2 --expect red
expect 1 "red-check non-discriminating" run verify ts-polyrepo-api cart --tier fast --task 1.2 --red-check
grep -q "non-discriminating" "$T/last.log" && ok "출력에 non-discriminating" || fail "non-discriminating 표시 없음"
expect 1 "L0' 거부" run evidence check cart 1.2
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== 부정 2: flaky (task 1.3)\n'
expect 0 "evidence init 1.3" run evidence init cart 1.3
printf 'n=$(cat "$TMPDIR_FLAKY/cnt" 2>/dev/null || echo 0); echo $((n+1)) > "$TMPDIR_FLAKY/cnt"; [ "$n" -ge 1 ] || { echo "FAIL  tests/flaky.test.sh > sometimes"; exit 1; }\n' > "$WT/tests/flaky.test.sh"
export TMPDIR_FLAKY="$T"
expect 5 "재실행으로 결과가 바뀜 → flaky(통과 아님)" run verify ts-polyrepo-api cart --tier fast --task 1.3
expect 5 "L0'도 flaky" run evidence check cart 1.3
expect 0 "격리 등록" run evidence quarantine add --unit ts-polyrepo-api --test "tests/flaky.test.sh > sometimes" --slug cart --task 1.3 --evidence logs/evidence/cart/1.3.json
grep -q "| Q-" "$F/doc/quarantine.md" && ok "doc/quarantine.md에 행 추가" || fail "격리 행 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== 부정 3: red 기록 생략 (task 1.4)\n'
expect 0 "evidence init 1.4" run evidence init cart 1.4
printf '. src/neg.sh || exit 1\n[ "$(neg 2)" = -2 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/neg.test.sh"
printf 'neg() { echo $((0 - $1)); }\n' > "$WT/src/neg.sh"
expect 0 "fast + red-check 자체는 통과" run verify ts-polyrepo-api cart --tier fast --task 1.4 --red-check
expect 1 "L0' check-first 위반으로 거부" run evidence check cart 1.4
grep -q "check-first" "$T/last.log" && ok "사유 = check-first 위반" || fail "check-first 사유 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== gate와 증거 문서\n'
expect 0 "gate tier (unit 전체)" run verify ts-polyrepo-api cart --tier gate
expect 0 "evidence render" run evidence render cart
[ -s "$F/doc/specs/cart/05-evidence.html" ] && ok "05-evidence.html 생성" || fail "05-evidence.html 없음"
grep -q "✓ red → green" "$F/doc/specs/cart/05-evidence.md" && ok "증거 표에 red → green" || fail "red → green 표시 없음"
expect 0 "PR 본문 요약" run evidence render cart --pr-body
grep -q "ts-polyrepo-api ✓" "$T/last.log" && ok "PR 요약에 gate 통과" || fail "PR 요약에 gate 없음"
[ ! -s "$T/claude-calls.log" ] && ok "LLM 호출 0회" || fail "claude가 호출됨"

printf '\n'
if [ "$FAILS" = 0 ]; then rm -rf "$T"; echo "loop-sim 전체 통과"; else echo "loop-sim 실패 ${FAILS}건 (작업 디렉토리 보존: $T)"; exit 1; fi
