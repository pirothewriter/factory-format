"""[5] compose: intake + proposal + decisions (+env, analyses) → factory.yaml (스키마 + 의미 검증)

validate_semantics()/load_and_validate()는 생성된 팩토리의 bin/* 에도 복사되어 재사용된다.
"""
from __future__ import annotations

import argparse
import copy
import pathlib
import re
import sys

from . import models
from .common import BootstrapError, read_json, read_yaml, validate, work_dir, write_json, write_yaml

COMMON_GATES = [
    ("prod-migration", "운영 DB 마이그레이션 적용", "운영·스테이징 DB에 마이그레이션을 실행하는 명령"),
    ("publish", "패키지 publish", "npm/pypi/maven 등 레지스트리 배포 명령"),
    ("deploy", "배포", "운영·스테이징 배포 명령"),
    ("remote-create", "원격 저장소 생성·첫 push", "gh repo create, 새 원격으로의 첫 push"),
    ("external-send", "외부 전송", "이슈·코멘트 작성, PR ready 전환, 메시지 발송 (draft PR 생성은 예외)"),
    ("merge", "PR merge", "모든 merge는 사람이 한다"),
    ("history-rewrite", "히스토리 파괴", "force push, reset --hard, clean -fd, 광범위 rm -rf"),
]
VERIFY_KINDS = ("build", "test", "lint", "typecheck")
TIERS = ("fast", "gate")
# 평면 4키 → 2단계 매핑(사양 agentic-verification-loop §2.1). fast는 싼 것부터 실행한다
FAST_FROM_FLAT = ("lint", "typecheck", "test")
GATE_FROM_FLAT = ("build", "test", "e2e")
TIER_ORDER = ("lint", "typecheck", "build", "test", "test_all", "e2e", "differential")
FALLBACK_KEY = "test_all"  # $CHANGED_FILES가 비었을 때 fast.test 대신 쓰는 대체 명령(별도 실행하지 않음)
CMD_NAME = re.compile(r"^[a-z][a-z0-9_-]*$")
VERIFICATION_DEFAULTS = {
    "check_first": "required",      # D3
    "red_check": True,              # D4
    "flaky": {"reruns": 1, "action": "quarantine"},  # D5
    "fast_budget_sec": 60,          # D12
    "fast_budget_alert_after": 2,   # OQ6
    "output": {"max_lines_per_failure": 40, "max_bytes_per_command": 4096},
    "evidence_doc": True,           # D7
    "lessons": "required",          # D11
    "differential": "auto",         # D10
    "property": "suggest",          # D9
}
TEST_GLOBS = {
    "typescript": ["**/*.test.*", "**/*.spec.*", "**/__tests__/**"],
    "javascript": ["**/*.test.*", "**/*.spec.*", "**/__tests__/**"],
    "python": ["tests/**", "**/test_*.py", "**/*_test.py"],
    "java": ["src/test/**"], "kotlin": ["src/test/**"], "jvm": ["src/test/**"],
}
DEFAULT_TEST_GLOBS = ["**/test/**", "**/tests/**", "**/*test*.*", "**/*spec*.*"]
# 판단 전용 모델(Jev)이 약한 질문은 LLM으로 보낸다 — tests/judge 회귀 실측:
# review-needed(다단계 정책 판단) Jev 45% vs Haiku 100% (2026-10-13)
# criteria-coverage(기준↔check 짝 대조) Jev 75~88%(실행마다 흔들림) vs Haiku 94~100% (2026-10-15, OQ5: Jev 85% 미만이면 Haiku)
# task-done(n/a task 전용) Jev 75~92% vs Haiku 92% — 같은 기준 적용(2026-10-15)
JUDGE_ROUTES = {"review-needed": {"provider": "claude", "model": "haiku",
                                  "reason": "다단계 정책 판단 — 회귀 실측 Jev 45% / Haiku 100%"},
                "criteria-coverage": {"provider": "claude", "model": "haiku",
                                      "reason": "기준↔check 짝 대조 — 회귀 실측 Jev 75~88% / Haiku 94~100%"},
                "task-done": {"provider": "claude", "model": "haiku",
                              "reason": "n/a task 텍스트 판정 — 회귀 실측 Jev 75~92%(흔들림) / Haiku 92%"}}
