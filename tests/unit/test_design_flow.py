"""재정립 Task 3.2: plan loop 순서(검증 설계 승인 필수)·execute 전제·미승인 경고(판정 영향 없음)."""
import json
import subprocess
import sys

import yaml

from conftest import ROOT, SAMPLES, sample_analysis
from factory_bootstrap import evidence, render


def rendered(tmp_path, cfg):
    out = tmp_path / "out"
    render.render_tree(cfg, out, str(out), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    return out


def test_plan_order_and_execute_precondition(tmp_path, factory_sample):
    # 목적: plan은 tasks 뒤 검증 설계 승인(lit, 필수) 단계를 갖고 spec 승인은 가볍게, decompose 끝에 design,
    #       execute는 미승인 task를 dispatch하지 않음
    out = rendered(tmp_path, factory_sample)
    plan = (out / ".claude/skills/plan/SKILL.md").read_text()
    assert plan.index("/plan-decompose") < plan.index("bin/evidence design") and "검증 설계" in plan
    assert "--accept" in plan
    dec = (out / ".claude/skills/plan-decompose/SKILL.md").read_text()
    assert "bin/evidence design" in dec
    ex = (out / ".claude/skills/execute/SKILL.md").read_text()
    assert "03-design.json" in ex and "dispatch하지 않는다" in ex


def test_unapproved_warns_without_changing_verdict(tmp_path):
    # 목적: 미승인 task는 init이 경고하고 L0' reasons에 design: unapproved — 판정 코드는 그대로(OQ5)
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log", "console"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    (root / "doc/specs/s").mkdir(parents=True)
    (root / "doc/specs/s/03-tasks.md").write_text("### Task 1.1: a\n**Unit:** api\n**Check:** unit: x\n")
    env = {"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)}
    r = subprocess.run([sys.executable, str(root / "bin/evidence"), "init", "s", "1.1"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "검증 설계" in r.stdout and "승인" in r.stdout
    d = evidence.load(evidence.evidence_path(root, "s", "1.1"))
    d["attempts"] = [{"at": "t0", "tier": "fast", "expect": "red", "commands": [{"name": "test", "cmd": "t", "status": "fail"}], "red": "ok"},
                     {"at": "t1", "tier": "fast", "expect": "green", "changed_files": ["a.ts"], "red_check": {"result": "ok"},
                      "commands": [{"name": "test", "cmd": "t", "status": "pass"}]}]
    evidence.save(evidence.evidence_path(root, "s", "1.1"), d)
    r = subprocess.run([sys.executable, str(root / "bin/evidence"), "check", "s", "1.1", "--json"], capture_output=True, text=True, env=env)
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 0 and "design: unapproved" in out["reasons"]
    evidence.design_accept(root, "s", {"runId": "x", "decided_at": "t", "decisions": {"task.1.1": {"value": "approve"}}})
    r = subprocess.run([sys.executable, str(root / "bin/evidence"), "check", "s", "1.1", "--json"], capture_output=True, text=True, env=env)
    assert "design: unapproved" not in json.loads(r.stdout.strip().splitlines()[-1])["reasons"]
