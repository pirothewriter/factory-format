"""모노레포 감지: pnpm/npm/yarn workspaces, turbo/nx, uv workspace, Gradle multi-project, Maven modules.

Gradle/Maven 하위 프로젝트 목록 파싱은 jvm 감지기(jvm.subprojects)에 있다.
"""
from __future__ import annotations

import pathlib

import yaml

from . import detect_stacks, read_json_safe, read_toml_safe

MANIFESTS = ("package.json", "pyproject.toml", "build.gradle", "build.gradle.kts", "pom.xml")


def _expand(root: pathlib.Path, globs: list[str]) -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    excluded = {root / g[1:] for g in globs if g.startswith("!")}
    for g in globs:
        if not isinstance(g, str) or g.startswith("!"):
            continue
        for p in sorted(root.glob(g.rstrip("/"))):
            if p.is_dir() and p not in excluded and p not in out and any((p / m).exists() for m in MANIFESTS):
                out.append(p)
    return out


def _name(p: pathlib.Path) -> str:
    pkg = read_json_safe(p / "package.json")
    if pkg.get("name"):
        return str(pkg["name"])
    proj = read_toml_safe(p / "pyproject.toml").get("project", {})
    if proj.get("name"):
        return str(proj["name"])
    return p.name


def workspace_globs(root: pathlib.Path) -> tuple[str, list[str]] | None:
    pw = root / "pnpm-workspace.yaml"
    if pw.exists():
        try:
            data = yaml.safe_load(pw.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            data = {}
        return "pnpm-workspace", list(data.get("packages") or [])
    ws = read_json_safe(root / "package.json").get("workspaces")
    if isinstance(ws, dict):
        ws = ws.get("packages")
    if isinstance(ws, list) and ws:
        tool = "turbo" if (root / "turbo.json").exists() else "nx" if (root / "nx.json").exists() else "npm-workspaces"
        return tool, ws
    uvws = read_toml_safe(root / "pyproject.toml").get("tool", {}).get("uv", {}).get("workspace")
    if isinstance(uvws, dict) and uvws.get("members"):
        return "uv-workspace", list(uvws["members"])
    for marker, tool in (("turbo.json", "turbo"), ("nx.json", "nx")):
        if (root / marker).exists():
            return tool, ["apps/*", "packages/*", "libs/*"]
    return None


def _jvm(root: pathlib.Path) -> dict | None:
    from . import jvm

    found = jvm.subprojects(root)
    if not found:
        return None
    tool, subs = found
    return {"tool": tool, "packages": [{"name": n, "path": str(p), "stacks": detect_stacks(p)} for n, p in subs]}


def detect(root: pathlib.Path) -> dict | None:
    found = workspace_globs(root)
    if not found:
        return _jvm(root)
    tool, globs = found
    packages = [{"name": _name(p), "path": str(p), "stacks": detect_stacks(p)} for p in _expand(root, globs)]
    if not packages:
        return None
    return {"tool": tool, "packages": packages}
