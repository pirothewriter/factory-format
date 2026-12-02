"""하네스 보강 1.1: 기존 테스트 약화(삭제·assertion 감소·skip/only 추가)를 결정적으로 감지한다."""
import subprocess

import pytest

from factory_bootstrap import evidence, test_integrity as ti

PY_BEFORE = """def test_total():
    assert total([1, 2]) == 3
    assert total([]) == 0


def test_neg():
    assert total([-1]) == -1
"""
TS_BEFORE = """describe('cart', () => {
  it('sums', () => { expect(sum(1, 2)).toBe(3) })
  it('empty', () => { expect(sum()).toBe(0) })
})
"""
JAVA_BEFORE = """class CartTest {
  @Test void total() { assertEquals(3, total(1, 2)); }
}
"""


def kinds(findings):
    return sorted(f["kind"] for f in findings)


@pytest.mark.parametrize("before,after,want", [
    (PY_BEFORE, PY_BEFORE, []),
    (PY_BEFORE, PY_BEFORE.replace("    assert total([]) == 0\n", ""), ["asserts-reduced"]),
    (PY_BEFORE, PY_BEFORE.split("\n\n\n")[0] + "\n", ["asserts-reduced", "tests-removed"]),
    (PY_BEFORE, "import pytest\n\n@pytest.mark.skip(reason='x')\n" + PY_BEFORE, ["skip-added"]),
    (PY_BEFORE, PY_BEFORE.replace("def test_neg", "@pytest.mark.xfail\ndef test_neg"), ["skip-added"]),
    (TS_BEFORE, TS_BEFORE.replace("it('empty'", "it.skip('empty'"), ["skip-added"]),
    (TS_BEFORE, TS_BEFORE.replace("it('sums'", "it.only('sums'"), ["only-added"]),
    (TS_BEFORE, TS_BEFORE.replace("expect(sum()).toBe(0) ", ""), ["asserts-reduced"]),
    (JAVA_BEFORE, JAVA_BEFORE.replace("@Test", "@Disabled @Test"), ["skip-added"]),
    (PY_BEFORE, PY_BEFORE + "\n\ndef test_more():\n    assert total([5]) == 5\n", []),  # 강화는 통과
])
def test_compare(before, after, want):
    assert kinds(ti.compare(before, after, "t")) == want


def test_deleted_and_new_files():
    assert kinds(ti.compare(PY_BEFORE, None, "t")) == ["test-file-deleted"]
    assert ti.compare(None, PY_BEFORE, "t") == []  # 새 테스트 파일은 약화가 아니다
    assert kinds(ti.compare(None, TS_BEFORE.replace("it('sums'", "fit('sums'"), "t")) == ["only-added"]


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "tests").mkdir(parents=True)
    (r / "src").mkdir()
    (r / "tests/test_cart.py").write_text(PY_BEFORE, encoding="utf-8")
    (r / "tests/test_other.py").write_text(PY_BEFORE, encoding="utf-8")
    (r / "src/cart.py").write_text("def total(x): return sum(x)\n", encoding="utf-8")
    snaps = r / "tests/__snapshots__"
    snaps.mkdir()
    for i in range(7):
        (snaps / f"s{i}.snap").write_text("a\n", encoding="utf-8")
    git(r, "init", "-q", "-b", "main")
    git(r, "add", ".")
    git(r, "commit", "-qm", "base")
    return r, git(r, "rev-parse", "HEAD")


GLOBS = ["tests/**"]


def test_run_ok_when_only_impl_and_new_tests_change(repo):
    r, base = repo
    (r / "src/cart.py").write_text("def total(x):\n    return sum(x)\n", encoding="utf-8")
    (r / "tests/test_new.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    assert ti.run(r, base, GLOBS) == {"result": "ok", "findings": []}


def test_run_detects_delete_weaken_and_snapshots(repo):
    r, base = repo
    (r / "tests/test_other.py").unlink()
    (r / "tests/test_cart.py").write_text(PY_BEFORE.replace("    assert total([]) == 0\n", ""), encoding="utf-8")
    for i in range(6):
        (r / f"tests/__snapshots__/s{i}.snap").write_text("b\n", encoding="utf-8")
    out = ti.run(r, base, GLOBS)
    assert out["result"] == "weakened"
    assert kinds(out["findings"]) == ["asserts-reduced", "snapshots-rewritten", "test-file-deleted"]
    assert any(ti.describe(f).startswith("테스트 파일 삭제: tests/test_other.py") for f in out["findings"])


def test_run_unsupported_without_base_or_globs(repo):
    r, _ = repo
    assert ti.run(r, None, GLOBS)["result"] == "unsupported"
    assert ti.run(r, "HEAD", [])["result"] == "unsupported"


def _data(test_integrity, kind="unit"):
    green = {"at": "x", "tier": "fast", "expect": "green", "commands": [{"name": "test", "cmd": "t", "status": "pass"}],
             "red_check": {"result": "ok"}, "changed_files": ["src/a.py"], "test_integrity": test_integrity}
    if kind == "refactor":
        green.pop("red_check")
    attempts = [{"at": "x", "tier": "fast", "expect": "red", "red": "ok", "commands": []}, green]
    if kind == "refactor":
        attempts = [{"at": "x", "tier": "fast", "expect": "green", "changed_files": [],
                     "commands": [{"name": "test", "cmd": "t", "status": "pass"}]}, green]
    return {"slug": "s", "task": "1.1", "unit": "api", "check": {"kind": kind, "ref": "t", "reason": None},
            "criteria": [], "attempts": attempts, "judgments": []}


WEAK = {"result": "weakened", "findings": [{"kind": "test-file-deleted", "file": "tests/a.py", "before": 2, "after": 0}]}


def test_decide_escalates_weakened_to_l2():
    r = evidence.decide(_data(WEAK), {"check_first": "required", "red_check": True})
    assert r["code"] == 3 and r["verdict"] == "escalate"
    assert "L2_REQUIRED: test-integrity" in r["next"] and "LIT: test-integrity" in r["next"]
    assert "테스트 파일 삭제: tests/a.py (테스트 2개)" in r["reasons"]


def test_decide_ok_integrity_passes():
    r = evidence.decide(_data({"result": "ok", "findings": []}), {"check_first": "required", "red_check": True})
    assert r["code"] == 0


def test_decide_can_be_disabled_and_refactor_only_warns():
    assert evidence.decide(_data(WEAK), {"check_first": "required", "red_check": True, "test_integrity": False})["code"] == 0
    r = evidence.decide(_data(WEAK, kind="refactor"), {"check_first": "required", "red_check": True})
    assert r["code"] == 0
    assert any(x.startswith("테스트 약화(경고)") for x in r["reasons"])


def test_decide_failure_keeps_failure():
    d = _data(WEAK)
    d["attempts"][1]["commands"][0]["status"] = "fail"
    assert evidence.decide(d, {"check_first": "required", "red_check": True})["code"] == 1
