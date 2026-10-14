"""Task 3.1: property 테스트 제안 — decompose 지시가 감지된 도구·verification.property 설정에 따라 달라진다."""
import copy

import pytest

from conftest import sample_analysis
from factory_bootstrap import check, render


def render_decompose(tmp_path, cfg):
    out = tmp_path / "f"
    render.render_tree(cfg, out, str(out), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    return out, (out / ".claude/skills/plan-decompose/SKILL.md").read_text()


def test_tool_present_and_absent(tmp_path, factory_sample):
    # 목적: 도구가 있는 unit은 그 도구로 쓰라고, 없는 unit은 개발 의존성 추가 선행 task를 제안하라고 지시
    out, s = render_decompose(tmp_path, factory_sample)  # api: fast-check, web: 없음
    assert "**Property:**" in s and "round-trip" in s and "idempotency" in s
    assert "api: `fast-check`" in s
    assert "web" in s and "fast-check" in s.split("도구가 없는 unit")[1][:400]
    assert check.find_placeholders(out) == []


def test_required_risk_mode(tmp_path, factory_sample):
    # 목적: property=required_risk면 risk_paths 계산 로직 task에 property check가 필수라고 지시
    cfg = copy.deepcopy(factory_sample)
    cfg["verification"]["property"] = "required_risk"
    _, s = render_decompose(tmp_path, cfg)
    assert "property check가 **반드시**" in s.split("### Property")[1]


def test_off_mode_has_no_property_section(tmp_path, factory_sample):
    # 목적: property=off면 property 절을 렌더하지 않음
    cfg = copy.deepcopy(factory_sample)
    cfg["verification"]["property"] = "off"
    _, s = render_decompose(tmp_path, cfg)
    assert "### Property" not in s and "**Property:**" not in s


def test_shrunk_case_contract(tmp_path, factory_sample):
    # 목적: engineer 정의와 dispatch 계약에 '최소 실패 사례를 예시 회귀 테스트로 저장' 지시
    out, _ = render_decompose(tmp_path, factory_sample)
    assert "최소 실패 사례" in (out / ".claude/agents/api-engineer.md").read_text()
    assert "최소 실패 사례" in (out / "doc/dispatch-contract.md").read_text()
