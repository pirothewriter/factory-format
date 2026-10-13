"""git 정보: 루트, 기본 브랜치, origin remote."""
from __future__ import annotations

import pathlib
import subprocess


def _git(path: pathlib.Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def info(path: pathlib.Path) -> dict:
    root = _git(path, "rev-parse", "--show-toplevel")
    if not root:
        return {"git_root": None, "default_branch": None, "remote_url": None, "is_github": False}
    head = _git(path, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    branch = head.split("/", 1)[1] if head and "/" in head else _git(path, "branch", "--show-current")
    remote = _git(path, "remote", "get-url", "origin")
    return {
        "git_root": str(pathlib.Path(root).resolve()),
        "default_branch": branch,
        "remote_url": remote,
        "is_github": bool(remote and "github.com" in remote),
    }
