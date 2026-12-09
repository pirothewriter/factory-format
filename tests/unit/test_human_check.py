"""UI 실기 확인을 증거로 — 개편 계획 Phase 4 (run.apply·human-check·visual-batch·경고만)."""
import json
import subprocess
import sys

import yaml

from conftest import ROOT
from factory_bootstrap import compose, evidence, render
from factory_bootstrap.detectors.runtime import node_apply

V = {"check_first": "required", "red_check": True}


def cmd(status="pass"):
    return {"name": "test", "cmd": "x", "status": status, "duration_s": 0.1}


def ui_data(task="1.1", visual=("다크모드 대비",), green_at="2026-12-09T10:00:00", diff="d1"):
    return {"slug": "s", "task": task, "unit": "web", "title": f"화면 {task}",
            "check": {"kind": "unit", "ref": "r", "reason": None}, "criteria": [], "judgments": [],
            "visual": list(visual),
            "attempts": [{"at": "2026-12-09T09:00:00", "tier": "fast", "expect": "red", "commands": [cmd("fail")], "red": "ok"},
                         {"at": green_at, "tier": "fast", "expect": "green", "commands": [cmd()], "diff_sha": diff,
                          "changed_files": ["src/a.tsx"], "red_check": {"result": "ok"}}]}


def test_parse_visual_line_list_and_kind_ui():
    # 목적: **Visual:** 한 줄(;)·목록, **Kind:** ui 만 있으면 기본 항목 하나
    md = """### Task 1.1: 버튼
**Unit:** web
**Visual:** 다크모드 대비; 호버 색

### Task 1.2: 목록
**Unit:** web
**Visual:**
- 스크롤 끝까지
- [ ] 빈 상태 문구

### Task 1.3: 레이아웃
**Unit:** web
**Kind:** ui

### Task 1.4: API
**Unit:** api
"""
    assert evidence.parse_task(md, "1.1")["visual"] == ["다크모드 대비", "호버 색"]
    assert evidence.parse_task(md, "1.2")["visual"] == ["스크롤 끝까지", "빈 상태 문구"]
    assert evidence.parse_task(md, "1.3")["visual"] == ["화면 변경 확인"]
    assert evidence.parse_task(md, "1.4")["visual"] == []


def test_ui_task_without_check_warns_but_passes():
    # 목적: 확인 없는 UI task는 통과 후보 그대로(코드 0) + 경고(결정 3)
    r = evidence.decide(ui_data(), V)
    assert r["code"] == 0 and any("실기 확인 없음" in x for x in r["reasons"])
    plain = {**ui_data(), "visual": []}
    assert not any("실기 확인" in x for x in evidence.decide(plain, V)["reasons"])


def test_human_check_pass_fail_and_stale():
    # 목적: pass면 경고 없음, fail이면 실패(execute로), 확인 뒤 새 green(diff 변경)이면 다시 경고
    d = ui_data()
    d["human_checks"] = [{"items": ["다크모드 대비"], "result": "pass", "at": "2026-12-09T11:00:00", "diff_sha": "d1"}]
    r = evidence.decide(d, V)
    assert r["code"] == 0 and not any("실기 확인" in x for x in r["reasons"])
    d["human_checks"].append({"items": [], "result": "fail", "at": "2026-12-09T12:00:00", "note": "대비 낮음", "after_attempts": 2})
    r = evidence.decide(d, V)
    assert r["code"] == 1 and r["next"] == ["EXECUTE: human-check fail"] and any("대비 낮음" in x for x in r["reasons"])
    fixed = ui_data(diff="d2")
    fixed["attempts"].append({**fixed["attempts"][1], "at": "2026-12-09T13:00:00"})  # 확인 뒤 새 green
    fixed["human_checks"] = d["human_checks"]
    assert evidence.ui_check(fixed) == "stale" and evidence.decide(fixed, V)["code"] == 0
    moved = ui_data(diff="d9")
    moved["human_checks"] = [{"items": [], "result": "pass", "at": "2026-12-09T11:00:00", "diff_sha": "d1"}]
    assert evidence.ui_check(moved) == "stale"


