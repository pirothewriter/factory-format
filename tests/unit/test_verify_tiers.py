"""Task 1.1: verify 2단계(fast/gate)·tests·run·verification 스키마와 compose 정규화."""
import copy

import pytest

from factory_bootstrap import compose
from factory_bootstrap.common import BootstrapError, validate


def test_flat_verify_normalized_to_tiers():
    # 목적: 기존 평면 4키 입력이 fast={lint,typecheck,test} / gate={build,test}로 정규화(사양 §2.1 하위 호환)
    t = compose.tier_verify({"build": "b", "test": "t", "lint": "l", "typecheck": "tc"})
    assert t == {"fast": {"lint": "l", "typecheck": "tc", "test": "t"}, "gate": {"build": "b", "test": "t"}}
    assert list(t["fast"]) == ["lint", "typecheck", "test"]  # 싼 것부터 실행


def test_fast_test_template_keeps_full_test_as_fallback():
    # 목적: 관련 테스트만 도는 fast.test 템플릿이 있으면 fast.test로 쓰고 전체 test는 test_all 대체로 보존
    t = compose.tier_verify({"test": "pnpm vitest run"}, fast_test="pnpm vitest related $CHANGED_FILES --run")
    assert t["fast"] == {"test": "pnpm vitest related $CHANGED_FILES --run", "test_all": "pnpm vitest run"}
    assert t["gate"] == {"test": "pnpm vitest run"}


def test_tiered_input_passes_through_and_dotted_keys():
    # 목적: 이미 2단계인 입력은 그대로, 'gate.e2e' 같은 점 표기는 해당 tier로 들어감
    tiered = {"fast": {"test": "a"}, "gate": {"e2e": "pw"}}
    assert compose.tier_verify(copy.deepcopy(tiered)) == tiered
    assert compose.tier_verify({"test": "t", "gate.e2e": "pw"})["gate"] == {"test": "t", "e2e": "pw"}
    assert compose.parse_verify_text("fast.test: a $CHANGED_FILES; gate.e2e = pw; lint: l") == \
        {"fast.test": "a $CHANGED_FILES", "gate.e2e": "pw", "lint": "l"}


def test_commands_for_skips_fallback_and_substitutes_when_no_changes():
    # 목적: test_all은 별도 실행하지 않고, 변경 파일이 없으면 $CHANGED_FILES 명령 대신 test_all을 씀
    tier = {"lint": "l", "test": "x related $CHANGED_FILES", "test_all": "x run"}
    assert compose.commands_for(tier, changed=True) == [("lint", "l"), ("test", "x related $CHANGED_FILES")]
    assert compose.commands_for(tier, changed=False) == [("lint", "l"), ("test", "x run")]
    # test_all이 없으면 원래 명령(빈 변수로 확장) 그대로
    assert compose.commands_for({"test": "pytest $CHANGED_TESTS"}, changed=False) == [("test", "pytest $CHANGED_TESTS")]


def test_verification_defaults_match_spec(factory_sample):
    # 목적: verification 기본값이 결정 D2~D12·OQ6과 일치
    v = compose.VERIFICATION_DEFAULTS
    assert v["check_first"] == "required" and v["red_check"] is True
    assert v["flaky"] == {"reruns": 1, "action": "quarantine"}
    assert v["fast_budget_sec"] == 60 and v["fast_budget_alert_after"] == 2
    assert v["lessons"] == "required" and v["differential"] == "auto" and v["property"] == "suggest"
    assert v["evidence_doc"] is True


def test_semantics_require_fast_and_fast_test(factory_sample):
    # 목적: fast가 비면 DoD 위반, check_first=required인데 fast.test가 없으면 check를 실행할 수 없어 오류
    cfg = copy.deepcopy(factory_sample)
    cfg["units"][0]["verify"] = {"fast": {}, "gate": {"build": "b"}}
    with pytest.raises(BootstrapError, match="fast"):
        compose.validate_semantics(cfg)
    cfg = copy.deepcopy(factory_sample)
    cfg["units"][0]["verify"] = {"fast": {"lint": "l"}, "gate": {}}
    with pytest.raises(BootstrapError, match="check를 실행할 테스트"):
        compose.validate_semantics(cfg)
    cfg["verification"]["check_first"] = "advisory"
    assert compose.validate_semantics(cfg) == []


@pytest.mark.parametrize("mutate", [
    lambda c: c["units"][0]["verify"]["fast"].update({"Bad Name": "x"}),
    lambda c: c["verification"]["flaky"].update({"action": "retry"}),
    lambda c: c["units"][0].update({"verify": {"build": "b"}}),            # 평면 형식은 출력 스키마에서 거부
    lambda c: c["units"][0].update({"run": {"health": "curl x"}}),          # run.start 필수
])
def test_schema_rejects(factory_sample, mutate):
    # 목적: cmdMap 키 패턴·flaky.action enum·평면 verify·run 필수 키 위반을 스키마가 거부
    cfg = copy.deepcopy(factory_sample)
    mutate(cfg)
    with pytest.raises(BootstrapError):
        validate(cfg, "factory")


def test_sample_has_tests_and_run_slot(factory_sample):
    # 목적: 샘플이 tests.globs와 run(null 허용) 자리를 갖고 스키마를 통과
    validate(factory_sample, "factory")
    assert factory_sample["units"][0]["tests"]["globs"]
    assert factory_sample["units"][0]["run"] is None
