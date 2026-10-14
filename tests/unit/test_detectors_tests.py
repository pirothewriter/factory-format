"""Task 1.2: detectors가 테스트 위치(globs)·property/E2E 도구·관련 테스트 fast 명령을 제안한다."""
import json

import pytest

from factory_bootstrap import compose
from factory_bootstrap.common import validate
from factory_bootstrap.detectors import jvm, node, python


def write(p, rel, content=""):
    f = p / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content if isinstance(content, str) else json.dumps(content))
    return f


@pytest.mark.parametrize("lock,runner,expected", [
    ("pnpm-lock.yaml", "vitest", "pnpm exec vitest related $CHANGED_FILES --run"),
    ("package-lock.json", "vitest", "npx vitest related $CHANGED_FILES --run"),
    ("yarn.lock", "jest", "yarn jest --findRelatedTests $CHANGED_FILES --passWithNoTests"),
    ("bun.lockb", "jest", "bunx jest --findRelatedTests $CHANGED_FILES --passWithNoTests"),
])
def test_node_fast_test_by_runner(tmp_path, lock, runner, expected):
    # 목적: vitest/jest를 감지하면 변경 파일 관련 테스트만 도는 fast 명령을 패키지 매니저에 맞게 제안
    write(tmp_path, "package.json", {"name": "x", "scripts": {"test": runner}, "devDependencies": {runner: "1"}})
    write(tmp_path, lock)
    t = node.detect(tmp_path)["tests"]
    assert t["fast_test"] == expected
    assert "**/*.test.*" in t["globs"]


def test_node_tools_detected_and_none_when_unknown_runner(tmp_path):
    # 목적: fast-check·playwright 감지, 러너를 모르면 fast_test를 제안하지 않음(전체 test가 fast로 감)
    write(tmp_path, "package.json", {"name": "x", "scripts": {"test": "node run-tests.js"},
                                    "devDependencies": {"fast-check": "3", "@playwright/test": "1"}})
    t = node.detect(tmp_path)["tests"]
    assert t["property_tool"] == "fast-check" and t["e2e_tool"] == "playwright"
    assert "fast_test" not in t


def test_cypress_detected_by_config(tmp_path):
    # 목적: 의존성 표기가 없어도 cypress 설정 파일이 있으면 E2E 도구로 감지
    write(tmp_path, "package.json", {"name": "x"})
    write(tmp_path, "cypress.config.ts", "export default {}")
    assert node.detect(tmp_path)["tests"]["e2e_tool"] == "cypress"


@pytest.mark.parametrize("lock,prefix", [("uv.lock", "uv run pytest"), (None, "python3 -m pytest")])
def test_python_fast_test_and_hypothesis(tmp_path, lock, prefix):
    # 목적: pytest면 변경된 테스트 파일만 도는 fast 명령, hypothesis 의존성은 property 도구로 감지
    write(tmp_path, "pyproject.toml", '[project]\nname="x"\ndependencies=["hypothesis>=6"]\n[tool.pytest.ini_options]\n')
    if lock:
        write(tmp_path, lock)
    (tmp_path / "tests").mkdir()
    t = python.detect(tmp_path)["tests"]
    assert t["fast_test"] == f"{prefix} -q -x $CHANGED_TESTS"
    assert t["property_tool"] == "hypothesis" and "tests/**" in t["globs"]


def test_jvm_gradle_property_tool_and_globs(tmp_path):
    # 목적: Gradle 빌드 파일의 jqwik/kotest-property 의존성 감지, 테스트 위치는 src/test/**
    write(tmp_path, "build.gradle.kts", 'dependencies { testImplementation("net.jqwik:jqwik:1.8.0") }')
    write(tmp_path, "gradlew", "#!/bin/sh\n")
    t = jvm.detect(tmp_path)["tests"]
    assert t["property_tool"] == "jqwik" and t["globs"] == ["src/test/**"]


def test_maven_submodule_uses_also_make(tmp_path):
    # 목적: Maven 하위 모듈 명령에 -am을 넣어 형제 모듈 의존성도 함께 빌드(기존 Known Issue 수정)
    write(tmp_path, "pom.xml", "<project/>")
    write(tmp_path, "mvnw", "#!/bin/sh\n")
    write(tmp_path, "core/pom.xml", "<project><dependency>kotest-property</dependency></project>")
    st = jvm.detect(tmp_path / "core")
    cmds = {c["kind"]: c["cmd"] for c in st["verify_candidates"]}
    assert "-pl core -am " in cmds["test"] and "-pl core -am " in cmds["build"]
    assert st["tests"]["property_tool"] == "kotest-property"


def test_tests_hint_validates_and_flows_into_compose(tmp_path):
    # 목적: stack.tests가 manifest 스키마를 통과하고, compose가 fast_test·globs·도구를 unit에 반영
    write(tmp_path, "package.json", {"name": "x", "scripts": {"test": "vitest run"}, "devDependencies": {"vitest": "1", "fast-check": "3"}})
    write(tmp_path, "pnpm-lock.yaml")
    st = node.detect(tmp_path)
    validate({"runId": "r", "purpose": "p", "targets": [{
        "path": str(tmp_path), "git_root": None, "default_branch": None, "remote_url": None, "is_github": False,
        "stacks": [st], "monorepo": None, "ci_commands": [], "size": {"files": 1, "lines_by_lang": {}},
        "ai_config": {"claude_md": False, "agents_md": False, "dot_claude": False}}]}, "manifest")
    v = compose.tier_verify({"test": "pnpm run test"}, fast_test=st["tests"]["fast_test"])
    assert v["fast"]["test"].startswith("pnpm exec vitest related") and v["fast"]["test_all"] == "pnpm run test"


def test_runtime_vars_not_flagged_as_placeholders(tmp_path):
    # 목적: $CHANGED_FILES/$CHANGED_TESTS는 런타임 변수라 DoD placeholder 검사에서 오탐되지 않음
    from factory_bootstrap import check
    write(tmp_path, "CLAUDE.md", "fast.test: `pnpm exec vitest related $CHANGED_FILES --run` · `pytest $CHANGED_TESTS`\n")
    write(tmp_path, "bad.md", "__UNIT__\n")
    hits = check.find_placeholders(tmp_path)
    assert len(hits) == 1 and "bad.md" in hits[0]
