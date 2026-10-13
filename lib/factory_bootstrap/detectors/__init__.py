"""결정론적 스택 감지기 모음. 각 감지기는 detect(path) -> stack dict | None.

stack 형식은 schemas/manifest.schema.json#/$defs/stack 과 같다.
"""
from __future__ import annotations

import json
import pathlib
import re

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

KINDS = ("build", "test", "lint", "typecheck")
PRIORITY = {"ci": 3, "scripts": 2, "convention": 1}


def candidate(kind: str, cmd: str, source: str) -> dict:
    return {"kind": kind, "cmd": cmd, "source": source, "priority": PRIORITY[source]}


def read_json_safe(path: pathlib.Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def read_toml_safe(path: pathlib.Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


_KIND_PATTERNS = [
    ("typecheck", re.compile(r"\b(tsc|typecheck|type-check|check-types|mypy|pyright)\b")),
    ("lint", re.compile(r"\b(lint|eslint|ruff|flake8|pylint|ktlint\w*|detekt|spotless\w*|biome)\b")),
    ("test", re.compile(r"\b(test|tests|pytest|vitest|jest|mocha)\b")),
    ("build", re.compile(r"\b(build|compile|assemble|package)\b")),
]


def classify(cmd: str) -> str | None:
    """명령 문자열에서 verify kind 추정 (CI 명령 분류용)."""
    low = cmd.lower()
    for kind, pat in _KIND_PATTERNS:
        if pat.search(low):
            return kind
    return None


def detect_stacks(path: pathlib.Path) -> list[dict]:
    from . import node, python

    stacks = []
    for mod in (node, python):
        s = mod.detect(path)
        if s:
            stacks.append(s)
    try:
        from . import jvm  # Task 3.1

        s = jvm.detect(path)
        if s:
            stacks.append(s)
    except ImportError:
        pass
    return stacks


def sort_candidates(cands: list[dict]) -> list[dict]:
    """kind 순서 고정, 같은 kind 안에서는 priority 높은 순, 중복 명령 제거."""
    seen, out = set(), []
    for c in sorted(cands, key=lambda c: (KINDS.index(c["kind"]), -c["priority"])):
        if c["cmd"] in seen:
            continue
        seen.add(c["cmd"])
        out.append(c)
    return out
