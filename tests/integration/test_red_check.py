"""Task 2.2: red-check — 구현만 base로 되돌린 임시 사본에서 이번 task의 테스트가 실패해야 한다."""
import json
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import red_check, render
from factory_bootstrap.common import BootstrapError

RUNNER = 'for t in $CHANGED_TESTS; do sh "$t" || exit 1; done'
TEST_OK = '. src/sum.sh\n[ "$(add 1 2)" = 3 ] || { echo "AssertionError: expected 3 got $(add 1 2)"; exit 1; }\n'


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "factory"
    render.install_runtime(root)
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "src/sum.sh").write_text("add() { echo 0; }\n")          # base: 틀린 구현
    (repo / "tests/test_old.sh").write_text("exit 0\n")               # 기존 테스트(base에서도 통과)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD")
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    unit = cfg["units"][0]
    unit.update(path=str(repo), repo=str(repo), tests={"globs": ["tests/**"]},
                verify={"fast": {"test": RUNNER, "test_all": "for t in tests/*.sh; do sh $t || exit 1; done"}, "gate": {}})
    return root, repo, base, cfg, unit


def attempt(repo, base):
    from factory_bootstrap import verify_runtime as vr
    return {"base_sha": base, "changed_files": vr.changed_files(repo, base)}


def rc(env, kind="unit"):
    root, repo, base, cfg, unit = env
    return red_check.run(root, cfg, unit, "cart", attempt(repo, base), kind=kind, workdir=repo)


def no_scratch_left(root, repo):
    wts = git(repo, "worktree", "list")
    return ".redcheck" not in wts and not list((root / ".worktrees").glob(".redcheck-*"))


def test_timeout_in_scratch_is_timeout_not_error(env, monkeypatch):
    # 목적: 구현 없는 사본의 시간 초과는 판정 불가(timeout) — 실패(error)로 세지 않고 bin/verify 종료 코드 6
    from factory_bootstrap import verify_runtime as vr
    root, repo, *_ = env
    (repo / "tests/test_sum.sh").write_text("sleep 5\n")
    monkeypatch.setattr(red_check, "TIMEOUT", 1)
    r = rc(env)
    assert r["result"] == "timeout" and no_scratch_left(root, repo)
    green = {"expect": "green", "commands": [{"name": "test", "status": "pass"}], "red_check": r}
    assert vr.exit_code(green) == vr.EXIT_TIMEOUT


def test_discriminating_test_is_ok(env):
    # 목적: 구현을 되돌리면 실패하는 테스트 → ok(assertion), 임시 worktree는 정리됨
    root, repo, *_ = env
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    r = rc(env)
    assert r["result"] == "ok" and r["failure_kind"] == "assertion"
    assert r["impl_files"] == ["src/sum.sh"] and r["test_files"] == ["tests/test_sum.sh"]
    assert no_scratch_left(root, repo)


def test_always_passing_test_is_non_discriminating(env):
    # 목적: 구현 유무와 무관하게 통과하는 테스트 → non-discriminating(테스트가 아무것도 검사하지 않음)
    root, repo, *_ = env
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    (repo / "tests/test_sum.sh").write_text(". src/sum.sh\nadd 1 2 >/dev/null; exit 0\n")
    assert rc(env)["result"] == "non-discriminating"


def test_no_test_changes(env):
    # 목적: 이번 task에서 바뀐 테스트 파일이 없으면 no-tests
    _, repo, *_ = env
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    assert rc(env)["result"] == "no-tests"


def test_new_impl_file_removed_gives_compile_kind(env):
    # 목적: base에 없던 구현 파일은 사본에서 사라지고, 그 때문에 실패하면 ok(compile)
    root, repo, *_ = env
    (repo / "src/mul.sh").write_text("mul() { echo $(($1 * $2)); }\n")
    (repo / "tests/test_mul.sh").write_text('. src/mul.sh || exit 1\n[ "$(mul 2 3)" = 6 ]\n')
    r = rc(env)
    assert r["result"] == "ok" and r["failure_kind"] == "compile"


def test_only_changed_tests_run(env, tmp_path):
    # 목적: 사본에서는 이번 task의 테스트 파일만 실행한다(OQ7 — 기존 테스트가 base에서 통과하는 noise 배제)
    root, repo, base, cfg, unit = env
    seen = tmp_path / "seen.txt"
    unit["verify"]["fast"]["test"] = f'echo "$CHANGED_TESTS" > {seen}; ' + RUNNER
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    rc(env)
    assert seen.read_text().split() == ["tests/test_sum.sh"]


@pytest.mark.parametrize("kind", ["refactor", "n/a"])
def test_exempt_kinds(env, kind):
    # 목적: refactor(green→green 기대)·n/a check는 exempt — 면제 사유는 L1·L2가 검토
    assert rc(env, kind)["result"] == "exempt"


def test_inline_doctest_unsupported(env):
    # 목적: 테스트와 구현이 같은 파일(doctest·Rust inline)이면 분리할 수 없어 unsupported(OQ1 → L0' escalate)
    root, repo, *_ = env
    (repo / "src/calc.py").write_text('def add(a, b):\n    """\n    >>> add(1, 2)\n    3\n    """\n    return a + b\n')
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    r = rc(env)
    assert r["result"] == "unsupported" and "src/calc.py" in r["note"]


