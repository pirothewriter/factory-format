"""Task 3.6: scan이 앱 실행 진입점(run 후보)과 E2E 명령 후보를 결정적으로 감지한다(LLM 없음)."""
import json

import pytest

from factory_bootstrap.common import validate
from factory_bootstrap.detectors import jvm, node, python


def write(p, rel, content=""):
    f = p / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content if isinstance(content, str) else json.dumps(content))
    return f


def test_node_vite_dev_and_playwright(tmp_path):
    # 목적: dev 스크립트(vite)는 기본 포트 5173으로, playwright 설정이 있으면 gate E2E 명령 후보
    write(tmp_path, "package.json", {"name": "w", "scripts": {"dev": "vite", "start": "node server.js"},
                                     "devDependencies": {"vite": "5", "@playwright/test": "1"}})
    write(tmp_path, "pnpm-lock.yaml")
    write(tmp_path, "playwright.config.ts", "export default {}")
    st = node.detect(tmp_path)
    assert st["run_candidates"][0] == {"start": "pnpm run dev", "health": "curl -fsS http://localhost:5173", "source": "scripts.dev"}
    assert st["tests"]["e2e_cmd"] == "pnpm exec playwright test"


def test_node_explicit_port_and_next(tmp_path):
    # 목적: 스크립트에 --port가 있으면 그 포트, next는 3000
    write(tmp_path, "package.json", {"name": "w", "scripts": {"dev": "next dev --port 4000"}, "dependencies": {"next": "14"}})
    assert node.detect(tmp_path)["run_candidates"][0]["health"] == "curl -fsS http://localhost:4000"
    write(tmp_path, "package.json", {"name": "w", "scripts": {"dev": "next dev"}, "dependencies": {"next": "14"}})
    assert node.detect(tmp_path)["run_candidates"][0]["health"] == "curl -fsS http://localhost:3000"


def test_python_fastapi(tmp_path):
    # 목적: FastAPI 앱 객체를 찾아 uvicorn 기동 후보(모듈 경로 포함)
    write(tmp_path, "pyproject.toml", '[project]\nname="x"\ndependencies=["fastapi","uvicorn"]\n')
    write(tmp_path, "uv.lock")
    write(tmp_path, "src/shop/main.py", "from fastapi import FastAPI\napp = FastAPI()\n")
    c = python.detect(tmp_path)["run_candidates"][0]
    assert c["start"] == "uv run uvicorn shop.main:app --app-dir src --port 8000"
    assert c["health"] == "curl -fsS http://localhost:8000/docs"


def test_python_django(tmp_path):
    # 목적: manage.py가 있으면 runserver 후보
    write(tmp_path, "requirements.txt", "django\n")
    write(tmp_path, "manage.py", "")
    assert python.detect(tmp_path)["run_candidates"][0]["start"] == "python3 manage.py runserver 8000"


def test_spring_boot_actuator(tmp_path):
    # 목적: Spring Boot는 bootRun, actuator가 있으면 /actuator/health로 준비 확인
    write(tmp_path, "build.gradle.kts", 'plugins { id("org.springframework.boot") }\n'
                                       'dependencies { implementation("org.springframework.boot:spring-boot-starter-actuator") }')
    write(tmp_path, "gradlew", "#!/bin/sh\n")
    c = jvm.detect(tmp_path)["run_candidates"][0]
    assert c["start"] == "./gradlew bootRun" and c["health"] == "curl -fsS http://localhost:8080/actuator/health"


def test_compose_file(tmp_path):
    # 목적: docker-compose가 있으면 compose 기동·종료 후보(첫 노출 포트로 준비 확인)
    write(tmp_path, "package.json", {"name": "w"})
    write(tmp_path, "docker-compose.yml", "services:\n  api:\n    ports:\n      - \"8081:8080\"\n")
    cands = node.detect(tmp_path)["run_candidates"]
    assert {"start": "docker compose up -d", "stop": "docker compose down",
            "health": "curl -fsS http://localhost:8081", "source": "docker-compose.yml"} in cands


def test_nothing_detected_keeps_empty_and_schema(tmp_path):
    # 목적: 실행 진입점이 없으면 후보가 비고(→ factory.yaml run: null), stack은 manifest 스키마를 통과
    write(tmp_path, "package.json", {"name": "lib", "scripts": {"test": "vitest"}})
    st = node.detect(tmp_path)
    assert st["run_candidates"] == [] and "e2e_cmd" not in st["tests"]
    validate({"runId": "r", "purpose": "p", "targets": [{
        "path": str(tmp_path), "git_root": None, "default_branch": None, "remote_url": None, "is_github": False,
        "stacks": [st], "monorepo": None, "ci_commands": [], "size": {"files": 1, "lines_by_lang": {}},
        "ai_config": {"claude_md": False, "agents_md": False, "dot_claude": False}}]}, "manifest")
