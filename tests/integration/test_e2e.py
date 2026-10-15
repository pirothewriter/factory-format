"""bootstrap.sh 전체 흐름 E2E (fixture 5종, LLM·네트워크 없음). FACTORY_SKIP_E2E=1 이면 건너뜀."""
import os
import subprocess

import pytest

from conftest import ROOT


@pytest.mark.skipif(os.environ.get("FACTORY_SKIP_E2E") == "1", reason="FACTORY_SKIP_E2E=1")
def test_bootstrap_e2e_fixtures():
    # 목적: 사용자가 실제로 겪는 경로(clone → bootstrap.sh → 팩토리 생성 → DoD)가 끝까지 동작하는지
    r = subprocess.run([str(ROOT / "tests/e2e/bootstrap_e2e.sh")], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "E2E 전체 통과" in r.stdout


@pytest.mark.skipif(os.environ.get("FACTORY_SKIP_E2E") == "1", reason="FACTORY_SKIP_E2E=1")
def test_loop_sim():
    # 목적: 생성된 팩토리 안에서 검증 루프(red → green → red-check → L0' → gate → 증거)가 결정적으로 돌고,
    #       항상 통과하는 테스트·flaky·red 생략은 각각 거부되는지
    r = subprocess.run([str(ROOT / "tests/e2e/loop_sim.sh")], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "loop-sim 전체 통과" in r.stdout