ROLE_ERR = ("subagent 역할은 Claude Code 안에서 실행되므로 Claude 모델만 지정할 수 있습니다. "
            "다른 provider는 models.wrappers로 옮겨주세요.")
HEADER = """# factory.yaml — 이 팩토리의 단일 출처(single source of truth)
# - models.roles: subagent 역할별 모델 (Claude 모델만: opus|sonnet|haiku|fable|opusplan|inherit|claude-*)
# - models.wrappers: bin/judge·bin/xreview 등 래퍼 역할 (providers에 정의된 어떤 provider든 가능)
# - 모델·provider를 바꾼 뒤에는 bin/factory-sync 를 실행하세요.
"""


def parse_verify_text(text: str) -> dict:
    """'test: pnpm test; lint: pnpm lint; gate.e2e: pw' → dict. kind 없는 단일 명령은 test로 본다.

    점 표기(`fast.<name>`/`gate.<name>`)는 그 tier에 그대로 들어간다(tier_verify).
    """
    out: dict[str, str] = {}
    for part in re.split(r"[;\n]", text or ""):
        part = part.strip()
        if not part:
            continue
        block = re.match(r"^(fast|gate)\s*:\s*([a-z][a-z0-9_-]*\s*=.+)$", part, re.I)
        if block:  # 'fast: lint=…, test=…' — 쉼표는 다음 '이름=' 앞에서만 끊는다(명령 안의 쉼표 보존)
            for pair in re.split(r",\s*(?=[a-z][a-z0-9_-]*\s*=)", block.group(2)):
                name, _, cmd = pair.partition("=")
                if cmd.strip():
                    out[f"{block.group(1).lower()}.{name.strip().lower()}"] = cmd.strip()
            continue
        m = (re.match(r"^((?:fast|gate)\.[a-z][a-z0-9_-]*)\s*[:=]\s*(.+)$", part, re.I)
             or re.match(r"^(build|test|lint|typecheck|e2e)\s*[:=]\s*(.+)$", part, re.I))
        if m:
            out[m.group(1).lower()] = m.group(2).strip()
        else:
            out.setdefault("test", part)
    return out


def clean_verify(v: dict) -> dict:
    return {k: str(v[k]).strip() for k in VERIFY_KINDS if isinstance(v.get(k), str) and v[k].strip()}


def _ordered(m: dict) -> dict:
    rank = {k: i for i, k in enumerate(TIER_ORDER)}
    return dict(sorted(m.items(), key=lambda kv: rank.get(kv[0], len(rank))))


def tier_verify(v: dict, fast_test: str | None = None) -> dict:
    """verify 입력(평면 4키·점 표기·이미 2단계)을 {fast, gate}로 정규화한다.

    fast_test: 관련 테스트만 도는 명령 템플릿(detectors 제안). 있으면 fast.test로 쓰고 전체 test는 test_all로 보존.
    """
    v = v or {}
    if isinstance(v.get("fast"), dict) or isinstance(v.get("gate"), dict):
        return {t: _ordered({k: c.strip() for k, c in (v.get(t) or {}).items() if isinstance(c, str) and c.strip()})
                for t in TIERS}
    flat = {k: c.strip() for k, c in v.items() if isinstance(c, str) and c.strip()}
    tiers: dict[str, dict] = {"fast": {}, "gate": {}}
    for k, c in flat.items():
        t, _, name = k.partition(".")
        if name and t in tiers:
            tiers[t][name] = c
    plain = {k: c for k, c in flat.items() if "." not in k}
    explicit_fast_test = "test" in tiers["fast"]
    for k in FAST_FROM_FLAT:
        if k in plain:
            tiers["fast"].setdefault(k, plain[k])
    for k in GATE_FROM_FLAT:
        if k in plain:
            tiers["gate"].setdefault(k, plain[k])
    if fast_test and "test" in plain and not explicit_fast_test:
        tiers["fast"]["test"] = fast_test
        tiers["fast"].setdefault(FALLBACK_KEY, plain["test"])
    return {t: _ordered(m) for t, m in tiers.items()}