def test_cleanup_on_exception(env, monkeypatch):
    # 목적: 실행 중 예외가 나도 임시 worktree가 남지 않는다
    root, repo, *_ = env
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(red_check, "_run_test", boom)
    with pytest.raises(RuntimeError):
        rc(env)
    assert no_scratch_left(root, repo)


def test_scratch_must_stay_inside_factory(env, tmp_path):
    # 목적: 임시 사본 경로가 팩토리 밖이면 거부(심볼릭 링크로 .worktrees를 밖으로 돌린 경우)
    root, repo, *_ = env
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / ".worktrees").symlink_to(outside)
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    with pytest.raises(BootstrapError, match="팩토리 밖"):
        rc(env)


def test_cli_red_check_uses_evidence_check_kind(env):
    # 목적: bin/verify --red-check가 증거의 check 종류를 읽고 결과를 attempt에 기록, non-discriminating이면 종료 1
    root, repo, base, cfg, unit = env
    (root / "bin").mkdir()
    for name in ("verify", "evidence", "run-log"):
        (root / "bin" / name).write_bytes((ROOT / "templates/factory/bin" / name).read_bytes())
    cfg["units"] = [unit]
    cfg["roster"] = [dict(r, units=["api"]) for r in cfg["roster"] if r["role"] != "web-engineer"]
    cfg["models"]["roles"].pop("web-engineer")
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    (repo / "tests/test_sum.sh").write_text(". src/sum.sh\nexit 0\n")
    r = subprocess.run([sys.executable, str(root / "bin/verify"), "api", "cart", "--tier", "fast", "--task", "1.1",
                        "--red-check", "--workdir", str(repo), "--base", base],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads((root / "logs/evidence/cart/1.1.json").read_text())
    assert data["attempts"][-1]["red_check"]["result"] == "non-discriminating" and "red-check" in r.stdout


def test_sequential_tasks_use_task_base(env):
    # 목적: 앞 task를 커밋한 뒤 다음 task의 red-check는 task 시작 시점(task_base) 기준이어야 한다 —
    #       worktree 생성 시점 기준이면 앞 task의 테스트가 '구별함'으로 잡혀 항상 통과하는 테스트를 놓친다
    root, repo, base, cfg, unit = env
    (root / "bin").mkdir()
    for name in ("verify", "evidence", "run-log"):
        (root / "bin" / name).write_bytes((ROOT / "templates/factory/bin" / name).read_bytes())
    cfg["units"] = [unit]
    cfg["roster"] = [dict(r, units=["api"]) for r in cfg["roster"] if r["role"] != "web-engineer"]
    cfg["models"]["roles"].pop("web-engineer")
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    (root / "doc/specs/cart").mkdir(parents=True)
    (root / "doc/specs/cart/03-tasks.md").write_text(
        "### Task 1.1: 합\n**Unit:** api\n**Check:** unit: tests/test_sum.sh\n\n### Task 1.2: 곱\n**Unit:** api\n**Check:** unit: tests/test_mul.sh\n")
    envp = {"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)}

    def cli(tool, *args):
        return subprocess.run([sys.executable, str(root / "bin" / tool), *args], capture_output=True, text=True, env=envp)

    # task 1.1: 구별하는 테스트 + 구현 → 커밋
    (repo / "src/sum.sh").write_text("add() { echo $(($1 + $2)); }\n")
    (repo / "tests/test_sum.sh").write_text(TEST_OK)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "task 1.1")
    head = git(repo, "rev-parse", "HEAD")
    # task 1.2: 항상 통과하는 테스트 + 구현
    assert cli("evidence", "init", "cart", "1.2", "--base", head).returncode == 0
    (repo / "src/mul.sh").write_text("mul() { echo $(($1 * $2)); }\n")
    (repo / "tests/test_mul.sh").write_text("exit 0\n")
    r = cli("verify", "api", "cart", "--tier", "fast", "--task", "1.2", "--red-check", "--workdir", str(repo))
    att = json.loads((root / "logs/evidence/cart/1.2.json").read_text())["attempts"][-1]
    assert att["base_sha"] == head and att["changed_files"] == ["src/mul.sh", "tests/test_mul.sh"]
    assert att["red_check"]["result"] == "non-discriminating" and r.returncode == 1


@pytest.mark.parametrize("output,kind", [
    ("src/mul.sh: line 1: src/mul.sh: No such file or directory", "compile"),       # bash
    ("sh: 1: .: cannot open src/mul.sh: No such file", "compile"),                  # dash(ubuntu /bin/sh)
    ("Error: Cannot find module './cart'", "compile"),
    ("ModuleNotFoundError: No module named 'cart'", "compile"),
    ("error TS2304: Cannot find name 'add'.", "compile"),
    ("AssertionError: expected 3 got 0", "assertion"),
    ("Segmentation fault", "other"),
])
def test_classify_across_shells(output, kind):
    # 목적: 실패 종류 분류가 셸·러너별 메시지 차이(bash vs dash 등)에 흔들리지 않음 — CI(ubuntu)에서 발견
    assert red_check.classify(output) == kind
