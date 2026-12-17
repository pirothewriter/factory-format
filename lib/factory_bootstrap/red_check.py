"""red-check — 구현 파일만 base로 되돌린 임시 사본에서 이번 task의 테스트가 실패하는지 확인한다 (사양 §3-7, D4)

테스트가 구현 유무를 구별하지 못하면(non-discriminating) 그 테스트는 아무것도 검사하지 않는 것이다.
사본은 <factory>/.worktrees/.redcheck-* 에 base 커밋으로 만들고, 이번 task에서 바뀐 테스트 파일만 복사한다.
"""
from __future__ import annotations

import os
import pathlib
import re
import secrets
import shutil
import subprocess

from .common import BootstrapError
from .compose import commands_for

EXEMPT = ("refactor", "n/a")
DEP_DIRS = ("node_modules", ".venv", "venv", ".gradle", "build", "target", ".pnpm-store")
INLINE_TEST_LANGS = ("rust",)
DOCTEST = re.compile(r"^\s*>>>\s", re.M)
RUST_INLINE = re.compile(r"#\[cfg\(test\)\]")
COMPILE_RE = re.compile(r"(Cannot find module|ModuleNotFoundError|ImportError|cannot find symbol|error TS\d+|"
                        r"Unresolved reference|[Cc]ompilation failed|SyntaxError|No such file|cannot open|"
                        r"is not defined|has no exported member|not found: )")
ASSERT_RE = re.compile(r"(AssertionError|\bassert|Expected|expected .+ to |toBe|toEqual|AssertionFailedError|FAILED)")
TIMEOUT = 300


def _git(cwd: pathlib.Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise BootstrapError(f"git {' '.join(args)} 실패: {(r.stderr or r.stdout).strip()}")
    return r


def _contained(root: pathlib.Path, path: pathlib.Path) -> pathlib.Path:
    root_r, p = root.resolve(), path.resolve()
    if root_r not in p.parents:
        raise BootstrapError(f"red-check 임시 사본 경로가 팩토리 밖입니다: {p}")
    return p


def classify(output: str) -> str:
    if COMPILE_RE.search(output):
        return "compile"
    if ASSERT_RE.search(output):
        return "assertion"
    return "other"


def inline_test_files(unit: dict, workdir: pathlib.Path, impl: list[str]) -> list[str]:
    """테스트와 구현이 한 파일에 있어 분리할 수 없는 변경 파일(doctest·Rust inline)."""
    lang = ((unit.get("stack") or {}).get("lang") or "").lower()
    out = []
    for f in impl:
        p = workdir / f
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if (f.endswith(".py") and DOCTEST.search(text)) or \
                ((lang in INLINE_TEST_LANGS or f.endswith(".rs")) and RUST_INLINE.search(text)):
            out.append(f)
    return out


def _link_deps(src: pathlib.Path, dst: pathlib.Path) -> None:
    for name in DEP_DIRS:
        s, d = src / name, dst / name
        if s.is_dir() and not d.exists():
            try:
                d.symlink_to(s, target_is_directory=True)
            except OSError:
                if os.name != "nt":
                    raise
                # Windows: symlink은 개발자 모드·관리자 권한이 필요하다. junction은 권한 없이 된다
                subprocess.run(["cmd", "/c", "mklink", "/J", str(d), str(s)], check=True, capture_output=True)


def _run_test(cmd: str, cwd: pathlib.Path, env: dict) -> dict:
    from .check import run_cmd

    return run_cmd(cmd, str(cwd), TIMEOUT, env=env)


def run(root: pathlib.Path, cfg: dict, unit: dict, slug: str, attempt: dict, *, kind: str,
        workdir: pathlib.Path) -> dict:
    from .verify_runtime import build_env, match_any

    if kind in EXEMPT:
        return {"result": "exempt", "note": f"check 종류가 {kind} — 사유는 L1·L2가 검토합니다"}
    from .compose import effective_check_first

    advisory = effective_check_first(cfg, unit) == "advisory"
    if advisory and "test" not in ((unit.get("verify") or {}).get("fast") or {}):
        return {"result": "exempt", "note": "테스트 명령이 없는 unit(check_first advisory) — 테스트 러너 도입 전"}
    base = attempt.get("base_sha")
    if not base:
        return {"result": "error", "note": "base 커밋을 알 수 없습니다(bin/wt 또는 --base)"}
    globs = (unit.get("tests") or {}).get("globs") or []
    changed = list(attempt.get("changed_files") or [])
    tests = [f for f in changed if match_any(f, globs)]
    impl = [f for f in changed if f not in tests]
    inline = inline_test_files(unit, workdir, impl)
    if inline:
        return {"result": "unsupported", "impl_files": impl, "test_files": tests,
                "note": f"테스트와 구현이 같은 파일에 있습니다: {', '.join(inline)} — L2 리뷰어 질문 1 필수"}
    if not tests and advisory:
        return {"result": "exempt", "impl_files": impl, "test_files": [], "note": "이번 task에 테스트 변경 없음(check_first advisory)"}
    if not tests:
        return {"result": "no-tests", "impl_files": impl, "test_files": [],
                "note": "이번 task에서 바뀐 테스트 파일이 없습니다(tests.globs 기준)"}
    test_cmd = dict(commands_for((unit.get("verify") or {}).get("fast") or {},
                                 changed={"CHANGED_FILES": True, "CHANGED_TESTS": True})).get("test")
    if not test_cmd:
        return {"result": "error", "note": f"units.{unit['id']}.verify.fast.test 가 없습니다"}

    top = pathlib.Path(_git(workdir, "rev-parse", "--show-toplevel").stdout.strip())
    sub = workdir.resolve().relative_to(top.resolve())
    scratch_root = root / ".worktrees"
    scratch_root.mkdir(parents=True, exist_ok=True)
    scratch = _contained(root, scratch_root) / f".redcheck-{secrets.token_hex(4)}"
    _contained(root, scratch.parent)
    _git(top, "worktree", "add", "--detach", "--quiet", str(scratch), base)
    try:
        sdir = scratch / sub if str(sub) != "." else scratch
        for f in tests:  # 이번 task의 테스트만 현재 상태로, 구현은 base 그대로(새 구현 파일은 없음)
            dst = sdir / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(workdir / f, dst)
        _link_deps(workdir, sdir)
        if str(sub) != ".":
            _link_deps(top, scratch)
        env = build_env(f"{slug}:redcheck", tests, tests)
        r = _run_test(test_cmd, sdir, env)
    finally:
        _git(top, "worktree", "remove", "--force", str(scratch), check=False)
        if scratch.exists():
            shutil.rmtree(scratch, ignore_errors=True)
        _git(top, "worktree", "prune", check=False)
    out = r.get("output") or r.get("tail", "")
    if r["code"] == 0:
        return {"result": "non-discriminating", "impl_files": impl, "test_files": tests,
                "note": "구현을 base로 되돌려도 테스트가 통과합니다 — 테스트가 이번 변경을 검사하지 않습니다"}
    if r["code"] == 124:
        return {"result": "timeout", "impl_files": impl, "test_files": tests,
                "note": "구현 없는 사본에서 테스트가 시간 초과 — 판정 불가(실패로 세지 않음)"}
    return {"result": "ok", "failure_kind": classify(out), "impl_files": impl, "test_files": tests}


__all__ = ["run", "classify", "inline_test_files", "EXEMPT"]
