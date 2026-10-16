"""bin/wt · bin/run-log · bin/console: 임시 팩토리·임시 git 레포에서 실제 실행 (Task 2.10)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import render

BIN = ROOT / "templates" / "factory" / "bin"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def make_repo(path):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "README.md").write_text("hi\n")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "init")
    return path


def make_factory(tmp_path, units):
    root = tmp_path / "factory"
    render.install_runtime(root)
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    base = {u["id"]: u for u in cfg["units"]}
    cfg["units"] = [{**base["api"], "id": uid, "path": str(path), "repo": str(repo)} for uid, path, repo in units]
    for r in cfg["roster"]:
        r["units"] = [units[0][0]]
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    (root / "bin").mkdir()
    for name in ("wt", "run-log", "console"):
        shutil.copy2(BIN / name, root / "bin" / name)
    return root


def tool(root, name, *args, stdin=None):
    env = {**os.environ, **GIT_ENV, "FACTORY_ROOT": str(root)}
    return subprocess.run([sys.executable, str(root / "bin" / name), *args], capture_output=True, text=True,
                          env=env, input=stdin, cwd=root)


@pytest.fixture
def single(tmp_path):
    repo = make_repo(tmp_path / "acme-api")
    return make_factory(tmp_path, [("api", repo, repo)]), repo


# ---------------------------------------------------------------- bin/wt

def test_wt_create_path_list_remove(single):
    # 목적: create→path→list→(merge 후)remove 전체 흐름이 임시 git 레포에서 동작하는지
    root, repo = single
    r = tool(root, "wt", "create", "api", "login-fix")
    assert r.returncode == 0, r.stderr
    wt = root / ".worktrees" / "acme-api" / "login-fix"
    assert r.stdout.strip() == str(wt) and (wt / "README.md").exists()
    assert git(wt, "rev-parse", "--abbrev-ref", "HEAD") == "factory/login-fix"
    assert tool(root, "wt", "path", "api", "login-fix").stdout.strip() == str(wt)

    (wt / "a.txt").write_text("x\n")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "work")
    row = tool(root, "wt", "list").stdout.strip().split("\t")
    assert row == ["api", "login-fix", str(wt), "factory/login-fix", "unmerged"]

    git(repo, "merge", "-q", "--no-edit", "factory/login-fix")
    assert tool(root, "wt", "list").stdout.strip().endswith("\tmerged")
    r = tool(root, "wt", "remove", "api", "login-fix")
    assert r.returncode == 0, r.stderr
    assert not wt.exists() and tool(root, "wt", "list").stdout.strip() == ""
    assert tool(root, "wt", "path", "api", "login-fix").returncode == 1


def test_wt_remove_refuses_unmerged(single):
    # 목적: 기본 브랜치에 merge되지 않은 브랜치의 worktree는 제거를 거부하는지(--force 없음)
    root, repo = single
    wt = pathlib.Path(tool(root, "wt", "create", "api", "s1").stdout.strip())
    (wt / "b.txt").write_text("y\n")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "unmerged")
    r = tool(root, "wt", "remove", "api", "s1")
    assert r.returncode == 1 and "merge되지 않았습니다" in r.stderr
    assert (wt / "b.txt").exists()
    assert tool(root, "wt", "remove", "api", "s1", "--force").returncode == 2


def test_wt_branch_suffix(single):
    # 목적: factory/<slug> 브랜치가 이미 있으면 -2 접미사 브랜치로 만드는지
    root, repo = single
    git(repo, "branch", "factory/dup")
    r = tool(root, "wt", "create", "api", "dup")
    assert r.returncode == 0, r.stderr
    assert git(r.stdout.strip(), "rev-parse", "--abbrev-ref", "HEAD") == "factory/dup-2"


def test_wt_monorepo_shares_worktree(tmp_path):
    # 목적: 같은 repo의 2 unit이 worktree 1개를 공유하고 path가 unit 하위 경로를 돌려주는지
    repo = make_repo(tmp_path / "mono")
    for sub in ("packages/api", "packages/web"):
        (repo / sub).mkdir(parents=True)
        (repo / sub / "index.ts").write_text("//\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "pkgs")
    root = make_factory(tmp_path, [("api", repo / "packages/api", repo), ("web", repo / "packages/web", repo)])
    a = tool(root, "wt", "create", "api", "feat")
    w = tool(root, "wt", "create", "web", "feat")
    assert a.returncode == 0 and w.returncode == 0, a.stderr + w.stderr
    wt = root / ".worktrees" / "mono" / "feat"
    assert a.stdout.strip() == str(wt / "packages/api") and w.stdout.strip() == str(wt / "packages/web")
    assert "재사용" in w.stderr
    assert tool(root, "wt", "path", "web", "feat").stdout.strip() == str(wt / "packages/web")
    assert len(git(repo, "worktree", "list").splitlines()) == 2  # main + 공유 worktree 1개
    rows = [line.split("\t") for line in tool(root, "wt", "list").stdout.strip().splitlines()]
    assert sorted(r[0] for r in rows) == ["api", "web"] and {r[2] for r in rows} == {str(wt / "packages/api"), str(wt / "packages/web")}
    idx = json.loads((root / ".worktrees" / "index.json").read_text())
    assert idx["worktrees"][0]["units"] == ["api", "web"]


def test_wt_usage_errors(single):
    # 목적: 알 수 없는 unit은 1, 잘못된 인자·slug는 사용 오류로 거부하는지
    root, _ = single
    assert tool(root, "wt", "create", "nope", "x").returncode == 1
    assert tool(root, "wt", "create", "api").returncode == 2
    assert tool(root, "wt", "create", "api", "../evil").returncode == 2  # 잘못된 slug는 사용 오류(실행 전 거부)
    assert tool(root, "wt", "bogus").returncode == 2


# ---------------------------------------------------------------- bin/run-log

def test_run_log_appends_and_rejects_invalid(single):
    # 목적: run-log가 logging.runs_dir의 날짜별 jsonl에 append하고 잘못된 JSON·event는 종료 코드 2로 거부하는지
    root, _ = single
    assert tool(root, "run-log", "dispatch", '{"unit": "api", "role": "api-engineer"}').returncode == 0
    assert tool(root, "run-log", "note", "-", stdin='{"msg": "안녕"}').returncode == 0
    bad = tool(root, "run-log", "note", "{not json")
    assert bad.returncode == 2 and "유효하지 않은 JSON" in bad.stderr
    assert tool(root, "run-log", "bogus", "{}").returncode == 2
    assert tool(root, "run-log", "note", "[1, 2]").returncode == 2
    files = list((root / "logs" / "runs").glob("*.jsonl"))
    assert len(files) == 1 and len(files[0].stem) == 8
    recs = [json.loads(x) for x in files[0].read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in recs] == ["dispatch", "note"]
    assert recs[0]["unit"] == "api" and recs[1]["msg"] == "안녕" and "ts" in recs[0]


# ---------------------------------------------------------------- bin/console

def test_console_doc_mode_in_factory(single):
    # 목적: 팩토리 디렉토리의 런타임 사본만으로 bin/console이 doc 모드 HTML을 만드는지
    root, _ = single
    (root / "doc").mkdir()
    (root / "doc" / "spec.md").write_text("# 사양서\n\n본문입니다.\n", encoding="utf-8")
    r = tool(root, "console", "--mode", "doc", "--body", "doc/spec.md", "--out", "doc/spec.html")
    assert r.returncode == 0, r.stderr
    page = (root / "doc" / "spec.html").read_text(encoding="utf-8")
    assert "<title>사양서</title>" in page and "본문입니다." in page
    assert tool(root, "console", "--mode", "doc", "--out", "doc/x.html").returncode == 1  # 본문 없음
