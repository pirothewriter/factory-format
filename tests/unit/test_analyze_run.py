"""Task 3.7: 분석 제안(run·feature_map) → 결정 콘솔 카드 → factory.yaml run·gate.e2e, doc/feature-map.md 렌더."""
import copy
import json

import pytest

from conftest import sample_analysis, sample_proposal
from factory_bootstrap import analyze, check, compose, decide, render
from factory_bootstrap.common import validate

FLOWS = [{"feature": "주문 생성", "path": "/orders/new", "selector_api": "button[data-test=submit] · POST /orders",
          "expected": "주문 상세로 이동, 201", "gotcha": "결제는 테스트 모드"},
         {"feature": "주문 목록", "path": "/orders", "selector_api": "GET /orders", "expected": "최근 순 20건", "gotcha": ""}]


def unit():
    return {"id": "api", "path": "/tmp/api", "repo": "/tmp/api", "ci_commands": [],
            "stacks": [{"lang": "typescript", "pm": "pnpm", "manifest_file": "package.json", "scripts": {},
                        "verify_candidates": [{"kind": "test", "cmd": "pnpm run test", "source": "scripts", "priority": 2}],
                        "tests": {"globs": ["**/*.test.*"], "e2e_tool": "playwright", "e2e_cmd": "pnpm exec playwright test"},
                        "run_candidates": [{"start": "pnpm run dev", "health": "curl -fsS http://localhost:5173",
                                            "source": "scripts.dev"}]}]}


def analysis(**kw):
    return {**sample_analysis(), "run": {"start": "pnpm run dev", "health": "curl -fsS http://localhost:5173/health"},
            "feature_map": FLOWS, **kw}


def console(an):
    p = analyze.normalize_proposal(sample_proposal(), [unit()], [])
    data, defaults = decide.build_console_data("r1", p, [unit()], {"api": an}, {"tools": {}})
    items = {it["id"]: it for g in data["groups"] for it in g["items"]}
    return p, data, defaults, items


def test_schema_accepts_run_and_feature_map_and_llm_schema_clean():
    # 목적: 분석 스키마가 run·feature_map(최대 5)을 받고, LLM용 스키마에 $schema/$id가 없음(기존 회귀)
    validate(analysis(), "analysis")
    bad = analysis(feature_map=FLOWS * 3)
    with pytest.raises(Exception):
        validate(bad, "analysis")
    s = analyze.llm_schema("analysis")
    assert "$schema" not in s and "$id" not in s and "feature_map" in s["properties"]


def test_console_cards():
    # 목적: unit별 run 카드(분석 제안 추천·감지 후보·없음·직접 입력)와 E2E gate 카드, feature map 채택 카드
    _, _, _, items = console(analysis())
    run = items["run.api"]
    labels = [o["label"] for o in run["options"]]
    assert labels[0].startswith("분석 제안") and run["options"][0].get("recommended")
    assert any(l.startswith("감지") for l in labels) and "실행 하네스 없음" in labels and run["custom"]
    e2e = items["e2e.api"]
    assert any("pnpm exec playwright test" in (o.get("desc") or "") for o in e2e["options"])
    fm = items["feature_map"]
    assert [o["value"] for o in fm["options"]] == ["adopt", "later"] and "주문 생성" in fm["context_md"]


def test_no_cards_without_signals():
    # 목적: 실행 후보·분석 제안·feature map이 모두 없으면 카드를 만들지 않음
    u = unit()
    u["stacks"][0]["run_candidates"] = []
    u["stacks"][0]["tests"].pop("e2e_cmd")
    p = analyze.normalize_proposal(sample_proposal(), [u], [])
    data, _ = decide.build_console_data("r1", p, [u], {"api": sample_analysis()}, {"tools": {}})
    ids = {it["id"] for g in data["groups"] for it in g["items"]}
    assert not ids & {"run.api", "e2e.api", "feature_map"}


def compose_with(dec_extra, an=None):
    p, data, defaults, items = console(an or analysis())
    core = {"risk": {"value": "medium"}, "units": {"value": ["api"]}, "roster": {"value": [r["role"] for r in p["roster"]]},
            "verify.api": {"value": items["verify.api"]["options"][0]["value"]}}
    final = decide.fill_defaults(data, {"runId": "r1", "decided_at": "x", "decisions": {**core, **dec_extra}}, defaults)
    intake = {"name": "S", "slug": "s", "purpose": "p", "targets": [], "factory_path": "/tmp/f"}
    return compose.compose(intake, p, final, {"tools": {}}, [unit()], {"api": an or analysis()}), final


def test_compose_run_e2e_and_feature_map_rows():
    # 목적: 기본(추천)은 분석 제안 run 채택·E2E gate 미추가, 직접 입력·없음·E2E 추가가 factory.yaml에 반영
    cfg, final = compose_with({})
    assert cfg["units"][0]["run"] == {"start": "pnpm run dev", "health": "curl -fsS http://localhost:5173/health"}
    assert "e2e" not in cfg["units"][0]["verify"]["gate"]
    assert compose.feature_map_rows(final["decisions"], {"api": analysis()}) == [{**f, "unit": "api"} for f in FLOWS]
    cfg, _ = compose_with({"run.api": {"value": "custom", "custom": "start: make run; health: curl -fsS localhost:9; stop: make stop"},
                           "e2e.api": {"value": "add"}})
    assert cfg["units"][0]["run"] == {"start": "make run", "health": "curl -fsS localhost:9", "stop": "make stop"}
    assert cfg["units"][0]["verify"]["gate"]["e2e"] == "pnpm exec playwright test"
    cfg, final = compose_with({"run.api": {"value": "none"}, "feature_map": {"value": "later"}})
    assert cfg["units"][0]["run"] is None and compose.feature_map_rows(final["decisions"], {"api": analysis()}) == []
    validate(cfg, "factory")


def test_feature_map_rendered(tmp_path, factory_sample):
    # 목적: 채택한 흐름이 doc/feature-map.md 표로 렌더되고, 없으면 빈 상태 문장 유지
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={"api": sample_analysis()},
                       extra={"feature_map": [{**f, "unit": "api"} for f in FLOWS]})
    md = (out / "doc/feature-map.md").read_text()
    assert "| 주문 생성 | api | `/orders/new` |" in md and "아직 작성되지 않았습니다" not in md
    assert check.find_placeholders(out) == []
    out2 = tmp_path / "g"
    render.render_tree(factory_sample, out2, str(out2), "r1", analyses={"api": sample_analysis()})
    assert "아직 작성되지 않았습니다" in (out2 / "doc/feature-map.md").read_text()
