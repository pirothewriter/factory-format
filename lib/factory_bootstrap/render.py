"""[6] render: templates/factory + factory.yaml → .work/<runId>/staging → 팩토리 경로

템플릿 규칙
- `*.j2`  : Jinja2(StrictUndefined) 렌더 후 확장자 제거. 변수 누락 시 즉시 실패
- 그 외   : 그대로 복사 (bin/* 는 실행 권한)
- 경로 토큰: `__role__`(roster), `__unit__`(units), `__rule__`(rules), `__skill__`(skills) 는 항목마다 파일 1개
- 조건부  : .j2 첫 줄 `{# when: <jinja 식> #}` 이 거짓이면 생성하지 않음
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import pathlib
import re
import shutil
import stat
import sys

import jinja2

from . import __version__
from .common import SCHEMAS, CONSOLE, TEMPLATES, BootstrapError, read_json, read_yaml, venv_python, work_dir

WHEN_RE = re.compile(r"^\{#\s*when:\s*(.+?)\s*#\}\s*\n")
# .j2가 아닌 파일의 조건부 생성(개편 Phase 6 — opt-in 장치). 경로 접두어 → jinja 식
PATH_WHEN = [
    (".claude/skills/doc-update/", 'loops["docs-sync"].enabled'),
    ("bin/xreview", "models.wrappers.xreview is defined"),
    ("schemas/verdict.schema.json", "models.wrappers.xreview is defined"),
]
TOKENS = {"__role__": ("roster", "role", "role"), "__unit__": ("units", "unit", "id"),
          "__rule__": ("rules", "rule", "id"), "__skill__": ("skills", "skill", "id")}
# 팩토리 bin/* 이 재사용하는 시드 모듈 (→ <factory>/.factory/lib/factory_bootstrap/)
RUNTIME_MODULES = ["common.py", "compose.py", "console.py", "models.py", "check.py", "reports.py", "evidence.py", "verify_runtime.py", "red_check.py", "test_integrity.py", "stats.py", "hooks.py",
                   "detectors/__init__.py"]
HISTORY_FILES = ["intake.json", "manifest.json", "units.json", "proposal.json", "decisions.json",
                 "decisions-console.json", "usage.jsonl", "env.json"]



def verify_permission_prefixes(cfg: dict) -> list[str]:
    """settings 허용 규칙용 verify 명령 접두사(fast·gate 모두).

    `$CHANGED_FILES` 같은 런타임 변수가 들어간 명령은 변수 앞까지만 접두사로 쓴다.
    한 단어 명령(make, pytest 등)을 접두 허용하면 하위 명령 전체가 열리므로 두 단어 이상만 넣는다.
    """
    out = []
    for u in cfg["units"]:
        for tier in ("fast", "gate"):
            for cmd in ((u.get("verify") or {}).get(tier) or {}).values():
                words = []
                for w in cmd.split():
                    if "$" in w:
                        break
                    words.append(w)
                if len(words) >= 2:
                    out.append(" ".join(words))
    return list(dict.fromkeys(out))

def model_id(alias: str, pins: dict) -> str:
    return pins.get(alias, alias)


def make_env(root: pathlib.Path) -> jinja2.Environment:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(root)), undefined=jinja2.StrictUndefined,
                             keep_trailing_newline=True, autoescape=False, trim_blocks=True, lstrip_blocks=True)
    env.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "sort_keys": False}  # 한글 가독성
    env.filters["model_id"] = lambda alias, pins: model_id(alias, pins)
    env.filters["yesno"] = lambda b: "예" if b else "아니오"
    return env


def _boundary_suggest() -> dict:
    from .detectors.runtime import BOUNDARY_SUGGEST

    return dict(BOUNDARY_SUGGEST)


def unmachined_boundaries(cfg: dict, analyses: dict | None) -> list[dict]:
    """경계 규칙이 있는데 기계 검사 도구가 없는 unit(→ CLAUDE.md 첫 작업 후보). 개편 Phase 5.2"""
    from .detectors.runtime import BOUNDARY_SUGGEST

    out = []
    for u in cfg["units"]:
        a = (analyses or {}).get(u["id"]) or {}
        bs = (a.get("structure") or {}).get("boundaries") or []
        machine = {x["boundary"]: x for x in (a.get("structure") or {}).get("boundary_machine") or []}
        if not bs or u.get("boundary_tools"):
            continue
        todo = [b for b in bs if (machine.get(b) or {}).get("enforceable", True)]
        tool = BOUNDARY_SUGGEST.get((u.get("stack") or {}).get("lang") or "")
        if todo and tool:
            out.append({"unit": u["id"], "count": len(todo), "tool": tool})
    return out


def context(cfg: dict, factory_path: str, run_id: str, analyses: dict | None = None) -> dict:
    roles = {r["role"]: {**r, **cfg["models"]["roles"].get(r["role"], {})} for r in cfg.get("roster", [])}
    return {
        **cfg,
        "cfg": cfg,
        "factory_path": factory_path,
        "run_id": run_id,
        "seed_version": __version__,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "roles": roles,
        "units_by_id": {u["id"]: u for u in cfg["units"]},
        "enabled_loops": [k for k, v in cfg["loops"].items() if v["enabled"]],
        "analyses": analyses or {},
        "boundary_suggest": _boundary_suggest(),
        "unmachined_boundaries": unmachined_boundaries(cfg, analyses),
        # app-drive 대상: 기동 명령(run.start)이 있는 unit. E2E 도구 없이 브라우저로 조작하는 실사용이 있어 run.start만 본다
        "drive_units": [u for u in cfg["units"] if (u.get("run") or {}).get("start")],
        # 한 단어 명령(make, pytest 등)을 접두 허용하면 하위 명령 전체가 열리므로 두 단어 이상만 허용 규칙에 넣는다
        "verify_commands": verify_permission_prefixes(cfg),
        "unit_repos": list(dict.fromkeys(u["repo"] for u in cfg["units"])),
        "worktree_root": cfg["execution"]["worktree_root"].replace("{factory}", factory_path),
    }


def _expand(rel: str, ctx: dict) -> list[tuple[str, dict]]:
    """경로 토큰 펼치기 → [(출력 상대경로, 추가 컨텍스트)]."""
    for tok, (coll, var, key) in TOKENS.items():
        if tok in rel:
            items = ctx.get(coll) or []
            out = []
            for it in items:
                extra = {var: ctx["roles"][it["role"]] if var == "role" else it}
                for sub_rel, sub_ctx in _expand(rel.replace(tok, str(it[key])), {**ctx, **extra}):
                    out.append((sub_rel, {**extra, **sub_ctx}))
            return out
    return [(rel, {})]


def render_tree(cfg: dict, staging: pathlib.Path, factory_path: str, run_id: str,
                templates: pathlib.Path = TEMPLATES, analyses: dict | None = None, extra: dict | None = None) -> list[str]:
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    env = make_env(templates)
    base_ctx = {"feature_map": [], **context(cfg, factory_path, run_id, analyses), **(extra or {})}
    written = []
    for src in sorted(p for p in templates.rglob("*") if p.is_file()):
        rel = src.relative_to(templates).as_posix()
        if rel.endswith((".DS_Store",)) or "/__pycache__/" in rel or rel.startswith("_macros/"):
            continue  # _macros/ 는 include·import 전용(출력하지 않음)
        is_tpl = rel.endswith(".j2")
        out_rel_base = rel[:-3] if is_tpl else rel
        cond = next((expr for prefix, expr in PATH_WHEN if out_rel_base.startswith(prefix)), None)
        if cond and not env.compile_expression(cond, undefined_to_none=False)(**base_ctx):
            continue
        for out_rel, extra in _expand(out_rel_base, base_ctx):
            ctx = {**base_ctx, **extra}
            dst = staging / out_rel
            if not dst.resolve().is_relative_to(staging.resolve()):  # 경로 토큰으로 staging 밖에 쓰지 않게(리뷰 #12)
                raise BootstrapError(f"렌더 경로가 staging 밖입니다: {out_rel}")
            if is_tpl:
                raw = src.read_text(encoding="utf-8")
                m = WHEN_RE.match(raw)
                if m:
                    try:
                        ok = env.compile_expression(m.group(1), undefined_to_none=False)(**ctx)
                    except jinja2.exceptions.UndefinedError as e:
                        raise BootstrapError(f"{rel}: when 조건 오류: {e}") from None
                    if not ok:
                        continue
                    raw = raw[m.end():]
                try:
                    text = env.from_string(raw).render(**ctx)
                except jinja2.exceptions.UndefinedError as e:
                    raise BootstrapError(f"템플릿 렌더 실패 ({rel} → {out_rel}): {e}") from None
                except jinja2.exceptions.TemplateSyntaxError as e:
                    raise BootstrapError(f"템플릿 문법 오류 ({rel}:{e.lineno}): {e.message}") from None
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(text, encoding="utf-8")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            if out_rel.startswith("bin/"):
                normalize_bin_script(dst)
                dst.chmod(dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            written.append(out_rel)
    return written


SKILL_PATH_REWRITES = [(".claude/agents/", ".codex/agents/"), (".claude/skills/", ".agents/skills/")]


def mirror_skills(staging: pathlib.Path) -> None:
    """Codex 하네스용으로 .claude/skills 를 .agents/skills 에 복사한다(에이전트·skill 경로만 바꿈)."""
    src, dst = staging / ".claude" / "skills", staging / ".agents" / "skills"
    if not src.is_dir():
        return
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        out = dst / f.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        text = f.read_text(encoding="utf-8")
        for a, b in SKILL_PATH_REWRITES:
            text = text.replace(a, b)
        out.write_text(text, encoding="utf-8")


def install_runtime(staging: pathlib.Path) -> None:
    """bin/* 이 쓰는 시드 모듈·스키마·콘솔 템플릿을 <factory>/.factory/ 에 복사."""
    seed_lib = pathlib.Path(__file__).resolve().parent
    lib = staging / ".factory" / "lib" / "factory_bootstrap"
    lib.mkdir(parents=True, exist_ok=True)
    (lib / "__init__.py").write_text(
        f'"""factory-format 런타임 사본 (seed {__version__}). 시드 sentinel 아님."""\n'
        f'__version__ = "{__version__}"\nSEED_SENTINEL = False\n', encoding="utf-8")
    for m in RUNTIME_MODULES:
        (lib / m).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(seed_lib / m, lib / m)
    shutil.copytree(SCHEMAS, staging / ".factory" / "schemas", dirs_exist_ok=True)
    shutil.copytree(CONSOLE, staging / ".factory" / "console", dirs_exist_ok=True)


def copy_history(wd: pathlib.Path, staging: pathlib.Path) -> None:
    hist = staging / "doc" / "bootstrap"
    hist.mkdir(parents=True, exist_ok=True)
    for name in HISTORY_FILES:
        if (wd / name).exists():
            shutil.copy2(wd / name, hist / name)
    if (wd / "analysis").is_dir():
        shutil.copytree(wd / "analysis", hist / "analysis", dirs_exist_ok=True)
    reports = staging / "doc" / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    for name in ("bootstrap-decisions.html", "analysis-report.html"):
        if (wd / name).exists():
            shutil.copy2(wd / name, reports / name)


def write_overview(cfg: dict, wd: pathlib.Path, staging: pathlib.Path) -> None:
    """doc/reports/factory-overview.md + .html (loop 그래프 SVG, 역할·모델, 비용, cascade, gate)."""
    from . import console, reports

    proposal = read_json(wd / "proposal.json") if (wd / "proposal.json").exists() else None
    body = reports.overview_md(cfg, proposal)
    out = staging / "doc" / "reports" / "factory-overview.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding="utf-8")
    console.build(mode="doc", out=out.with_suffix(".html"), title=f"{cfg['project']['name']} 팩토리 개요", body_md=body,
                  meta={"path": "doc/reports/factory-overview.md", "extra_html": reports.loop_svg(cfg["loops"])})


def stage(run_id: str, templates: pathlib.Path = TEMPLATES) -> pathlib.Path:
    wd = work_dir(run_id)
    from .compose import validate_semantics
    from .common import validate

    cfg = read_yaml(wd / "factory.yaml")
    validate(cfg, "factory")  # 사람이 고친 factory.yaml도 렌더 전에 다시 검증한다
    validate_semantics(cfg)
    intake = read_json(wd / "intake.json")
    staging = wd / "staging"
    analyses = {p.stem: read_json(p) for p in sorted((wd / "analysis").glob("*.json"))} if (wd / "analysis").is_dir() else {}
    fm = wd / "feature_map.json"
    extra = {"feature_map": read_json(fm)} if fm.is_file() else None
    written = render_tree(cfg, staging, intake["factory_path"], run_id, templates, analyses, extra)
    if cfg["harness"]["codex"]:
        mirror_skills(staging)
    install_runtime(staging)
    copy_history(wd, staging)
    write_overview(cfg, wd, staging)
    shutil.copy2(wd / "factory.yaml", staging / "factory.yaml")  # 주석 헤더 포함 원본
    print(f"  ✓ {len(written)}개 파일 렌더 (Claude{' + Codex' if cfg['harness']['codex'] else ''} 하네스) → staging",
          file=sys.stderr)
    return staging


def move(run_id: str) -> pathlib.Path:
    wd = work_dir(run_id)
    staging = wd / "staging"
    target = pathlib.Path(read_json(wd / "intake.json")["factory_path"])
    if not staging.is_dir():
        raise BootstrapError("staging이 없습니다 (render --stage를 먼저 실행)")
    if target.exists():
        raise BootstrapError(f"팩토리 경로가 그 사이에 생겼습니다: {target} (덮어쓰지 않습니다)")
    try:
        os.rename(staging, target)
    except OSError:  # 다른 파일시스템
        shutil.copytree(staging, target, symlinks=True)
        shutil.rmtree(staging)
    return target


def normalize_bin_script(path: pathlib.Path, windows: bool = os.name == "nt") -> None:
    """bin/* 은 LF로 쓴다(Windows checkout의 CRLF는 shebang 끝에 \\r을 붙인다).
    Windows에서는 `python3`가 없거나 Microsoft Store 스텁이므로 shebang을 `python`으로 바꾼다."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    old = b"#!/usr/bin/env python3\n"
    if windows and data.startswith(old):
        data = b"#!/usr/bin/env python\n" + data[len(old):]
    path.write_bytes(data)


RUNTIME_PACKAGES = ["PyYAML>=6.0", "jsonschema>=4.20", "tomli>=2.0; python_version < '3.11'"]


def create_runtime_venv(target: pathlib.Path) -> bool:
    """<factory>/.factory/venv 생성 + bin/* 의존성 설치. 실패해도 생성은 계속(경고만)."""
    import subprocess

    venv = target / ".factory" / "venv"
    try:
        if shutil.which("uv"):
            subprocess.run(["uv", "venv", "-q", str(venv)], check=True, capture_output=True, timeout=120)
            subprocess.run(["uv", "pip", "install", "-q", "--python", str(venv_python(venv)), *RUNTIME_PACKAGES],
                           check=True, capture_output=True, timeout=300)
        else:
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True, timeout=120)
            subprocess.run([str(venv_python(venv)), "-m", "pip", "install", "-q", *RUNTIME_PACKAGES],
                           check=True, capture_output=True, timeout=300)
        return True
    except (OSError, subprocess.SubprocessError) as e:
        err = getattr(e, "stderr", b"") or b""
        print(f"  ⚠ 팩토리 venv 준비 실패({e}): {err.decode(errors='ignore')[:200]}\n"
              f"    bin/* 은 시스템 python3로 실행됩니다. 나중에 생성: python3 -m venv {venv} && "
              f"{venv_python(venv)} -m pip install PyYAML jsonschema", file=sys.stderr)
        return False


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="render")
    ap.add_argument("--run", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stage", action="store_true")
    g.add_argument("--move", action="store_true")
    a = ap.parse_args(argv)
    if a.stage:
        stage(a.run)
    else:
        target = move(a.run)
        if os.environ.get("FACTORY_SKIP_VENV") != "1":  # 테스트/오프라인용
            if create_runtime_venv(target):
                print("  ✓ 팩토리 런타임 venv (.factory/venv)", file=sys.stderr)
        print(target)  # stdout은 경로만 (bootstrap.sh가 캡처)
    return 0
