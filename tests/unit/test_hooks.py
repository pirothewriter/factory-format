"""장부 자동화 — SubagentStop hook(dispatch 기록·리뷰 판정 부착)과 bin/evidence status (개편 Phase 2.1)."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

from factory_bootstrap import evidence, hooks, render

ROOT = pathlib.Path(__file__).resolve().parents[2]
TASKS = "### Task 1.1: 합계 [MVP]\n**Unit:** api\n**Check:** unit: tests/sum.test.sh\n\n### Task 1.2: 곱\n**Status:** ✅ completed\n**Unit:** api\n"


def _transcript(path: pathlib.Path, brief: str, report: str) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"type": "user", "timestamp": "2026-12-09T10:00:00Z", "message": {"role": "user", "content": brief}},
            {"type": "assistant", "timestamp": "2026-12-09T10:01:30Z",
             "message": {"content": [{"type": "text", "text": "중간 보고"}]}},
            {"type": "assistant", "timestamp": "2026-12-09T10:03:00Z",
             "message": {"content": [{"type": "text", "text": report}]}}]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return path


def _factory(tmp_path) -> pathlib.Path:
    root = tmp_path / "f"
    (root / "doc/specs/20261209-합계").mkdir(parents=True)
    (root / "doc/specs/20261209-합계/03-tasks.md").write_text(TASKS, encoding="utf-8")
    evidence.init(root, "20261209-합계", "1.1")
    return root


REPORT = ('판정: fix-then-merge\n근거: …\n\n```verdict\n{"level": "L2", "answer": "fix-then-merge", "note": "경계값 미검사"}\n```\n')


def test_parse_tag_and_verdict():
    # 목적: brief 첫 줄 [slug/task]와 보고 끝의 verdict 블록(마지막 것)을 읽고, 형식이 틀리면 무시
    assert hooks.parse_tag("[20261209-합계/1.1]\n## 목표") == ("20261209-합계", "1.1")
    assert hooks.parse_tag("[20261209-합계]\n…") == ("20261209-합계", None)
    assert hooks.parse_tag("## 목표 없음") == (None, None)
    assert hooks.parse_verdict(REPORT) == {"level": "L2", "answer": "fix-then-merge", "note": "경계값 미검사"}
    two = REPORT + '\n```verdict\n{"level": "L3", "answer": "mergeable"}\n```'
    assert hooks.parse_verdict(two) == {"level": "L3", "answer": "mergeable"}
    assert hooks.parse_verdict('```verdict\n{"answer": "좋아요"}\n```') is None
    assert hooks.parse_verdict("판정: mergeable") is None


def test_subagent_stop_records_dispatch_and_judgment(tmp_path):
    # 목적: hook이 역할·slug·task·소요 시간을 dispatch로 돌려주고, 리뷰 판정을 증거에 붙임(lead의 add-judgment 대신)
    root = _factory(tmp_path)
    tp = tmp_path / "s1.jsonl"
    _transcript(tmp_path / "s1" / "subagents" / "agent-a1.jsonl", "[20261209-합계/1.1]\n## 리뷰", REPORT)
    rec = hooks.subagent_stop(root, {"agent_type": "reviewer", "agent_id": "a1", "transcript_path": str(tp)})
    assert rec == {"role": "reviewer", "agent_id": "a1", "auto": True, "slug": "20261209-합계", "task": "1.1",
                   "duration_s": 180.0, "verdict": "fix-then-merge", "judgment_recorded": True}
    j = evidence.load(evidence.evidence_path(root, "20261209-합계", "1.1"))["judgments"][-1]
    assert (j["level"], j["answer"], j["by"]) == ("L2", "fix-then-merge", "reviewer")


def test_hook_never_blocks(tmp_path):
    # 목적: 입력이 깨져도·transcript가 없어도 run-log subagent_stop은 종료 코드 0이고 기록을 남김
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    (root / "bin/run-log").write_bytes((ROOT / "templates/factory/bin/run-log").read_bytes())
    env = {"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)}
    for payload in ("not json", json.dumps({"agent_type": "api-engineer", "agent_id": "x", "transcript_path": "/없음.jsonl"})):
        r = subprocess.run([sys.executable, str(root / "bin/run-log"), "subagent_stop", "-"], input=payload,
                           capture_output=True, text=True, env=env)
        assert r.returncode == 0, r.stderr
    lines = [json.loads(x) for f in (root / "logs/runs").glob("*.jsonl") for x in f.read_text().splitlines()]
    assert [x["event"] for x in lines] == ["note", "dispatch"]
    assert lines[1]["role"] == "api-engineer" and "slug" not in lines[1]


def test_status_states(tmp_path):
    # 목적: status가 증거에서 task 상태(대기·red·실패·green·리뷰·통과)와 마지막 실패 한 줄을 만든다
    root = _factory(tmp_path)
    slug = "20261209-합계"
    rows = evidence.status(root, slug)[0]["tasks"]
    assert [(t["task"], t["state"]) for t in rows] == [("1.1", "대기"), ("1.2", "통과")]
    green = {"tier": "fast", "expect": "green", "commands": [{"name": "test", "cmd": "t", "status": "pass"}], "at": "2026-12-09T10:00:00"}
    fail = {"tier": "fast", "expect": "green", "at": "2026-12-09T09:00:00",
            "commands": [{"name": "test", "cmd": "t", "status": "fail", "failures": [{"test": "sum › add", "message": "expected 3"}]}]}
    evidence.append_attempt(root, slug, "1.1", {"tier": "fast", "expect": "red", "red": "ok", "commands": [], "at": "2026-12-09T08:00:00"})
    assert evidence.status(root, slug)[0]["tasks"][0]["state"] == "red"
    evidence.append_attempt(root, slug, "1.1", fail)
    t = evidence.status(root, slug)[0]["tasks"][0]
    assert t["state"] == "실패" and t["note"] == "test: sum › add — expected 3" and t["fast_failures"] == 1
    evidence.append_attempt(root, slug, "1.1", green)
    assert evidence.status(root, slug)[0]["tasks"][0]["state"] == "green"
    evidence.add_judgment(root, slug, "1.1", {"level": "L2", "answer": "fix-then-merge", "at": "2026-12-09T11:00:00"})
    assert evidence.status(root, slug)[0]["tasks"][0]["state"] == "리뷰 fix-then-merge"
    evidence.add_judgment(root, slug, "1.1", {"level": "L2", "answer": "mergeable", "at": "2026-12-09T12:00:00"})
    assert evidence.status(root, slug)[0]["tasks"][0]["state"] == "통과"
    assert evidence.status(root) == []  # 슬러그 생략 시 모두 통과한 spec은 뺀다