def merge_verify(tiers: dict, overrides: dict) -> dict:
    """2단계 verify 위에 직접 입력(parse_verify_text 결과)을 덮어쓴다.

    점 표기(fast.x/gate.x)는 그 tier만, 평면 키는 평면→tier 매핑대로 덮어쓴다. 평면 test를 바꾸면
    fast의 관련 테스트 명령과 test_all 대체도 그 명령으로 대신한다(사람이 고른 명령이 우선).
    """
    out = {t: dict((tiers or {}).get(t) or {}) for t in TIERS}
    for k, cmd in overrides.items():
        t, _, name = k.partition(".")
        if name and t in out:
            out[t][name] = cmd
            continue
        if k == "test":
            out["fast"].pop(FALLBACK_KEY, None)
        for tier, keys in (("fast", FAST_FROM_FLAT), ("gate", GATE_FROM_FLAT)):
            if k in keys:
                out[tier][k] = cmd
    return {t: _ordered(m) for t, m in out.items()}


def parse_run_text(text: str) -> dict | None:
    """'start: …; health: …; stop: …' → run dict (start·health 필수)."""
    out = {}
    for part in re.split(r"[;\n]", text or ""):
        m = re.match(r"^\s*(start|health|stop)\s*[:=]\s*(.+?)\s*$", part, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2)
    if not out:
        return None
    if not (out.get("start") and out.get("health")):
        raise BootstrapError("run 직접 입력에는 start와 health가 모두 필요합니다(형식: start: 명령; health: 명령; stop: 명령)")
    return out


def feature_map_rows(decisions: dict, analyses: dict[str, dict]) -> list[dict]:
    """결정 콘솔에서 '채택'한 경우 unit별 분석 feature_map 흐름(→ doc/feature-map.md)."""
    if _value(decisions, "feature_map") != "adopt":
        return []
    return [{**f, "unit": uid} for uid, a in analyses.items() if not a.get("analysis_failed") for f in a.get("feature_map") or []]


GATE_S3_KEYWORDS = re.compile(r"state|machine|reconcile|sweeper|payment|billing|결제|환불|auth|인증|login|secret|token", re.I)


def default_gate_strength(gate: dict) -> dict:
    """상태머신·결제·인증 계열 gate는 요구 강도 S3(D3). 사람이 적은 값은 유지한다."""
    if not gate.get("required_strength"):
        text = " ".join(str(gate.get(k, "")) for k in ("id", "title", "trigger"))
        if GATE_S3_KEYWORDS.search(text):
            gate["required_strength"] = "S3"
    return gate


def effective_check_first(cfg: dict, unit: dict) -> str:
    return unit.get("check_first") or (cfg.get("verification") or {}).get("check_first", "required")


def apply_check_first_fallback(cfg: dict) -> list[str]:
    """fast.test가 없는 unit은 check-first를 강제할 수 없으므로 unit 단위로 advisory로 낮춘다(경고 반환).

    unit에 check_first를 명시한 경우는 건드리지 않는다 — 사람이 required라고 적었으면 의미 검증에서 오류가 난다.
    """
    warns = []
    if (cfg.get("verification") or {}).get("check_first", "required") != "required":
        return warns
    for u in cfg["units"]:
        if "check_first" in u or "test" in ((u.get("verify") or {}).get("fast") or {}):
            continue
        u["check_first"] = "advisory"
        warns.append(f"units.{u['id']}: 테스트 명령(fast.test)이 없어 check-first를 advisory로 둡니다 — "
                     "테스트 러너를 도입하는 task를 먼저 진행한 뒤 factory.yaml에서 check_first를 지우면 required로 돌아갑니다")
    return warns


def commands_for(tier: dict, changed: bool | dict) -> list[tuple[str, str]]:
    """tier 맵 → 실행할 (이름, 명령) 목록. test_all은 대체용이라 따로 실행하지 않는다.

    changed: 변경 파일 유무(bool) 또는 변수별 유무({"CHANGED_FILES": True, "CHANGED_TESTS": False}).
    명령이 쓰는 $CHANGED_* 변수가 비어 있으면 test_all로 바꾼다(없으면 그대로 — 빈 변수로 확장).
    """
    out = []
    for name, cmd in tier.items():
        if name == FALLBACK_KEY:
            continue
        used = re.findall(r"\$\{?(CHANGED_[A-Z]+)", cmd)
        empty = [v for v in used if not (changed.get(v, False) if isinstance(changed, dict) else changed)]
        if empty and tier.get(FALLBACK_KEY):
            cmd = tier[FALLBACK_KEY]
        out.append((name, cmd))
    return out


