"""결정론적 감지기: 스택·패키지 매니저·verify 후보·모노레포·CI."""
import json
import subprocess

import pytest

from factory_bootstrap import scan
from factory_bootstrap.common import validate
from factory_bootstrap.detectors import ci, classify, monorepo, node, python


def write(p, rel, content=""):
    f = p / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content if isinstance(content, str) else json.dumps(content))
    return f


def pkg(scripts=None, **kw):
    return {"name": "x", "scripts": scripts or {}, **kw}


@pytest.mark.parametrize("lock,pm,test_cmd", [
    ("pnpm-lock.yaml", "pnpm", "pnpm run test"),
    ("yarn.lock", "yarn", "yarn run test"),
    ("bun.lockb", "bun", "bun run test"),
    ("package-lock.json", "npm", "npm test"),
])
def test_node_package_manager_by_lockfile(tmp_path, lock, pm, test_cmd):
    # 목적: lockfile만 보고 패키지 매니저와 명령 형태를 정확히 고르는지 (잘못 고르면 verify가 깨짐)
    write(tmp_path, "package.json", pkg({"test": "vitest", "build": "tsc -p ."}))
    write(tmp_path, lock)
    s = node.detect(tmp_path)
    assert s["pm"] == pm
    cmds = {c["kind"]: c["cmd"] for c in s["verify_candidates"]}
    assert cmds["test"] == test_cmd
    assert cmds["build"] == f"{pm} run build" if pm != "npm" else "npm run build"


def test_node_ts_convention_typecheck_and_placeholder_test(tmp_path):
    # 목적: TS인데 typecheck 스크립트가 없으면 관례 명령을 추가하고, npm init 기본 test는 무시
    write(tmp_path, "package.json", pkg({"test": 'echo "Error: no test specified" && exit 1'}))
    write(tmp_path, "tsconfig.json", "{}")
    write(tmp_path, "pnpm-lock.yaml")
    s = node.detect(tmp_path)
    assert s["lang"] == "typescript"
    kinds = {c["kind"]: c for c in s["verify_candidates"]}
    assert "test" not in kinds
    assert kinds["typecheck"]["cmd"] == "pnpm exec tsc --noEmit" and kinds["typecheck"]["source"] == "convention"


def test_node_package_manager_field_without_lockfile(tmp_path):
    # 목적: lockfile이 없으면 packageManager 필드를 따른다
    write(tmp_path, "package.json", pkg(packageManager="pnpm@9.1.0"))
    assert node.detect(tmp_path)["pm"] == "pnpm"


@pytest.mark.parametrize("files,tool,test_cmd", [
    ({"uv.lock": "", "pyproject.toml": "[project]\nname='a'\n[tool.pytest.ini_options]\n"}, "uv", "uv run pytest"),
    ({"poetry.lock": "", "pyproject.toml": "[tool.poetry]\nname='a'\n", "tests/test_a.py": ""}, "poetry", "poetry run pytest"),
    ({"requirements.txt": "pytest\n"}, "pip", "python3 -m pytest"),
])
def test_python_tools(tmp_path, files, tool, test_cmd):
    # 목적: uv / poetry / pip 프로젝트를 구분해 올바른 실행 접두로 pytest 후보를 만드는지
    for k, v in files.items():
        write(tmp_path, k, v)
    s = python.detect(tmp_path)
    assert s["pm"] == tool
    assert {c["kind"]: c["cmd"] for c in s["verify_candidates"]}["test"] == test_cmd


def test_python_ruff_and_mypy(tmp_path):
    # 목적: 설정 파일에서 lint/typecheck 후보를 추론
    write(tmp_path, "pyproject.toml", "[project]\nname='a'\n[tool.ruff]\n[tool.mypy]\n")
    write(tmp_path, "uv.lock")
    cmds = {c["kind"]: c["cmd"] for c in python.detect(tmp_path)["verify_candidates"]}
    assert cmds["lint"] == "uv run ruff check ." and cmds["typecheck"] == "uv run mypy ."


def test_pnpm_workspace_packages(tmp_path):
    # 목적: pnpm workspace의 하위 패키지를 경계 단위 후보로 나열(제외 패턴 반영)
    write(tmp_path, "package.json", pkg())
    write(tmp_path, "pnpm-workspace.yaml", "packages:\n  - 'apps/*'\n  - 'packages/*'\n  - '!packages/legacy'\n")
    write(tmp_path, "apps/web/package.json", {"name": "@acme/web", "scripts": {"test": "vitest"}})
    write(tmp_path, "packages/ui/package.json", {"name": "@acme/ui"})
    write(tmp_path, "packages/legacy/package.json", {"name": "legacy"})
    write(tmp_path, "packages/empty/README.md", "no manifest")
    m = monorepo.detect(tmp_path)
    assert m["tool"] == "pnpm-workspace"
    assert [p["name"] for p in m["packages"]] == ["@acme/web", "@acme/ui"]


