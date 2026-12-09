#!/usr/bin/env bash
# 생성된 팩토리 안에서 검증 루프를 결정적으로 한 바퀴 돈다 (LLM·네트워크 없음).
#   worktree → 증거 초기화 → check 작성·red → 구현 → fast+red-check → L0' 판정 → gate → 05-evidence
# 부정 시나리오: 항상 통과하는 테스트(non-discriminating), flaky, red 기록 생략, 기존 테스트 삭제 — 각각 반드시 거부되어야 한다.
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
u["risk_paths"] = ["src/payments/**"]
u["zones"] = {"yellow": ["src/legacy/**"]}
w = next(u for u in cfg["units"] if u["id"] == "ts-polyrepo-web")
w["verify"] = {"fast": {"typecheck": "true"}, "gate": {"build": "true"}}   # 테스트 러너 없는 unit(S0)
w["check_first"] = "advisory"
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

### Task 1.5: 웹 문구 [MVP]
**Unit:** ts-polyrepo-web
**Check:** unit: (테스트 러너 없음)

### Task 1.6: 결제 수수료 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/fee.test.sh

### Task 1.7: 결제 한도 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/limit.test.sh
**Check Author:** qa-engineer

### Task 1.8: 뺄셈 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/sub.test.sh

### Task 1.9: 나눗셈 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/div.test.sh
**Budget:** attempts 2

### Task 1.10: 레거시 할인 [MVP]
**Unit:** ts-polyrepo-api
**Check:** unit: tests/disc.test.sh
MD
BOOK=0; VERIFIES=0
run() {  # 장부성 호출(evidence·run-log)과 verify 횟수를 센다(개편 Phase 2.1 — verify 1회당 장부 1 이하)
  case "$1" in evidence|run-log) BOOK=$((BOOK + 1)) ;; verify) VERIFIES=$((VERIFIES + 1)) ;; esac
  FACTORY_ROOT="$F" "$PY" "$F/bin/$1" "${@:2}"
}
commit() { git -C "$WT" -c user.email=e2e@test -c user.name=e2e add -A; git -C "$WT" -c user.email=e2e@test -c user.name=e2e commit -q -m "$1"; }

printf '\n== 정상 경로 (task 1.1)\n'
expect 0 "bin/wt create" run wt create ts-polyrepo-api cart
WT="$(FACTORY_ROOT="$F" "$PY" "$F/bin/wt" path ts-polyrepo-api cart 2>/dev/null)"
BOOK=0; VERIFIES=0
mkdir -p "$WT/src" "$WT/tests"
printf '. src/sum.sh || exit 1\n[ "$(add 1 2)" = 3 ] || { echo "AssertionError: expected 3 got $(add 1 2)"; exit 1; }\n' > "$WT/tests/sum.test.sh"
expect 0 "check 먼저 — red 확인(증거 파일 자동 생성)" run verify ts-polyrepo-api cart --tier fast --task 1.1 --expect red
grep -q "증거 초기화(자동)" "$T/last.log" && ok "bin/evidence init 없이 증거 생성" || fail "자동 init 없음"
printf 'add() { echo $(($1 + $2)); }\n' > "$WT/src/sum.sh"
expect 0 "구현 후 fast + red-check (+ L0' 판정)" run verify ts-polyrepo-api cart --tier fast --task 1.1 --red-check
grep -q "L0' 판정: pass (코드 0)" "$T/last.log" && ok "verify 출력에 L0' 판정" || fail "L0' 판정 블록 없음"
grep -q "L1" "$T/last.log" && fail "L1 지시가 남아 있음" || ok "다음 단계 지시 없음(L1 judge 삭제)"
[ "$BOOK" -le "$VERIFIES" ] && ok "장부성 호출 $BOOK / verify $VERIFIES (1회당 1 이하)" || fail "장부성 호출 $BOOK > verify $VERIFIES"
expect 0 "evidence status" run evidence status cart
grep -q "1.1 *green" "$T/last.log" && ok "status에 task 1.1 green" || fail "status 표시 오류"
"$PY" -c "import json,sys; s=json.load(open(sys.argv[1]))['strength']; sys.exit(0 if (s['achieved'],s['required'])==('S2','S2') else 1)" \
  "$F/logs/evidence/cart/1.1.json" && ok "증거에 강도 기록(S2/S2)" || fail "증거 strength 없음"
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

