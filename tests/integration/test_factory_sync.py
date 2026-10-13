"""bin/factory-sync: factory.yaml 모델 변경이 대상 필드만 바꾸는지 (Task 3.5)."""
import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, sample_analysis
from factory_bootstrap import render
from factory_bootstrap.detectors import tomllib


@pytest.fixture
def factory(tmp_path, factory_sample):
    root = tmp_path / "f"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={"api": sample_analysis()})
    render.install_runtime(root)
    (root / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    shutil.copy(ROOT / "templates/factory/bin/factory-sync", root / "bin/factory-sync")
    return root


def run(root, *args):
    return subprocess.run([sys.executable, str(root / "bin/factory-sync"), *args], capture_output=True, text=True,
                          env={**os.environ, "FACTORY_ROOT": str(root)})


def edit_cfg(root, fn):
    cfg = yaml.safe_load((root / "factory.yaml").read_text())
    fn(cfg)
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))


def test_no_changes_when_in_sync(factory):
    # 목적: 갓 생성한 팩토리는 이미 factory.yaml과 일치(동기화가 아무것도 바꾸지 않음)
    r = run(factory)
    assert r.returncode == 0 and "변경 없음" in r.stdout


def test_model_change_touches_only_target_fields(factory):
    # 목적: 역할 모델·lead·pin·codex 모델을 바꾸면 해당 필드만 바뀌고 본문·다른 settings 키는 보존
    agent = factory / ".claude/agents/api-engineer.md"
    body_before = agent.read_text().split("\n---\n", 1)[1]
    settings_before = json.loads((factory / ".claude/settings.json").read_text())

    def change(cfg):
        cfg["models"]["roles"]["api-engineer"] = {"model": "opus", "effort": "high"}
        cfg["models"]["lead"]["model"] = "sonnet"
        cfg["models"]["pins"]["sonnet"] = "claude-sonnet-5"
        cfg["models"]["codex_roles"] = {"reviewer": "gpt-5.5"}

    edit_cfg(factory, change)
    r = run(factory)
    assert r.returncode == 0, r.stderr
    text = agent.read_text()
    assert "model: claude-opus-5-5" in text and "effort: high" in text
    assert text.split("\n---\n", 1)[1] == body_before
    s = json.loads((factory / ".claude/settings.json").read_text())
    assert s["model"] == "sonnet" and s["env"]["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "claude-sonnet-5"
    assert s["permissions"] == settings_before["permissions"]
    assert tomllib.loads((factory / ".codex/agents/reviewer.toml").read_text())["model"] == "gpt-5.5"
    assert "model" not in tomllib.loads((factory / ".codex/agents/explorer.toml").read_text())
    assert "+model: claude-opus-5-5" in r.stdout  # diff 출력
    assert run(factory).stdout.strip().endswith("일치합니다")  # 두 번째 실행은 변경 없음


def test_codex_model_removed_when_unset(factory):
    # 목적: codex_roles에서 지우면 toml의 model 줄도 지운다
    edit_cfg(factory, lambda c: c["models"].__setitem__("codex_roles", {"reviewer": "gpt-5.5"}))
    run(factory)
    edit_cfg(factory, lambda c: c["models"].__setitem__("codex_roles", {}))
    run(factory)
    assert "model" not in tomllib.loads((factory / ".codex/agents/reviewer.toml").read_text())


def test_non_claude_role_model_aborts(factory):
    # 목적: 역할에 비-Claude 모델을 넣으면 검증 오류로 중단하고 아무것도 바꾸지 않음
    before = (factory / ".claude/agents/api-engineer.md").read_text()
    edit_cfg(factory, lambda c: c["models"]["roles"]["api-engineer"].__setitem__("model", "gpt-5.5"))
    r = run(factory)
    assert r.returncode == 1 and "Claude 모델만" in r.stderr
    assert (factory / ".claude/agents/api-engineer.md").read_text() == before


def test_dry_run_changes_nothing(factory):
    # 목적: --dry-run은 diff만 보여주고 파일을 바꾸지 않음
    edit_cfg(factory, lambda c: c["models"]["roles"]["explorer"].__setitem__("model", "sonnet"))
    before = (factory / ".claude/agents/explorer.md").read_text()
    r = run(factory, "--dry-run")
    assert r.returncode == 0 and "(dry-run)" in r.stdout and "+model: claude-sonnet-5-5" in r.stdout
    assert (factory / ".claude/agents/explorer.md").read_text() == before


def test_unknown_role_in_yaml_warns(factory):
    # 목적: roster에 없는 역할을 yaml에만 추가하면 경고만 하고 새 파일을 만들지 않음
    edit_cfg(factory, lambda c: c["models"]["roles"].__setitem__("ghost", {"model": "haiku"}))
    r = run(factory)
    assert r.returncode == 0 and "ghost" in r.stderr and not (factory / ".claude/agents/ghost.md").exists()
