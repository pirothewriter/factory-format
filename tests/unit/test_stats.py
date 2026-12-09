"""팩토리 사용 지표 사후 집계(stats) — 개편 계획 Phase 0.1"""
from __future__ import annotations

import json
import pathlib

from factory_bootstrap import stats


def _jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _assistant(mid: str, out: int, cr: int, cmd: str | None = None) -> dict:
    content = [{"type": "tool_use", "id": f"t-{mid}", "name": "Bash", "input": {"command": cmd}}] if cmd else []
    return {"type": "assistant", "message": {"id": mid, "model": "claude-sonnet-5-5", "content": content,
                                             "usage": {"input_tokens": 1, "output_tokens": out,
                                                       "cache_read_input_tokens": cr, "cache_creation_input_tokens": 0}}}


def _human(text: str) -> dict:
    return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}}


def test_project_dir_name_matches_claude_code_encoding():
    assert stats.project_dir_name(r"C:\Users\A\workspace\my-factory") == "C--Users-A-workspace-my-factory"
    assert stats.project_dir_name("/home/a/f_x") == "-home-a-f-x"


def test_run_metrics_routes_escalations_and_legacy_judge(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "20261209.jsonl").write_text("\n".join([
        json.dumps({"ts": "2026-12-09T10:00:00+09:00", "event": "loop_start", "loop": "quick", "slug": "a"}),
        json.dumps({"ts": "2026-12-09T10:12:00+09:00", "event": "outcome", "slug": "a", "outcome": "success"}),
        json.dumps({"ts": "2026-12-09T11:00:00+09:00", "event": "loop_start", "loop": "plan", "slug": "b"}),
        json.dumps({"ts": "2026-12-09T11:30:00+09:00", "event": "verify", "slug": "b", "tier": "fast", "result": "pass"}),
        json.dumps({"ts": "2026-12-09T11:31:00+09:00", "event": "verify", "slug": "b", "level": "L1", "result": "pass"}),
        json.dumps({"ts": "2026-12-09T11:32:00+09:00", "event": "judge", "question": "task-done"}),
        json.dumps({"ts": "2026-12-09T13:00:00+09:00", "event": "escalation", "slug": "b", "to": "human", "reason": "flaky"}),
        "깨진 줄",
    ]) + "\n", encoding="utf-8")
    m = stats.run_metrics(stats.load_runs(runs))
    assert m["slugs"] == 2 and m["outcomes"] == {"success": 1} and m["verify_runs"] == 1
    assert m["route_minutes"]["fast"] == {"n": 1, "median": 12.0}
    assert m["route_minutes"]["plan"] == {"n": 1, "median": 120.0}
    assert m["human_escalations"] == 1 and m["escalations"] == {"human:flaky": 1}
    assert (m["judge_calls"], m["judge_final_pass"]) == (1, 1)


def test_transcript_metrics_dedups_usage_and_classifies(tmp_path):
    t = tmp_path / "proj"
    _jsonl(t / "s1.jsonl", [
        _human("/intake 버그 고쳐줘"),
        _assistant("m1", 100, 1000, "bin/verify api x --tier fast && bin/run-log note '{}'"),
        _assistant("m1", 100, 1000, "bin/verify api x --tier fast && bin/run-log note '{}'"),  # 스트리밍 중복
        _assistant("m2", 50, 500, "bin/evidence check x 1.1; bin/console --mode doc"),
        _human("계속 진행해"),
        _human("진행상황 보고"),
        _human("싱크해서 확인"),
        _human("너무 느리다"),
        _human("This session is being continued from a previous conversation"),
        {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "x"}]}},
        _human("<bash-input>ls</bash-input>"),
    ])
    sub = t / "s1" / "subagents" / "agent-1.jsonl"
    _jsonl(sub, [_assistant("m3", 10, 3000), _human("계속 진행해")])
    sub.with_suffix(".meta.json").write_text(json.dumps({"agentType": "api-engineer"}), encoding="utf-8")
    m = stats.transcript_metrics(t)
    assert m["tokens"]["main"]["output"] == 150 and m["tokens"]["main"]["cache_read"] == 1500
    assert m["tokens"]["sub:api-engineer"]["cache_read"] == 3000
    assert m["main_share"] == 0.33
    assert m["bin_calls"]["verify"] == 1 and m["bookkeeping_per_verify"] == 3.0
    assert m["compactions"] == 1
    h = m["human"]
    assert h["total"] == 5 and h["continue"] == 1 and h["progress"] == 1 and h["check"] == 1 and h["slow"] == 1


def test_collect_without_transcripts_still_reports_runs(tmp_path):
    runs = tmp_path / "logs" / "runs"
    _jsonl(runs / "20261209.jsonl", [{"ts": "2026-12-09T10:00:00+09:00", "event": "outcome", "slug": "a", "outcome": "success"}])
    s = stats.collect(tmp_path, runs, transcripts=tmp_path / "없음")
    assert s["transcripts"] is None
    md = stats.to_md(s)
    assert "작업(slug) | 1" in md and "transcript를 찾지 못해" in md