def test_uv_workspace_packages(tmp_path):
    # 목적: uv workspace members를 하위 패키지로 나열
    write(tmp_path, "pyproject.toml", "[project]\nname='root'\n[tool.uv.workspace]\nmembers=['packages/*']\n")
    write(tmp_path, "packages/core/pyproject.toml", "[project]\nname='core'\n")
    write(tmp_path, "packages/cli/pyproject.toml", "[project]\nname='cli'\n")
    m = monorepo.detect(tmp_path)
    assert m["tool"] == "uv-workspace" and sorted(p["name"] for p in m["packages"]) == ["cli", "core"]


def test_npm_workspaces_with_turbo(tmp_path):
    # 목적: package.json workspaces + turbo.json 조합을 turbo 모노레포로 인식
    write(tmp_path, "package.json", pkg(workspaces=["apps/*"]))
    write(tmp_path, "turbo.json", "{}")
    write(tmp_path, "apps/a/package.json", {"name": "a"})
    assert monorepo.detect(tmp_path)["tool"] == "turbo"


def test_not_monorepo(tmp_path):
    write(tmp_path, "package.json", pkg())
    assert monorepo.detect(tmp_path) is None


def test_ci_extraction_and_classification(tmp_path):
    # 목적: GitHub Actions run 단계에서 명령을 뽑고 kind를 분류(설치·echo 등 잡음 제외)
    write(tmp_path, ".github/workflows/ci.yml", """
jobs:
  test:
    steps:
      - uses: actions/checkout@v4
      - run: pnpm install --frozen-lockfile
      - run: |
          echo start
          pnpm lint
          pnpm vitest run
          pnpm exec tsc --noEmit
""")
    cmds = ci.extract(tmp_path)
    by = {c["cmd"]: c["kind"] for c in cmds}
    assert "echo start" not in by
    assert by["pnpm lint"] == "lint" and by["pnpm vitest run"] == "test" and by["pnpm exec tsc --noEmit"] == "typecheck"
    assert by["pnpm install --frozen-lockfile"] is None


def test_classify_order():
    # 목적: 'tsc'가 build가 아니라 typecheck로, 'npm run test:unit'이 test로 분류
    assert classify("tsc --noEmit") == "typecheck"
    assert classify("npm run test:unit") == "test"
    assert classify("./gradlew build") == "build"


def test_scan_target_ci_sorted_first_and_schema_valid(tmp_path):
    # 목적: 같은 kind라면 CI 명령이 scripts 후보보다 앞서고, 결과가 manifest 스키마를 통과
    write(tmp_path, "package.json", pkg({"test": "vitest"}))
    write(tmp_path, "pnpm-lock.yaml")
    write(tmp_path, ".github/workflows/ci.yml", "jobs:\n  t:\n    steps:\n      - run: pnpm test -- --coverage\n")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    t = scan.scan_target(tmp_path)
    tests = [c for c in t["stacks"][0]["verify_candidates"] if c["kind"] == "test"]
    assert tests[0]["source"] == "ci" and tests[1]["source"] == "scripts"
    assert t["git_root"] == str(tmp_path.resolve())
    validate({"runId": "r", "purpose": "p", "targets": [t]}, "manifest")


def test_unknown_stack_is_delegated(tmp_path):
    # 목적: 감지 대상 스택이 아니면 unknown으로 표시해 LLM 분석에 넘긴다
    write(tmp_path, "main.go", "package main")
    t = scan.scan_target(tmp_path)
    assert t["stacks"][0]["lang"] == "unknown" and t["size"]["files"] == 1


def test_ci_skips_gha_expressions_and_groups_cd(tmp_path):
    # 목적: ${{ }} 표현식 명령은 후보에서 빼고(placeholder 오탐·sh 실패 방지), cd가 있는 블록은 한 명령으로 묶음(리뷰 #4)
    write(tmp_path, ".github/workflows/ci.yml", """
jobs:
  t:
    steps:
      - run: pnpm test --shard=${{ matrix.shard }}
      - run: |
          cd packages/core
          pnpm run test
""")
    cmds = [c["cmd"] for c in ci.extract(tmp_path)]
    assert not any("${{" in c for c in cmds)
    assert "cd packages/core && pnpm run test" in cmds
