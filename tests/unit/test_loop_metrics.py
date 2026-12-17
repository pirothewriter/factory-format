"""하네스 보강 2.1: task 예산·진전 없음 정지, 런 결과 분류·런 지표."""
import json

from factory_bootstrap import evidence

TASKS_MD = """# Tasks

### Task 1.1: a
**Unit:** api
**Check:** unit: t
**Budget:** attempts 3

### Task 1.2: b
**Unit:** api
**Check:** unit: t
"""


def green(status="pass", diff="d1"):
    return {"at": "x", "tier": "fast", "expect": "green", "diff_sha": diff,
            "commands": [{"name": "test", "cmd": "t", "status": status}]}


def data(attempts, budget=None):
    return {"slug": "s", "task": "1.1", "unit": "api", "check": {"kind": "unit", "ref": "t", "reason": None},
            "criteria": [], "attempts": attempts, "judgments": [], "budget": budget}


def test_parse_budget():
    assert evidence.parse_task(TASKS_MD, "1.1")["budget"] == 3
    assert evidence.parse_task(TASKS_MD, "1.2")["budget"] is None


def test_budget_stop_task_over_default():
    assert evidence.loop_guard(data([green()] * 3, budget=3), {}) == []
    codes = [g["code"] for g in evidence.loop_guard(data([green()] * 4, budget=3), {})]
    assert codes == ["BUDGET_STOP"]
    assert [g["code"] for g in evidence.loop_guard(data([green()] * 9), {})] == ["BUDGET_STOP"]  # 기본 8
    assert evidence.loop_guard(data([green()] * 9), {"attempt_budget": None}) == []
    assert evidence.loop_guard(data([green()] * 9), {"attempt_budget": 20}) == []


def test_no_progress_needs_same_diff_and_same_failure():
    assert [g["code"] for g in evidence.loop_guard(data([green("fail"), green("fail")]), {})] == ["NO_PROGRESS"]
    assert evidence.loop_guard(data([green("fail", "d1"), green("fail", "d2")]), {}) == []  # 코드가 바뀜
    assert evidence.loop_guard(data([green("fail"), green("pass")]), {}) == []               # 통과
    assert evidence.loop_guard(data([green("fail"), green("timeout")]), {}) == []            # 다른 실패
    assert evidence.loop_guard(data([green("fail", None), green("fail", None)]), {}) == []   # 지문 없음(git 밖)


def test_timeouts_skip_budget_and_stop_when_repeated():
    # 목적: 시간 초과는 판정 불가라 시도 예산·진전 없음에 넣지 않고, 연속 2회면 TIMEOUT_REPEAT으로 멈춘다
    assert evidence.loop_guard(data([green()] * 3 + [green("timeout")], budget=3), {}) == []
    assert [g["code"] for g in evidence.loop_guard(data([green("timeout"), green("timeout")]), {})] == ["TIMEOUT_REPEAT"]
    assert evidence.loop_guard(data([green("timeout"), green("fail")]), {}) == []
    rc_to = dict(green(), red_check={"result": "timeout"})  # red-check 사본의 시간 초과도 같다
    assert [g["code"] for g in evidence.loop_guard(data([green("timeout"), rc_to]), {})] == ["TIMEOUT_REPEAT"]


def write_runs(root, events):
    d = root / "logs" / "runs"
    d.mkdir(parents=True)
    (d / "20261201.jsonl").write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")


def save(root, slug, key, attempts):
    p = evidence.evidence_path(root, slug, key)
    d = data(attempts)
    d.update(slug=slug, task=key)
    evidence.save(p, d)


def test_run_metrics_and_health_md(tmp_path):
    save(tmp_path, "a", "1.1", [green(), green()])
    save(tmp_path, "b", "1.1", [green()])
    save(tmp_path, "c", "1.1", [green("fail")])
    write_runs(tmp_path, [
        {"ts": "2026-12-01T10:00:00+09:00", "event": "dispatch", "slug": "a"},
        {"ts": "2026-12-01T10:10:00+09:00", "event": "dispatch", "slug": "a"},
        {"ts": "2026-12-01T10:20:00+09:00", "event": "dispatch", "slug": "b"},
        {"ts": "2026-12-01T11:00:00+09:00", "event": "escalation", "slug": "c", "to": "human", "reason": "flaky"},
        {"ts": "2026-12-01T11:30:00+09:00", "event": "escalation", "slug": "c", "to": "lead", "reason": "no_progress"},
        {"ts": "2026-12-01T11:40:00+09:00", "event": "gate_block", "gate": "merge"},
        {"ts": "2026-12-01T12:00:00+09:00", "event": "outcome", "slug": "a", "outcome": "success"},
        {"ts": "2026-12-01T12:00:00+09:00", "event": "outcome", "slug": "b", "outcome": "success"},
        {"ts": "2026-12-01T12:00:00+09:00", "event": "outcome", "slug": "c", "outcome": "blocked"},
        {"ts": "2026-12-01T14:00:00+09:00", "event": "outcome", "slug": "b", "outcome": "flawed"},  # 나중에 결함 발견
    ])
    h = evidence.health(tmp_path, {})
    r = h["runs"]
    assert r["outcomes"] == {"success": 1, "flawed": 1, "blocked": 1, "manual": 0}
    assert r["dispatch_per_success"] == 2.0 and r["attempts_per_success"] == 2.0
    assert r["human_interventions"] == 1 and r["mtbi_hours"] == 4.0
    assert r["gate_blocks"] == 1 and r["no_progress"] == 1 and r["budget_stops"] == 0
    assert any("flawed로 끝난 런 33%" in w for w in h["warnings"])
    md = evidence.health_md(h)
    assert "런 결과: success 1 · flawed 1 · blocked 1 · manual 0" in md
    assert "사람 개입 1회(평균 간격 4.0시간) · gate 차단 1회" in md
