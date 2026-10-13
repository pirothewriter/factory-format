"""실제 templates/factory 렌더 결과 검증 (Task 2.7 Claude 하네스)."""
import json
import re

import pytest
import yaml

from conftest import sample_analysis
from factory_bootstrap import render


@pytest.fixture
def rendered(tmp_path, factory_sample):
    out = tmp_path / "f"
    analyses = {"api": sample_analysis(), "web": {**sample_analysis(), "unit": "web", "path": "/abs/path/acme-web"}}
    render.render_tree(factory_sample, out, str(tmp_path / "f"), "r1", analyses=analyses)
    return out, factory_sample


def frontmatter(path):
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, f"frontmatter 없음: {path}"
    return yaml.safe_load(m.group(1)), text


def test_roster_table_matches_agent_files(rendered):
    # 목적: CLAUDE.md roster 표와 .claude/agents 파일 목록이 일치(dispatch 대상 누락·잉여 방지)
    out, cfg = rendered
    agents = {p.stem for p in (out / ".claude/agents").glob("*.md")}
    roles = {r["role"] for r in cfg["roster"]}
    assert agents == roles
    claude_md = (out / "CLAUDE.md").read_text()
    table_roles = set(re.findall(r"^\| ([a-z0-9-]+) \| (?:engineer|explorer|qa|reviewer|senior-reviewer|doc-writer|other) \|",
                                 claude_md, re.M))
    assert table_roles == roles


def test_agent_frontmatter_has_model_and_effort(rendered):
    # 목적: 모든 agent가 frontmatter로 모델·effort를 가지며 pins로 전체 ID가 해석됨(#11)
    out, cfg = rendered
    for p in (out / ".claude/agents").glob("*.md"):
        fm, _ = frontmatter(p)
        assert fm["name"] == p.stem
        assert fm["model"].startswith("claude-") and fm["effort"] in ("low", "medium", "high")
        assert fm["description"] and "사용" in fm["description"]
    fm, body = frontmatter(out / ".claude/agents/senior-reviewer.md")
    assert fm["model"] == "claude-opus-5-5" and "보고 형식" in body
    fm, body = frontmatter(out / ".claude/agents/api-engineer.md")
    assert "pnpm tsc --noEmit" in body and "src/payments/**" in body and "Edit" in fm["tools"]
    fm, _ = frontmatter(out / ".claude/agents/explorer.md")
    assert "Edit" not in fm["tools"] and "Write" not in fm["tools"]


def test_settings_json_valid_without_hooks_or_deny(rendered):
    # 목적: settings.json이 유효 JSON이고, 지시문 위주 정책(#15)대로 hooks·deny가 기본 없음
    out, cfg = rendered
    s = json.loads((out / ".claude/settings.json").read_text())
    assert s["model"] == "opusplan"
    assert s["env"]["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "claude-opus-5-5"
    assert "hooks" not in s and "deny" not in s["permissions"]
    assert "Bash(pnpm tsc --noEmit:*)" in s["permissions"]["allow"]
    assert "Bash(gh pr create --draft:*)" in s["permissions"]["allow"]
    assert not any("push --force" in a or a == "Bash(git:*)" for a in s["permissions"]["allow"])
    assert s["permissions"]["additionalDirectories"] == ["/abs/path/acme-api", "/abs/path/acme-web"]


def test_git_workflow_has_gates_and_draft_exception(rendered):
    # 목적: 🚧 gate 단일 출처에 공통·도메인 gate와 draft PR 예외(#19)가 명시
    out, cfg = rendered
    gw = (out / ".claude/rules/git-workflow.md").read_text()
    assert "gh pr create --draft" in gw and "**만**" in gw
    for g in cfg["gates"]:
        assert g["title"] in gw
    assert "(도메인)" in gw


def test_judge_cascade_reflects_config(rendered):
    # 목적: cascade 규칙에 임계값·escalation 횟수·provider가 factory.yaml 값으로 들어감
    out, cfg = rendered
    jc = (out / ".claude/rules/judge-cascade.md").read_text()
    assert "P ≥ 0.8" in jc and "실패 2회" in jc and "실패 3회" in jc
    assert "openrouter" in jc and "bin/xreview" in jc  # codex on


def test_domain_rule_and_notices(rendered):
    # 목적: 채택된 도메인 rule이 파일로 생성되고 CLAUDE.md 트리거에 연결, MIT 고지 포함
    out, cfg = rendered
    assert (out / ".claude/rules/domain-payments-safety.md").read_text().count("정수") == 1
    assert "domain-payments-safety.md" in (out / "CLAUDE.md").read_text()
    notices = (out / "THIRD_PARTY_NOTICES.md").read_text()
    assert "Copyright (c) 2025 Kenneth Priester" in notices and "MIT License" in notices


def test_architecture_uses_analysis(rendered):
    # 목적: architecture 문서가 분석 결과(레이어·경계·risk_paths 근거)를 담음
    out, _ = rendered
    arch = (out / "doc/architecture.md").read_text()
    assert "src/routes" in arch and "src/routes → src/services" in arch and "인증" in arch


def test_no_placeholders_left(rendered):
    # 목적: 렌더 결과에 Jinja 잔재나 __PLACEHOLDER__가 없음
    out, _ = rendered
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".json", ".yaml"):
            t = p.read_text()
            assert "{{" not in t and "{%" not in t, p
            assert not re.search(r"__[A-Z][A-Z0-9_]*__", t), p


def test_codex_off_still_renders(tmp_path, factory_sample):
    # 목적: codex off·분석 없음(전부 실패)에서도 렌더가 깨지지 않음
    factory_sample["harness"]["codex"] = False
    factory_sample["rules"] = []
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    jc = (out / ".claude/rules/judge-cascade.md").read_text()
    assert "bin/xreview" not in jc
    assert "계약 지점이 없습니다" in (out / "doc/architecture.md").read_text()