def default_test_globs(lang: str | None) -> list[str]:
    return list(TEST_GLOBS.get((lang or "").lower(), DEFAULT_TEST_GLOBS))


def is_claude_model(model: str, pins: dict) -> bool:
    return model in models.CLAUDE_ALIASES or model in pins or model.startswith("claude-")


def validate_semantics(cfg: dict) -> list[str]:
    """의미 검증. 오류는 BootstrapError, 자동 교정한 사항은 경고 목록으로 반환(cfg를 수정함)."""
    errors, warnings = [], []
    pins = cfg["models"]["pins"]
    for role, rm in {"lead": cfg["models"]["lead"], **cfg["models"]["roles"]}.items():
        if not is_claude_model(rm["model"], pins):
            errors.append(f"models.roles.{role}.model={rm['model']!r}: {ROLE_ERR}")
    providers = cfg["providers"]
    for name, w in cfg["models"]["wrappers"].items():
        for label, ref in (("provider", w.get("provider")), ("fallback.provider", (w.get("fallback") or {}).get("provider"))):
            if ref and ref not in providers:
                errors.append(f"models.wrappers.{name}.{label}={ref!r}: providers에 정의되지 않았습니다")
    for name in models.ALWAYS_LIT:
        lp = cfg["loops"].get(name)
        if lp and lp["mode"] == "dark":
            lp["mode"] = "lit"
            warnings.append(f"loops.{name}.mode=dark → lit로 바꿨습니다 (사람 승인 지점 보호)")
    ids = [u["id"] for u in cfg["units"]]
    if len(ids) != len(set(ids)):
        errors.append(f"units id 중복: {ids}")
    for u in cfg["units"]:
        check_first = effective_check_first(cfg, u)
        fast = ((u.get("verify") or {}).get("fast") or {})
        if not commands_for(fast, changed=True):
            errors.append(f"units.{u['id']}.verify.fast: 명령이 최소 1개 필요합니다 (DoD 요건)")
        elif check_first == "required" and "test" not in fast:
            errors.append(f"units.{u['id']}.verify.fast.test: check를 실행할 테스트 명령이 없습니다 "
                          "(verification.check_first=required)")
    roster = cfg.get("roster", [])
    roles = [r["role"] for r in roster]
    if len(roles) != len(set(roles)):
        errors.append(f"roster 역할 중복: {roles}")
    for r in roster:
        bad = [x for x in r["units"] if x not in ids]
        if bad:
            errors.append(f"roster.{r['role']}.units: 없는 unit {bad}")
        if r["role"] not in cfg["models"]["roles"]:
            errors.append(f"models.roles.{r['role']}: roster 역할의 모델 지정이 없습니다")
    extra = [k for k in cfg["models"]["roles"] if k not in roles] if roster else []
    if extra:
        warnings.append(f"models.roles에 roster에 없는 역할이 있습니다(무시됨): {extra}")
    for qid, route in (cfg["judge"].get("routes") or {}).items():
        if route["provider"] not in providers:
            errors.append(f"judge.routes.{qid}.provider={route['provider']!r}: providers에 정의되지 않았습니다")
    if cfg["judge"]["escalation"]["human_after_failures"] <= cfg["judge"]["escalation"]["l3_after_failures"]:
        errors.append("judge.escalation.human_after_failures는 l3_after_failures보다 커야 합니다")
    if errors:
        raise BootstrapError("factory.yaml 의미 검증 실패:\n  - " + "\n  - ".join(errors))
    return warnings


def load_and_validate(path: pathlib.Path) -> tuple[dict, list[str]]:
    cfg = read_yaml(path)
    validate(cfg, "factory")
    return cfg, validate_semantics(cfg)


def _value(decisions: dict, key: str, default=None):
    d = decisions.get(key)
    return default if d is None else d.get("value", default)


def _list(value) -> list:
    """복수 선택 값 정규화 (문자열 하나로 와도 리스트로)."""
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _custom(decisions: dict, key: str) -> str:
    return ((decisions.get(key) or {}).get("custom") or "").strip()


