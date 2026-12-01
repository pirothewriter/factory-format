"""하네스 보강 2.5: zone 지도 — red(risk_paths) · yellow(characterization 선행) · green."""
from factory_bootstrap import compose, evidence

UNIT = {"id": "api", "risk_paths": ["src/payments/**"], "zones": {"yellow": ["src/legacy/**"]},
        "tests": {"globs": ["tests/**"]}}


def test_zone_of_priority_and_default():
    assert evidence.zone_of(UNIT, "src/payments/fee.ts") == "red"
    assert evidence.zone_of(UNIT, "src/legacy/old.ts") == "yellow"
    assert evidence.zone_of(UNIT, "src/new.ts") == "green"
    u = {**UNIT, "zones": {"yellow": ["src/legacy/**"], "green": ["src/ui/**"], "default": "yellow"}}
    assert evidence.zone_of(u, "src/ui/a.ts") == "green" and evidence.zone_of(u, "src/x.ts") == "yellow"
    assert evidence.zone_of({"id": "w"}, "anything") == "green"  # zones 없는 이전 팩토리


def test_touched_zones_ignores_tests():
    z = evidence.touched_zones(UNIT, ["src/legacy/old.ts", "tests/legacy.test.ts", "src/payments/x.ts", "src/a.ts"])
    assert z == {"yellow": ["src/legacy/old.ts"], "red": ["src/payments/x.ts"], "green": ["src/a.ts"]}


def att(files, status="pass", expect="green", **kw):
    return {"at": "x", "tier": "fast", "expect": expect, "changed_files": files,
            "commands": [{"name": "test", "cmd": "t", "status": status}], **kw}


def data(attempts):
    return {"slug": "s", "task": "1.1", "unit": "api", "check": {"kind": "unit", "ref": "t", "reason": None},
            "criteria": [], "attempts": attempts, "judgments": []}


V = {"check_first": "required", "red_check": True}
RED = {"at": "x", "tier": "fast", "expect": "red", "red": "ok", "commands": [], "changed_files": ["tests/new.test.ts"]}


def test_yellow_without_characterization_escalates():
    d = data([RED, att(["src/legacy/old.ts", "tests/new.test.ts"], red_check={"result": "ok"})])
    r = evidence.decide(d, V, {"unit": UNIT})
    assert r["code"] == 3 and "CHARACTERIZE: zone-yellow" in r["next"] and "LIT: zone-yellow" in r["next"]
    assert "yellow zone 접촉: src/legacy/old.ts" in r["reasons"]


def test_yellow_with_characterization_passes():
    d = data([att(["tests/legacy_char.test.ts"]), RED,
              att(["src/legacy/old.ts", "tests/new.test.ts"], red_check={"result": "ok"})])
    assert evidence.characterized(d, UNIT)
    assert evidence.decide(d, V, {"unit": UNIT})["code"] == 0


def test_characterization_must_be_green_and_tests_only():
    assert not evidence.characterized(data([att(["tests/a.test.ts"], status="fail")]), UNIT)
    assert not evidence.characterized(data([att(["tests/a.test.ts", "src/legacy/old.ts"])]), UNIT)
    assert not evidence.characterized(data([att([])]), UNIT)


def test_green_change_unaffected():
    d = data([RED, att(["src/new.ts", "tests/new.test.ts"], red_check={"result": "ok"})])
    assert evidence.decide(d, V, {"unit": UNIT})["code"] == 0


def test_compose_maps_yellow_paths_to_zones():
    # 목적: 분석의 yellow_paths가 factory.yaml units[].zones.yellow로 가고 스키마를 통과, 없으면 zones 키 없음
    import test_compose as tc
    from factory_bootstrap import analyze, decide
    from factory_bootstrap.common import validate

    from conftest import sample_analysis, sample_proposal

    units = [tc.unit("api"), tc.unit("web")]
    proposal = analyze.normalize_proposal(sample_proposal(), units, [])
    analyses = {"api": {**sample_analysis(), "yellow_paths": [{"glob": "src/legacy/**", "reason": "테스트 없음"}]},
                "web": {**sample_analysis(), "unit": "web", "path": "/tmp/web"}}
    env = {"tools": {"openrouter_key": True, "codex": False}}
    data, defaults = decide.build_console_data("r1", proposal, units, analyses, env)
    validate(analyses["api"], "analysis")
    def rec(it):  # test_compose ctx와 같은 방식으로 핵심 항목을 추천안으로 채운다
        vals = [o.get("value", o["label"]) for o in it["options"] if o.get("recommended")]
        return vals if it["type"] == "multi" else (vals[0] if vals else it["options"][0].get("value"))

    core = {it["id"]: {"value": rec(it)} for g in data["groups"] for it in g["items"] if it.get("core")}
    final = decide.fill_defaults(data, {"runId": "r1", "decided_at": "x", "decisions": core}, defaults)
    cfg = compose.compose({"name": "A", "slug": "a", "purpose": "p", "targets": [], "factory_path": "/tmp/f"},
                          proposal, final, env, units, analyses)
    validate(cfg, "factory")
    assert cfg["units"][0]["zones"] == {"yellow": ["src/legacy/**"]} and "zones" not in cfg["units"][1]
