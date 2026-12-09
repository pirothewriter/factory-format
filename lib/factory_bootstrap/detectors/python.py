"""Python 감지: pyproject.toml / requirements*.txt / setup.py, 도구는 uv·poetry·pip."""
from __future__ import annotations

import pathlib

from . import candidate, read_toml_safe
from .runtime import python_boundary_tools, python_run

RUN_PREFIX = {"uv": "uv run ", "poetry": "poetry run ", "pip": ""}


def _deps_text(path: pathlib.Path, py: dict) -> str:
    parts = [str(py.get("project", {}).get("dependencies", "")),
             str(py.get("project", {}).get("optional-dependencies", "")),
             str(py.get("dependency-groups", "")),
             str(py.get("tool", {}).get("poetry", {}))]
    for req in path.glob("requirements*.txt"):
        try:
            parts.append(req.read_text(encoding="utf-8"))
        except OSError:
            pass
    return " ".join(parts).lower()


def tool_of(path: pathlib.Path, py: dict) -> str:
    if (path / "uv.lock").exists() or "uv" in py.get("tool", {}):
        return "uv"
    if (path / "poetry.lock").exists() or "poetry" in py.get("tool", {}):
        return "poetry"
    return "pip"


def detect(path: pathlib.Path) -> dict | None:
    pyproject = path / "pyproject.toml"
    if not (pyproject.exists() or any(path.glob("requirements*.txt")) or (path / "setup.py").exists()):
        return None
    py = read_toml_safe(pyproject) if pyproject.exists() else {}
    tool = tool_of(path, py)
    pre = RUN_PREFIX[tool]
    tools_cfg = py.get("tool", {})
    deps = _deps_text(path, py)
    cands, tests = [], {"globs": ["tests/**", "**/test_*.py", "**/*_test.py"]}
    has_pytest = ("pytest" in tools_cfg or (path / "pytest.ini").exists() or (path / "tests").is_dir()
                  or "pytest" in deps)
    if has_pytest:
        runner = f"{pre}pytest" if pre else "python3 -m pytest"
        cands.append(candidate("test", runner, "convention"))
        # 변경된 테스트 파일만(fast tier). 비면 bin/verify가 전체 test(test_all)로 대체한다
        tests["fast_test"] = f"{runner} -q -x $CHANGED_TESTS"
    if "hypothesis" in deps:
        tests["property_tool"] = "hypothesis"
    if "pytest-playwright" in deps or "playwright" in deps:
        tests["e2e_tool"] = "playwright"
    if "ruff" in tools_cfg or (path / "ruff.toml").exists() or (path / ".ruff.toml").exists() or "ruff" in deps:
        cands.append(candidate("lint", f"{pre}ruff check .", "convention"))
    if "mypy" in tools_cfg or (path / "mypy.ini").exists():
        cands.append(candidate("typecheck", f"{pre}mypy .", "convention"))
    elif "pyright" in tools_cfg or (path / "pyrightconfig.json").exists():
        cands.append(candidate("typecheck", f"{pre}pyright", "convention"))
    return {
        "lang": "python",
        "pm": tool,
        "manifest_file": "pyproject.toml" if pyproject.exists() else (
            "setup.py" if (path / "setup.py").exists() else "requirements.txt"),
        "scripts": {},
        "verify_candidates": cands,
        "tests": tests,
        "run_candidates": python_run(path, pre, deps),
        "boundary_tools": python_boundary_tools(path, deps),
    }
