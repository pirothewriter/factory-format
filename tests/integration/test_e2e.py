"""bootstrap.sh 전체 흐름 E2E (fixture 5종, LLM·네트워크 없음). slow — gate(`pytest -m ""`)에서만 돈다.
FACTORY_SKIP_E2E=1 이면 건너뜀."""
import os
import subprocess

import pytest

from conftest import ROOT

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(os.environ.get("FACTORY_SKIP_E2E") == "1", reason="FACTORY_SKIP_E2E=1"),
]


def failures(r):
    """실패 진단용: 끝부분을 자르는 대신 시나리오 제목과 ✗ 줄(+뒤 2줄)만 모은다."""
    lines = (r.stdout + r.stderr).splitlines()
    keep = set()
    for i, line in enumerate(lines):
        if line.startswith("==") or "작업 디렉토리 보존" in line:
            keep.add(i)
        if "✗" in line or "Traceback" in line:
            keep.update(range(i, min(i + 3, len(lines))))
    picked = "\n".join(lines[i] for i in sorted(keep))
    return picked if "✗" in picked or "Traceback" in picked else "\n".join(lines[-40:])


@pytest.mark.parametrize("scenario", ["ts-polyrepo", "py-uv-mono", "jvm-gradle-multi", "mixed-polyrepo", "ts-web-e2e"])
def test_bootstrap_e2e_fixtures(scenario):
    # 목적: 사용자가 실제로 겪는 경로(clone → bootstrap.sh → 팩토리 생성 → DoD)가 끝까지 동작하는지
    #       (시나리오마다 따로 돌려 gate에서 병렬로 돌고, 실패한 시나리오가 이름으로 드러나게)
    r = subprocess.run([str(ROOT / "tests/e2e/bootstrap_e2e.sh"), scenario],
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, failures(r)
    assert "E2E 전체 통과" in r.stdout


def test_loop_sim():
    # 목적: 생성된 팩토리 안에서 검증 루프(red → green → red-check → L0' → gate → 증거)가 결정적으로 돌고,
    #       항상 통과하는 테스트·flaky·red 생략은 각각 거부되는지
    r = subprocess.run([str(ROOT / "tests/e2e/loop_sim.sh")], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, failures(r)
    assert "loop-sim 전체 통과" in r.stdout