def _factory(tmp_path):
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    (root / "bin/evidence").write_bytes((ROOT / "templates/factory/bin/evidence").read_bytes())
    cfg = {"units": [{"id": "web", "path": "/r/web", "repo": "/r/web", "run": {"apply": "npm run apply:factory"}},
                     {"id": "api", "path": "/r/api", "repo": "/r/api"}]}
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    for t in ("1.1", "1.2", "1.3"):
        evidence.save(evidence.evidence_path(root, "s", t), ui_data(t, visual=(f"항목 {t}",)))
    evidence.save(evidence.evidence_path(root, "s", "1.4"), {**ui_data("1.4"), "unit": "api", "visual": []})
    return root, cfg


def test_visual_batch_one_question_for_three_tasks(tmp_path):
    # 목적: 묶음 3개 UI task → 확인 목록 1개(질문 1번), run.apply는 UI task가 있는 unit에 한 번, UI 아닌 task 제외
    root, cfg = _factory(tmp_path)
    b = evidence.visual_batch(root, cfg, "s")
    assert [t["task"] for t in b["tasks"]] == ["1.1", "1.2", "1.3"]
    assert b["apply"] == [{"unit": "web", "cmd": "npm run apply:factory", "cwd": "$(bin/wt path web s)"}]
    evidence.add_human_check(root, "s", "1.2", items=[], result="pass")
    assert [t["task"] for t in evidence.visual_batch(root, cfg, "s")["tasks"]] == ["1.1", "1.3"]
    assert evidence.load(evidence.evidence_path(root, "s", "1.2"))["human_checks"][0]["items"] == ["항목 1.2"]


def test_cli_human_check_and_visual_batch(tmp_path):
    # 목적: bin/evidence human-check 기록, visual-batch --json, fail이면 check가 실패
    root, _ = _factory(tmp_path)
    env = {"FACTORY_ROOT": str(root), "PATH": "/usr/bin:/bin"}
    run = lambda *a: subprocess.run([sys.executable, str(root / "bin/evidence"), *a], capture_output=True, text=True, env=env)  # noqa: E731
    b = json.loads(run("visual-batch", "s", "--json").stdout)
    assert len(b["tasks"]) == 3
    r = run("human-check", "s", "--task", "1.1", "--result", "fail", "--note", "버튼이 잘림")
    assert r.returncode == 0 and "execute로" in r.stdout, r.stderr
    out = run("visual-batch", "s").stdout
    assert "AskUserQuestion 한 번" in out and "1.1" not in out.split("먼저 반영")[0]
    md = evidence.render_md(root, "s")
    assert "## 실기 확인" in md and "사람 확인 fail" in md and "실기 확인 없음" in md


def test_node_apply_candidates_and_compose():
    # 목적: package.json 스크립트에서 apply·sync·deploy:local 후보를 찾고, 결정이 run.apply로 들어간다
    c = node_apply("npm", {"dev": "vite", "apply:factory": "x", "sync": "y", "deploy:local": "z", "deploy": "w", "synchronize": "q"})
    assert [x["apply"] for x in c] == ["npm run apply:factory", "npm run deploy:local", "npm run sync"]
    assert compose._value({"apply.web": {"value": "npm run apply:factory"}}, "apply.web") == "npm run apply:factory"


def test_schema_accepts_apply_only_run():
    # 목적: run은 start·health 또는 apply만으로도 유효(TUI·데스크톱 앱)
    from factory_bootstrap.common import validate

    s = json.loads((ROOT / "schemas/factory.schema.json").read_text(encoding="utf-8"))
    u = s["$defs"].get("unit") or s["properties"]["units"]["items"]
    run = u["properties"]["run"]["oneOf"][1]
    assert run["anyOf"] == [{"required": ["start", "health"]}, {"required": ["apply"]}]
    assert "apply" in run["properties"]
    assert validate  # 스키마 로더가 존재
