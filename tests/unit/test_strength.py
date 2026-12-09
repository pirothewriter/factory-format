"""재정립 Task 2.1: oracle 강도(달성·요구·권장)와 판정표 7행(작성자)·10행(강도 라우팅)."""
import pytest

from factory_bootstrap import evidence

V = {"check_first": "required", "red_check": True}
UNIT = {"id": "api", "risk_paths": ["src/payments/**"], "verify": {"fast": {"test": "t"}, "gate": {}}}
FE = {"id": "web", "risk_paths": [], "run": {"start": "dev", "health": "curl x"}, "tests": {"e2e_tool": "playwright"},
      "verify": {"fast": {"test": "t"}, "gate": {}}}
GATES = {"state-machine-change": {"id": "state-machine-change", "required_strength": "S3"}, "copy": {"id": "copy"}}


def red(by="unknown"):
    return {"at": "t0", "tier": "fast", "expect": "red", "commands": [{"name": "test", "cmd": "t", "status": "fail"}],
            "red": "ok", "by": by}


def green(rc="ok", changed=("src/a.ts", "tests/a.test.ts"), cmds=("test",)):
    a = {"at": "t1", "tier": "fast", "expect": "green", "changed_files": list(changed),
         "commands": [{"name": n, "cmd": n, "status": "pass"} for n in cmds]}
    if rc:
        a["red_check"] = {"result": rc}
    return a


def ev(kind="unit", attempts=None, unit="api", **kw):
    return {"slug": "s", "task": "1.1", "unit": unit, "check": {"kind": kind, "ref": "r", "reason": None},
            "criteria": [], "judgments": [], "attempts": attempts if attempts is not None else [red(), green()], **kw}


def ctx(unit=UNIT, gate_data=None):
    return {"unit": unit, "gates": GATES, "gate_evidence": gate_data}


@pytest.mark.parametrize("data,c,achieved", [
    (ev("e2e", e2e=[{"flow": "f", "status": "pass", "api": [{"req": "GET /", "status": 200}]}]), ctx(), "S4"),
    (ev("e2e", e2e=[{"flow": "f", "status": "pass"}]), ctx(), "S3"),                         # API 기록 없으면 S4 아님
    (ev("differential"), ctx(gate_data={"differential": {"mismatches": 3, "unapproved": 0, "approved": 3}}), "S4"),
    (ev("differential"), ctx(gate_data={"differential": {"mismatches": 3, "unapproved": 1, "approved": 2}}), "S3"),
    (ev("property"), ctx(), "S3"),
    (ev("model"), ctx(), "S3"),
    (ev("integration"), ctx(), "S3"),
    (ev("unit"), ctx(), "S2"),
    (ev("unit", attempts=[red(), green(rc="unsupported")]), ctx(), "S1"),
    (ev("unit", attempts=[green(rc="exempt", cmds=("typecheck",))]), ctx(), "S0"),          # 정적 검사만
    (ev("n/a", attempts=[green(rc="exempt", cmds=("lint",))]), ctx(), "S0"),
])
def test_achieved(data, c, achieved):
    # 목적: 증거로부터 달성 강도를 기계적으로 계산(S0~S4, e2e·differential 승격 조건 포함)
    assert evidence.strength(data, c)["achieved"] == achieved


@pytest.mark.parametrize("data,expected", [
    (ev(), "S2"),                                                                  # 기본 floor
    (ev(attempts=[red(), green(changed=("src/payments/charge.ts",))]), "S3"),      # risk_paths 접촉
    (ev(gates=["state-machine-change"]), "S3"),                                     # gate 요구 강도
    (ev(gates=["copy"]), "S2"),
    (ev(required_strength="S4"), "S4"),                                             # 선언이 더 높으면 선언
    (ev(required_strength="S1"), "S2"),                                             # floor보다 낮은 선언은 무시
])
def test_required(data, expected):
    # 목적: 요구 강도 = max(선언, floor) — floor는 S2·risk_paths S3·gate 요구 강도
    assert evidence.strength(data, ctx())["required"] == expected


