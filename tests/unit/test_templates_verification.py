"""Task 2.7: 생성물 skill·rule·문서가 증거 기반 검증 루프(check-first·L0'·flaky·gate·리뷰 계약)를 담는다."""
import json
import re

import pytest

from conftest import sample_analysis
from factory_bootstrap import check, render


@pytest.fixture
def rendered(tmp_path, factory_sample):
    out = tmp_path / "f"
    analyses = {"api": sample_analysis(), "web": {**sample_analysis(), "unit": "web", "path": "/abs/path/acme-web"}}
    render.render_tree(factory_sample, out, str(out), "r1", analyses=analyses)
    return out, factory_sample


def positions(text, needles):
    return [text.index(n) for n in needles]


def test_verify_skill_cascade_order_and_branches(rendered):
    # 목적: verify skill이 L0 → L0' → L1 → L2 → L3 순서와 각 도구의 종료 코드 분기(0/1/3/5)를 모두 담음
    out, _ = rendered
    s = (out / ".claude/skills/verify/SKILL.md").read_text()
    body = s[s.index("## 1. L0"):]  # frontmatter description의 언급은 제외하고 본문 절 순서만 본다
    p = positions(body, ["--red-check", "## 2. L0'", "criteria-coverage.md", "## 4. L2", "## 5. L3"])
    assert p == sorted(p)
    for marker in ("| 5 | flaky → 6", "L2_REQUIRED: reviewer-q1", "quarantine add", "propose-skip", "BUDGET_ALERT",
                   "bin/evidence render", "engineer의 보고 서술은 넣지 않는다"):
        assert marker in s, marker
    assert "task-done.md --state <state.json>     # n/a task만" in s


def test_execute_has_check_first_and_gate(rendered):
    # 목적: execute가 증거 초기화·check-first 순서·unit별 gate를 지시
    out, cfg = rendered
    s = (out / ".claude/skills/execute/SKILL.md").read_text()
    assert "bin/evidence init" in s and "--expect red" in s and "--tier gate" in s
    assert cfg["units"][0]["verify"]["gate"]["build"] in s


def test_pr_requires_gate_evidence_and_body(rendered):
    # 목적: pr이 gate 증거(head 일치)·open 격리 확인 후에만 PR을 만들고 본문에 증거 요약을 넣음
    out, _ = rendered
    s = (out / ".claude/skills/pr/SKILL.md").read_text()
    assert "-gate.json" in s and "head_sha" in s and "PR을 만들지 않는다" in s and "--pr-body" in s


def test_decompose_and_contract_and_agents(rendered):
    # 목적: decompose의 Check 형식, dispatch 계약의 리뷰 절, reviewer 정의의 질문 3개, engineer의 check-first
    out, _ = rendered
    d = (out / ".claude/skills/plan-decompose/SKILL.md").read_text()
    assert "**Check:**" in d and "**Criteria→Check:**" in d and "n/a — 사유" in d
    c = (out / "doc/dispatch-contract.md").read_text()
    assert "## 리뷰 dispatch" in c and "그럴듯하지만 틀린 구현" in c and "--brief" in c
    rv = (out / ".claude/agents/reviewer.md").read_text()
    assert "질문 1(구별하지 못하는 변형)" in rv and "설명을 요구하지 않는다" in rv
    # /cr과 같은 지적 원칙(의도 먼저·diff 밖 확인·not-to-flag는 P0 제외)을 리뷰어도 따름
    assert '"지적 원칙"' in rv and "cr-not-to-flag.md" in rv and "두면 생기는 일" in rv
    rubric = (out / "doc/rubrics/review.md").read_text()
    assert "## 지적 원칙" in rubric and "P0(틀린 동작" in rubric
    eng = (out / ".claude/agents/api-engineer.md").read_text()
    assert "--expect red" in eng and "재시도로 통과시키지" in eng


def test_cascade_rule_reflects_verification(rendered):
    # 목적: verification rule이 L0'와 재실행 금지, verification 설정값(예산·연속 횟수)을 반영
    out, cfg = rendered
    s = (out / ".claude/rules/verification.md").read_text()
    assert "| L0' |" in s and "재실행으로 통과시키지 않습니다" in s
    assert f"{cfg['verification']['fast_budget_sec']}초" in s and f"{cfg['verification']['fast_budget_alert_after']}회" in s


def test_settings_allow_new_bins_only(rendered):
    # 목적: settings 허용에 bin/verify·bin/evidence가 들어가고 그 밖에 넓은 권한이 새로 생기지 않음
    out, _ = rendered
    allow = json.loads((out / ".claude/settings.json").read_text())["permissions"]["allow"]
    assert "Bash(bin/verify:*)" in allow and "Bash(bin/evidence:*)" in allow
    assert not any(a in allow for a in ("Bash(*)", "Bash(git:*)", "Bash(sh:*)", "Bash(bash:*)"))


def test_new_docs_and_no_placeholders(rendered):
    # 목적: testing 표준·격리 문서가 생기고 렌더 결과에 placeholder가 없음
    out, _ = rendered
    assert (out / "doc/standards/testing.md").is_file() and (out / "doc/quarantine.md").is_file()
    assert check.find_placeholders(out) == []


def test_loop_dedup_wording(rendered):
    # 목적: 작업 순서 중복 정리(20261202) — L0 재사용, 리뷰 확정 시 L1 생략, red zone은 L2 없이 L3,
    #       intake 조사 재사용, 결정을 받았으면 spec 승인 생략, 03-tasks.html은 배치 단위
    out, _ = rendered
    verify = (out / ".claude/skills/verify/SKILL.md").read_text()
    assert "--red-check --reuse" in verify and "**L1 없이** 4" in verify and "**L2 없이** 5" in verify
    rule = (out / ".claude/rules/verification.md").read_text()
    assert "--red-check --reuse" in rule and "**L1을 건너뜁니다**" in rule and "**red zone 변경**(L2 대신)" in rule
    agent = (out / ".claude/agents/api-engineer.md").read_text()
    assert "마지막 실행에는 `--red-check`" in agent
    assert "intake 재사용" in (out / ".claude/skills/plan-brainstorm/SKILL.md").read_text()
    assert "이 단계를 건너뛰고" in (out / ".claude/skills/plan/SKILL.md").read_text()
    assert "skipped-decided" in (out / ".claude/skills/plan-spec/SKILL.md").read_text()
    ex = (out / ".claude/skills/execute/SKILL.md").read_text()
    assert "**배치가 끝날 때**" in ex and "갱신할 때마다 `bin/console" not in ex
