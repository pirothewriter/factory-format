"""fast lane(/quick)·intake 경로 선택·중복 확인 — 개편 계획 Phase 1 (fast-lane 실행 경로는 tests/e2e/loop_sim.sh)."""
from __future__ import annotations

import json
import subprocess

from conftest import sample_analysis
from factory_bootstrap import evidence, render


def test_quick_skill_rendered_with_conditions(rendered):
    # 목적: /quick skill이 생성되고 방향 선택·fast-lane 확인·draft PR·승격 경로, red zone·diff 상한을 담음
    out, cfg = rendered
    s = (out / ".claude/skills/quick/SKILL.md").read_text()
    for x in ("AskUserQuestion", "bin/evidence fast-lane", "bin/evidence overlap", "--draft", "bin/wt push",
              "/plan-spec", "src/payments/**", "400줄", "--tier fast"):
        assert x in s, x
    assert "--tier gate" not in s and "bin/judge" not in s
    assert "/quick" in (out / "CLAUDE.md").read_text()
    loops = (out / ".claude/rules/loops.md").read_text()
    assert "## fast lane (`/quick`)" in loops and "bin/evidence fast-lane" in loops
    assert "fast lane(`/quick`)에서는" in (out / ".claude/rules/verification.md").read_text()


def test_quick_skill_skipped_when_disabled(tmp_path, factory_sample):
    # 목적: fast_lane.enabled=false면 quick skill을 만들지 않고 intake는 plan으로 안내
    factory_sample["fast_lane"] = {"enabled": False, "diff_lines_max": 400}
    o = tmp_path / "f"
    render.render_tree(factory_sample, o, str(o), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    assert not (o / ".claude/skills/quick").exists()
    assert "꺼져 있음 → `/plan`" in (o / ".claude/skills/intake/SKILL.md").read_text()


def test_intake_routes_by_uncertainty_and_checks_overlap(rendered):
    # 목적: intake가 중복 확인 → 불확실성(low·mid·high)으로 경로를 권하고 00-intake에 경로·겹침을 남김
    out, _ = rendered
    s = (out / ".claude/skills/intake/SKILL.md").read_text()
    assert s.index("bin/evidence overlap") < s.index("## 3. 분류")
    for x in ("| low |", "| mid |", "| high |", "`/quick`", "**불확실성:**", "**경로:** quick | plan", "**겹치는 작업:**"):
        assert x in s, x


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=cwd, check=True, capture_output=True)


def test_overlap_finds_spec_task_and_worktree(tmp_path):
    # 목적: 요청과 겹치는 spec(키워드)·미완료 task(경로)·열린 worktree(변경 파일 경로)를 결정적으로 찾고, 완료 task·무관 spec은 빼냄
    root = tmp_path / "f"
    s1 = root / "doc/specs/20261201-채팅-스크롤-버그-수정"
    s1.mkdir(parents=True)
    (s1 / "00-intake.md").write_text("# Intake: 채팅 목록 스크롤이 맨 위로 튐\n", encoding="utf-8")
    (s1 / "03-tasks.md").write_text(
        "### Task 1.1: 스크롤 위치 보존\n**Status:** ⏳ pending\n\n**Files to Modify:**\n- `web/src/chat/List.tsx` (목록)\n\n"
        "### Task 1.2: 끝난 일\n**Status:** ✅ completed\n\n**Files to Modify:**\n- `web/src/chat/List.tsx`\n", encoding="utf-8")
    s2 = root / "doc/specs/20261202-결제-환불-API"
    s2.mkdir(parents=True)
    (s2 / "00-intake.md").write_text("# Intake: 환불 API 추가\n", encoding="utf-8")
    repo = tmp_path / "wt"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "a.txt").write_text("a")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    (repo / "web/src/chat").mkdir(parents=True)
    (repo / "web/src/chat/Input.tsx").write_text("x")
    (root / ".worktrees").mkdir()
    (root / ".worktrees/index.json").write_text(json.dumps({"worktrees": [
        {"repo": str(repo), "slug": "20261203-입력창-개선", "path": str(repo), "branch": "factory/20261203-입력창-개선",
         "base_sha": base, "units": ["web"]}]}), encoding="utf-8")

    found = evidence.overlap(root, "채팅 스크롤이 자꾸 튀는 버그 고쳐줘", ["web/src/chat/"])
    kinds = {(f["kind"], f["ref"].split(" ")[0]) for f in found}
    assert ("spec", "doc/specs/20261201-채팅-스크롤-버그-수정") in kinds
    tasks = [f for f in found if f["kind"] == "task"]
    assert len(tasks) == 1 and "Task 1.1" in tasks[0]["ref"] and tasks[0]["paths"] == ["web/src/chat/List.tsx"]
    wts = [f for f in found if f["kind"] == "worktree"]
    assert len(wts) == 1 and wts[0]["paths"] == ["web/src/chat/Input.tsx"]
    assert not any("환불" in f["ref"] for f in found)
    assert evidence.overlap(root, "로그인 버튼 색 변경") == []