def test_recommended_ui_auto():
    # 목적: 프론트엔드 unit(run+E2E 도구)의 변경은 권장 S4 — 미달은 경고만(OQ1)
    s = evidence.strength(ev(unit="web"), ctx(FE))
    assert s["recommended"] == "S4" and any("권장" in r for r in s["reasons"])
    assert evidence.decide(ev(unit="web"), V, ctx(FE))["code"] == 0


def test_routing_one_and_two_levels_short():
    # 목적: 1단계 부족 → 3 + 리뷰·LIT, 2단계 이상 부족 → 3 + 리뷰·HUMAN, 충족 → 0 (risk_paths는 red zone이라 L3)
    one = evidence.decide(ev(attempts=[red(), green(changed=("src/payments/a.ts", "tests/a.test.ts"))]), V, ctx())
    assert one["code"] == 3 and "L3_REQUIRED: strength" in one["next"] and "LIT: strength" in one["next"]
    assert "HUMAN_REQUIRED: strength" not in one["next"] and one["strength"]["achieved"] == "S2"
    two = evidence.decide(ev(attempts=[red(), green(rc="unsupported", changed=("src/payments/a.ts",))]), V, ctx())
    assert two["code"] == 3 and "L3_REQUIRED: reviewer-q1" in two["next"]                # unsupported 행이 먼저
    adv = {"check_first": "advisory", "red_check": False}
    s0 = evidence.decide(ev(attempts=[green(rc="exempt", cmds=("typecheck",))]), adv, ctx())
    assert s0["code"] == 3 and "HUMAN_REQUIRED: strength" in s0["next"] and s0["strength"]["achieved"] == "S0"
    ok = evidence.decide(ev(), V, ctx())
    assert ok["code"] == 0 and ok["strength"] == {"required": "S2", "achieved": "S2", "recommended": None, "reasons": []}


def test_author_separation_row():
    # 목적: check 작성자가 지정된 task는 그 역할의 red 기록이 있어야 함(7행) — red-check 행보다 먼저
    bad = evidence.decide(ev(check_author="qa-engineer", attempts=[red("api-engineer"), green(rc="non-discriminating")]), V, ctx())
    assert bad["code"] == 1 and "작성자" in bad["line"]
    good = evidence.decide(ev(check_author="qa-engineer", attempts=[red("qa-engineer"), green()]), V, ctx())
    assert good["code"] == 0


def test_no_ctx_backward_compatible():
    # 목적: ctx 없이 호출해도(기존 호출부) 기본 floor S2로 동작
    assert evidence.decide(ev(), V)["code"] == 0


def test_review_required_has_no_l1():
    # 목적: L0'가 리뷰를 요구하면 L2_REQUIRED만 지시한다(L1 judge 삭제 — 개편 Phase 2.2)
    for d in (ev(gates=["state-machine-change"]),                       # 강도 1단계 부족(green zone)
              ev(attempts=[red(), green(rc="unsupported")])):          # red-check unsupported
        r = evidence.decide(d, V, ctx())
        assert r["code"] == 3 and any(n.startswith("L2_REQUIRED:") for n in r["next"]), r
        assert not any(n.startswith("L1") for n in r["next"]), r["next"]


def test_red_zone_routes_review_to_l3():
    # 목적: red zone(risk_paths) 변경은 L2를 거치지 않고 L3로 — green zone은 그대로 L2
    red_zone = evidence.decide(ev(attempts=[red(), green(changed=("src/payments/a.ts", "tests/a.test.ts"))]), V, ctx())
    assert "L3_REQUIRED: strength" in red_zone["next"] and not any(n.startswith("L2") for n in red_zone["next"])
    assert any("red zone" in x for x in red_zone["reasons"])
    green_zone = evidence.decide(ev(gates=["state-machine-change"]), V, ctx())
    assert "L2_REQUIRED: strength" in green_zone["next"]