printf '\n== 강도 1: 테스트 러너 없는 unit (task 1.5, S0)\n'
expect 0 "bin/wt create (web)" run wt create ts-polyrepo-web cart
WTW="$(FACTORY_ROOT="$F" "$PY" "$F/bin/wt" path ts-polyrepo-web cart 2>/dev/null)"
expect 0 "evidence init 1.5" run evidence init cart 1.5
printf 'export const label = "주문"\n' > "$WTW/src/label.ts"
expect 0 "fast(typecheck만) + red-check(advisory → exempt)" run verify ts-polyrepo-web cart --tier fast --task 1.5 --red-check
expect 3 "L0' — 강도 S0 < S2, 사람 확인" run evidence check cart 1.5
grep -q "HUMAN_REQUIRED: strength" "$T/last.log" && ok "HUMAN_REQUIRED: strength" || fail "HUMAN_REQUIRED 없음"
git -C "$WTW" checkout -q -- . && git -C "$WTW" clean -qfd

printf '\n== 강도 2: risk_paths 접촉 unit 테스트 (task 1.6, S2 < S3)\n'
expect 0 "evidence init 1.6" run evidence init cart 1.6
mkdir -p "$WT/src/payments"
printf '. src/payments/fee.sh || exit 1\n[ "$(fee 1000)" = 30 ] || { echo "AssertionError: expected 30 got $(fee 1000)"; exit 1; }\n' > "$WT/tests/fee.test.sh"
expect 0 "red" run verify ts-polyrepo-api cart --tier fast --task 1.6 --expect red --by ts-polyrepo-api-engineer
printf 'fee() { echo $(($1 * 3 / 100)); }\n' > "$WT/src/payments/fee.sh"
expect 0 "fast + red-check" run verify ts-polyrepo-api cart --tier fast --task 1.6 --red-check
expect 3 "L0' — 강도 1단계 부족(lit 승격)" run evidence check cart 1.6
grep -q "LIT: strength" "$T/last.log" && ! grep -q "HUMAN_REQUIRED" "$T/last.log" && ok "LIT(사람까지는 아님)" || fail "LIT 표지 오류"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== 작성자 분리 위반 (task 1.7)\n'
expect 0 "evidence init 1.7 (Check Author qa-engineer)" run evidence init cart 1.7
printf '. src/limit.sh || exit 1\n[ "$(limit)" = 100 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/limit.test.sh"
expect 0 "engineer가 red 기록" run verify ts-polyrepo-api cart --tier fast --task 1.7 --expect red --by ts-polyrepo-api-engineer
printf 'limit() { echo 100; }\n' > "$WT/src/limit.sh"
expect 0 "fast + red-check" run verify ts-polyrepo-api cart --tier fast --task 1.7 --red-check
expect 1 "L0' — 작성자 분리 위반" run evidence check cart 1.7
grep -q "작성자 분리 위반" "$T/last.log" && ok "사유 = 작성자 분리 위반" || fail "작성자 사유 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== 부정 4: 기존 테스트 삭제로 약화 (task 1.8)\n'
expect 0 "evidence init 1.8" run evidence init cart 1.8
printf '. src/sub.sh || exit 1\n[ "$(sub 3 1)" = 2 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/sub.test.sh"
expect 0 "red" run verify ts-polyrepo-api cart --tier fast --task 1.8 --expect red
printf 'sub() { echo $(($1 - $2)); }\n' > "$WT/src/sub.sh"
rm "$WT/tests/sum.test.sh"
expect 0 "fast + red-check 자체는 통과" run verify ts-polyrepo-api cart --tier fast --task 1.8 --red-check
grep -q "테스트 약화 감지" "$T/last.log" && ok "verify 출력에 테스트 약화 경고" || fail "verify 약화 경고 없음"
expect 3 "L0' — 테스트 약화로 escalate(dark 불가)" run evidence check cart 1.8
grep -q "L2_REQUIRED: test-integrity" "$T/last.log" && grep -q "테스트 파일 삭제: tests/sum.test.sh" "$T/last.log" \
  && ok "L2_REQUIRED: test-integrity + 삭제 사유" || fail "test-integrity 사유 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== 🚧 gate 기계적 강제 (PreToolUse hook)\n'
hook() { printf '%s' "$1" | FACTORY_ROOT="$F" "$PY" "$F/bin/gate-guard"; }
"$PY" -c "import json,sys; h=json.load(open(sys.argv[1]))['hooks']['PreToolUse']; sys.exit(0 if any('gate-guard' in x['command'] for m in h for x in m['hooks']) else 1)" \
  "$F/.claude/settings.json" && ok "settings.json PreToolUse에 gate-guard" || fail "gate-guard hook 등록 없음"
