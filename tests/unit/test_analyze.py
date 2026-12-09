"""analyze: 헤드리스 분석 명령 구성, 재시도, 병렬 상한, fixture 모드, 제안 보정."""
import json
import threading
import time

import pytest

from conftest import sample_analysis, sample_manifest, sample_proposal
from factory_bootstrap import analyze, models
from factory_bootstrap.common import validate


def unit(uid="api", path="/tmp/api"):
    return {"id": uid, "path": path, "repo": path, "ci_commands": [],
            "stacks": [{"lang": "typescript", "pm": "pnpm", "manifest_file": "package.json", "scripts": {},
                        "verify_candidates": []}]}


def test_claude_cmd_is_read_only_and_blocks_secrets():
    # 목적: 분석 호출이 대상 레포를 수정할 수 없고 시크릿 파일을 읽을 수 없도록 구성되는지
    cmd = analyze.claude_cmd(model="sonnet", schema={"type": "object"}, add_dir="/tmp/api",
                             tools="Read,Grep,Glob", max_turns=40)
    assert cmd[cmd.index("--tools") + 1] == "Read,Grep,Glob"
    assert "Edit" not in " ".join(cmd) and "Write" not in cmd
    assert "Read(**/.env*)" in cmd and "Read(**/*.pem)" in cmd
    assert "--bare" not in cmd  # 구독 로그인과 호환되지 않음(실측)
    assert cmd[cmd.index("--setting-sources") + 1] == ""
    assert cmd[cmd.index("--permission-prompts") + 1] == "none"


def test_synth_cmd_has_no_tools():
    # 목적: 종합 단계는 도구 없이 입력만으로 판단(파일 접근 불필요)
    cmd = analyze.claude_cmd(model="sonnet", schema={}, add_dir=None, tools="", max_turns=4)
    assert cmd[cmd.index("--tools") + 1] == "" and "--disallowedTools" not in cmd and "--add-dir" not in cmd


def test_plan_units_monorepo_and_unique_ids():
    # 목적: 모노레포는 패키지마다 unit, 이름이 겹치면 접미사로 고유 id
    m = sample_manifest()
    t = m["targets"][0]
    t["monorepo"] = {"tool": "pnpm-workspace", "packages": [
        {"name": "@acme/web", "path": "/tmp/api/apps/web", "stacks": []},
        {"name": "@other/web", "path": "/tmp/api/packages/web", "stacks": []}]}
    m["targets"].append({**t, "path": "/tmp/svc", "monorepo": None, "git_root": "/tmp/svc"})
    ids = [u["id"] for u in analyze.plan_units(m)]
    assert ids == ["web", "web-2", "svc"]


def test_analyze_unit_retries_once_then_marks_failed(tmp_path, monkeypatch):
    # 목적: 스키마 불일치 응답은 1회 재시도 후 analysis_failed로 기록되어 전체 흐름을 막지 않는지
    calls = []

    def fake(cmd, prompt, cwd, timeout):
        calls.append(1)
        return {"structured_output": {"unit": "api"}, "total_cost_usd": 0.01, "usage": {}}, None, 5

    monkeypatch.setattr(analyze, "run_claude", fake)
    out = analyze.analyze_unit(unit(), "목적", tmp_path, "sonnet", 10)
    assert len(calls) == 2
    assert out["analysis_failed"] is True and "스키마 검증 실패" in out["error"]
    validate(out, "analysis")  # 실패 기록도 스키마 형태를 유지
    assert len((tmp_path / "usage.jsonl").read_text().splitlines()) == 2


def test_analyze_unit_success_overrides_unit_identity(tmp_path, monkeypatch):
    # 목적: LLM이 unit/path를 다르게 써도 우리 값으로 고정
    good = {**sample_analysis(), "unit": "WRONG", "path": "/wrong"}
    monkeypatch.setattr(analyze, "run_claude", lambda *a: ({"structured_output": good, "usage": {}}, None, 3))
    out = analyze.analyze_unit(unit(), "목적", tmp_path, "sonnet", 10)
    assert out["unit"] == "api" and out["path"] == "/tmp/api" and not out.get("analysis_failed")


def test_parallelism_capped_at_4(tmp_path, monkeypatch):
    # 목적: unit이 많아도 동시 분석 프로세스가 4개를 넘지 않는지(구독 한도·로컬 부하 보호)
    m = sample_manifest()
    m["targets"] = [{**m["targets"][0], "path": f"/tmp/u{i}", "git_root": f"/tmp/u{i}"} for i in range(9)]
    wd = tmp_path / "r"
    wd.mkdir()
    (wd / "manifest.json").write_text(json.dumps(m))
    active, peak, lock = [0], [0], threading.Lock()

    def fake_unit(u, purpose, wd_, model, timeout):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return {**sample_analysis(), "unit": u["id"], "path": u["path"]}

    monkeypatch.setattr(analyze, "analyze_unit", fake_unit)
    monkeypatch.setattr(analyze, "synthesize", lambda units, an, *a: analyze.normalize_proposal(
        analyze.heuristic_proposal(units, an), units, an))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path))
    assert analyze.main(["--run", "r"]) == 0
    assert peak[0] <= 4 and peak[0] >= 2


