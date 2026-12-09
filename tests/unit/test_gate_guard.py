"""하네스 보강 1.2: bin/gate-guard — 🚧 gate를 PreToolUse hook으로 기계적으로 막는다."""
import importlib.machinery
import importlib.util
import json
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT

GG = ROOT / "templates/factory/bin/gate-guard"


def load():
    loader = importlib.machinery.SourceFileLoader("gate_guard", str(GG))
    spec = importlib.util.spec_from_loader("gate_guard", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def factory(tmp_path):
    root = tmp_path / "factory"
    repo = tmp_path / "repos" / "api"
    (repo / "src").mkdir(parents=True)
    (root / "bin").mkdir(parents=True)
    cfg = {"units": [{"id": "api", "repo": str(repo), "path": str(repo)}],
           "execution": {"worktree_root": "{factory}/.worktrees"},
           "gates": [{"id": "deploy-prod", "title": "운영 배포", "trigger": "deploy.sh prod", "block": [r"deploy\.sh\s+prod"]}]}
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return root, repo


BLOCKED = [
    ("git push origin factory/x", "remote-create"),
    ("git -C /tmp/r push", "remote-create"),
    ("FOO=1 git push --force origin main", "history-rewrite"),
    ("git push origin +main", "history-rewrite"),
    ("git push -f", "history-rewrite"),
    ("cd x && git reset --hard HEAD~1", "history-rewrite"),
    ("git clean -fdx", "history-rewrite"),
    ("git branch -D main", "history-rewrite"),
    ("git branch -D factory/x main", "history-rewrite"),
    ("git branch -D -r factory/x", "history-rewrite"),
    ("bin/gate-guard --check x && git push", "remote-create"),
    ("bin/gate-guard --check x; npm publish", "publish"),
    ("bash <<'EOF'\ngit push origin main\nEOF", "remote-create"),
    ("ssh host <<EOF\nnpm publish\nEOF", "publish"),
    ("cat <<EOF > a.txt\nx\nEOF\ngit push", "remote-create"),
    ("rm -rf /", "history-rewrite"),
    ("rm -rf ~", "history-rewrite"),
    ("sudo rm -fr ..", "history-rewrite"),
    ("gh pr merge 12 --squash", "merge"),
    ("gh pr create --title t --body b", "external-send"),
    ("gh pr ready 12", "external-send"),
    ("gh pr comment 12 -b hi", "external-send"),
    ("gh issue create -t x", "external-send"),
    ("gh api -X POST repos/o/r/issues", "external-send"),
    ("gh api repos/o/r/issues -f title=x", "external-send"),
    ("gh repo create o/r --private", "remote-create"),
    ("npm publish", "publish"),
    ("pnpm publish --access public", "publish"),
    ("./gradlew :lib:publish", "publish"),
    ("mvn -q deploy", "publish"),
    ("echo ok; twine upload dist/*", "publish"),
    ("bash scripts/deploy.sh prod", "deploy-prod"),
]
ALLOWED = [
    "bin/wt push api 20261201-x",
    "gh pr create --draft --title t --body b",
    "gh pr view 12",
    "gh api repos/o/r/pulls",
    "git status && git diff --stat",
    "git commit -m 'push 기능'",
    "git reset --soft HEAD~1",
    "rm -rf node_modules",
    "rm -rf build/",
    "npm test",
    "bash scripts/deploy.sh staging",
    "echo 'git push'",
    "git branch -D factory/20261201-x",
    "git branch -D factory/a factory/b",
    "bin/gate-guard --check 'git push origin main && npm publish'",
    "bin/gate-guard --check 'bash scripts/deploy.sh prod'",
    "git commit -F - <<'EOF'\nfix: git push 금지 문구 정리\n\nnpm publish 는 사람이 합니다\nEOF",
    "cat > doc/x.md <<EOF\ngh pr merge 12\nbash scripts/deploy.sh prod\nEOF",
]


@pytest.mark.parametrize("cmd,gate", BLOCKED)
def test_blocked_commands(factory, monkeypatch, cmd, gate):
    root, _ = factory
    monkeypatch.setenv("FACTORY_ROOT", str(root))
    hit = load().check_command(cmd, root)
    assert hit and hit[0] == gate, (cmd, hit)


@pytest.mark.parametrize("cmd", ALLOWED)
def test_allowed_commands(factory, cmd):
    root, _ = factory
    assert load().check_command(cmd, root) is None, cmd


def test_rm_on_target_repo_blocked(factory):
    root, repo = factory
    assert load().check_command(f"rm -rf {repo}/src", root)[0] == "history-rewrite"


def test_edit_paths(factory):
    root, repo = factory
    gg = load()
    assert gg.check_path(str(repo / "src/a.ts"), root)[0] == "target-repo"
    wt = root / ".worktrees" / "api" / "x"
    wt.mkdir(parents=True)
    assert gg.check_path(str(wt / "src/a.ts"), root) is None
    assert gg.check_path(str(root / "doc/specs/x/01.md"), root) is None
    assert gg.check_path("src/a.ts", root, cwd=str(repo))[0] == "target-repo"


def run_hook(root, payload):
    return subprocess.run([sys.executable, str(GG)], input=json.dumps(payload), capture_output=True, text=True,
                          env={"FACTORY_ROOT": str(root), "PATH": "/usr/bin:/bin"})


def test_hook_protocol_exit2_and_reason(factory):
    root, repo = factory
    r = run_hook(root, {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}, "cwd": str(root)})
    assert r.returncode == 2 and "gate(remote-create)" in r.stderr and "bin/wt push" in r.stderr
    r = run_hook(root, {"tool_name": "Write", "tool_input": {"file_path": str(repo / "src/x.ts")}})
    assert r.returncode == 2 and "worktree" in r.stderr
    r = run_hook(root, {"tool_name": "Read", "tool_input": {"file_path": str(repo / "src/x.ts")}})
    assert r.returncode == 0
    r = run_hook(root, {"tool_name": "Bash", "tool_input": {"command": "bin/wt push api x"}})
    assert r.returncode == 0 and r.stderr == ""


def test_hook_internal_error_does_not_block(factory):
    root, _ = factory
    r = subprocess.run([sys.executable, str(GG)], input="{not json", capture_output=True, text=True,
                       env={"FACTORY_ROOT": str(root), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 1 and "차단하지 않음" in r.stderr


def test_check_cli(factory):
    root, _ = factory
    env = {"FACTORY_ROOT": str(root), "PATH": "/usr/bin:/bin"}
    assert subprocess.run([sys.executable, str(GG), "--check", "gh pr merge 1"], env=env, capture_output=True).returncode == 2
    assert subprocess.run([sys.executable, str(GG), "--check", "gh pr view 1"], env=env, capture_output=True).returncode == 0