expect 2 "git push 직접 실행 차단" hook '{"tool_name":"Bash","tool_input":{"command":"git push origin main"}}'
grep -q "bin/wt push" "$T/last.log" && ok "대안(bin/wt push) 안내" || fail "대안 안내 없음"
expect 2 "gh pr merge 차단" hook '{"tool_name":"Bash","tool_input":{"command":"gh pr merge 1 --squash"}}'
expect 2 "대상 레포 원본 Edit 차단" hook "{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$REPO/src/x.ts\"}}"
expect 0 "worktree 안 Edit 허용" hook "{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$WT/src/x.ts\"}}"
expect 0 "bin/wt push 허용" hook '{"tool_name":"Bash","tool_input":{"command":"bin/wt push ts-polyrepo-api cart"}}'
expect 0 "draft PR 생성 허용" hook '{"tool_name":"Bash","tool_input":{"command":"gh pr create --draft --title t --body b"}}'
grep -q '"gate_block"' "$F"/logs/runs/*.jsonl && ok "막힌 시도가 런 로그(gate_block)에 기록" || fail "gate_block 기록 없음"

printf '\n== 진전 없음·예산 정지 (task 1.9)\n'
expect 0 "evidence init 1.9 (Budget 2)" run evidence init cart 1.9
printf '. src/div.sh || exit 1\n[ "$(div 6 3)" = 2 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/div.test.sh"
expect 0 "red" run verify ts-polyrepo-api cart --tier fast --task 1.9 --expect red
printf 'div() { echo 0; }\n' > "$WT/src/div.sh"
expect 1 "틀린 구현 — 실패" run verify ts-polyrepo-api cart --tier fast --task 1.9
expect 1 "코드 그대로 재실행 — 실패" run verify ts-polyrepo-api cart --tier fast --task 1.9
grep -q "🛑 NO_PROGRESS \[1.9\]" "$T/last.log" && ok "같은 diff·같은 실패 → NO_PROGRESS" || fail "NO_PROGRESS 없음"
printf 'div() { echo 1; }\n' > "$WT/src/div.sh"
expect 1 "다른 구현 — 3번째 시도(예산 2 초과)" run verify ts-polyrepo-api cart --tier fast --task 1.9
grep -q "🛑 BUDGET_STOP \[1.9\]" "$T/last.log" && ! grep -q "NO_PROGRESS" "$T/last.log" && ok "예산 초과 → BUDGET_STOP(진전은 있음)" || fail "BUDGET_STOP 표시 오류"
expect 0 "rework — 처음부터(원인 기록)" run evidence rework cart 1.9 --cause spec --reason "나눗셈 반올림 규칙이 명세에 없음"
[ ! -e "$WT/src/div.sh" ] && [ ! -e "$WT/tests/div.test.sh" ] && ok "worktree가 task 시작 시점으로" || fail "rework 후 파일이 남음"
grep -q "나눗셈 반올림 규칙" "$F/doc/specs/cart/05-feedback.md" && ok "05-feedback.md Rework 기록" || fail "Rework 기록 없음"
expect 1 "rework 뒤 red 없이 판정 — check-first부터 다시" run evidence check cart 1.9
expect 0 "런 결과 기록(blocked)" run evidence outcome cart blocked --note "loop-sim"
expect 0 "health" run evidence health --slug cart
grep -q "blocked 1" "$T/last.log" && grep -q "예산 초과 1 · 진전 없음 1" "$T/last.log" && ok "health에 런 결과·정지 집계" || fail "health 런 지표 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== yellow zone — characterization 선행 (task 1.10)\n'
mkdir -p "$WT/src/legacy"
printf 'disc() { echo $(($1 - 1)); }\n' > "$WT/src/legacy/disc.sh"
commit "legacy 코드(기존)"
expect 0 "evidence init 1.10" run evidence init cart 1.10
printf '. src/legacy/disc.sh || exit 1\n[ "$(disc 10)" = 8 ] || { echo "AssertionError: expected 8"; exit 1; }\n' > "$WT/tests/disc.test.sh"
expect 0 "red(새 동작 check: 10 → 8)" run verify ts-polyrepo-api cart --tier fast --task 1.10 --expect red
printf 'disc() { echo $(($1 - 2)); }\n' > "$WT/src/legacy/disc.sh"
expect 0 "구현 + red-check" run verify ts-polyrepo-api cart --tier fast --task 1.10 --red-check
expect 3 "L0' — yellow zone인데 characterization 없음" run evidence check cart 1.10
grep -q "CHARACTERIZE: zone-yellow" "$T/last.log" && ok "CHARACTERIZE 지시" || fail "CHARACTERIZE 없음"
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd
expect 0 "rework로 기록 정리" run evidence rework cart 1.10 --cause structure --reason "레거시 동작을 먼저 고정하지 않음"
printf '. src/legacy/disc.sh || exit 1\n[ "$(disc 5)" = 4 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/disc_char.test.sh"
expect 0 "characterization — 테스트만 바꾼 green" run verify ts-polyrepo-api cart --tier fast --task 1.10
printf '. src/legacy/disc.sh || exit 1\n[ "$(disc 10)" = 8 ] || { echo "AssertionError: expected 8"; exit 1; }\n' > "$WT/tests/disc.test.sh"
printf '. src/legacy/disc.sh || exit 1\n[ "$(disc 5)" = 3 ] || { echo "AssertionError"; exit 1; }\n' > "$WT/tests/disc_char.test.sh"
expect 0 "red(새 동작)" run verify ts-polyrepo-api cart --tier fast --task 1.10 --expect red
printf 'disc() { echo $(($1 - 2)); }\n' > "$WT/src/legacy/disc.sh"
expect 0 "구현 + red-check" run verify ts-polyrepo-api cart --tier fast --task 1.10 --red-check
expect 0 "L0' 통과 후보(characterization 있음)" run evidence check cart 1.10
git -C "$WT" checkout -q -- . && git -C "$WT" clean -qfd

printf '\n== gate와 증거 문서\n'
expect 0 "gate tier (unit 전체)" run verify ts-polyrepo-api cart --tier gate
expect 0 "evidence render" run evidence render cart
[ -s "$F/doc/specs/cart/05-evidence.html" ] && ok "05-evidence.html 생성" || fail "05-evidence.html 없음"
grep -q "✓ red → green" "$F/doc/specs/cart/05-evidence.md" && ok "증거 표에 red → green" || fail "red → green 표시 없음"
expect 0 "PR 본문 요약" run evidence render cart --pr-body
grep -q "ts-polyrepo-api ✓" "$T/last.log" && ok "PR 요약에 gate 통과" || fail "PR 요약에 gate 없음"
[ ! -s "$T/claude-calls.log" ] && ok "LLM 호출 0회" || fail "claude가 호출됨"

printf '\n== fast lane (/quick) — 정상 1 · 부정 3\n'
expect 0 "bin/wt create (quick)" run wt create ts-polyrepo-api quick1
WQ="$(FACTORY_ROOT="$F" "$PY" "$F/bin/wt" path ts-polyrepo-api quick1 2>/dev/null)"
cq() { git -C "$WQ" -c user.email=e2e@test -c user.name=e2e add -A; git -C "$WQ" -c user.email=e2e@test -c user.name=e2e commit -q -m "$1"; }
mkdir -p "$WQ/src" "$WQ/tests"
printf 'sub() { echo $(($1 - $2)); }\n' > "$WQ/src/sub.sh"
printf '. src/sub.sh || exit 1\n[ "$(sub 3 1)" = 2 ] || { echo "AssertionError"; exit 1; }\n' > "$WQ/tests/sub.test.sh"
cq "sub 추가"
expect 0 "fast green (task 없음)" run verify ts-polyrepo-api quick1 --tier fast
expect 0 "fast-lane 통과 — 전달 가능" run evidence fast-lane ts-polyrepo-api quick1
grep -q "전달 가능" "$T/last.log" && ok "전달 가능 안내" || fail "전달 가능 안내 없음"
printf 'sub() { echo $(($1 - $2 - 0)); }\n' > "$WQ/src/sub.sh"
expect 1 "부정: 커밋 안 한 변경" run evidence fast-lane ts-polyrepo-api quick1
cq "sub 수정"
expect 1 "부정: fast green 이후 코드가 바뀜" run evidence fast-lane ts-polyrepo-api quick1
grep -q "fast green 이후 코드가 바뀌었습니다" "$T/last.log" && ok "코드 변경 사유" || fail "코드 변경 사유 없음"
"$PY" -c "import sys; open(sys.argv[1],'w').write(''.join(f'v{i}() {{ echo {i}; }}\n' for i in range(450)))" "$WQ/src/big.sh"
cq "큰 변경"
expect 0 "fast green (큰 변경)" run verify ts-polyrepo-api quick1 --tier fast
expect 3 "부정: diff 상한 초과 → plan 승격" run evidence fast-lane ts-polyrepo-api quick1
git -C "$WQ" reset -q --hard HEAD~1
mkdir -p "$WQ/src/payments"
printf 'pay() { echo 1; }\n' > "$WQ/src/payments/pay.sh"
cq "결제 변경"
expect 0 "fast green (red zone 변경)" run verify ts-polyrepo-api quick1 --tier fast
expect 3 "부정: red zone 변경 → plan 승격" run evidence fast-lane ts-polyrepo-api quick1
grep -q "red zone" "$T/last.log" && ok "red zone 사유" || fail "red zone 사유 없음"

printf '\n'
if [ "$FAILS" = 0 ]; then rm -rf "$T"; echo "loop-sim 전체 통과"; else echo "loop-sim 실패 ${FAILS}건 (작업 디렉토리 보존: $T)"; exit 1; fi