def test_fixture_mode_no_llm(tmp_path, monkeypatch):
    # 목적: --fixture면 claude를 전혀 호출하지 않고 proposal을 만든다(E2E 전제)
    wd = tmp_path / "r"
    wd.mkdir()
    (wd / "manifest.json").write_text(json.dumps(sample_manifest()))
    fx = tmp_path / "fx"
    (fx / "analysis").mkdir(parents=True)
    (fx / "analysis" / "api.json").write_text(json.dumps(sample_analysis()))
    (fx / "proposal.json").write_text(json.dumps(sample_proposal()))
    monkeypatch.setattr(analyze, "run_claude", lambda *a: pytest.fail("LLM 호출 금지"))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path))
    assert analyze.main(["--run", "r", "--fixture", str(fx)]) == 0
    assert (wd / "proposal.json").exists() and not (wd / "usage.jsonl").exists()


def test_normalize_enforces_defaults():
    # 목적: LLM이 엉뚱한 모델·역할을 제안해도 권장 배정(#11)과 공통 역할, plan/pr lit이 보장되는지
    units = [unit("api"), unit("web", "/tmp/web")]
    p = sample_proposal()
    p["roster"] = [{"role": "api-engineer", "kind": "engineer", "units": ["api", "ghost"], "tools": ["Read"],
                    "model": "fable", "effort": "max", "rationale": "x"},
                   {"role": "reviewer", "kind": "reviewer", "units": [], "tools": [], "model": "haiku",
                    "effort": "low", "rationale": "dup"}]
    p["loops"] = {"plan": {"mode": "dark", "rationale": "x"}, "verify": {"mode": "lit", "rationale": "고위험"}}
    out = analyze.normalize_proposal(p, units, [])
    roles = {r["role"]: r for r in out["roster"]}
    assert roles["api-engineer"]["model"] == "sonnet" and roles["api-engineer"]["units"] == ["api"]
    assert roles["web-engineer"]["kind"] == "engineer"  # 담당 없는 unit 보충
    assert roles["reviewer"]["model"] == "sonnet" and roles["senior-reviewer"]["model"] == "opus"
    assert roles["explorer"]["model"] == "haiku"
    assert out["loops"]["plan"]["mode"] == "lit" and out["loops"]["verify"]["mode"] == "lit"
    assert set(out["loops"]) == set(models.LOOP_DEFAULTS)
    costs = {c["role"]: c["relative_cost"] for c in out["cost_estimate"]["per_role"]}
    assert costs["senior-reviewer"] > costs["reviewer"] > costs["explorer"]
    assert not any("judge" in r for r in costs)  # L1 judge 삭제(개편 Phase 2.2)


def test_synthesize_falls_back_to_heuristic(tmp_path, monkeypatch, capsys):
    # 목적: 종합 호출이 계속 실패해도 기본 제안으로 진행해 사람이 콘솔에서 보정할 수 있는지
    monkeypatch.setattr(analyze, "run_claude", lambda *a: (None, "타임아웃(1s)", 1000))
    units = [unit()]
    out = analyze.synthesize(units, [], {"purpose": "p"}, {}, tmp_path, "sonnet", 1)
    assert "기본 제안" in out["risk_evidence"][0]
    assert "기본 제안을 사용" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["analysis", "proposal"])
def test_llm_schema_strips_meta_keys(name):
    # 목적: claude CLI는 --json-schema에 $schema(2020-12 URI)가 있으면 거부한다(2.1.293 실측 회귀)
    s = analyze.llm_schema(name)
    assert "$schema" not in s and "$id" not in s and s["type"] == "object"
    assert "\"$ref\":" not in json.dumps(s)  # 자기완결 유지 (키로서의 $ref)


def test_normalize_no_duplicate_common_roles():
    # 목적: kind 없는 'qa-engineer'·kind other의 'reviewer' 제안이 공통 역할과 중복되지 않음(리뷰 #3: decide 단계 중단)
    units = [unit("api")]
    p = sample_proposal()
    p["roster"] = [{"role": "qa-engineer", "units": ["api"], "tools": [], "model": "x", "effort": "low", "rationale": "x"},
                   {"role": "reviewer", "kind": "other", "units": ["api"], "tools": [], "model": "x", "effort": "low", "rationale": "x"},
                   {"role": "api-engineer", "kind": "other", "units": ["api"], "tools": [], "model": "x", "effort": "low", "rationale": "x"}]
    out = analyze.normalize_proposal(p, units, [])
    names = [r["role"] for r in out["roster"]]
    assert len(names) == len(set(names))
    assert {r["kind"] for r in out["roster"] if r["role"] == "qa-engineer"} == {"qa"}
    assert "api-engineer-2" in names  # 같은 이름의 other 역할이 있어 보충 engineer는 접미사
