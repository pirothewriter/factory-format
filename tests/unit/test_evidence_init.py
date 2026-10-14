"""Task 1.3: 증거 JSON 스키마와 bin/evidence init·add-judgment."""
import json
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import evidence, render
from factory_bootstrap.common import BootstrapError

TASKS_MD = """# Tasks: 장바구니 합계

## Phase 1: Core

### Task 1.1: 합계 계산 [MVP]
**Status:** ⏳ pending
**Unit:** api
**Depends On:** none
**Check:** unit: tests/cart.test.ts › total equals sum of items

**Criteria→Check:**
| 기준 | Check |
|---|---|
| 합계는 항목 금액의 합이다 | tests/cart.test.ts › total equals sum of items |
| 음수 금액은 거부한다 | tests/cart.test.ts › rejects negative |

**Acceptance Criteria:**
- [ ] 합계는 항목 금액의 합이다
- [ ] 음수 금액은 거부한다

---

### Task 1.2: README 갱신 [MVP]
**Status:** ⏳ pending
**Unit:** api
**Check:** n/a — 문서 변경만 있음

**Acceptance Criteria:**
- [ ] README에 합계 규칙 설명

---

### Task 1.3: 계산 모듈 분리 [MVP]
**Unit:** api
**Check:** refactor — 외부 동작 동일, 기존 테스트가 oracle

---

### Task 1.4: 체크 없음 [MVP]
**Unit:** api

**Acceptance Criteria:**
- [ ] 무언가
"""


@pytest.fixture
def factory(tmp_path):
    root = tmp_path / "factory"
    render.install_runtime(root)
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    (root / "bin").mkdir()
    for name in ("evidence", "run-log"):
        (root / "bin" / name).write_bytes((ROOT / "templates/factory/bin" / name).read_bytes())
        (root / "bin" / name).chmod(0o755)
    spec = root / "doc/specs/cart"
    spec.mkdir(parents=True)
    (spec / "03-tasks.md").write_text(TASKS_MD, encoding="utf-8")
    return root


def run(factory, *args):
    return subprocess.run([sys.executable, str(factory / "bin/evidence"), *args], cwd=factory,
                          capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(factory)})


def test_parse_check_kinds():
    # 목적: Check 3형식(kind: ref / n/a — 사유 / refactor — 사유)과 누락을 구분해 파싱
    t = evidence.parse_task(TASKS_MD, "1.1")
    assert t["unit"] == "api" and t["check"] == {"kind": "unit", "ref": "tests/cart.test.ts › total equals sum of items", "reason": None}
    assert [c["check_ref"] for c in t["criteria"]] == ["tests/cart.test.ts › total equals sum of items", "tests/cart.test.ts › rejects negative"]
    assert evidence.parse_task(TASKS_MD, "1.2")["check"] == {"kind": "n/a", "ref": None, "reason": "문서 변경만 있음"}
    assert evidence.parse_task(TASKS_MD, "1.3")["check"]["kind"] == "refactor"
    t4 = evidence.parse_task(TASKS_MD, "1.4")
    assert t4["check"]["kind"] == "missing" and t4["criteria"] == [{"id": "AC1", "text": "무언가", "check_ref": None}]
    with pytest.raises(BootstrapError, match="9.9"):
        evidence.parse_task(TASKS_MD, "9.9")


def test_criteria_fallback_to_acceptance_checkboxes():
    # 목적: Criteria→Check 표가 없으면 Acceptance Criteria 체크박스를 기준으로 쓰고 check_ref는 비움
    t = evidence.parse_task(TASKS_MD, "1.2")
    assert t["criteria"] == [{"id": "AC1", "text": "README에 합계 규칙 설명", "check_ref": None}]


def test_init_writes_and_preserves_attempts(factory):
    # 목적: init은 증거 파일을 만들고, 재실행 시 check·criteria만 갱신하며 attempts·judgments는 보존
    r = run(factory, "init", "cart", "1.1")
    assert r.returncode == 0, r.stderr
    path = factory / "logs/evidence/cart/1.1.json"
    data = json.loads(path.read_text())
    assert data["slug"] == "cart" and data["unit"] == "api" and data["attempts"] == [] and data["check"]["kind"] == "unit"
    data["attempts"].append({"at": "2026-10-15T00:00:00Z", "tier": "fast", "expect": "red", "commands": [], "red": "ok"})
    path.write_text(json.dumps(data))
    (factory / "doc/specs/cart/03-tasks.md").write_text(TASKS_MD.replace("rejects negative", "rejects negative amount"))
    assert run(factory, "init", "cart", "1.1").returncode == 0
    data = json.loads(path.read_text())
    assert len(data["attempts"]) == 1 and data["criteria"][1]["check_ref"].endswith("rejects negative amount")


def test_add_judgment_validates(factory):
    # 목적: add-judgment는 스키마에 맞는 판정만 append하고, 위반은 종료 코드 2로 거부
    run(factory, "init", "cart", "1.1")
    ok = run(factory, "add-judgment", "cart", "1.1", json.dumps({"level": "L1", "question": "criteria-coverage", "answer": "yes", "p": 0.93}))
    assert ok.returncode == 0, ok.stderr
    bad = run(factory, "add-judgment", "cart", "1.1", json.dumps({"level": "L9", "answer": "yes"}))
    assert bad.returncode == 2
    data = json.loads((factory / "logs/evidence/cart/1.1.json").read_text())
    assert [j["level"] for j in data["judgments"]] == ["L1"] and data["judgments"][0]["at"]


@pytest.mark.parametrize("slug,task", [("../x", "1.1"), ("cart", "../1"), ("cart", "1.1/../../x")])
def test_path_escape_rejected(factory, slug, task):
    # 목적: slug·task가 logs/evidence 밖을 가리키면 거부(경로 탈출 방지)
    r = run(factory, "init", slug, task)
    assert r.returncode == 2 and not list(factory.glob("x*"))
