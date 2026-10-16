"""unit별 check_first — 테스트 러너가 없는 unit은 advisory로 낮추고 경고, 나머지는 전역 설정(required) 유지."""
import copy

import pytest

from factory_bootstrap import compose, evidence
from factory_bootstrap.common import BootstrapError, validate


def test_effective_check_first(factory_sample):
    # 목적: unit 설정이 있으면 그것, 없으면 전역 verification.check_first
    u = factory_sample["units"][0]
    assert compose.effective_check_first(factory_sample, u) == "required"
    u["check_first"] = "advisory"
    assert compose.effective_check_first(factory_sample, u) == "advisory"
    validate(factory_sample, "factory")


def test_auto_downgrade_units_without_test(factory_sample):
    # 목적: fast.test 없는 unit만 advisory로 바꾸고 경고(생성 실패 대신) — 테스트가 있는 unit은 required 유지
    cfg = copy.deepcopy(factory_sample)
    cfg["units"][0]["verify"] = {"fast": {"typecheck": "tsc"}, "gate": {"build": "b"}}
    warns = compose.apply_check_first_fallback(cfg)
    assert cfg["units"][0]["check_first"] == "advisory" and "check_first" not in cfg["units"][1]
    assert any("api" in w and "테스트 러너" in w for w in warns)
    assert compose.validate_semantics(cfg) == []


def test_explicit_required_without_test_still_errors(factory_sample):
    # 목적: 사람이 unit에 required를 명시했는데 fast.test가 없으면 여전히 오류(조용히 약화하지 않음)
    cfg = copy.deepcopy(factory_sample)
    cfg["units"][0]["verify"] = {"fast": {"typecheck": "tsc"}, "gate": {}}
    cfg["units"][0]["check_first"] = "required"
    assert compose.apply_check_first_fallback(cfg) == []
    with pytest.raises(BootstrapError, match="check를 실행할 테스트"):
        compose.validate_semantics(cfg)


def test_decide_uses_unit_override():
    # 목적: 결정적 판정(L0')이 unit별 check_first를 따름 — advisory unit은 red 기록이 없어도 1~9행에서 실패하지 않음
    data = {"slug": "s", "task": "1.1", "unit": "api", "check": {"kind": "unit", "ref": "r", "reason": None},
            "criteria": [], "judgments": [],
            "attempts": [{"at": "t", "tier": "fast", "expect": "green", "commands": [{"name": "typecheck", "cmd": "x", "status": "pass"}]}]}
    assert evidence.decide(data, {"check_first": "required", "red_check": True})["code"] == 1
    # 강도 S0(정적 검사만) → 통과가 아니라 사람 확인으로 올라감(재정립 D2)
    r = evidence.decide(data, {"check_first": "advisory", "red_check": False})
    assert r["code"] == 3 and "HUMAN_REQUIRED: strength" in r["next"]


def test_red_check_exempt_for_advisory_unit_without_runner(tmp_path, factory_sample):
    # 목적: 테스트 러너가 없는 advisory unit에서 verify --red-check가 실패하지 않고 exempt(사유 포함)
    from factory_bootstrap import red_check
    u = copy.deepcopy(factory_sample["units"][0])
    u["verify"] = {"fast": {"typecheck": "tsc"}, "gate": {}}
    u["check_first"] = "advisory"
    r = red_check.run(tmp_path, factory_sample, u, "s", {"base_sha": "x", "changed_files": ["src/a.ts"]}, kind="unit", workdir=tmp_path)
    assert r["result"] == "exempt" and "advisory" in r["note"]
    u["check_first"] = "required"
    u["verify"]["fast"]["test"] = "true"
    r = red_check.run(tmp_path, factory_sample, u, "s", {"base_sha": "x", "changed_files": ["src/a.ts"]}, kind="unit", workdir=tmp_path)
    assert r["result"] == "no-tests"
