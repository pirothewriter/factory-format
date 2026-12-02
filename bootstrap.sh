#!/usr/bin/env bash
# factory-format 부트스트랩 진입점.
#   ./bootstrap.sh                 대화형으로 소프트웨어 팩토리를 생성합니다
#   ./bootstrap.sh --help          옵션 보기
# 로직은 lib/factory_bootstrap(Python)에 있고, 이 스크립트는 단계 진행과 입출력만 담당합니다.

# sh/zsh로 실행해도 bash로 다시 실행한다
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi
set -euo pipefail

SEED="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$SEED/.venv"
PY="$VENV/bin/python"
# Windows(Git Bash): venv 인터프리터는 Scripts/python.exe, 콘솔 기본 인코딩(cp949) 대신 UTF-8
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) PY="$VENV/Scripts/python.exe"; export PYTHONUTF8=1 ;;
esac

say()  { printf '%s\n' "$*"; }
step() { printf '\n[%s/8] %s\n' "$1" "$2"; }
die()  { printf '오류: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
사용법: ./bootstrap.sh [옵션]

옵션:
  --answers <yaml>          intake 답변 파일 (비대화형)
  --analysis-fixture <dir>  claude 분석 대신 녹화된 analysis/proposal 사용 (테스트용)
  --decisions <json>        결정 콘솔 대신 결정 결과 파일 사용 (비대화형)
  --yes                     확인 질의에 모두 Y로 응답
  --dry-run                 staging까지만 생성하고 팩토리 경로로 옮기지 않음
  --check <factory-dir>     생성된 팩토리의 DoD(placeholder·구조·verify) 재검사
  -h, --help                도움말

환경 변수:
  FACTORY_RUN_ID            runId 고정 (테스트용)
  FACTORY_DOWNLOADS_DIR     결정 JSON 다운로드 감시 폴더 (기본 ~/Downloads)
  OPENROUTER_API_KEY        Jev(L1 판정) 사용 시 필요
EOF
}

# --- 시드 판별: 생성된 팩토리나 복사본에서 실행되는 것을 막는다 ---
[ -f "$SEED/lib/factory_bootstrap/__init__.py" ] \
  || die "factory-format 시드 저장소에서만 실행할 수 있습니다 (lib/factory_bootstrap 없음)."

ANSWERS="" FIXTURE="" DECISIONS="" YES=0 DRY_RUN=0 CHECK_DIR=""
while [ $# -gt 0 ]; do
  case "$1" in
    --answers)          ANSWERS="${2:?--answers 값 필요}"; shift 2 ;;
    --analysis-fixture) FIXTURE="${2:?--analysis-fixture 값 필요}"; shift 2 ;;
    --decisions)        DECISIONS="${2:?--decisions 값 필요}"; shift 2 ;;
    --yes|-y)           YES=1; shift ;;
    --dry-run)          DRY_RUN=1; shift ;;
    --check)            CHECK_DIR="${2:?--check 값 필요}"; shift 2 ;;
    -h|--help)          usage; exit 0 ;;
    *)                  usage >&2; exit 2 ;;
  esac
done

# --- venv 준비 (최초 1회) ---
ensure_venv() {
  if [ -x "$PY" ] && "$PY" -c 'import yaml, jinja2, jsonschema' 2>/dev/null; then return 0; fi
  local base
  # 실제로 실행되는 첫 인터프리터 (Windows의 python3는 Microsoft Store 스텁일 수 있다)
  base=""
  for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c '' >/dev/null 2>&1; then base="$(command -v "$cand")"; break; fi
  done
  [ -n "$base" ] || die "python3가 없습니다 (3.10 이상 필요)."
  "$base" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || die "Python 3.10 이상이 필요합니다 (현재: $("$base" --version 2>&1))."
  say "  Python 가상환경을 준비합니다 (.venv)…"
  if command -v uv >/dev/null 2>&1; then
    uv venv -q --python "$base" "$VENV" && uv pip install -q --python "$PY" -r "$SEED/requirements.txt"
  else
    "$base" -m venv "$VENV" && "$PY" -m pip install -q -r "$SEED/requirements.txt"
  fi
}

