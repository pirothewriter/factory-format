"""Task 2.5: 격리 목록(doc/quarantine.md) add·list·resolve와 스택별 skip 패치 제안(OQ3)."""
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import evidence, render

PY = "import pytest\n\n\ndef test_ok():\n    assert True\n\n\ndef test_total():\n    assert 1 + 1 == 2\n"
PY_NOIMPORT = "def test_total():\n    assert 1 + 1 == 2\n"
TS = "import { it, expect } from 'vitest'\n\ndescribe('cart', () => {\n  it('sometimes', () => {\n    expect(1).toBe(1)\n  })\n})\n"
JAVA = ("package acme;\n\nimport org.junit.jupiter.api.Test;\n\nclass CartTest {\n    @Test\n    void total() {\n    }\n}\n")
KT = 'class CartSpec : FunSpec({\n    test("rounds down") {\n        1 shouldBe 1\n    }\n})\n'


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd,
                          capture_output=True, text=True)


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log", "console"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "doc").mkdir()
    (root / "doc/quarantine.md").write_text((ROOT / "templates/factory/doc/quarantine.md").read_text())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    repo = tmp_path / "repo"
    files = {"tests/test_cart.py": PY, "tests/test_bare.py": PY_NOIMPORT, "src/cart.test.ts": TS,
             "src/test/java/acme/CartTest.java": JAVA, "src/test/kotlin/CartSpec.kt": KT}
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    return root, repo, files


def ev(root, *args):
    return subprocess.run([sys.executable, str(root / "bin/evidence"), *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})


def add(root, test, unit="api"):
    r = ev(root, "quarantine", "add", "--unit", unit, "--test", test, "--slug", "cart", "--task", "1.1",
           "--evidence", "logs/evidence/cart/1.1.json")
    assert r.returncode == 0, r.stderr
    return r.stdout.split()[1]


def test_add_list_resolve_lifecycle(env):
    # 목적: add → open 목록 → resolve(accepted) 상태 전이, 같은 open 테스트 중복 등록은 기존 id 반환
    root, *_ = env
    qid = add(root, "tests/test_cart.py::test_total")
    assert qid.startswith("Q-") and add(root, "tests/test_cart.py::test_total") == qid
    assert evidence.open_quarantine(root, "api") == {"tests/test_cart.py::test_total"}
    assert "아직 격리된 테스트가 없습니다" not in (root / "doc/quarantine.md").read_text()
    r = ev(root, "quarantine", "list", "--open")
    assert qid in r.stdout
    assert ev(root, "quarantine", "resolve", qid, "--accepted", "--note", "러너 skip 적용").returncode == 0
    assert evidence.open_quarantine(root, "api") == set()
    row = evidence.read_quarantine(root)[0]
    assert row["status"] == "accepted" and row["note"] == "러너 skip 적용"
    assert ev(root, "quarantine", "resolve", "Q-0-0", "--fixed").returncode == 2


@pytest.mark.parametrize("test,rel,marker", [
    ("tests/test_cart.py::test_total", "tests/test_cart.py", '@pytest.mark.skip(reason="quarantined: doc/quarantine.md#'),
    ("tests/test_bare.py::test_total", "tests/test_bare.py", "+import pytest"),
    ("src/cart.test.ts > cart > sometimes", "src/cart.test.ts", "it.skip('sometimes'"),
    ("acme.CartTest.total", "src/test/java/acme/CartTest.java", '@Disabled("quarantined: doc/quarantine.md#'),
    ("CartSpec > rounds down", "src/test/kotlin/CartSpec.kt", 'xtest("rounds down")'),
])
def test_propose_skip_patch_applies_and_does_not_modify(env, test, rel, marker):
    # 목적: 스택별 skip 패치를 제안 diff로만 만들고(git apply --check 통과), 대상 파일은 바꾸지 않는다
    root, repo, files = env
    qid = add(root, test)
    r = ev(root, "quarantine", "propose-skip", qid, "--workdir", str(repo))
    assert r.returncode == 0, r.stdout + r.stderr
    patch = root / f"logs/evidence/cart/quarantine-{qid}.patch"
    text = patch.read_text()
    assert marker in text and f"a/{rel}" in text
    assert git(repo, "apply", "--check", str(patch)).returncode == 0
    assert (repo / rel).read_text() == files[rel]


def test_propose_skip_unlocatable(env):
    # 목적: 테스트 위치를 특정할 수 없으면 패치 대신 수동 안내 + 종료 3
    root, repo, _ = env
    qid = add(root, "nowhere > ghost test")
    r = ev(root, "quarantine", "propose-skip", qid, "--workdir", str(repo))
    assert r.returncode == 3 and "수동" in r.stdout
    assert not list((root / "logs/evidence/cart").glob("*.patch"))
