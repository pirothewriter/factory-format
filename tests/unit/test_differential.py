"""Task 3.2: differential — migration 작업에서 옛 시스템을 oracle로, 승인 차이(사유 필수)와 gate 판정."""
import copy
import json
import subprocess
import sys

import pytest

from conftest import ROOT, SAMPLES, sample_analysis
from factory_bootstrap import check, evidence, render


@pytest.mark.parametrize("mode,present", [("auto", True), ("template", True), ("off", False)])
def test_skill_rendered_by_mode(tmp_path, factory_sample, mode, present):
    # 목적: verification.differential이 off면 differential skill을 만들지 않고, auto·template이면 만든다
    cfg = copy.deepcopy(factory_sample)
    cfg["verification"]["differential"] = mode
    out = tmp_path / "f"
    render.render_tree(cfg, out, str(out), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    p = out / ".claude/skills/differential/SKILL.md"
    assert p.exists() is present
    if present:
        s = p.read_text()
        assert "oracle" in s and "differential approve" in s and "differential record" in s and "옛 시스템 제거" in s
        assert check.find_placeholders(out) == []


@pytest.fixture
def factory(tmp_path):
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log", "console"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    (root / "doc/specs/mig").mkdir(parents=True)
    return root


def ev(root, *args):
    return subprocess.run([sys.executable, str(root / "bin/evidence"), *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})


def report(tmp_path, mismatches, total=100):
    p = tmp_path / "diff-report.json"
    p.write_text(json.dumps({"total": total, "mismatches": mismatches}))
    return p


def test_approve_requires_reason(factory):
    # 목적: 사유 없는 승인 차이는 거부(종료 2) — '다른 것'이 정상으로 굳지 않게
    assert ev(factory, "differential", "approve", "mig", "--input", "order#7", "--reason", "  ").returncode == 2
    r = ev(factory, "differential", "approve", "mig", "--input", "order#7", "--old", "10.0", "--new", "10",
           "--reason", "소수점 표기만 다름(값 동일)")
    assert r.returncode == 0
    assert "소수점 표기만 다름" in (factory / "doc/specs/mig/differential.md").read_text()


def test_record_gates_on_unapproved(factory, tmp_path):
    # 목적: 승인되지 않은 불일치가 있으면 record가 종료 1, 증거·05-evidence에서 gate가 실패로 보이고,
    #       모두 승인되면 0 — gate 판정이 승인 목록과 연결됨
    rep = report(tmp_path, [{"input": "order#7", "old": "10.0", "new": "10"}, {"input": "order#9", "old": "A", "new": "B"}])
    ev(factory, "differential", "approve", "mig", "--input", "order#7", "--reason", "표기 차이")
    r = ev(factory, "differential", "record", "mig", "--unit", "api", "--report", str(rep))
    assert r.returncode == 1 and "order#9" in r.stdout
    data = json.loads((factory / "logs/evidence/mig/api-gate.json").read_text())
    assert data["differential"] == {"total": 100, "mismatches": 2, "approved": 1, "unapproved": 1,
                                    "ref": "doc/specs/mig/differential.md"}
    ev(factory, "render", "mig")
    md = (factory / "doc/specs/mig/05-evidence.md").read_text()
    assert "differential 미승인 1" in md
    assert "✗" in ev(factory, "render", "mig", "--pr-body").stdout
    ev(factory, "differential", "approve", "mig", "--input", "order#9", "--reason", "버그 수정으로 의도한 변경(이슈 #12)")
    assert ev(factory, "differential", "record", "mig", "--unit", "api", "--report", str(rep)).returncode == 0
