"""[0] preflight: 필수 도구 확인 + 선택 도구 감지 → .work/<runId>/env.json

venv 준비는 bootstrap.sh(셸)가 먼저 한다. 여기서는 venv 안의 python으로 실행된다.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import urllib.request

from .common import BootstrapError, work_dir, write_json

# 헤드리스 분석·판정에 쓰는 플래그는 2.1.293에서 실측 확인했다(2026-10-13).
# 버전 비교만으로는 플래그 지원을 보장할 수 없어서 --help 기능 감지를 함께 한다.
MIN_CLAUDE_VERSION = (2, 1, 251)  # subagent frontmatter model이 CLAUDE_CODE_SUBAGENT_MODEL보다 우선하는 버전
REQUIRED_CLAUDE_FLAGS = ["--json-schema", "--tools", "--add-dir", "--no-session-persistence",
                         "--output-format", "--setting-sources", "--permission-prompts", "--model"]
MIN_PYTHON = (3, 10)


def _run(cmd: list[str], timeout: int = 15) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def parse_version(text: str) -> tuple[int, ...] | None:
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def check_claude() -> tuple[str, list[str]]:
    """(버전 문자열, 문제 목록)."""
    if not shutil.which("claude"):
        return "", ["Claude Code CLI(claude)가 없습니다 → https://code.claude.com 에서 설치해주세요"]
    r = _run(["claude", "--version"])
    ver = parse_version(r.stdout if r else "")
    problems = []
    if not ver:
        problems.append("claude --version 결과를 해석하지 못했습니다")
    elif ver < MIN_CLAUDE_VERSION:
        problems.append(f"Claude Code {'.'.join(map(str, ver))} < 최소 {'.'.join(map(str, MIN_CLAUDE_VERSION))} → `claude update`")
    h = _run(["claude", "--help"])
    help_text = (h.stdout + h.stderr) if h else ""
    missing = [f for f in REQUIRED_CLAUDE_FLAGS if f not in help_text]
    if missing:
        problems.append(f"claude CLI에 필요한 플래그가 없습니다: {', '.join(missing)} → `claude update`")
    return ".".join(map(str, ver)) if ver else "?", problems


def check_required(skip_claude: bool = False) -> dict:
    problems: list[str] = []
    info: dict = {"python": ".".join(map(str, sys.version_info[:3]))}
    if sys.version_info[:2] < MIN_PYTHON:
        problems.append(f"Python {info['python']} < 3.10")
    if skip_claude:
        info["claude_version"] = "skipped"
    else:
        info["claude_version"], p = check_claude()
        problems += p
    for tool in ("git", "jq"):
        if not shutil.which(tool):
            problems.append(f"{tool}가 없습니다 (macOS: brew install {tool})")
    if problems:
        raise BootstrapError("필수 도구 확인 실패:\n  - " + "\n  - ".join(problems))
    return info


def detect_optional() -> dict:
    gh = shutil.which("gh") is not None
    gh_authed = False
    if gh:
        r = _run(["gh", "auth", "status"])
        gh_authed = bool(r and r.returncode == 0)
    ollama_running = False
    if shutil.which("ollama"):
        try:
            with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2) as resp:
                ollama_running = resp.status == 200
        except OSError:
            ollama_running = False
    return {
        "gh": gh,
        "gh_authed": gh_authed,
        "codex": shutil.which("codex") is not None,
        "ollama": shutil.which("ollama") is not None,
        "ollama_running": ollama_running,
        # 키 값은 절대 기록하지 않는다(존재 여부만)
        "openrouter_key": bool(os.environ.get("OPENROUTER_API_KEY")),
        "typesafe_key": bool(os.environ.get("TYPESAFE_API_KEY")),
    }


def status_line(info: dict, opt: dict) -> str:
    mark = lambda b: "✓" if b else "✗"  # noqa: E731
    return (f"claude {info['claude_version']} ✓ python {info['python']} ✓ git ✓ jq ✓ | "
            f"gh {mark(opt['gh_authed'])} codex {mark(opt['codex'])} "
            f"ollama {mark(opt['ollama_running'])} TYPESAFE_API_KEY {mark(opt.get('typesafe_key'))} "
            f"OPENROUTER_API_KEY {mark(opt['openrouter_key'])}")


def warnings(opt: dict) -> list[str]:
    w = []
    if not opt.get("typesafe_key") and not opt["openrouter_key"]:
        w.append("TYPESAFE_API_KEY·OPENROUTER_API_KEY 없음 → judge 기본 provider를 claude/haiku로 설정합니다")
    if not opt["gh_authed"]:
        w.append("gh 미설치/미인증 → draft PR 자동 생성은 PR 단계에서 사람에게 안내합니다")
    if not opt["codex"]:
        w.append("codex 미설치 → Codex 하네스·교차 리뷰는 기본 off로 추천합니다")
    return w


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="preflight")
    ap.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    skip = os.environ.get("FACTORY_SKIP_CLAUDE_CHECK") == "1"  # 테스트/CI 전용
    info = check_required(skip_claude=skip)
    opt = detect_optional()
    write_json(work_dir(a.run) / "env.json", {**info, "tools": opt})
    print(status_line(info, opt))
    for w in warnings(opt):
        print(f"  ⚠ {w}")
    return 0
