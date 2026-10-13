"""코드 리뷰 지적에 대한 bin/wt 회귀 테스트 (동시성·분기 시작점·squash·empty·push)."""
import concurrent.futures as cf
import json
import pathlib

from test_wt import git, make_factory, make_repo, tool


def test_parallel_create_keeps_all_index_entries(tmp_path):
    # 목적: 병렬 dispatch에서 create가 동시에 돌아도 index 항목이 유실되지 않음(리뷰 #2: 6개 중 2개만 남던 문제)
    units = []
    for i in range(6):
        repo = make_repo(tmp_path / f"r{i}")
        units.append((f"u{i}", repo, repo))
    root = make_factory(tmp_path, units)
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda u: tool(root, "wt", "create", u[0], "s"), units))
    assert all(r.returncode == 0 for r in results), [r.stderr for r in results]
    idx = json.loads((root / ".worktrees/index.json").read_text())
    assert len(idx["worktrees"]) == 6
    assert all(tool(root, "wt", "path", f"u{i}", "s").returncode == 0 for i in range(6))


def test_worktree_branches_from_default_not_current_head(tmp_path):
    # 목적: 원본 레포가 feature 브랜치에 체크아웃돼 있어도 factory 브랜치는 기본 브랜치에서 분기(리뷰 #9)
    repo = make_repo(tmp_path / "api")
    git(repo, "switch", "-q", "-c", "feature/wip")
    (repo / "wip.txt").write_text("wip\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "wip")
    root = make_factory(tmp_path, [("api", repo, repo)])
    git(repo, "symbolic-ref", "HEAD", "refs/heads/feature/wip")
    # origin/HEAD가 없으므로 default_ref는 현재 HEAD가 된다 → origin을 흉내 내 main을 기본으로 지정
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    wt = pathlib.Path(tool(root, "wt", "create", "api", "s").stdout.strip())
    assert not (wt / "wip.txt").exists()


def test_squash_merge_counts_as_merged(tmp_path):
    # 목적: GitHub squash merge 후에도 remove가 가능해야 함(리뷰 #10: 영원히 거부되던 문제)
    repo = make_repo(tmp_path / "api")
    root = make_factory(tmp_path, [("api", repo, repo)])
    wt = pathlib.Path(tool(root, "wt", "create", "api", "s").stdout.strip())
    for i in range(2):
        (wt / f"f{i}.txt").write_text(f"{i}\n")
        git(wt, "add", ".")
        git(wt, "commit", "-q", "-m", f"c{i}")
    assert tool(root, "wt", "list").stdout.strip().endswith("\tunmerged")
    git(repo, "merge", "-q", "--squash", "factory/s")
    git(repo, "commit", "-q", "-m", "squash")
    assert tool(root, "wt", "list").stdout.strip().endswith("\tmerged")
    r = tool(root, "wt", "remove", "api", "s")
    assert r.returncode == 0, r.stderr


def test_new_branch_is_empty_not_merged(tmp_path):
    # 목적: 커밋 없는 새 브랜치는 'merged'가 아니라 'empty'로 표시(리뷰 #10)
    repo = make_repo(tmp_path / "api")
    root = make_factory(tmp_path, [("api", repo, repo)])
    tool(root, "wt", "create", "api", "s")
    assert tool(root, "wt", "list").stdout.strip().endswith("\tempty")


def test_push_requires_origin_and_never_forces(tmp_path):
    # 목적: bin/wt push는 origin이 없으면 거부, 있으면 factory 브랜치만 고정 refspec으로 push(리뷰 #1 대체 경로)
    repo = make_repo(tmp_path / "api")
    root = make_factory(tmp_path, [("api", repo, repo)])
    wt = pathlib.Path(tool(root, "wt", "create", "api", "s").stdout.strip())
    r = tool(root, "wt", "push", "api", "s")
    assert r.returncode == 1 and "origin" in r.stderr
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    (wt / "x.txt").write_text("x\n")
    git(wt, "add", ".")
    git(wt, "commit", "-q", "-m", "x")
    r = tool(root, "wt", "push", "api", "s")
    assert r.returncode == 0, r.stderr
    assert git(remote, "branch", "--list", "factory/s").strip().endswith("factory/s")
    assert git(remote, "branch", "--list", "main") == ""  # 기본 브랜치는 건드리지 않음
