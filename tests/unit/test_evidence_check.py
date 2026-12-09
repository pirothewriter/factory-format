"""Task 2.3: bin/evidence check — 증거 JSON만으로 task-done을 결정적으로 판정(L0', 모델 호출 없음)."""
import json
import socket
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import evidence, render

V = {"check_first": "required", "red_check": True}


def cmd(status="pass", name="test"):
    return {"name": name, "cmd": "x", "status": status, "duration_s": 0.1}


def red():
    return {"at": "t0", "tier": "fast", "expect": "red", "commands": [cmd("fail")], "red": "ok"}


def green(*statuses, rc="ok", changed=("src/a.ts", "tests/a.test.ts")):
    a = {"at": "t1", "tier": "fast", "expect": "green", "commands": [cmd(s, f"c{i}") for i, s in enumerate(statuses or ("pass",))],
         "changed_files": list(changed)}
    if rc:
        a["red_check"] = {"result": rc}
    return a


def data(kind="unit", attempts=()):
    return {"slug": "s", "task": "1.1", "unit": "api", "check": {"kind": kind, "ref": "r", "reason": None},
            "criteria": [], "attempts": list(attempts), "judgments": []}


# (설명, 증거, 기대 코드, 출력에 있어야 할 표지)
CASES = [
    ("기록 없음", data(attempts=[red()]), 1, "green 기록이 없습니다"),
    ("fast 실패", data(attempts=[red(), green("pass", "fail")]), 1, "실패"),
    ("타임아웃", data(attempts=[red(), green("timeout")]), 1, "실패"),
    ("flaky만", data(attempts=[red(), green("pass", "flaky")]), 5, "flaky"),
    ("check 누락", data("missing", [red(), green()]), 1, "Check가 없습니다"),
    ("red 기록 없음", data(attempts=[green()]), 1, "check-first"),
    ("red unexpected-pass만", data(attempts=[{**red(), "red": "unexpected-pass"}, green()]), 1, "check-first"),
    ("non-discriminating", data(attempts=[red(), green(rc="non-discriminating")]), 1, "non-discriminating"),
    ("no-tests", data(attempts=[red(), green(rc="no-tests")]), 1, "no-tests"),
    ("red-check 안 돌림", data(attempts=[red(), green(rc=None)]), 1, "red-check 기록이 없습니다"),
    ("unsupported", data(attempts=[red(), green(rc="unsupported")]), 3, "L2_REQUIRED: reviewer-q1"),
    ("refactor 기준선 없음", data("refactor", [green(rc="exempt")]), 3, "기준선"),
    ("refactor 기준선 있음", data("refactor", [green(changed=()), green(rc="exempt")]), 0, "refactor"),
    ("n/a", data("n/a", [green(rc="exempt")]), 3, "L2_REQUIRED: task-done"),
    ("정상", data(attempts=[red(), green()]), 0, "red-check ok"),
    ("범위 밖 변경", {**data(attempts=[red(), green()]), "paths": ["src/b.ts"]}, 3, "L2_REQUIRED: scope-drift"),
    ("범위 안 변경", {**data(attempts=[red(), green()]), "paths": ["src/**"]}, 0, "red-check ok"),
    ("refactor 범위 밖", {**data("refactor", [green(changed=()), green(rc="exempt")]), "paths": ["lib/"]}, 3, "scope-drift"),
    ("격리된 실패는 실패 아님", data(attempts=[red(), green("pass", "quarantined")]), 0, "quarantined"),
]


@pytest.mark.parametrize("desc,ev,code,marker", CASES, ids=[c[0] for c in CASES])
def test_decision_table(desc, ev, code, marker):
    # 목적: 사양 §5 판정 표의 각 행이 정해진 종료 코드와 다음 단계 표지를 낸다
    r = evidence.decide(ev, V)
    assert r["code"] == code, r
    assert marker in r["line"] + " ".join(r["next"]) + " ".join(r["reasons"])


def test_order_fail_beats_flaky_and_red():
    # 목적: 순서가 판정을 바꾸는 경우 — fail과 flaky가 함께면 fail, red 기록이 없어도 fast 실패가 먼저 보고됨
    assert evidence.decide(data(attempts=[red(), green("fail", "flaky")]), V)["code"] == 1
    r = evidence.decide(data(attempts=[green("fail")]), V)
    assert r["code"] == 1 and "실패" in r["line"] and "check-first" not in r["line"]


def test_advisory_config_relaxes_check_first():
    # 목적: check_first=advisory·red_check=false면 red 기록·red-check 없이도 1~9행은 통과하지만,
    #       구별을 확인한 테스트 증거가 없어 강도 S0 → 10행에서 사람 확인으로 올라감(재정립 D2)
    r = evidence.decide(data(attempts=[green(rc=None)]), {"check_first": "advisory", "red_check": False})
    assert r["code"] == 3 and r["strength"]["achieved"] == "S0" and "HUMAN_REQUIRED: strength" in r["next"]


def test_cli_records_judgment_without_network(tmp_path, monkeypatch):
    # 목적: CLI가 판정 결과를 증거 judgments(L0')에 남기고 --json을 출력하며, 네트워크를 쓰지 않는다
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    evidence.save(evidence.evidence_path(root, "s", "1.1"), data(attempts=[red(), green()]))
    guard = tmp_path / "sitecustomize.py"
    guard.write_text("import socket\ndef _no(*a, **k):\n    raise RuntimeError('network used')\nsocket.socket.connect = _no\n")
    r = subprocess.run([sys.executable, str(root / "bin/evidence"), "check", "s", "1.1", "--json"], capture_output=True,
                       text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root), "PYTHONPATH": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["verdict"] == "pass" and out["next"] == []
    saved = json.loads((root / "logs/evidence/s/1.1.json").read_text())
    assert saved["judgments"][-1]["level"] == "L0'" and saved["judgments"][-1]["verdict"] == "pass"


def test_scope_drift_paths_parsing_and_tests_excluded():
    # 목적: L1 scope-drift 질문을 대신하는 결정적 검사 — Paths 줄·Files to Modify 목록을 읽고, 테스트 파일·접두어 경로는 범위 안
    body = "**Paths:** `src/a.ts`, src/util/\n"
    assert evidence._paths_field(body) == ["src/a.ts", "src/util/"]
    body = "**Files to Modify:**\n- `src/a.ts` (설명)\n- `path/to/file.ts` (unit 루트 기준 경로)\n\n---\n"
    assert evidence._paths_field(body) == ["src/a.ts"]
    unit = {"tests": {"globs": ["tests/**"]}}
    d = {**data(attempts=[red(), green(changed=("src/a.ts", "src/util/x.ts", "tests/a.test.ts", "README.md"))]),
         "paths": ["src/a.ts", "src/util/"]}
    assert evidence.scope_drift(d, unit) == ["README.md"]
    assert evidence.scope_drift({**d, "paths": []}, unit) == []  # 경로를 적지 않은 task는 검사하지 않음
