#!/usr/bin/env bash
# fixture 레포로 bootstrap.sh 전체 흐름을 검증한다 (네트워크·API 키·LLM 호출 없음).
#   tests/e2e/bootstrap_e2e.sh [시나리오...]   기본: ts-polyrepo py-uv-mono jvm-gradle-multi mixed-polyrepo ts-web-e2e
set -euo pipefail
SEED="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$SEED/.venv/bin/python"
FX="$SEED/tests/fixtures"
SCENARIOS=("$@"); [ ${#SCENARIOS[@]} -gt 0 ] || SCENARIOS=(ts-polyrepo py-uv-mono jvm-gradle-multi mixed-polyrepo ts-web-e2e)
FAILS=0
fail() { printf '  ✗ %s\n' "$*"; FAILS=$((FAILS + 1)); }
ok()   { printf '  ✓ %s\n' "$*"; }

repos_of() {
  case "$1" in
    ts-polyrepo) echo "ts-polyrepo-api ts-polyrepo-web" ;;
    py-uv-mono)  echo "py-uv-mono" ;;
    jvm-gradle-multi) echo "jvm-gradle-multi" ;;
    mixed-polyrepo)   echo "ts-polyrepo-api py-worker" ;;
    ts-web-e2e)       echo "ts-web-app" ;;
    *) echo "알 수 없는 시나리오: $1" >&2; exit 2 ;;
  esac
}

