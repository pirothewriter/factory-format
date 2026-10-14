"""Task 3.4: 루프 건강도 — 증거·런 로그 집계, 경고 기준, 개선 제안, 런 요약 절."""
import json
import subprocess
import sys

import pytest

from conftest import ROOT, SAMPLES
from factory_bootstrap import evidence, render, reports

V = {"fast_budget_sec": 60, "fast_budget_alert_after": 2}


def cmd(status="pass"):
    return {"name": "test", "cmd": "t", "status": status, "duration_s": 1.0}


def green(dur, rc="ok", status="pass"):
    return {"at": "2026-10-15T00:00:00+00:00", "tier": "fast", "expect": "green", "duration_s": dur,
            "commands": [cmd(status)], "red_check": {"result": rc}}


def put(root, task, attempts, kind="unit", judgments=()):
    evidence.save(evidence.evidence_path(root, "s", task), {
        "slug": "s", "task": task, "unit": "api", "check": {"kind": kind, "ref": None, "reason": None}, "criteria": [],
        "attempts": attempts, "judgments": [{"level": l, "answer": "x", "at": "t"} for l in judgments]})


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "f"
    render.install_runtime(r)
    (r / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    return r


def test_metrics_and_warnings(root):
    # 목적: fast p50/p95·red-check 실패율·재dispatch·판정 단계 분포·n/a 비율을 계산하고 기준을 넘으면 경고+개선 제안
    put(root, "1.1", [green(10), green(150, status="fail"), green(140), green(13), green(14)], judgments=["L0'", "L1"])
    put(root, "1.2", [green(12, rc="non-discriminating"), green(11, rc="non-discriminating")], judgments=["L0'", "human"])
    put(root, "1.3", [green(9, rc="exempt")], kind="n/a", judgments=["L1"])
    h = evidence.health(root, V)
    u = h["units"]["api"]
    assert u["fast_p50"] == 12.5 and u["fast_p95"] == 150
    assert h["red_check_fail_rate"] == pytest.approx(2 / 7)  # 시도 단위, exempt 제외 7건 중 2건
    assert h["redispatch_avg"] == pytest.approx((4 + 1 + 0) / 3)
    assert h["levels"] == {"L1": 2, "human": 1} and h["na_ratio"] == pytest.approx(1 / 3)
    w = " ".join(h["warnings"])
    assert "fast p95" in w and "red-check" in w and "재dispatch" in w and "사람" in w and "n/a" in w
    assert any("관련 테스트" in s for s in h["suggestions"])


def test_quarantine_and_budget_state(root):
    # 목적: open 격리 수와 예산 연속 초과 상태를 반영
    evidence.quarantine_add(root, unit="api", test="t > x", slug="s", task="1.1", evidence_ref="e")
    (root / "logs/evidence").mkdir(parents=True, exist_ok=True)
    (root / "logs/evidence/_budget.json").write_text(json.dumps({"api": 2}))
    h = evidence.health(root, V)
    assert h["flaky_open"] == 1 and h["budget_streak"] == {"api": 2}
    assert any("flaky" in w for w in h["warnings"]) and any("연속" in w for w in h["warnings"])


def test_empty_is_no_data(root):
    # 목적: 증거가 없으면 '데이터 없음' — 오류 없이
    h = evidence.health(root, V)
    assert h["tasks"] == 0 and h["warnings"] == []
    assert "데이터 없음" in evidence.health_md(h)


def test_run_summary_includes_health(root):
    # 목적: 런 요약 md에 '루프 건강도' 절이 들어감(팩토리 루트를 알 때)
    put(root, "1.1", [green(10)], judgments=["L1"])
    md = reports.run_summary_md([], "s", {"verification": V}, root=root)
    assert "## 루프 건강도" in md and "fast p50" in md.split("## 루프 건강도")[1]


def test_cli_json(root):
    # 목적: bin/evidence health --json 출력
    (root / "bin").mkdir()
    (root / "bin/evidence").write_bytes((ROOT / "templates/factory/bin/evidence").read_bytes())
    put(root, "1.1", [green(10)], judgments=["L1"])
    r = subprocess.run([sys.executable, str(root / "bin/evidence"), "health", "--json"], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1])["tasks"] == 1
