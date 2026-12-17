"""compose: decisions 병합과 factory.yaml 의미 검증."""
import json

import pytest

from conftest import sample_analysis, sample_proposal
from factory_bootstrap import analyze, compose, decide
from factory_bootstrap.common import BootstrapError, validate

RUN = "r1"


def unit(uid):
    return {"id": uid, "path": f"/tmp/{uid}", "repo": f"/tmp/{uid}", "ci_commands": [],
            "stacks": [{"lang": "typescript", "pm": "pnpm", "manifest_file": "package.json", "scripts": {},
                        "verify_candidates": [{"kind": "test", "cmd": "pnpm run test", "source": "scripts", "priority": 2}]}]}


@pytest.fixture
def ctx():
    units = [unit("api"), unit("web")]
    p = sample_proposal()
    p["rules"] = [{"id": "money", "title": "정수 금액", "body_md": "- 금액은 정수"}]
    p["gates"] = [{"id": "pay", "title": "결제 변경", "trigger": "src/payments/**", "rationale": "금전"}]
    proposal = analyze.normalize_proposal(p, units, [])
    analyses = {"api": sample_analysis(), "web": {**sample_analysis(), "unit": "web", "path": "/tmp/web"}}
    env = {"tools": {"codex": False}}
    data, defaults = decide.build_console_data(RUN, proposal, units, analyses, env)
    def rec(it):
        vals = [o.get("value", o["label"]) for o in it["options"] if o.get("recommended")]
        return vals if it["type"] == "multi" else (vals[0] if vals else it["options"][0].get("value"))
    core = {it["id"]: {"value": rec(it)} for g in data["groups"] for it in g["items"] if it.get("core")}
    intake = {"name": "Acme", "slug": "acme", "purpose": "주문", "targets": [], "factory_path": "/tmp/f"}
    return dict(intake=intake, proposal=proposal, data=data, defaults=defaults, core=core, env=env,
                units=units, analyses=analyses)


def run_compose(ctx, **overrides):
    dec = {**ctx["core"], **overrides}
    final = decide.fill_defaults(ctx["data"], {"runId": RUN, "decided_at": "x", "decisions": dec}, ctx["defaults"])
    return compose.compose(ctx["intake"], ctx["proposal"], final, ctx["env"], ctx["units"], ctx["analyses"])


def test_composed_config_is_valid(ctx):
    # 목적: 정상 결정으로 만든 factory.yaml이 스키마와 의미 검증을 모두 통과
    cfg = run_compose(ctx)
    validate(cfg, "factory")
    assert compose.validate_semantics(cfg) == []
    assert [u["id"] for u in cfg["units"]] == ["api", "web"]
    assert cfg["units"][0]["verify"] == {"fast": {"test": "pnpm test"}, "gate": {"test": "pnpm test"}} and cfg["units"][0]["risk_paths"] == ["src/auth/**"]
    assert cfg["models"]["wrappers"] == {}  # 개편 6: xreview는 opt-in(+ codex 하네스)
    assert cfg["verification"]["differential"] == "off" and cfg["loops"]["docs-sync"]["enabled"] is False
    assert set(cfg["providers"]) == {"claude", "codex"} and "judge" not in cfg
    assert cfg["verification"]["escalation"] == {"l3_after_failures": 2, "human_after_failures": 3}
    assert cfg["models"]["roles"]["senior-reviewer"]["model"] == "opus"
    assert {g["source"] for g in cfg["gates"]} == {"common", "domain"}  # 도메인 초안 기본 채택
    assert cfg["rules"][0]["id"] == "money" and cfg["harness"]["codex"] is False
    assert cfg["logging"]["hooks"] is False and cfg["loops"]["plan"]["mode"] == "lit"


def test_custom_model_id_and_verify_text(ctx):
    # 목적: 직접 입력한 전체 모델 ID와 'kind: cmd; ...' verify가 반영되고 빈 문자열은 무시
    cfg = run_compose(ctx, **{
        "model.api-engineer": {"value": "sonnet", "custom": "claude-sonnet-5"},
        "verify.web": {"value": {"test": "pnpm test", "lint": ""}, "custom": "typecheck: pnpm tsc; lint: pnpm lint"},
    })
    assert cfg["models"]["roles"]["api-engineer"]["model"] == "claude-sonnet-5"
    assert cfg["units"][1]["verify"] == {"fast": {"lint": "pnpm lint", "typecheck": "pnpm tsc", "test": "pnpm test"},
                                         "gate": {"test": "pnpm test"}}


def test_non_claude_role_model_rejected(ctx):
    # 목적: subagent 역할에 gpt 같은 비-Claude 모델을 넣으면 이유와 함께 거부
    cfg = run_compose(ctx)
    cfg["models"]["roles"]["api-engineer"]["model"] = "gpt-5.5"
    with pytest.raises(BootstrapError, match="Claude 모델만"):
        compose.validate_semantics(cfg)


def test_undefined_provider_rejected(ctx):
    # 목적: wrappers가 정의되지 않은 provider를 참조하면 거부
    cfg = run_compose(ctx)
    cfg["models"]["wrappers"]["xreview"] = {"provider": "gemini", "threshold": 0.8}
    with pytest.raises(BootstrapError, match="providers에 정의되지 않았습니다"):
        compose.validate_semantics(cfg)


def test_escalation_order_rejected(ctx):
    # 목적: 사람 escalation 임계값이 L3 임계값보다 작거나 같으면 거부(verification.escalation)
    cfg = run_compose(ctx)
    cfg["verification"]["escalation"] = {"l3_after_failures": 3, "human_after_failures": 3}
    with pytest.raises(BootstrapError, match="human_after_failures"):
        compose.validate_semantics(cfg)