for sc in "${SCENARIOS[@]}"; do
  printf '\n== 시나리오: %s\n' "$sc"
  T="$(mktemp -d "${TMPDIR:-/tmp}/factory-e2e.XXXXXX")"
  mkdir -p "$T/repos" "$T/out" "$T/bin"
  # LLM이 호출되면 바로 드러나도록 가짜 claude를 PATH 맨 앞에 둔다
  printf '#!/bin/sh\necho "claude called: $*" >> "%s/claude-calls.log"\nexit 99\n' "$T" > "$T/bin/claude"
  chmod +x "$T/bin/claude"
  for r in $(repos_of "$sc"); do
    cp -R "$FX/repos/$r" "$T/repos/$r"
    git -C "$T/repos/$r" init -q
    git -C "$T/repos/$r" -c user.email=e2e@test -c user.name=e2e add -A
    git -C "$T/repos/$r" -c user.email=e2e@test -c user.name=e2e commit -q -m init
    # 의존성 설치 제안이 나오지 않게(오프라인)
    [ -f "$T/repos/$r/package.json" ] && mkdir -p "$T/repos/$r/node_modules"
  done
  sed "s|__OUT__|$T/out|" "$FX/answers/$sc.yaml" > "$T/repos/answers.yaml"

  set +e
  PATH="$T/bin:$PATH" FACTORY_RUN_ID="e2e-$sc" FACTORY_WORK_ROOT="$T/work" FACTORY_NO_BROWSER=1 \
    FACTORY_SKIP_VENV=1 FACTORY_SKIP_CLAUDE_CHECK=1 \
    "$SEED/bootstrap.sh" --answers "$T/repos/answers.yaml" --analysis-fixture "$FX/analysis/$sc" \
    --decisions "$FX/decisions/$sc.json" --yes > "$T/run.log" 2>&1
  code=$?
  set -e
  F="$T/out/factory"
  [ "$code" = 0 ] && ok "bootstrap 종료 코드 0" || { fail "bootstrap 종료 코드 $code"; tail -30 "$T/run.log"; }
  [ "$(cat "$F/doc/bootstrap/STATUS" 2>/dev/null)" = "ready" ] && ok "STATUS=ready" || fail "STATUS가 ready가 아님"
  if FACTORY_ROOT="$F" "$PY" "$F/bin/factory-check" --yes > "$T/check.log" 2>&1; then ok "bin/factory-check 통과"; else fail "bin/factory-check 실패"; tail -20 "$T/check.log"; fi
  [ ! -s "$T/claude-calls.log" ] && ok "LLM 호출 0회" || fail "claude가 호출됨: $(cat "$T/claude-calls.log")"
  [ ! -s "$T/work/e2e-$sc/usage.jsonl" ] && ok "usage.jsonl 비어 있음" || fail "usage 기록이 있음"
  git -C "$F" log --oneline | grep -q "bootstrap factory" && ok "팩토리 첫 커밋" || fail "첫 커밋 없음"
  n_agents=$(ls "$F/.claude/agents" | wc -l | tr -d ' ')
  n_roster=$(grep -c '^  - role:\|^- role:' "$F/factory.yaml" || true)
  [ "$n_agents" = "$n_roster" ] && ok "agents ${n_agents}개 = roster" || fail "agents ${n_agents} ≠ roster ${n_roster}"
  if grep -q 'codex: true' "$F/factory.yaml"; then
    [ -f "$F/AGENTS.md" ] && ok "codex on → AGENTS.md" || fail "codex on인데 AGENTS.md 없음"
    n_codex=$(ls "$F/.codex/agents/"*.toml 2>/dev/null | wc -l | tr -d ' ')
    [ "$n_codex" = "$n_roster" ] && ok "codex agents ${n_codex}개 = roster" || fail "codex agents ${n_codex} ≠ roster ${n_roster}"
    [ -d "$F/.agents/skills" ] && ok "codex on → .agents/skills" || fail "codex on인데 .agents/skills 없음"
  fi
  # 증거 기반 검증 루프(agentic-verification-loop)
  grep -q '^      fast:\|^    fast:' "$F/factory.yaml" && grep -q 'gate:' "$F/factory.yaml" && ok "verify 2단계(fast/gate)" || fail "factory.yaml verify가 2단계가 아님"
  grep -q '^verification:' "$F/factory.yaml" && ok "verification 설정" || fail "verification 설정 없음"
  for f in bin/verify bin/evidence doc/quarantine.md doc/standards/testing.md .factory/schemas/evidence.schema.json; do
    [ -e "$F/$f" ] || fail "$f 없음"
  done
  grep -q '| fast\.' "$F/doc/bootstrap/verify-report.md" && ok "DoD가 fast tier 실행" || fail "verify 리포트에 fast tier 없음"
  [ -f "$F/.claude/rules/verification.md" ] && [ ! -e "$F/.claude/rules/judge-cascade.md" ] \
    && ok "verification rule(V0~V4), judge-cascade 없음" || fail "verification rule 구성 오류"
  # 시나리오별 단언
  if [ "$sc" != ts-web-e2e ]; then
    [ ! -d "$F/.claude/skills/app-drive" ] && ok "run 없음 → app-drive 없음" || fail "run이 없는데 app-drive가 생김"
  fi
  case "$sc" in
    jvm-gradle-multi)
      for u in core api; do
        grep -q "\./gradlew :${u}:test" "$F/factory.yaml" && ok "JVM verify: ./gradlew :${u}:test" \
          || fail "factory.yaml verify에 ./gradlew :${u}:test 없음"
      done
      ;;
    ts-web-e2e)
      grep -q 'start: pnpm run dev' "$F/factory.yaml" && ok "run 채택(factory.yaml)" || fail "factory.yaml에 run 없음"
      [ -f "$F/.claude/skills/app-drive/SKILL.md" ] && ok "run 있음 → app-drive skill" || fail "app-drive skill 없음"
      grep -q '| 주문 상세 보기 | ts-web-app |' "$F/doc/feature-map.md" && ok "feature map 채택 흐름 렌더" || fail "feature map에 채택 흐름 없음"
      grep -q 'e2e:' "$F/factory.yaml" && fail "E2E는 '추가 안 함'인데 gate에 들어감" || ok "E2E gate 미추가(결정대로)"
      ;;
    mixed-polyrepo)
      grep -q 'codex: true' "$F/factory.yaml" && ok "혼합 polyrepo: codex on" || fail "혼합 polyrepo인데 codex off"
      grep -q 'python3 ' "$F/factory.yaml" && ok "Python verify는 python3" || fail "Python verify에 python3 없음"
      ;;
  esac
  # 같은 경로로 재실행하면 거부
  set +e
  PATH="$T/bin:$PATH" FACTORY_RUN_ID="e2e-$sc-2" FACTORY_WORK_ROOT="$T/work" FACTORY_NO_BROWSER=1 \
    FACTORY_SKIP_VENV=1 FACTORY_SKIP_CLAUDE_CHECK=1 \
    "$SEED/bootstrap.sh" --answers "$T/repos/answers.yaml" --analysis-fixture "$FX/analysis/$sc" \
    --decisions "$FX/decisions/$sc.json" --yes > "$T/rerun.log" 2>&1
  rcode=$?
  set -e
  [ "$rcode" = 1 ] && grep -q "이미 존재하는 경로" "$T/rerun.log" && ok "기존 팩토리 경로 재실행 거부" || fail "재실행이 거부되지 않음 (exit $rcode)"
  [ "$FAILS" = 0 ] && rm -rf "$T" || printf '  (작업 디렉토리 보존: %s)\n' "$T"
done

printf '\n'
if [ "$FAILS" = 0 ]; then echo "E2E 전체 통과"; else echo "E2E 실패 ${FAILS}건"; exit 1; fi
