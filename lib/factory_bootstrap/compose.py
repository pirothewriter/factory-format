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
from .common import BootstrapError, read_json, read_yaml, validate, work_dir, write_yaml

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
# 판단 전용 모델(Jev)이 약한 질문은 LLM으로 보낸다 — tests/judge 회귀 실측(2026-10-13):
# review-needed(다단계 정책 판단) Jev 45% vs Haiku 100%
JUDGE_ROUTES = {"review-needed": {"provider": "claude", "model": "haiku",
                                  "reason": "다단계 정책 판단 — 회귀 실측 Jev 45% / Haiku 100%"}}
ROLE_ERR = ("subagent 역할은 Claude Code 안에서 실행되므로 Claude 모델만 지정할 수 있습니다. "
            "다른 provider는 models.wrappers로 옮겨주세요.")
HEADER = """# factory.yaml — 이 팩토리의 단일 출처(single source of truth)
# - models.roles: subagent 역할별 모델 (Claude 모델만: opus|sonnet|haiku|fable|opusplan|inherit|claude-*)
# - models.wrappers: bin/judge·bin/xreview 등 래퍼 역할 (providers에 정의된 어떤 provider든 가능)
# - 모델·provider를 바꾼 뒤에는 bin/factory-sync 를 실행하세요.
"""


def parse_verify_text(text: str) -> dict:
    """'test: pnpm test; lint: pnpm lint' → dict. kind 없는 단일 명령은 test로 본다."""
    out: dict[str, str] = {}
    for part in re.split(r"[;\n]", text or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(build|test|lint|typecheck)\s*[:=]\s*(.+)$", part, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2).strip()
        else:
            out.setdefault("test", part)
    return out


def clean_verify(v: dict) -> dict:
    return {k: str(v[k]).strip() for k in VERIFY_KINDS if isinstance(v.get(k), str) and v[k].strip()}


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
        if not clean_verify(u.get("verify") or {}):
            errors.append(f"units.{u['id']}.verify: 명령이 최소 1개 필요합니다 (DoD 요건)")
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
        verify = clean_verify(v if isinstance(v, dict) else {})
        custom = _custom(dec, f"verify.{uid}") or (v if isinstance(v, str) else "")
        verify.update(clean_verify(parse_verify_text(custom)))
        st = u["stacks"][0] if u["stacks"] else {"lang": "unknown", "pm": None}
        entry = {"id": uid, "path": u["path"], "repo": u["repo"],
                 "stack": {"lang": (a.get("stack") or {}).get("lang") or st["lang"], "pm": st.get("pm")},
                 "verify": verify,
                 "risk_paths": [r["glob"] for r in a.get("risk_paths", []) if r.get("glob")]}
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
    gates += [{**{k: g[k] for k in ("id", "title", "trigger", "rationale")}, "source": "domain"}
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
    warnings = validate_semantics(cfg)
    jp = cfg["models"]["wrappers"]["judge"]["provider"]
    key_env = cfg["providers"].get(jp, {}).get("key_env")
    if key_env and not env.get("tools", {}).get({"TYPESAFE_API_KEY": "typesafe_key",
                                                  "OPENROUTER_API_KEY": "openrouter_key"}.get(key_env, ""), False):
        warnings.append(f"judge provider가 {jp}인데 {key_env}가 없습니다 — 키를 설정하기 전까지 "
                        "bin/judge는 fallback(claude/haiku)으로 동작합니다")
    for w in warnings:
        print(f"  ⚠ {w}", file=sys.stderr)
    path = write_yaml(wd / "factory.yaml", cfg)
    path.write_text(HEADER + path.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"  ✓ factory.yaml (unit {len(cfg['units'])} · 역할 {len(cfg['roster'])} · judge {cfg['models']['wrappers']['judge']['provider']}"
          f" · codex {'on' if cfg['harness']['codex'] else 'off'})")
    return 0