fb() { PYTHONPATH="$SEED/lib" "$PY" -m factory_bootstrap "$@"; }

ensure_venv

# --- 재검사 모드 ---
if [ -n "$CHECK_DIR" ]; then
  args=(check --factory "$CHECK_DIR" --verify)
  [ "$YES" = 1 ] && args+=(--yes)
  fb "${args[@]}"
  exit $?
fi

RUN_ID="$(PYTHONPATH="$SEED/lib" "$PY" -c 'from factory_bootstrap.common import new_run_id; print(new_run_id())')"
WORK="${FACTORY_WORK_ROOT:-$SEED/.work}/$RUN_ID"
mkdir -p "$WORK"

FINISHED=0
cleanup() {
  local code=$?
  rm -rf "$WORK/staging"
  if [ $code -ne 0 ] && [ "$FINISHED" != 1 ]; then
    printf '\n중단되었습니다 (종료 코드 %s). 중간 산출물: %s\n' "$code" "$WORK" >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

say "factory-format 부트스트랩 (runId: $RUN_ID)"

step 0 "환경 확인…"
fb preflight --run "$RUN_ID"

step 1 "프로젝트 정보"
args=(intake --run "$RUN_ID"); [ -n "$ANSWERS" ] && args+=(--answers "$ANSWERS")
fb "${args[@]}"

step 2 "스캔…"
fb scan --run "$RUN_ID"

step 3 "분석…"
args=(analyze --run "$RUN_ID"); [ -n "$FIXTURE" ] && args+=(--fixture "$FIXTURE")
fb "${args[@]}"

step 4 "결정"
args=(decide --run "$RUN_ID"); [ -n "$DECISIONS" ] && args+=(--decisions "$DECISIONS")
fb "${args[@]}"

step 5 "factory.yaml 확정…"
fb compose --run "$RUN_ID"

step 6 "생성…"
fb render --run "$RUN_ID" --stage
fb check --run "$RUN_ID" --staged          # placeholder·구조 검사 (staging)
if [ "$DRY_RUN" = 1 ]; then
  say "  --dry-run: staging에서 멈춥니다 → $WORK/staging"
  trap - EXIT
  exit 0
fi
FACTORY="$(fb render --run "$RUN_ID" --move)"

step 7 "DoD 검사…"
args=(check --factory "$FACTORY" --verify); [ "$YES" = 1 ] && args+=(--yes)
set +e; fb "${args[@]}"; CHECK_CODE=$?; set -e

step 8 "마무리"
answer="Y"
if [ "$YES" != 1 ]; then
  if [ -t 0 ]; then
    read -r -p "  git init 후 첫 커밋을 만들까요? [Y/n] " answer || answer="N"
  else
    answer="N"  # 비대화형(파이프 입력)에서는 --yes 없이 커밋하지 않는다
  fi
fi
case "${answer:-Y}" in
  [Nn]*) say "  git 초기화를 건너뜁니다." ;;
  *)
    git -C "$FACTORY" init -q
    git -C "$FACTORY" add -A
    git -C "$FACTORY" commit -q -m "chore: bootstrap factory ($RUN_ID)" \
      && say "  ✓ 첫 커밋을 만들었습니다." \
      || say "  ⚠ 커밋에 실패했습니다 (git user 설정을 확인해주세요)."
    ;;
esac

say ""
if [ "$CHECK_CODE" = 0 ]; then
  say "완료했습니다. 다음 단계:"
else
  say "생성은 완료했지만 verify 검사에 실패한 항목이 있습니다 (doc/bootstrap/verify-report.md)."
  say "수정한 뒤 다음 명령으로 다시 검사해주세요: $FACTORY/bin/factory-check"
  say ""
  say "다음 단계:"
fi
say "  cd \"$FACTORY\" && claude"
for f in doc/reports/factory-overview.html doc/reports/analysis-report.html; do
  if [ -f "$FACTORY/$f" ]; then say "  사람용 개요: $f"; break; fi
done
say "  모델 변경: factory.yaml 수정 → bin/factory-sync"
FINISHED=1  # 생성 완료 — verify 실패로 인한 종료 코드 1은 '중단'이 아니다
exit "$CHECK_CODE"
