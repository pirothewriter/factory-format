"""[3] analyze: unit별 claude -p 분석 + 종합 제안 → analysis/<unit>.json, proposal.json

- 분석 호출은 읽기 전용 도구(Read/Grep/Glob)만 허용하고 시크릿 경로 Read를 차단한다.
- `--bare`는 구독(OAuth) 로그인을 쓰지 않으므로 사용하지 않고 `--setting-sources ""`로 격리한다(2.1.293 실측).
- LLM 제안은 그대로 쓰지 않고 normalize_proposal()로 권장 배정·필수 역할·loop 기본값·비용을 보정한다.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import re
import shutil
import subprocess
import time

from . import models, usage
from .common import PROMPTS, BootstrapError, load_schema, read_json, validate, work_dir, write_json

MAX_PARALLEL = 4
SECRET_GLOBS = ["**/.env*", "**/*.pem", "**/*.key", "**/secrets/**", "**/credentials/**"]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "unit"


def plan_units(manifest: dict) -> list[dict]:
    """경계 단위 결정: 모노레포면 하위 패키지마다, 아니면 대상마다 하나."""
    units, seen = [], set()

    def add(path: str, name: str, stacks: list[dict], target: dict):
        base = _slug(name.split("/")[-1])  # "@acme/web" → "web"
        uid, n = base, 2
        while uid in seen:
            uid, n = f"{base}-{n}", n + 1
        seen.add(uid)
        units.append({"id": uid, "path": path, "repo": target.get("git_root") or target["path"],
                      "stacks": stacks, "ci_commands": target.get("ci_commands", [])})

    for t in manifest["targets"]:
        if t.get("monorepo"):
            for p in t["monorepo"]["packages"]:
                add(p["path"], p["name"], p["stacks"], t)
        else:
            add(t["path"], pathlib.Path(t["path"]).name, t["stacks"], t)
    return units


def llm_schema(name: str) -> dict:
    """claude --json-schema 용 스키마. CLI가 $schema(draft 2020-12 URI)를 거부하므로 메타 키를 뺀다(2.1.293 실측)."""
    schema = load_schema(name)
    for k in ("$schema", "$id"):
        schema.pop(k, None)
    return schema


def claude_cmd(*, model: str, schema: dict, add_dir: str | None, tools: str, max_turns: int) -> list[str]:
    cmd = ["claude", "-p", "--model", model, "--output-format", "json",
           "--json-schema", json.dumps(schema, ensure_ascii=False),
           "--tools", tools, "--permission-prompts", "none",
           "--setting-sources", "", "--no-session-persistence", "--max-turns", str(max_turns)]
    if add_dir:
        cmd += ["--add-dir", add_dir]
    if tools:
        cmd += ["--disallowedTools", *[f"Read({g})" for g in SECRET_GLOBS]]
    return cmd


def run_claude(cmd: list[str], prompt: str, cwd: str | None, timeout: int) -> tuple[dict | None, str | None, int]:
    """(결과 JSON, 오류, 소요 ms)."""
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"타임아웃({timeout}s)", int((time.monotonic() - t0) * 1000)
    except OSError as e:
        return None, str(e), int((time.monotonic() - t0) * 1000)
    ms = int((time.monotonic() - t0) * 1000)
    try:
        res = json.loads(r.stdout)
    except ValueError:
        return None, f"JSON 아님 (exit {r.returncode}): {(r.stderr or r.stdout)[:300]}", ms
    if res.get("is_error") or res.get("structured_output") is None:
        return res, f"claude 오류: {str(res.get('result'))[:300]}", ms
    return res, None, ms


def empty_analysis(unit: dict, error: str) -> dict:
    lang = unit["stacks"][0]["lang"] if unit["stacks"] else "unknown"
    pm = unit["stacks"][0].get("pm") if unit["stacks"] else None
    return {"unit": unit["id"], "path": unit["path"], "stack": {"lang": lang, "pm": pm},
            "structure": {"layers": [], "source_glob": "", "boundaries": []}, "contracts": [],
            "verify": {"evidence": []}, "test_harness": {"runner": None, "limitations": []},
            "risk_paths": [], "domain_signals": [], "gotcha_candidates": [],
            "analysis_failed": True, "error": error[:500]}


def analyze_unit(unit: dict, purpose: str, wd: pathlib.Path, model: str, timeout: int) -> dict:
    schema = llm_schema("analysis")
    payload = {"purpose": purpose, "unit": {"id": unit["id"], "path": unit["path"]},
               "scan": {"stacks": unit["stacks"], "ci_commands": unit["ci_commands"][:30]}}
    prompt = (PROMPTS / "analyze-unit.md").read_text(encoding="utf-8") + "\n```json\n" + \
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n```\n"
    cmd = claude_cmd(model=model, schema=schema, add_dir=unit["path"], tools="Read,Grep,Glob", max_turns=40)
    last_err = "알 수 없는 오류"
    for _ in range(2):  # 1회 재시도
        res, err, ms = run_claude(cmd, prompt, unit["path"], timeout)
        if not err:
            out = {**res["structured_output"], "unit": unit["id"], "path": unit["path"]}
            try:
                validate(out, "analysis")
                usage.record(wd, step="analyze", unit=unit["id"], model=model, result=res, duration_ms=ms, ok=True)
                return out
            except BootstrapError as e:
                err = str(e)
        usage.record(wd, step="analyze", unit=unit["id"], model=model, result=res, duration_ms=ms, ok=False, error=err)
        last_err = err
    return empty_analysis(unit, last_err)


def heuristic_proposal(units: list[dict], analyses: list[dict]) -> dict:
    """종합 분석 실패 시 쓰는 결정론적 기본 제안."""
    return {
        "risk_level": "medium",
        "risk_evidence": ["종합 분석 실패 — 결정론적 기본 제안입니다. 결정 콘솔에서 확인해주세요."],
        "units": [{"id": u["id"], "path": u["path"], "include": True, "rationale": "스캔으로 감지"} for u in units],
        "roster": [{"role": f"{u['id']}-engineer", "kind": "engineer", "units": [u["id"]],
                    "tools": models.WRITE_TOOLS, "model": "sonnet", "effort": "medium",
                    "description": f"{u['id']} unit 구현 담당.", "rationale": "unit별 구현 담당"} for u in units],
        "rules": [], "gates": [], "skills": [],
        "loops": {},
        "dependency_patterns": [],
        "cost_estimate": {"per_role": []},
    }


def normalize_proposal(p: dict, units: list[dict], analyses: list[dict]) -> dict:
    """LLM 제안을 시스템 규칙으로 보정한다(권장 배정·필수 역할·loop·비용·unit 목록)."""
    unit_ids = [u["id"] for u in units]
    by_id = {u["id"]: u for u in p.get("units", [])}
    p["units"] = [{"id": u["id"], "path": u["path"],
                   "include": by_id.get(u["id"], {}).get("include", True),
                   "rationale": by_id.get(u["id"], {}).get("rationale", "스캔으로 감지")} for u in units]
    failed = {a["unit"] for a in analyses if a.get("analysis_failed")}
    for u in p["units"]:
        if u["id"] in failed and "분석 실패" not in u["rationale"]:
            u["rationale"] += " (분석 실패 — 직접 입력 필요)"
    common_names = {name for name, *_ in models.COMMON_ROLES}
    common_kinds = {kind for _, kind, *_ in models.COMMON_ROLES}
    roster, seen = [], set(common_names)  # 공통 역할 이름은 예약(아래에서 표준 정의로 넣는다)
    for r in p.get("roster", []):
        kind = r.get("kind") or ("engineer" if r["role"].endswith("-engineer") else "other")
        if r["role"] in seen or kind in common_kinds:
            continue  # 중복·공통 역할(이름 또는 종류가 겹치면) 제외 — 리뷰 #3
        seen.add(r["role"])
        model, effort = models.DEFAULTS_BY_KIND[kind]
        roster.append({**r, "kind": kind, "model": model, "effort": effort,
                       "units": [x for x in r.get("units", []) if x in unit_ids] or unit_ids,
                       "tools": r.get("tools") or models.WRITE_TOOLS,
                       "description": r.get("description") or r.get("rationale", "")})
    for u in unit_ids:  # 담당 engineer가 없는 unit 보충
        if not any(u in r["units"] and r["kind"] == "engineer" for r in roster):
            name, n = f"{u}-engineer", 2
            while name in seen:
                name, n = f"{u}-engineer-{n}", n + 1
            seen.add(name)
            roster.append({"role": name, "kind": "engineer", "units": [u], "tools": models.WRITE_TOOLS,
                           "model": "sonnet", "effort": "medium", "description": f"{u} unit 구현 담당.",
                           "rationale": "담당 engineer가 없어 자동 추가"})
    for role, kind, tools, desc in models.COMMON_ROLES:
        model, effort = models.DEFAULTS_BY_KIND[kind]
        roster.append({"role": role, "kind": kind, "units": unit_ids, "tools": tools, "model": model,
                       "effort": effort, "description": desc, "rationale": "공통 역할"})
    p["roster"] = roster
    loops = {}
    for name, (_enabled, mode) in models.LOOP_DEFAULTS.items():
        sug = (p.get("loops") or {}).get(name) or {}
        m = "lit" if name in models.ALWAYS_LIT else sug.get("mode", mode)
        loops[name] = {"mode": m, "rationale": sug.get("rationale") or "기본값"}
    p["loops"] = loops
    p["cost_estimate"] = {
        "per_role": [{"role": "lead", "model": models.LEAD_MODEL, "relative_cost": models.relative_cost(models.LEAD_MODEL)}]
        + [{"role": r["role"], "model": r["model"], "relative_cost": models.relative_cost(r["model"])} for r in roster]
        + [{"role": "judge (bin/judge)", "model": "jev", "relative_cost": models.relative_cost("jev")}],
        "note": "대표 호출(입력 10k·출력 2k 토큰) 1회 비용 × 1000 USD. 역할 간 상대 비교용입니다.",
    }
    for key in ("rules", "gates", "skills", "dependency_patterns", "risk_evidence"):
        p.setdefault(key, [])
    p.setdefault("risk_level", "medium")
    validate(p, "proposal")
    return p


def synthesize(units, analyses, manifest, env, wd, model, timeout) -> dict:
    schema = llm_schema("proposal")
    payload = {"purpose": manifest["purpose"], "units": [{"id": u["id"], "path": u["path"]} for u in units],
               "analyses": analyses, "tools": env.get("tools", {})}
    prompt = (PROMPTS / "synthesize.md").read_text(encoding="utf-8") + "\n```json\n" + \
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n```\n"
    cmd = claude_cmd(model=model, schema=schema, add_dir=None, tools="", max_turns=4)
    for _ in range(2):
        res, err, ms = run_claude(cmd, prompt, None, timeout)
        usage.record(wd, step="synthesize", unit=None, model=model, result=res, duration_ms=ms, ok=not err, error=err)
        if not err:
            try:
                return normalize_proposal(res["structured_output"], units, analyses)
            except (BootstrapError, KeyError, TypeError) as e:
                usage.record(wd, step="synthesize", unit=None, model=model, result=None, duration_ms=0, ok=False,
                             error=f"보정 실패: {e}")
    print("  ⚠ 종합 분석에 실패해 기본 제안을 사용합니다 (결정 콘솔에서 보정해주세요).")
    return normalize_proposal(heuristic_proposal(units, analyses), units, analyses)


def from_fixture(fixture: pathlib.Path, wd: pathlib.Path, units: list[dict]) -> None:
    src = fixture / "analysis"
    if not src.is_dir() or not (fixture / "proposal.json").exists():
        raise BootstrapError(f"fixture 형식 오류: {fixture} (analysis/*.json, proposal.json 필요)")
    (wd / "analysis").mkdir(exist_ok=True)
    analyses = []
    paths = {u["id"]: u["path"] for u in units}
    for f in sorted(src.glob("*.json")):
        a = read_json(f)
        if a.get("unit") in paths:
            a["path"] = paths[a["unit"]]  # 녹화 시점 경로 대신 이번 실행의 실제 경로
        if not a.get("analysis_failed"):
            validate(a, "analysis")
        analyses.append(a)
        write_json(wd / "analysis" / f.name, a)
    proposal = normalize_proposal(read_json(fixture / "proposal.json"), units, analyses)
    write_json(wd / "proposal.json", proposal)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="analyze")
    ap.add_argument("--run", required=True)
    ap.add_argument("--fixture", type=pathlib.Path)
    a = ap.parse_args(argv)
    wd = work_dir(a.run)
    manifest = read_json(wd / "manifest.json")
    env = read_json(wd / "env.json") if (wd / "env.json").exists() else {}
    units = plan_units(manifest)
    write_json(wd / "units.json", units)
    if a.fixture:
        from_fixture(a.fixture.resolve(), wd, units)
        print(f"  ✓ fixture 사용 ({a.fixture}) — LLM 호출 없음")
        return 0
    model = os.environ.get("FACTORY_ANALYZE_MODEL", "sonnet")
    timeout = int(os.environ.get("FACTORY_ANALYZE_TIMEOUT", "900"))
    (wd / "analysis").mkdir(exist_ok=True)
    print(f"  분석 중 (claude -p, {model}, unit {len(units)}개, 동시 최대 {MAX_PARALLEL})…")
    analyses: dict[str, dict] = {}
    with cf.ThreadPoolExecutor(max_workers=MAX_PARALLEL) as ex:
        futs = {ex.submit(analyze_unit, u, manifest["purpose"], wd, model, timeout): u for u in units}
        for f in cf.as_completed(futs):
            u = futs[f]
            res = f.result()
            analyses[u["id"]] = res
            write_json(wd / "analysis" / f"{u['id']}.json", res)
            print(f"    {u['id']} {'⚠ 실패: ' + res['error'][:80] if res.get('analysis_failed') else '✓'}")
    ordered = [analyses[u["id"]] for u in units]
    proposal = synthesize(units, ordered, manifest, env, wd, model, timeout)
    write_json(wd / "proposal.json", proposal)
    print(f"  ✓ 종합 제안: 위험 {proposal['risk_level']} · 역할 {len(proposal['roster'])}개"
          f" (사용량 기록: ${usage.total_cost(wd):.2f} 상당)")
    return 0
