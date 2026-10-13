"""TS/JS 감지: package.json + lockfile."""
from __future__ import annotations

import pathlib

from . import candidate, read_json_safe

LOCKFILES = [("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("bun.lock", "bun"),
             ("package-lock.json", "npm")]
SCRIPT_NAMES = {
    "build": ["build"],
    "test": ["test", "test:unit"],
    "lint": ["lint"],
    "typecheck": ["typecheck", "type-check", "check-types", "tsc", "types"],
}
TSC = {"npm": "npx tsc --noEmit", "pnpm": "pnpm exec tsc --noEmit", "yarn": "yarn tsc --noEmit",
       "bun": "bunx tsc --noEmit"}
_PLACEHOLDER_TEST = "no test specified"


def package_manager(path: pathlib.Path, pkg: dict) -> str:
    for name, pm in LOCKFILES:
        if (path / name).exists():
            return pm
    declared = str(pkg.get("packageManager") or "")
    for pm in ("pnpm", "yarn", "bun", "npm"):
        if declared.startswith(pm):
            return pm
    return "npm"


def run_cmd(pm: str, script: str) -> str:
    if pm == "npm" and script == "test":
        return "npm test"
    return f"{pm} run {script}"


def detect(path: pathlib.Path) -> dict | None:
    pj = path / "package.json"
    if not pj.exists():
        return None
    pkg = read_json_safe(pj)
    pm = package_manager(path, pkg)
    scripts = {k: str(v) for k, v in (pkg.get("scripts") or {}).items()}
    is_ts = (path / "tsconfig.json").exists() or "typescript" in {
        **(pkg.get("devDependencies") or {}), **(pkg.get("dependencies") or {})}
    cands = []
    for kind, names in SCRIPT_NAMES.items():
        for n in names:
            body = scripts.get(n)
            if body is None or _PLACEHOLDER_TEST in body:
                continue
            cands.append(candidate(kind, run_cmd(pm, n), "scripts"))
            break
    if is_ts and not any(c["kind"] == "typecheck" for c in cands):
        cands.append(candidate("typecheck", TSC[pm], "convention"))
    return {
        "lang": "typescript" if is_ts else "javascript",
        "pm": pm,
        "manifest_file": "package.json",
        "scripts": scripts,
        "verify_candidates": cands,
    }
