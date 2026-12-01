"""하네스 보강 2.3: 리뷰 라운드 상한 → REWORK_REQUIRED, rework는 worktree를 task 시작 시점으로 되돌리고 기록을 보관."""
import subprocess

import pytest

from factory_bootstrap import evidence
from factory_bootstrap.common import BootstrapError


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def data(judgments, slug="s", task="1.1"):
    green = {"at": "x", "tier": "fast", "expect": "green", "commands": [{"name": "test", "cmd": "t", "status": "pass"}],
             "red_check": {"result": "ok"}}
    return {"slug": slug, "task": task, "unit": "api", "check": {"kind": "unit", "ref": "t", "reason": None},
            "criteria": [], "attempts": [{"at": "x", "tier": "fast", "expect": "red", "red": "ok", "commands": []}, green],
            "judgments": [{"level": lv, "answer": ans, "at": "x"} for lv, ans in judgments]}


V = {"check_first": "required", "red_check": True}


def test_review_rounds_counts_only_failed_l2_l3():
    d = data([("L1", "no"), ("L2", "fix-then-merge"), ("L2", "mergeable"), ("L3", "rework"), ("human", "no")])
    assert evidence.review_rounds(d) == 2


def test_rework_required_at_max_rounds():
    assert evidence.decide(data([("L2", "fix-then-merge")] * 2), V)["code"] == 0
    r = evidence.decide(data([("L2", "fix-then-merge"), ("L2", "fix-then-merge"), ("L3", "rework")]), V)
    assert r["code"] == 3 and r["next"] == ["REWORK_REQUIRED: review-rounds"]
    assert "bin/evidence rework s 1.1" in r["line"]
    assert evidence.decide(data([("L2", "x")] * 2), {**V, "max_review_rounds": 2})["next"] == ["REWORK_REQUIRED: review-rounds"]


@pytest.fixture
def wt(tmp_path):
    repo = tmp_path / "wt"
    repo.mkdir()
    (repo / "a.txt").write_text("base\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD")
    root = tmp_path / "factory"
    d = data([("L2", "fix-then-merge")])
    d["task_base"] = base
    evidence.save(evidence.evidence_path(root, "s", "1.1"), d)
    return root, repo, base


def test_rework_resets_worktree_and_archives(wt):
    root, repo, base = wt
    (repo / "a.txt").write_text("changed\n")
    (repo / "new.txt").write_text("x\n")
    d = evidence.rework(root, "s", "1.1", cause="context", reason="계약 예시가 없어 응답 형식을 추측함", workdir=repo)
    assert (repo / "a.txt").read_text() == "base\n" and not (repo / "new.txt").exists()
    assert d["attempts"] == [] and d["judgments"] == []
    rw = d["reworks"][0]
    assert rw["cause"] == "context" and len(rw["attempts"]) == 2 and rw["judgments"][0]["answer"] == "fix-then-merge"
    fb = (root / "doc/specs/s/05-feedback.md").read_text()
    assert "## Rework 기록" in fb and "계약 예시가 없어" in fb and "doc·계약·예시 보강" in fb
    # 되돌린 뒤에는 check-first부터 다시 — 보관된 red는 인정되지 않는다
    assert evidence.decide(evidence.load(evidence.evidence_path(root, "s", "1.1")), V)["code"] == 1


def test_rework_refuses_later_commits_and_bad_input(wt):
    root, repo, _ = wt
    with pytest.raises(BootstrapError, match="--cause"):
        evidence.rework(root, "s", "1.1", cause="bad", reason="x", workdir=repo)
    with pytest.raises(BootstrapError, match="--reason"):
        evidence.rework(root, "s", "1.1", cause="spec", reason=" ", workdir=repo)
    (repo / "b.txt").write_text("other task\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "task 1.2")
    with pytest.raises(BootstrapError, match="커밋 1개"):
        evidence.rework(root, "s", "1.1", cause="spec", reason="x", workdir=repo)
    assert (repo / "b.txt").exists()
