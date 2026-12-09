"""check: DoD 검사(placeholder·구조·verify 실행·STATUS)."""
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, sample_analysis
from factory_bootstrap import check, render


@pytest.fixture
def factory(tmp_path, factory_sample):
    """실제 템플릿으로 렌더한 팩토리 + verify가 즉시 통과하는 unit."""
    root = tmp_path / "f"
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "node_modules").mkdir()  # 설치 제안이 나오지 않게
    for u in factory_sample["units"]:
        u["path"] = u["repo"] = str(repo)
        u["verify"] = {"fast": {"lint": "echo lint-ok", "test": "true"}, "gate": {"build": "echo build-ok", "test": "true"}}
    factory_sample["units"] = factory_sample["units"][:1]
    for r in factory_sample["roster"]:
        r["units"] = ["api"]
    factory_sample["roster"] = [r for r in factory_sample["roster"] if r["role"] != "web-engineer"]
    factory_sample["models"]["roles"].pop("web-engineer")
    factory_sample["harness"]["codex"] = False
    render.render_tree(factory_sample, root, str(root), "r1", analyses={"api": sample_analysis()})
    render.install_runtime(root)
    (root / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    return root


def test_clean_factory_passes_and_writes_ready(factory):
    # 목적: 정상 팩토리는 placeholder 0·구조 통과·verify 통과 → STATUS=ready, 리포트 md+html 생성
    assert check.check_factory(factory, verify=True, yes=True) == 0
    assert (factory / "doc/bootstrap/STATUS").read_text().strip() == "ready"
    rep = (factory / "doc/bootstrap/verify-report.md").read_text()
    assert "✅ 통과" in rep and (factory / "doc/bootstrap/verify-report.html").exists()


@pytest.mark.parametrize("rel,text", [
    ("doc/extra.md", "남은 값 __BE_REPO__ 입니다"),
    (".codex/agents/x.toml", "name = \"{{ role }}\""),
    ("doc/reports/x.html", "<p>{% if %}</p>"),
])
def test_placeholders_detected(factory, rel, text):
    # 목적: md·toml·html에 남은 placeholder/Jinja 잔재를 각각 잡는다(시드의 toml 미검사 결함 수정)
    p = factory / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    hits = check.find_placeholders(factory)
    assert any(h.startswith(rel) for h in hits)


def test_code_fences_and_scripts_ignored(factory):
    # 목적: 문서 예시 코드블록·HTML 스크립트 속 중괄호는 오탐하지 않음
    (factory / "doc/ok.md").write_text("설명\n```\n{{ example }}\n```\n")
    (factory / "doc/reports").mkdir(parents=True, exist_ok=True)
    (factory / "doc/reports/ok.html").write_text("<script>const x = {{a:1}};</script><p>ok</p>")
    assert check.find_placeholders(factory) == []


def test_roster_mismatch_detected(factory):
    # 목적: CLAUDE.md 표 ↔ agents 파일 불일치(누락·잉여 역할)를 구조 오류로 잡음
    (factory / ".claude/agents/ghost.md").write_text("---\nname: ghost\ndescription: x\ntools: Read\nmodel: haiku\n---\n")
    errors, _ = check.check_structure(factory)
    assert any("roster 불일치" in e for e in errors)


def test_non_claude_agent_model_detected(factory):
    # 목적: agent frontmatter에 비-Claude 모델이 들어가면 오류
    p = factory / ".claude/agents/explorer.md"
    p.write_text(p.read_text().replace("model: claude-haiku-5-5", "model: gpt-5.5"))
    errors, _ = check.check_structure(factory)
    assert any("Claude 모델이 아님" in e for e in errors)


def test_missing_loop_skill_is_error(factory):
    # 목적: 활성 loop의 skill이 없으면 구조 오류(Task 3.3 이후 경고 예외 없음), 비활성 loop는 검사 대상 아님
    shutil.rmtree(factory / ".claude/skills/execute")
    shutil.rmtree(factory / ".claude/skills/intake")
    shutil.rmtree(factory / ".claude/skills/ci-triage", ignore_errors=True)  # 개편 6: 비활성이면 애초에 없음
    errors, warnings = check.check_structure(factory)
    assert any("`execute`" in e for e in errors) and any("`intake`" in e for e in errors)
    assert not any("ci-triage" in x for x in errors + warnings)
    assert not any("skill" in w for w in warnings)


def test_verify_failure_marks_incomplete(factory):
    # 목적: verify 실패 시 STATUS=incomplete, 종료 코드 1, 실패 출력이 리포트에 남음
    cfg = yaml.safe_load((factory / "factory.yaml").read_text())
    cfg["units"][0]["verify"]["fast"]["test"] = "echo boom-output && exit 3"
    (factory / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    assert check.check_factory(factory, verify=True, yes=True) == 1
    assert (factory / "doc/bootstrap/STATUS").read_text().strip() == "incomplete"
    rep = (factory / "doc/bootstrap/verify-report.md").read_text()
    assert "❌ 실패(3)" in rep and "boom-output" in rep and "bin/factory-check" in rep


def test_install_hint():
    # 목적: 의존성 미설치 감지(node_modules·uv .venv 부재) 시 설치 명령 제안
    assert check.install_hint({"path": "/nonexistent", "repo": "/nonexistent", "stack": {"lang": "typescript", "pm": "pnpm"}}) == "pnpm install"
    assert check.install_hint({"path": "/nonexistent", "repo": "/nonexistent", "stack": {"lang": "python", "pm": "uv"}}) == "uv sync"


def test_bin_factory_check_matches_seed_check(factory):
    # 목적: 팩토리 안 bin/factory-check(런타임 사본)가 시드 check와 같은 결과를 낸다
    shutil.copy(ROOT / "templates/factory/bin/factory-check", factory / "bin/factory-check")
    env = {**os.environ, "FACTORY_ROOT": str(factory)}
    r = subprocess.run([sys.executable, str(factory / "bin/factory-check"), "--yes"], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "STATUS = ready" in r.stdout
    seed = subprocess.run(["sh", str(ROOT / "bootstrap.sh"), "--check", str(factory), "--yes"],
                          capture_output=True, text=True, env={**os.environ, "FACTORY_SKIP_CLAUDE_CHECK": "1"})
    assert seed.returncode == 0, seed.stdout + seed.stderr
    assert "STATUS = ready" in seed.stdout


def test_llm_text_with_braces_is_not_placeholder(tmp_path, factory_sample):
    # 목적: LLM이 쓴 설명의 `{{ }}`·`__DEV__`(Vue·RN 프로젝트에 흔함)가 placeholder 오탐으로 생성을 막지 않음(리뷰 #5)
    root = tmp_path / "f"
    for r in factory_sample["roster"]:
        if r["role"] == "explorer":
            r["description"] = "템플릿 {{ msg }} 보간과 __DEV__ 플래그를 이해하는 탐색 담당"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={})
    (root / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    assert check.find_placeholders(root) == []
    (root / "doc/leftover.md").write_text("치환 안 된 {{ project.slug }} 와 __BE_REPO__")
    assert len(check.find_placeholders(root)) == 1


def test_dod_runs_fast_then_gate_once_and_warns_budget(factory):
    # 목적: DoD는 fast → gate 순서로 실행하되 같은 명령은 한 번만, fast 예산 초과는 경고만(STATUS는 ready)
    cfg = yaml.safe_load((factory / "factory.yaml").read_text())
    cfg["units"][0]["verify"]["fast"]["test"] = "sleep 1.2 && echo slow"
    cfg["verification"]["fast_budget_sec"] = 1
    (factory / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    assert [k for k, _ in check.verify_plan(cfg["units"][0])] == ["fast.lint", "fast.test", "gate.build", "gate.test"]
    cfg["units"][0]["verify"]["gate"]["test"] = "sleep 1.2 && echo slow"  # fast.test와 같은 명령 → 한 번만
    assert [k for k, _ in check.verify_plan(cfg["units"][0])] == ["fast.lint", "fast.test", "gate.build"]
    (factory / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    assert check.check_factory(factory, verify=True, yes=True) == 0
    rep = (factory / "doc/bootstrap/verify-report.md").read_text()
    assert "예산 1초 초과" in rep
    assert (factory / "doc/bootstrap/STATUS").read_text().strip() == "ready"
