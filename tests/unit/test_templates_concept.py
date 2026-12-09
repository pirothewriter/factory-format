"""재정립 Task 2.3: 생성물이 V0~V4·검증/판정/리뷰 분리·강도·작성자 분리·모델 판정 권한을 담는다."""
import pytest

from conftest import sample_analysis
from factory_bootstrap import check, render


@pytest.fixture
def out(tmp_path, factory_sample):
    o = tmp_path / "f"
    render.render_tree(factory_sample, o, str(o), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    return o


def test_verification_rule_replaces_cascade(out):
    # 목적: judge-cascade 대신 verification rule(V0~V4·S0~S4·용어), 참조가 남지 않음
    assert not (out / ".claude/rules/judge-cascade.md").exists()
    s = (out / ".claude/rules/verification.md").read_text()
    for x in ("V0", "V1", "V2", "V3", "V4", "S0", "S4", "검증", "판정", "리뷰", "L0'"):
        assert x in s, x
    left = [p for p in out.rglob("*") if p.is_file() and p.suffix in (".md", ".toml") and "judge-cascade" in p.read_text()]
    assert left == []
    assert check.find_placeholders(out) == []


def test_verify_skill_without_l1_and_strength(out):
    # 목적: L1 단계 없이 L0' → L2 → L3, 범위 이탈·n/a는 L2_REQUIRED로, 강도 escalate(LIT·HUMAN) 처리가 있음
    s = (out / ".claude/skills/verify/SKILL.md").read_text()
    assert "## 3. L2" in s and "## 4. L3" in s and "L1" not in s and "bin/judge" not in s
    assert "L2_REQUIRED: scope-drift" in s and "L2_REQUIRED: task-done" in s and "L3_REQUIRED" in s
    assert "LIT: strength" in s and "HUMAN_REQUIRED: strength" in s and "mergeable" in s


def test_execute_two_stage_dispatch(out):
    # 목적: check 작성자 지정 task는 qa-engineer가 check를 쓰고(--by qa-engineer) engineer가 구현(check 수정 금지)
    s = (out / ".claude/skills/execute/SKILL.md").read_text()
    assert "--by qa-engineer" in s and "Check Author" in s and "--by <role>" in s
    c = (out / "doc/dispatch-contract.md").read_text()
    assert "## check 작성 dispatch" in c
    eng = (out / ".claude/agents/api-engineer.md").read_text()
    assert "받은 check" in eng
    rv = (out / ".claude/agents/reviewer.md").read_text()
    assert "강도" in rv and "실제 경계" in rv


def test_decompose_fields(out):
    # 목적: decompose가 Strength·Gates·Check Author 필드와 기준, 상태 머신 model check 제안을 지시
    s = (out / ".claude/skills/plan-decompose/SKILL.md").read_text()
    for x in ("**Strength:**", "**Gates:**", "**Check Author:**", "model:", "S3"):
        assert x in s, x
