"""실제 templates/factory 렌더 결과 검증 (Task 2.7 Claude 하네스)."""
import json
import re

import yaml

from factory_bootstrap import render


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


def test_settings_json_gate_guard_and_deny(rendered):
    # 목적: settings.json이 유효 JSON이고, 🚧 gate를 hook(gate-guard)·deny로 기계적으로 강제(하네스 보강 1.2 — #15 지시문 위주 정책 대체)
    out, cfg = rendered
    s = json.loads((out / ".claude/settings.json").read_text())
    assert s["model"] == "opusplan"
    assert s["env"]["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "claude-opus-5-5"
    pre = s["hooks"]["PreToolUse"][0]
    assert pre["matcher"] == "Bash|Edit|Write|MultiEdit|NotebookEdit"
    assert pre["hooks"][0]["command"] == '"$CLAUDE_PROJECT_DIR"/bin/gate-guard'
    stop = s["hooks"]["SubagentStop"][0]["hooks"][0]  # 장부 hook — 항상 켬, 동기(판정이 lead보다 먼저 기록되도록)
    assert stop["command"] == '"$CLAUDE_PROJECT_DIR"/bin/run-log subagent_stop -' and "async" not in stop
    deny = s["permissions"]["deny"]
    assert {"Bash(git push:*)", "Bash(gh pr merge:*)", "Read(./**/.env)"} <= set(deny)
    assert "Read(//abs/path/acme-api/**/.env)" in deny
    assert (out / "bin/gate-guard").is_file()
    assert "Bash(pnpm tsc --noEmit:*)" in s["permissions"]["allow"]
    assert "Bash(gh pr create --draft:*)" in s["permissions"]["allow"]
    allow = s["permissions"]["allow"]
    # 리뷰 #1: 모든 git 하위 명령을 여는 규칙·직접 push·브랜치 삭제 허용이 없어야 함
    assert not any(a in ("Bash(git:*)", "Bash(git -C:*)", "Bash(git branch:*)") or "git push" in a for a in allow)
    assert "additionalDirectories" not in s["permissions"]  # 대상 레포는 쓰기 영역이 아님
    assert "Read(//abs/path/acme-api/**)" in allow and "Read(//abs/path/acme-web/**)" in allow
    assert not any(a.startswith(("Edit(", "Write(")) and "/abs/path" in a for a in allow)


def test_single_word_verify_and_pr_off(tmp_path, factory_sample):
    # 목적: 한 단어 verify 명령은 접두 허용하지 않고, pr.auto_create=off면 gh pr 허용도 없음(리뷰 #1)
    factory_sample["units"][0]["verify"] = {"fast": {"lint": "make lint", "test": "pnpm vitest related $CHANGED_FILES --run"},
                                            "gate": {"test": "make"}}
    factory_sample["pr"]["auto_create"] = "off"
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    allow = json.loads((out / ".claude/settings.json").read_text())["permissions"]["allow"]
    assert "Bash(make:*)" not in allow and "Bash(make lint:*)" in allow
    # 런타임 변수가 든 명령은 변수 앞까지만 접두 허용(변수 자체를 허용 규칙에 넣지 않는다)
    assert "Bash(pnpm vitest related:*)" in allow and not any("$CHANGED" in a for a in allow)
    assert not any(a.startswith("Bash(gh pr") for a in allow)


def test_git_workflow_has_gates_and_draft_exception(rendered):
    # 목적: 🚧 gate 단일 출처에 공통·도메인 gate와 draft PR 예외(#19)가 명시
    out, cfg = rendered
    gw = (out / ".claude/rules/git-workflow.md").read_text()
    assert "gh pr create --draft" in gw and "**만**" in gw
    for g in cfg["gates"]:
        assert g["title"] in gw
    assert "(도메인)" in gw


def test_cascade_reflects_config(rendered):
    # 목적: cascade 규칙에 escalation 횟수(verification.escalation)가 들어가고 L1 judge 단계가 없음
    out, cfg = rendered
    jc = (out / ".claude/rules/verification.md").read_text()
    assert "실패 2회" in jc and "실패 3회" in jc and "bin/xreview" in jc  # codex on
    assert "bin/judge" not in jc and "| L1 |" not in jc and "scope-drift" in jc


def test_no_judge_left_in_rendered_factory(rendered):
    # 목적: L1 judge 삭제(개편 Phase 2.2) — 생성물 어디에도 bin/judge·prompts/judge·evals/judge·Jev가 남지 않음
    out, _ = rendered
    assert not (out / "bin/judge").exists() and not (out / "bin/judge-eval").exists()
    assert not (out / "prompts").exists() and not (out / "evals").exists()
    left = [p.relative_to(out).as_posix() for p in out.rglob("*")
            if p.is_file() and ".factory" not in p.parts and p.suffix in ("", ".md", ".json", ".yaml", ".toml")
            and any(w in p.read_text(encoding="utf-8", errors="ignore") for w in ("bin/judge", "prompts/judge", "judge_eval", "Jev"))]
    assert left == []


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
    jc = (out / ".claude/rules/verification.md").read_text()
    assert "bin/xreview" not in jc
    assert "계약 지점이 없습니다" in (out / "doc/architecture.md").read_text()


def test_core_skills_render_with_modes(tmp_path, factory_sample):
    # 목적: plan/execute/verify/status skill이 생성되고 loop 모드(lit/dark)·escalation 값이 반영
    out = tmp_path / "f"
    factory_sample["loops"]["execute"]["mode"] = "lit"
    factory_sample["loops"]["verify"]["mode"] = "dark"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    for name in ("plan", "execute", "verify", "status"):
        fm, body = frontmatter(out / f".claude/skills/{name}/SKILL.md")
        assert fm["name"] == name and fm["description"]
    _, ex = frontmatter(out / ".claude/skills/execute/SKILL.md")
    assert "**lit**" in ex and "먼저 사용자 확인" in ex and "api-engineer→api" in ex and "bin/wt create" in ex
    _, ve = frontmatter(out / ".claude/skills/verify/SKILL.md")
    assert "**dark**" in ve and "**2**" in ve and "**3 이상**" in ve and "`pnpm tsc --noEmit`" in ve
    _, pl = frontmatter(out / ".claude/skills/plan/SKILL.md")
    assert "execute loop는 **lit**" in pl


def test_all_skills_have_valid_frontmatter(rendered):
    # 목적: 이식·작성한 모든 skill이 렌더 후 유효한 frontmatter를 갖고, claudeflow 파생본엔 출처 주석이 있음
    out, _ = rendered
    expected = {"plan", "plan-brainstorm", "plan-clarify", "plan-spec", "plan-decompose", "plan-refine",
                "spec-create", "spec-validate", "doc-update", "execute", "verify", "status", "cr"}
    found = {p.parent.name for p in (out / ".claude/skills").glob("*/SKILL.md")}
    assert expected <= found
    for name in found:
        fm, body = frontmatter(out / f".claude/skills/{name}/SKILL.md")
        assert fm["name"] == name and fm["description"]
        if name.startswith(("plan-", "spec-")) or name in ("doc-update", "execute"):
            assert "claudeflow" in body and "MIT" in body


def test_codex_dual_harness_same_source(rendered):
    # 목적: codex on이면 AGENTS.md·.codex/agents/*.toml·.agents/skills가 같은 출처로 생성되고 TOML이 유효(Task 3.2)
    from factory_bootstrap.detectors import tomllib
    out, cfg = rendered
    agents_md = (out / "AGENTS.md").read_text()
    assert "(Codex)" in agents_md and ".codex/agents/<역할>.toml" in agents_md and "`intake` skill" in agents_md
    assert "## 역할 (roster)" in agents_md and "{{" not in agents_md
    tomls = {p.stem: tomllib.loads(p.read_text()) for p in (out / ".codex/agents").glob("*.toml")}
    assert set(tomls) == {r["role"] for r in cfg["roster"]}
    for role, t in tomls.items():
        _, md_text = frontmatter(out / f".claude/agents/{role}.md")
        md_body = md_text.split("\n---\n", 1)[1]
        assert t["name"] == role and t["developer_instructions"].strip() == md_body.strip()
    assert tomls["reviewer"]["sandbox_mode"] == "read-only" and "sandbox_mode" not in tomls["api-engineer"]
    assert "model" not in tomls["api-engineer"]  # codex_roles 비어 있으면 codex 기본 모델
    cfgt = tomllib.loads((out / ".codex/config.toml").read_text())
    assert cfgt["shell_environment_policy"]["inherit"] == "core"


def test_codex_role_model_override(tmp_path, factory_sample):
    # 목적: models.codex_roles 지정 시 해당 toml에만 model이 들어감
    from factory_bootstrap.detectors import tomllib
    factory_sample["models"]["codex_roles"] = {"reviewer": "gpt-5.5"}
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    assert tomllib.loads((out / ".codex/agents/reviewer.toml").read_text())["model"] == "gpt-5.5"


def test_stage_mirrors_skills_for_codex(tmp_path, factory_sample, monkeypatch):
    # 목적: Codex용 .agents/skills가 .claude/skills를 미러하고 에이전트·skill 경로를 바꿈
    import json as _json
    wd = tmp_path / "work" / "r1"
    wd.mkdir(parents=True)
    (wd / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    (wd / "intake.json").write_text(_json.dumps({"factory_path": str(tmp_path / "f")}))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    st = render.stage("r1")
    claude_skills = {p.relative_to(st / ".claude/skills") for p in (st / ".claude/skills").rglob("SKILL.md")}
    agent_skills = {p.relative_to(st / ".agents/skills") for p in (st / ".agents/skills").rglob("SKILL.md")}
    assert claude_skills == agent_skills and claude_skills
    mirrored = "\n".join(p.read_text() for p in (st / ".agents/skills").rglob("SKILL.md"))
    assert ".claude/agents/" not in mirrored and ".claude/skills/" not in mirrored
    assert not (st / "_macros").exists()


def test_p2_loop_skills_render(tmp_path, factory_sample):
    # 목적: intake·pr·nightly-maintenance·ci-triage skill이 생성되고 모드·비활성 표시·draft 정책이 반영(Task 3.3)
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    _, intake = frontmatter(out / ".claude/skills/intake/SKILL.md")
    assert "**dark**" in intake and "bin/judge" not in intake and "src/payments/**" in intake
    _, pr = frontmatter(out / ".claude/skills/pr/SKILL.md")
    assert "bin/wt push" in pr and "--draft" in pr and "꺼져 있다" not in pr
    assert "gh pr merge" in pr  # '하지 않는 것'에 명시
    for name in ("nightly-maintenance", "ci-triage"):  # 개편 6: 비활성 loop skill은 생성하지 않음
        assert not (out / f".claude/skills/{name}").exists(), name
    import copy

    base = copy.deepcopy(factory_sample)  # 새 기본값(opt-in 모두 끔)
    base["loops"]["docs-sync"]["enabled"] = False
    base["verification"]["differential"] = "off"
    base["models"]["wrappers"] = {}
    out0 = tmp_path / "default"
    render.render_tree(base, out0, str(out0), "r1", analyses={})
    for name in ("doc-update", "differential", "app-drive"):
        assert not (out0 / f".claude/skills/{name}").exists(), name
    assert not (out0 / "bin/xreview").exists() and "bin/xreview" not in (out0 / ".claude/settings.json").read_text()
    assert "/doc-update" not in (out0 / ".claude/skills/feedback-resolve/SKILL.md").read_text()
    assert "[docs-sync]" not in (out0 / ".claude/rules/loops.md").read_text()
    factory_sample["pr"]["auto_create"] = "off"
    factory_sample["loops"]["ci-triage"]["enabled"] = True
    out2 = tmp_path / "g"
    render.render_tree(factory_sample, out2, str(out2), "r1", analyses={})
    assert "꺼져 있다" in (out2 / ".claude/skills/pr/SKILL.md").read_text()
    assert "⏸" not in (out2 / ".claude/skills/ci-triage/SKILL.md").read_text()
    assert not (out2 / ".claude/skills/nightly-maintenance").exists()


def test_optin_matrix(tmp_path, factory_sample):
    # 목적: opt-in 장치는 켠 조건마다 렌더된다(개편 Phase 6)
    import copy

    cases = [
        ("docs-sync", lambda c: c["loops"]["docs-sync"].update(enabled=True), [".claude/skills/doc-update/SKILL.md"]),
        ("differential", lambda c: c["verification"].update(differential="auto"), [".claude/skills/differential/SKILL.md"]),
        ("xreview", lambda c: c["models"]["wrappers"].update(xreview={"provider": "codex", "threshold": 0.8}),
         ["bin/xreview", "schemas/verdict.schema.json"]),
        ("nightly", lambda c: c["loops"]["nightly-maintenance"].update(enabled=True), [".claude/skills/nightly-maintenance/SKILL.md"]),
        ("app-drive", lambda c: c["units"][0].update(run={"start": "npm run dev", "health": "curl -fsS localhost:5173"}),
         [".claude/skills/app-drive/SKILL.md"]),
    ]
    for name, on, files in cases:
        cfg = copy.deepcopy(factory_sample)
        on(cfg)
        out = tmp_path / name
        render.render_tree(cfg, out, str(out), "r1", analyses={})
        for f in files:
            assert (out / f).is_file(), (name, f)
    assert "Bash(bin/xreview:*)" in (tmp_path / "xreview/.claude/settings.json").read_text()
    assert "/doc-update" in (tmp_path / "docs-sync/.claude/skills/feedback-resolve/SKILL.md").read_text()


def test_option_rendering_on_off(tmp_path, factory_sample):
    # 목적: agent-teams·mcp·artifacts 옵션이 켜고 끌 때 정확히 생성/생략(Task 3.7)
    out = tmp_path / "off"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={})
    s = json.loads((out / ".claude/settings.json").read_text())
    assert set(s["hooks"]) == {"PreToolUse", "SubagentStop"} and "teammateMode" not in s and "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS" not in s["env"]
    assert json.loads((out / ".mcp.json.example").read_text())["mcpServers"] == {}
    assert "claude.ai Artifact" not in (out / "CLAUDE.md").read_text()

    factory_sample["logging"]["hooks"] = True
    factory_sample["execution"]["unit"] = "agent-teams"
    factory_sample["mcp"]["optional"] = ["zent", "context7"]
    factory_sample["artifacts"]["publish_option"] = True
    on = tmp_path / "on"
    render.render_tree(factory_sample, on, str(on), "r1", analyses={})
    s = json.loads((on / ".claude/settings.json").read_text())
    assert s["teammateMode"] == "in-process" and s["env"]["CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"] == "1"
    mcp = json.loads((on / ".mcp.json.example").read_text())["mcpServers"]
    assert set(mcp) == {"zent", "context7"} and mcp["zent"]["env"]["ZENT_INDEX_ROOT"] == "/abs/path/acme-api"
    md = (on / "CLAUDE.md").read_text()
    assert "claude.ai Artifact" in md and "enabledMcpjsonServers" in md


def test_app_drive_when_unit_without_e2e_tool(tmp_path, factory_sample):
    # 목적: tests에 e2e_tool이 없는 unit이 섞여 있어도 app-drive when 조건이 StrictUndefined로 깨지지 않는다(이식 중 발견)
    import copy

    cfg = copy.deepcopy(factory_sample)
    cfg["units"][0]["run"] = {"start": "npm run dev", "health": "curl -fsS localhost:5173"}
    cfg["units"][0]["tests"] = {"globs": ["**/*.test.ts"]}
    out = tmp_path / "f"
    render.render_tree(cfg, out, str(out), "r1", analyses={})
    # E2E 도구가 없어도 run.start가 있으면 생성(브라우저로 조작하는 실사용 — lolesports 팩토리)
    assert "npm run dev" in (out / ".claude/skills/app-drive/SKILL.md").read_text()
    cfg["units"][0]["run"] = {"apply": "npm run apply:factory"}  # 반영 명령만 있으면 생성 안 함
    out2 = tmp_path / "g"
    render.render_tree(cfg, out2, str(out2), "r1", analyses={})
    assert not (out2 / ".claude/skills/app-drive").exists()
