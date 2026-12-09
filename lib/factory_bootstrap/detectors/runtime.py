"""앱 실행 진입점(run 후보)·E2E 명령 감지 — 결정적, LLM 없음 (agentic-verification-loop Task 3.6).

후보 형식: {"start": 기동 명령, "health": 준비 확인 명령, "stop"?: 종료 명령, "source": 근거}
"""
from __future__ import annotations

import pathlib
import re

DEFAULT_PORTS = {"vite": 5173, "next": 3000, "nuxt": 3000, "astro": 4321, "remix": 3000, "react-scripts": 3000}
PORT_RE = re.compile(r"(?:--port|-p)[ =](\d{2,5})")
MAX_SCAN_FILES = 400


def curl(port: int, path: str = "") -> str:
    return f"curl -fsS http://localhost:{port}{path}"


def compose_candidate(path: pathlib.Path) -> dict | None:
    for name in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        f = path / name
        if f.is_file():
            try:
                text = f.read_text(encoding="utf-8")
            except OSError:
                return None
            m = re.search(r"""^\s*-\s*["']?(\d{2,5}):\d{2,5}""", text, re.M)
            c = {"start": "docker compose up -d", "stop": "docker compose down", "source": name}
            c["health"] = curl(int(m.group(1))) if m else "docker compose ps --status running"
            return c
    return None


def node_run(path: pathlib.Path, pm: str, deps: dict, scripts: dict) -> list[dict]:
    out = []
    for name in ("dev", "start", "preview"):
        body = scripts.get(name)
        if not body:
            continue
        m = PORT_RE.search(body)
        port = int(m.group(1)) if m else next((p for k, p in DEFAULT_PORTS.items() if k in body or k in deps), 3000)
        out.append({"start": f"{pm} run {name}", "health": curl(port), "source": f"scripts.{name}"})
        break
    c = compose_candidate(path)
    if c:
        out.append(c)
    return out


APPLY_SCRIPT_RE = re.compile(r"^(apply|sync|deploy:local)([:_-].*)?$")


def node_apply(pm: str, scripts: dict) -> list[dict]:
    """작업 결과를 실제 앱에 반영하는 스크립트 후보(apply*·sync*·deploy:local*) — 실기 확인 전에 실행(개편 Phase 4.1)."""
    return [{"apply": f"{pm} run {name}", "source": f"scripts.{name}"}
            for name in sorted(scripts) if APPLY_SCRIPT_RE.match(name)][:3]


# 경계(의존 방향) 규칙을 기계로 검사하는 도구 — 개편 Phase 5.2
BOUNDARY_SUGGEST = {"typescript": "eslint-plugin-boundaries 또는 dependency-cruiser",
                    "javascript": "eslint-plugin-boundaries 또는 dependency-cruiser",
                    "python": "import-linter", "java": "ArchUnit", "kotlin": "ArchUnit"}


def _texts(path: pathlib.Path, patterns: tuple[str, ...]) -> str:
    out = []
    for pat in patterns:
        for f in list(path.glob(pat))[:5]:
            try:
                out.append(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
    return "\n".join(out)


def node_boundary_tools(path: pathlib.Path, deps: dict) -> list[str]:
    out = []
    if "eslint-plugin-boundaries" in deps:
        out.append("eslint-plugin-boundaries")
    if "dependency-cruiser" in deps or any(path.glob(".dependency-cruiser.*")):
        out.append("dependency-cruiser")
    eslint = _texts(path, (".eslintrc*", "eslint.config.*"))
    if "no-restricted-paths" in eslint or "no-restricted-imports" in eslint:
        out.append("eslint(no-restricted-paths·imports)")
    return out


def python_boundary_tools(path: pathlib.Path, deps: str) -> list[str]:
    cfg = _texts(path, ("pyproject.toml", "setup.cfg", ".importlinter"))
    if "import-linter" in deps or "importlinter" in cfg:
        return ["import-linter"]
    return []


def jvm_boundary_tools(build_text: str) -> list[str]:
    return ["ArchUnit"] if "archunit" in build_text.lower() else []


def node_e2e(path: pathlib.Path, pmx: str, deps: dict) -> str | None:
    if "@playwright/test" in deps or any(path.glob("playwright.config.*")):
        return f"{pmx} playwright test"
    if "cypress" in deps or any(path.glob("cypress.config.*")):
        return f"{pmx} cypress run"
    return None


def _py_files(path: pathlib.Path):
    n = 0
    for p in path.rglob("*.py"):
        if any(x in p.parts for x in (".venv", "venv", "node_modules", ".git", "tests", "test")):
            continue
        n += 1
        if n > MAX_SCAN_FILES:
            return
        yield p


def python_run(path: pathlib.Path, pre: str, deps: str) -> list[dict]:
    out = []
    if (path / "manage.py").is_file():
        start = f"{pre}python manage.py runserver 8000" if pre else "python3 manage.py runserver 8000"
        out.append({"start": start, "health": curl(8000), "source": "manage.py"})
    elif "fastapi" in deps or "flask" in deps:
        kind = "fastapi" if "fastapi" in deps else "flask"
        pat = re.compile(r"^(\w+)\s*=\s*(?:fastapi\.)?FastAPI\(" if kind == "fastapi" else r"^(\w+)\s*=\s*(?:flask\.)?Flask\(", re.M)
        for f in _py_files(path):
            try:
                m = pat.search(f.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            if not m:
                continue
            rel = f.relative_to(path)
            app_dir = ""
            if rel.parts[0] == "src" and len(rel.parts) > 1:
                app_dir, rel = "src", rel.relative_to("src")
            module = ".".join(rel.with_suffix("").parts)
            if kind == "fastapi":
                start = f"{pre}uvicorn {module}:{m.group(1)}" + (f" --app-dir {app_dir}" if app_dir else "") + " --port 8000"
                out.append({"start": start, "health": curl(8000, "/docs"), "source": f"{f.relative_to(path)} (FastAPI)"})
            else:
                start = f"{pre}flask --app {module}:{m.group(1)} run --port 5000"
                out.append({"start": start, "health": curl(5000), "source": f"{f.relative_to(path)} (Flask)"})
            break
    c = compose_candidate(path)
    if c:
        out.append(c)
    return out


def jvm_run(path: pathlib.Path, text: str, run, pm: str) -> list[dict]:
    out = []
    if "org.springframework.boot" in text or "spring-boot" in text:
        start = run("bootRun") if pm == "gradle" else run("spring-boot:run")
        health = curl(8080, "/actuator/health") if "actuator" in text else curl(8080)
        out.append({"start": start, "health": health, "source": "Spring Boot"})
    c = compose_candidate(path)
    if c:
        out.append(c)
    return out