def test_plan_dark_warns_and_forces_lit(ctx):
    # 목적: plan/pr을 dark로 바꿔도 사람 승인 지점이 유지되도록 lit 강제 + 경고
    cfg = run_compose(ctx)
    cfg["loops"]["plan"]["mode"] = "dark"
    warnings = compose.validate_semantics(cfg)
    assert cfg["loops"]["plan"]["mode"] == "lit" and any("loops.plan" in w for w in warnings)


def test_unit_without_verify_rejected(ctx):
    # 목적: verify가 하나도 없는 unit은 DoD를 만족할 수 없으므로 compose 단계에서 거부
    cfg = run_compose(ctx)
    cfg["units"][0]["verify"] = {"fast": {}, "gate": {}}
    with pytest.raises(BootstrapError, match="최소 1개"):
        compose.validate_semantics(cfg)


def test_unit_and_roster_selection(ctx):
    # 목적: unit·역할 선택 해제가 roster.units와 models.roles에 반영
    cfg = run_compose(ctx, units={"value": ["api"]},
                      roster={"value": ["api-engineer", "reviewer", "explorer", "qa-engineer", "senior-reviewer", "doc-writer"]})
    assert [u["id"] for u in cfg["units"]] == ["api"]
    assert "web-engineer" not in cfg["models"]["roles"]
    assert all(r["units"] == ["api"] for r in cfg["roster"])


def test_engineer_and_qa_always_get_bash(ctx):
    # 목적: 분석이 문서 전용 레포로 보고 engineer 도구에서 Bash를 빼도, bin/verify를 돌릴 수 있게 다시 넣는다
    for r in ctx["proposal"]["roster"]:
        if r["kind"] in ("engineer", "qa"):
            r["tools"] = [t for t in r["tools"] if t != "Bash"]
    cfg = run_compose(ctx)
    for r in cfg["roster"]:
        assert ("Bash" in r["tools"]) == (r["kind"] in ("engineer", "qa", "reviewer", "senior-reviewer")), r


def test_parse_verify_text():
    # 목적: 사람이 콘솔에 자유 입력한 verify 문자열 해석 규칙
    assert compose.parse_verify_text("test: a; lint = b\ntypecheck:c") == {"test": "a", "lint": "b", "typecheck": "c"}
    assert compose.parse_verify_text("make check") == {"test": "make check"}


def test_sample_factory_yaml_semantics(factory_sample):
    # 목적: 사양서 §5 샘플이 의미 검증도 통과(문서-구현 정합성)
    assert compose.validate_semantics(factory_sample) == []


def test_main_writes_yaml_with_header(ctx, tmp_path, monkeypatch):
    # 목적: compose 단계 CLI가 주석 헤더 포함 factory.yaml을 쓰고 다시 읽어 검증 가능
    wd = tmp_path / RUN
    (wd / "analysis").mkdir(parents=True)
    for name, obj in (("intake", ctx["intake"]), ("proposal", ctx["proposal"]), ("env", ctx["env"]), ("units", ctx["units"])):
        (wd / f"{name}.json").write_text(json.dumps(obj))
    for k, v in ctx["analyses"].items():
        (wd / "analysis" / f"{k}.json").write_text(json.dumps(v))
    final = decide.fill_defaults(ctx["data"], {"runId": RUN, "decided_at": "x", "decisions": ctx["core"]}, ctx["defaults"])
    (wd / "decisions.json").write_text(json.dumps(final))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path))
    assert compose.main(["--run", RUN]) == 0
    text = (wd / "factory.yaml").read_text()
    assert text.startswith("# factory.yaml")
    cfg, warnings = compose.load_and_validate(wd / "factory.yaml")
    assert cfg["project"]["slug"] == "acme" and warnings == []


def test_failed_analysis_manual_verify_flows_to_factory_yaml():
    # 목적: 분석 실패 + 감지 후보 없음 unit도 결정 콘솔의 직접 입력(custom)만으로 factory.yaml verify가 완성됨(Task 4.4)
    u = unit("svc")
    u["stacks"][0]["verify_candidates"] = []
    failed = analyze.empty_analysis(u, "타임아웃(900s)")
    proposal = analyze.normalize_proposal(analyze.heuristic_proposal([u], [failed]), [u], [failed])
    data, defaults = decide.build_console_data(RUN, proposal, [u], {"svc": failed}, {"tools": {}})
    v = next(it for g in data["groups"] for it in g["items"] if it["id"] == "verify.svc")
    assert v["options"][0]["label"] == "직접 입력 필요" and "분석 실패" in v["context_md"]
    dec = {"risk": {"value": "medium"}, "units": {"value": ["svc"]},
           "roster": {"value": [r["role"] for r in proposal["roster"]]},
           "verify.svc": {"value": "직접 입력 필요", "custom": "test: make check; lint: make lint"}}
    final = decide.fill_defaults(data, {"runId": RUN, "decided_at": "x", "decisions": dec}, defaults)
    intake = {"name": "S", "slug": "s", "purpose": "p", "targets": [], "factory_path": "/tmp/f"}
    cfg = compose.compose(intake, proposal, final, {"tools": {}}, [u], {"svc": failed})
    assert cfg["units"][0]["verify"] == {"fast": {"lint": "make lint", "test": "make check"}, "gate": {"test": "make check"}}
    assert "source_glob" not in cfg["units"][0]  # 분석 실패 — 비워 둠
    assert compose.validate_semantics(cfg) == []
