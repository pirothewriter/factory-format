"""무거운 검증 lock·단독 재실행·unit별 fast 예산 — 개편 계획 Phase 3.1·3.2."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import textwrap
import time

from factory_bootstrap import check, verify_runtime as vr

LIB = pathlib.Path(__file__).resolve().parents[2] / "lib"


def test_two_processes_serialize(tmp_path):
    # 목적: 두 프로세스가 동시에 무거운 lock을 요청하면 직렬화된다(heavy_concurrency=1) — 구간이 겹치지 않음
    script = tmp_path / "hold.py"
    script.write_text(textwrap.dedent(f"""
        import json, pathlib, sys, time
        sys.path.insert(0, {str(LIB)!r})
        from factory_bootstrap.verify_runtime import HeavyLock
        root = pathlib.Path(sys.argv[1])
        with HeavyLock(root, 1, sys.argv[2], poll=0.05):
            t0 = time.time(); time.sleep(0.6); t1 = time.time()
        print(json.dumps([t0, t1]))
    """), encoding="utf-8")
    ps = [subprocess.Popen([sys.executable, str(script), str(tmp_path), f"p{i}"], stdout=subprocess.PIPE, text=True)
          for i in range(2)]
    spans = sorted(json.loads(p.communicate(timeout=30)[0]) for p in ps)
    assert spans[0][1] <= spans[1][0], spans
    assert not any((tmp_path / "logs/.locks").iterdir())  # 끝나면 슬롯을 비운다


def test_slots_allow_concurrency(tmp_path):
    # 목적: heavy_concurrency=2면 두 개까지 동시에 잡힌다
    a, b = vr.HeavyLock(tmp_path, 2, "a"), vr.HeavyLock(tmp_path, 2, "b")
    with a, b:
        assert {a.slot.name, b.slot.name} == {"heavy-0", "heavy-1"}


def test_stale_lock_reclaimed(tmp_path):
    # 목적: 프로세스가 없는 lock(같은 호스트, 죽은 pid)은 회수하고 잡는다
    import socket

    slot = tmp_path / "logs/.locks/heavy-0"
    slot.mkdir(parents=True)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (slot / "owner.json").write_text(json.dumps({"pid": dead.pid, "host": socket.gethostname(), "started": time.time()}))
    t0 = time.monotonic()
    with vr.HeavyLock(tmp_path, 1, "x", poll=0.05) as lk:
        assert lk.slot == slot and time.monotonic() - t0 < 5
        assert json.loads((slot / "owner.json").read_text())["pid"] == os.getpid()


def test_live_lock_not_reclaimed():
    # 목적: 살아 있는 프로세스의 lock은 회수하지 않는다
    assert vr._pid_alive(os.getpid()) is True


def test_timeout_under_load_rerun_alone_is_pass(tmp_path):
    # 목적: 부하 중 시간 초과가 단독 재실행에서 통과하면 flaky로 격리하지 않고 pass(lol 교훈) — 재실행은 lock 안
    marker = tmp_path / "ran"
    cmd = f'if [ -e "{marker}" ]; then exit 0; else touch "{marker}"; sleep 3; fi'
    lock = vr.HeavyLock(tmp_path, 1, "rerun")
    rec = vr.run_command("test", cmd, tmp_path, dict(os.environ), timeout=1, reruns=1, out_cfg={}, junit=None,
                         quarantined=set(), rerun_lock=lock)
    assert rec["status"] == "pass" and "단독 재실행" in rec["note"] and rec["reruns"][0]["alone"] is True


def test_assertion_flip_is_still_flaky(tmp_path):
    # 목적: 시간 초과가 아닌 실패가 재실행에서 바뀌면 여전히 flaky(재실행으로 통과시키지 않음)
    marker = tmp_path / "ran"
    cmd = f'if [ -e "{marker}" ]; then exit 0; else touch "{marker}"; echo "FAIL x"; exit 1; fi'
    rec = vr.run_command("test", cmd, tmp_path, dict(os.environ), timeout=30, reruns=1, out_cfg={}, junit=None,
                         quarantined=set(), rerun_lock=vr.HeavyLock(tmp_path, 1, "r"))
    assert rec["status"] == "flaky"


def test_unit_fast_budget_resolution_and_measurement(tmp_path):
    # 목적: unit별 예산 = 수동 지정 → DoD 실측(max(60, ceil(실측×2))) → 전역 기본값
    cfg = {"verification": {"fast_budget_sec": 60}, "units": [{"id": "api"}, {"id": "web"}, {"id": "doc"}]}
    results = [{"unit": "api", "kind": "fast.test", "seconds": 41.2, "code": 0}, {"unit": "api", "kind": "fast.lint", "seconds": 3.0, "code": 0},
               {"unit": "web", "kind": "fast.test", "seconds": 5.0, "code": 0}, {"unit": "web", "kind": "gate.build", "seconds": 300}]
    assert check.measured_budgets(cfg, results) == {"api": 89, "web": 60}
    skipped = [{"unit": "doc", "kind": "fast.test", "seconds": 0, "code": None}]
    assert check.measured_budgets(cfg, skipped) == {}  # 건너뛴 실행은 예산을 만들지 않는다
    check.write_measured_budgets(tmp_path, cfg, results)
    assert vr.fast_budget(tmp_path, cfg, {"id": "api"}) == 89
    assert vr.fast_budget(tmp_path, cfg, {"id": "api", "fast_budget_sec": 30}) == 30
    assert vr.fast_budget(tmp_path, cfg, {"id": "doc"}) == 60