def compose(intake: dict, proposal: dict, final: dict, env: dict, units: list[dict], analyses: dict[str, dict]) -> dict:
    dec = final["decisions"]
    tools = env.get("tools", {})
    chosen_units = _list(_value(dec, "units", [u["id"] for u in proposal["units"] if u["include"]]))
    if not chosen_units:
        raise BootstrapError("선택된 unit이 없습니다")
    by_id = {u["id"]: u for u in units}
    out_units = []
    for uid in chosen_units:
        if uid not in by_id:
            raise BootstrapError(f"알 수 없는 unit: {uid}")
        u, a = by_id[uid], analyses.get(uid, {})
        v = _value(dec, f"verify.{uid}")
        st = u["stacks"][0] if u["stacks"] else {"lang": "unknown", "pm": None}
        hints = st.get("tests") or {}
        if isinstance(v, dict) and any(t in v for t in TIERS):
            base = tier_verify(v)
        else:
            base = tier_verify(clean_verify(v if isinstance(v, dict) else {}), fast_test=hints.get("fast_test"))
        custom = _custom(dec, f"verify.{uid}") or (v if isinstance(v, str) else "")
        verify = merge_verify(base, parse_verify_text(custom))
        e2e_cmd = next((s.get("tests", {}).get("e2e_cmd") for s in u["stacks"] if s.get("tests", {}).get("e2e_cmd")), None)
        if e2e_cmd and _value(dec, f"e2e.{uid}") == "add":
            verify["gate"]["e2e"] = e2e_cmd
        rv = _value(dec, f"run.{uid}")
        run = parse_run_text(_custom(dec, f"run.{uid}")) if rv == "custom" or _custom(dec, f"run.{uid}") else (
            {k: rv[k] for k in ("start", "health", "stop") if rv.get(k)} if isinstance(rv, dict) else None)
        lang = (a.get("stack") or {}).get("lang") or st["lang"]
        tests = {"globs": hints.get("globs") or default_test_globs(lang)}
        for k in ("junit", "property_tool", "e2e_tool"):
            if hints.get(k):
                tests[k] = hints[k]
        entry = {"id": uid, "path": u["path"], "repo": u["repo"],
                 "stack": {"lang": lang, "pm": st.get("pm")},
                 "verify": verify,
                 "tests": tests, "run": run,
                 "risk_paths": [r["glob"] for r in a.get("risk_paths", []) if r.get("glob")]}
        yellow = [r["glob"] for r in a.get("yellow_paths", []) if r.get("glob")]
        if yellow:
            entry["zones"] = {"yellow": yellow}
        if (a.get("structure") or {}).get("source_glob"):
            entry["source_glob"] = a["structure"]["source_glob"]
        out_units.append(entry)

    chosen_roles = set(_list(_value(dec, "roster", [r["role"] for r in proposal["roster"]])))
    roster, role_models = [], {}
    for r in proposal["roster"]:
        if r["role"] not in chosen_roles:
            continue
        r_units = [x for x in r["units"] if x in chosen_units] or list(chosen_units)
        roster.append({"role": r["role"], "kind": r["kind"], "units": r_units, "tools": r["tools"],
                       "description": r.get("description") or r.get("rationale", "")})
        model = _custom(dec, f"model.{r['role']}") or _value(dec, f"model.{r['role']}", r["model"])
        role_models[r["role"]] = {"model": model, "effort": r["effort"]}

    if tools.get("typesafe_key"):
        default_judge = {"provider": "typesafe", "model": "jev-latest"}
    elif tools.get("openrouter_key"):
        default_judge = {"provider": "openrouter", "model": "typesafe/jev-latest"}
    else:
        default_judge = {"provider": "claude", "model": "haiku"}
    judge = dict(_value(dec, "judge.provider", default_judge))
    if judge["provider"] != "claude":
        judge["fallback"] = {"provider": "claude", "model": "haiku"}

    loops = {}
    for name, (enabled, mode) in models.LOOP_DEFAULTS.items():
        prop = (proposal.get("loops") or {}).get(name, {}).get("mode", mode)
        loops[name] = {"enabled": enabled, "mode": _value(dec, f"loop.{name}", prop)}

    domain = _list(_value(dec, "domain", []))
    pick = lambda typ: {d["id"] for d in domain if isinstance(d, dict) and d.get("type") == typ}  # noqa: E731
    gates = [{"id": g, "title": t, "trigger": tr, "source": "common"} for g, t, tr in COMMON_GATES]
    gates += [default_gate_strength({**{k: g[k] for k in ("id", "title", "trigger", "rationale")}, "source": "domain"})
              for g in proposal["gates"] if g["id"] in pick("gate")]

    cfg = {
        "version": 1,
        "project": {"name": intake["name"], "slug": intake["slug"], "purpose": intake["purpose"],
                    "risk_level": _value(dec, "risk", proposal["risk_level"]), "language": "ko"},
        "units": out_units,
        "providers": {
            "claude": {"kind": "claude-code"},
            "typesafe": {"kind": "typesafe", "base_url": "https://api.typesafe.ai", "key_env": "TYPESAFE_API_KEY"},
            "openrouter": {"kind": "openai-compatible", "base_url": "https://openrouter.ai/api/v1", "key_env": "OPENROUTER_API_KEY"},
            "codex": {"kind": "codex-cli", "model": None},
            "ollama": {"kind": "ollama", "base_url": "http://localhost:11434", "model": "qwen3:8b"},
        },
        "models": {
            "pins": dict(models.PINS),
            "lead": {"model": _custom(dec, "model.lead") or _value(dec, "model.lead", models.LEAD_MODEL)},
            "roles": role_models,
            "wrappers": {"judge": judge, "classify": copy.deepcopy(judge), "xreview": {"provider": "codex"}},
            "codex_roles": {},
        },
        "judge": {"accept_threshold": 0.8, "escalation": {"l3_after_failures": 2, "human_after_failures": 3},
                  "routes": dict(JUDGE_ROUTES) if judge["provider"] != "claude" else {}},
        "verification": copy.deepcopy(VERIFICATION_DEFAULTS),
        "loops": loops,
        "dark_policy": {"promote_to_lit_if": {"touches_risk_paths": True, "judge_unclear": True, "diff_lines_over": 400}},
        "execution": {"unit": "subagent", "parallel_max": None, "worktree_root": "{factory}/.worktrees"},
        "pr": {"auto_create": "draft", "merge": "human"},
        "gates": gates,
        "rules": [r for r in proposal["rules"] if r["id"] in pick("rule")],
        "skills": [s for s in proposal["skills"] if s["id"] in pick("skill")],
        "roster": roster,
        "dependency_patterns": list(proposal.get("dependency_patterns", [])),
        "harness": {"claude": True, "codex": bool(_value(dec, "harness.codex", bool(tools.get("codex"))))},
        "mcp": {"optional": _list(_value(dec, "mcp", []))},
        "logging": {"usage": True, "hooks": bool(_value(dec, "logging.hooks", False)), "runs_dir": "logs/runs"},
        "artifacts": {"publish_option": bool(_value(dec, "artifacts", False))},
    }
    validate(cfg, "factory")
    return cfg


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="compose")
    ap.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    wd = work_dir(a.run)
    env = read_json(wd / "env.json") if (wd / "env.json").exists() else {}
    analyses = {p.stem: read_json(p) for p in sorted((wd / "analysis").glob("*.json"))}
    cfg = compose(read_json(wd / "intake.json"), read_json(wd / "proposal.json"), read_json(wd / "decisions.json"),
                  env, read_json(wd / "units.json"), analyses)
    warnings = apply_check_first_fallback(cfg) + validate_semantics(cfg)
    jp = cfg["models"]["wrappers"]["judge"]["provider"]
    key_env = cfg["providers"].get(jp, {}).get("key_env")
    if key_env and not env.get("tools", {}).get({"TYPESAFE_API_KEY": "typesafe_key",
                                                  "OPENROUTER_API_KEY": "openrouter_key"}.get(key_env, ""), False):
        warnings.append(f"judge provider가 {jp}인데 {key_env}가 없습니다 — 키를 설정하기 전까지 "
                        "bin/judge는 fallback(claude/haiku)으로 동작합니다")
    for w in warnings:
        print(f"  ⚠ {w}", file=sys.stderr)
    rows = feature_map_rows(read_json(wd / "decisions.json")["decisions"], analyses)
    write_json(wd / "feature_map.json", rows)
    path = write_yaml(wd / "factory.yaml", cfg)
    path.write_text(HEADER + path.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"  ✓ factory.yaml (unit {len(cfg['units'])} · 역할 {len(cfg['roster'])} · judge {cfg['models']['wrappers']['judge']['provider']}"
          f" · codex {'on' if cfg['harness']['codex'] else 'off'})")
    return 0
