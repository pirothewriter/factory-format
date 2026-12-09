"""schemas/*.json 계약 테스트: 스키마 자체 유효성 + 스키마별 유효/무효 샘플."""
import json

import jsonschema
import pytest

from conftest import (ROOT, sample_analysis, sample_console, sample_manifest, sample_proposal,
                      sample_result, sample_verdict)
from factory_bootstrap.common import BootstrapError, validate

NAMES = ["manifest", "analysis", "proposal", "decisions", "factory", "verdict"]


@pytest.mark.parametrize("name", NAMES)
def test_schema_is_valid_draft2020(name):
    # 목적: 스키마 파일 자체가 깨지면 모든 단계가 무의미해지므로 먼저 보장
    schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)


VALID = {
    "manifest": sample_manifest,
    "analysis": sample_analysis,
    "proposal": sample_proposal,
    "verdict": sample_verdict,
}


@pytest.mark.parametrize("name", list(VALID))
def test_valid_samples_pass(name):
    # 목적: 단계 간 계약의 정상 형태가 실제로 통과하는지 확인
    validate(VALID[name](), name)


def test_decisions_accepts_console_and_result():
    # 목적: decisions 스키마는 콘솔 입력 데이터와 결정 결과 두 형태를 모두 받아야 함
    validate(sample_console(), "decisions")
    validate(sample_result(), "decisions")


def test_factory_sample_passes(factory_sample):
    # 목적: 사양서 §5 예시(factory.yaml)가 스키마와 일치하는지 — 사양-구현 불일치 조기 발견
    validate(factory_sample, "factory")


@pytest.mark.parametrize("name,mutate", [
    ("manifest", lambda d: d["targets"][0]["stacks"][0].update(lang="rust")),
    ("analysis", lambda d: d.pop("verify")),
    ("proposal", lambda d: d.update(risk_level="extreme")),
    ("verdict", lambda d: d.update(p=1.5)),
    ("decisions", lambda d: d.update(mode="vote")),
])
def test_invalid_samples_fail(name, mutate):
    # 목적: 대표적인 계약 위반이 조용히 통과하지 않고 위치가 담긴 오류로 드러나는지 확인
    data = {"manifest": sample_manifest, "analysis": sample_analysis, "proposal": sample_proposal,
            "verdict": sample_verdict, "decisions": sample_console}[name]()
    mutate(data)
    with pytest.raises(BootstrapError, match="스키마 검증 실패"):
        validate(data, name)


def test_factory_rejects_unknown_top_level_key(factory_sample):
    # 목적: factory.yaml 오타 키(예: modles)가 무시되지 않고 거부되는지
    factory_sample["modles"] = {}
    with pytest.raises(BootstrapError):
        validate(factory_sample, "factory")


def test_verdict_llm_subschema():
    # 목적: LLM용 판정 서브스키마를 별도로 꺼내 검증할 수 있는지(bin/xreview가 사용)
    validate({"answer": "yes", "confidence": 0.7, "reasons": []}, "verdict", defs="verdict_llm")
    with pytest.raises(BootstrapError):
        validate({"answer": "yes"}, "verdict", defs="verdict_llm")
