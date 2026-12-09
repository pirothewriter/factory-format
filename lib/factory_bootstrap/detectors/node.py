"""TS/JS 감지: package.json + lockfile."""
from __future__ import annotations

import pathlib

from . import candidate, read_json_safe
from .runtime import node_apply, node_boundary_tools, node_e2e, node_run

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
PMX = {"npm": "npx", "pnpm": "pnpm exec", "yarn": "yarn", "bun": "bunx"}
TEST_GLOBS = ["**/*.test.*", "**/*.spec.*", "**/__tests__/**"]
# 변경 파일과 관련된 테스트만 실행(fast tier). $CHANGED_FILES는 bin/verify가 주입한다
FAST_TEST = {"vitest": "{x} vitest related $CHANGED_FILES --run",
             "jest": "{x} jest --findRelatedTests $CHANGED_FILES --passWithNoTests"}


def tests_hint(path: pathlib.Path, pm: str, pkg: dict, scripts: dict) -> dict:
    """테스트 위치·도구 힌트(stack.tests). 러너를 확신할 수 없으면 fast_test를 넣지 않는다."""
    deps = {**(pkg.get("devDependencies") or {}), **(pkg.get("dependencies") or {})}
    test_script = scripts.get("test", "") + " " + scripts.get("test:unit", "")
    out: dict = {"globs": list(TEST_GLOBS)}
    for runner in ("vitest", "jest"):
        if runner in deps or runner in test_script.split() or f"{runner} " in test_script:
            out["fast_test"] = FAST_TEST[runner].format(x=PMX[pm])
            break
    if "fast-check" in deps or "@fast-check/vitest" in deps:
        out["property_tool"] = "fast-check"
    if "@playwright/test" in deps or any(path.glob("playwright.config.*")):
        out["e2e_tool"] = "playwright"
    elif "cypress" in deps or any(path.glob("cypress.config.*")):
        out["e2e_tool"] = "cypress"
    e2e = node_e2e(path, PMX[pm], deps)
    if e2e:
        out["e2e_cmd"] = e2e
    return out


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
        "tests": tests_hint(path, pm, pkg, scripts),
        "run_candidates": node_run(path, pm, {**(pkg.get("devDependencies") or {}), **(pkg.get("dependencies") or {})},
                                   scripts),
        "apply_candidates": node_apply(pm, scripts),
        "boundary_tools": node_boundary_tools(path, {**(pkg.get("devDependencies") or {}), **(pkg.get("dependencies") or {})}),
    }
