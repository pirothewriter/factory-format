"""[7] check: 팩토리 DoD 검사 — placeholder · 구조 · verify 명령 실제 실행.

  python -m factory_bootstrap check --run <id> --staged            # staging: placeholder + 구조
  python -m factory_bootstrap check --factory <dir> --verify [--yes]  # 생성된 팩토리: + verify 실행 → STATUS

생성된 팩토리의 bin/factory-check 도 이 모듈(런타임 사본)을 쓴다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import sys

from .common import BootstrapError, work_dir

PLACEHOLDER_RE = re.compile(r"__[A-Z][A-Z0-9_]*__|\{\{|\{%")
SCAN_SUFFIXES = {".md", ".json", ".toml", ".yaml", ".yml", ".html"}
SKIP_PREFIXES = ("doc/bootstrap/", "doc/specs/", "doc/reports/runs/", ".factory/", ".worktrees/", "logs/", ".git/")
SKIP_FILES = {"THIRD_PARTY_NOTICES.md"}
# loop → 그 loop를 실행하는 skill 디렉토리
LOOP_SKILLS = {"intake": "intake", "plan": "plan", "execute": "execute", "verify": "verify", "pr": "pr",
               "feedback": "feedback", "docs-sync": "doc-update"}
# 누락을 경고로만 처리하는 loop (Task 3.3으로 모든 활성 loop skill이 생겼으므로 비어 있다)
PENDING_LOOP_SKILLS: set[str] = set()
TAIL_LINES = 50
# 증거 기반 검증 루프(agentic-verification-loop)에 필요한 생성물
VERIFICATION_FILES = ("bin/verify", "bin/evidence", "doc/quarantine.md", "doc/standards/testing.md",
                      ".factory/schemas/evidence.schema.json")


def _strip_code(text: str, suffix: str) -> str:
    """md 펜스 코드 블록과 html <script> 내용은 검사에서 제외(문서 예시·데이터의 중괄호 오탐 방지)."""
    if suffix == ".md":
        out, fence = [], False
        for ln in text.splitlines():
            if ln.lstrip().startswith("```"):
                fence = not fence
                out.append("")
                continue
            out.append("" if fence else ln)
        return "\n".join(out)
    if suffix == ".html":
        return re.sub(r"<script\b[^>]*>.*?</script>", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S | re.I)
    return text


def _data_corpus(root: pathlib.Path) -> str:
    """factory.yaml·분석·제안의 문자열 값 모음. 여기서 온 `{{`·`__X__` 는 템플릿 잔재가 아니라 데이터다(리뷰 #5)."""
    vals: list[str] = []

    def walk(x):
        if isinstance(x, str):
            vals.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    sources = [root / "factory.yaml", root / "doc/bootstrap/proposal.json", *sorted((root / "doc/bootstrap/analysis").glob("*.json"))]
    for src in sources:
        try:
            if src.suffix == ".yaml":
                import yaml

                walk(yaml.safe_load(src.read_text(encoding="utf-8")))
            else:
                walk(json.loads(src.read_text(encoding="utf-8")))
        except (OSError, ValueError, ImportError):
            continue
        except Exception:  # noqa: BLE001 — yaml 오류 등은 구조 검사가 따로 보고한다
            continue
    return "\n".join(vals)


def _is_data(line: str, start: int, end: int, corpus: str) -> bool:
    window = line[start:end + 12].rstrip()  # 토큰 + 뒤 문맥(앞쪽은 YAML/JSON 따옴표가 섞일 수 있어 제외)
    token = line[start:end]
    if token.startswith("__"):
        return token in corpus
    return bool(window) and window in corpus


PRUNE_DIRS = {"node_modules", "__pycache__", ".venv", "venv"}


def _scan_files(root: pathlib.Path):
    """검사 대상 파일 — 제외 경로(.worktrees·logs·.git 등)와 node_modules는 들어가지도 않는다.

    rglob으로 전부 훑은 뒤 거르면 대상 레포 사본(.worktrees)이 큰 팩토리에서 몇 분씩 걸린다."""
    for dp, dns, fns in os.walk(root):
        rel_d = pathlib.Path(dp).relative_to(root).as_posix()
        prefix = "" if rel_d == "." else rel_d + "/"
        dns[:] = [d for d in dns if d not in PRUNE_DIRS and not (prefix + d + "/").startswith(SKIP_PREFIXES)]
        for fn in fns:
            yield pathlib.Path(dp) / fn


def find_placeholders(root: pathlib.Path) -> list[str]:
    hits = []
    corpus = _data_corpus(root)
    for p in sorted(_scan_files(root)):
        if p.suffix not in SCAN_SUFFIXES:
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith(SKIP_PREFIXES) or p.name in SKIP_FILES:
            continue
        try:
            text = _strip_code(p.read_text(encoding="utf-8"), p.suffix)
        except (OSError, UnicodeDecodeError):
            continue
        for i, ln in enumerate(text.splitlines(), 1):
            if p.suffix == ".md":
                ln = re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), ln)  # 인라인 코드 span 제외
            for m in PLACEHOLDER_RE.finditer(ln):
                if not _is_data(ln, m.start(), m.end(), corpus):
                    hits.append(f"{rel}:{i}: {m.group(0)} … {ln.strip()[:80]}")
                    break
    return hits


def _frontmatter(path: pathlib.Path) -> dict:
    import yaml

    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        raise ValueError("frontmatter 없음")
    data = yaml.safe_load(m.group(1))
    if not isinstance(data, dict):
        raise ValueError("frontmatter가 매핑이 아님")
    return data


def _claude_md_roles(text: str) -> set[str]:
    sec = re.search(r"^## 역할.*?$(.*?)(?=^## )", text, re.S | re.M)
    body = sec.group(1) if sec else ""
    return {m.group(1) for m in re.finditer(r"^\| ([a-z0-9][a-z0-9-]*) \|", body, re.M)} - {"역할"}


def check_structure(root: pathlib.Path) -> tuple[list[str], list[str]]:
    """(오류, 경고)."""
    from .compose import is_claude_model, load_and_validate

    errors, warnings = [], []
    cfg = None
    try:
        cfg, w = load_and_validate(root / "factory.yaml")
        warnings += w
    except (BootstrapError, OSError) as e:
        errors.append(f"factory.yaml: {e}")
    try:
        settings = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
        pre = (settings.get("hooks") or {}).get("PreToolUse") or []
        if not any("gate-guard" in (h.get("command") or "") for m in pre for h in m.get("hooks") or []):
            warnings.append(".claude/settings.json: PreToolUse에 bin/gate-guard hook이 없습니다 — 🚧 gate가 지시문으로만 지켜집니다")
        elif not (root / "bin" / "gate-guard").is_file():
            errors.append("bin/gate-guard 없음 — settings.json의 PreToolUse hook이 실패합니다")
    except (OSError, ValueError) as e:
        errors.append(f".claude/settings.json: {e}")
    agents = {}
    for p in sorted((root / ".claude" / "agents").glob("*.md")):
        try:
            fm = _frontmatter(p)
        except Exception as e:  # noqa: BLE001 — 사람에게 보여줄 메시지
            errors.append(f"{p.relative_to(root)}: {e}")
            continue
        for key in ("name", "description", "tools", "model"):
            if not fm.get(key):
                errors.append(f"{p.relative_to(root)}: frontmatter `{key}` 없음")
        if fm.get("name") and fm["name"] != p.stem:
            errors.append(f"{p.relative_to(root)}: name({fm['name']})이 파일명과 다름")
        if fm.get("model") and cfg and not is_claude_model(str(fm["model"]), cfg["models"]["pins"]):
            errors.append(f"{p.relative_to(root)}: model {fm['model']!r}는 Claude 모델이 아님")
        agents[p.stem] = fm
    claude_md = root / "CLAUDE.md"
    table = _claude_md_roles(claude_md.read_text(encoding="utf-8")) if claude_md.exists() else set()
    if not claude_md.exists():
        errors.append("CLAUDE.md 없음")
    if set(agents) != table:
        errors.append(f"roster 불일치: CLAUDE.md 표 {sorted(table)} ↔ .claude/agents {sorted(agents)}")
    if cfg:
        roster = {r["role"] for r in cfg.get("roster", [])}
        if roster and roster != set(agents):
            errors.append(f"roster 불일치: factory.yaml {sorted(roster)} ↔ .claude/agents {sorted(agents)}")
        codex_dir = root / ".codex" / "agents"
        if cfg["harness"]["codex"] and codex_dir.is_dir():
            from .detectors import tomllib

            codex = set()
            for t in sorted(codex_dir.glob("*.toml")):
                try:
                    tomllib.loads(t.read_text(encoding="utf-8"))
                    codex.add(t.stem)
                except ValueError as e:
                    errors.append(f"{t.relative_to(root)}: TOML 파싱 실패: {e}")
            if codex != set(agents):
                errors.append(f"roster 불일치: .codex/agents {sorted(codex)} ↔ .claude/agents {sorted(agents)}")
        for rel in VERIFICATION_FILES:
            if not (root / rel).exists():
                errors.append(f"검증 루프 파일 없음: {rel}")
        skills = root / ".claude" / "skills"
        for loop, lp in cfg["loops"].items():
            name = LOOP_SKILLS.get(loop)
            if lp["enabled"] and name and not (skills / name / "SKILL.md").exists():
                msg = f"활성 loop `{loop}` 의 skill(.claude/skills/{name}/SKILL.md)이 없습니다"
                (warnings if loop in PENDING_LOOP_SKILLS else errors).append(msg)
    return errors, warnings


# ------------------------------------------------------------------ verify 실행

def install_hint(unit: dict) -> str | None:
    path = pathlib.Path(unit["path"])
    lang, pm = unit["stack"].get("lang"), unit["stack"].get("pm")
    if lang in ("typescript", "javascript") and not (path / "node_modules").exists() \
            and not (pathlib.Path(unit["repo"]) / "node_modules").exists():
        return f"{pm or 'npm'} install"
    if lang == "python" and pm == "uv" and not (path / ".venv").exists():
        return "uv sync"
    if lang == "python" and pm == "poetry":
        try:
            r = subprocess.run(["poetry", "env", "info", "-p"], cwd=path, capture_output=True, text=True,
                               timeout=30) if _which("poetry") else None
        except subprocess.TimeoutExpired:
            r = None
        if not r or r.returncode != 0:
            return "poetry install"
    return None


def _which(cmd: str) -> bool:
    import shutil

    return shutil.which(cmd) is not None


def _confirm(prompt: str, yes: bool) -> bool:
    if yes:
        return True
    try:
        ans = input(prompt).strip().lower()
    except EOFError:
        return False
    return ans in ("", "y", "yes", "예", "ㅇ")


def _shell() -> str | None:
    """CI 명령은 대개 bash 문법이므로 bash가 있으면 bash로 실행한다(Linux의 /bin/sh=dash 대비)."""
    import shutil

    return shutil.which("bash")


OUTPUT_CAP = 256 * 1024  # 실패 요약용 전체 출력 상한(bin/verify)


def run_cmd(cmd: str, cwd: str, timeout: int, env: dict | None = None) -> dict:
    """명령 실행. 타임아웃이면 프로세스 그룹 전체를 종료한다(watch 모드 테스트·dev 서버 잔존 방지, 리뷰 #8)."""
    import signal

    t0 = dt.datetime.now()
    try:
        if os.name == "nt":
            # Windows: shell=True는 executable에 cmd 형식 인자(/c "...")를 넘겨 bash가 깨진다. bash -c로 직접 실행
            sh = _shell()
            proc = subprocess.Popen([sh, "-c", cmd] if sh else cmd, shell=not sh, cwd=cwd, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, env=env)
        else:
            proc = subprocess.Popen(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    executable=_shell(), start_new_session=True, env=env)
    except OSError as e:
        return {"cmd": cmd, "cwd": cwd, "code": 127, "seconds": 0.0, "tail": str(e)}
    try:
        raw, _ = proc.communicate(timeout=timeout)
        code = proc.returncode
        out = raw.decode(errors="replace")
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":  # 프로세스 트리 전체 종료
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
        raw, _ = proc.communicate()
        code, out = 124, f"타임아웃({timeout}s) — 프로세스 그룹을 종료했습니다\n" + (raw or b"").decode(errors="replace")
    secs = (dt.datetime.now() - t0).total_seconds()
    return {"cmd": cmd, "cwd": cwd, "code": code, "seconds": round(secs, 1),
            "tail": "\n".join(out.strip().splitlines()[-TAIL_LINES:]), "output": out[-OUTPUT_CAP:]}


def verify_plan(unit: dict) -> list[tuple[str, str]]:
    """DoD용 실행 목록: fast → gate 순서, 변경 파일 없음(=test_all 대체) 기준, 같은 명령은 한 번만."""
    from .compose import commands_for

    seen, out = set(), []
    for tier in ("fast", "gate"):
        for name, cmd in commands_for((unit.get("verify") or {}).get(tier) or {}, changed=False):
            if cmd not in seen:
                seen.add(cmd)
                out.append((f"{tier}.{name}", cmd))
    return out


def measured_budgets(cfg: dict, results: list[dict]) -> dict[str, int]:
    """DoD에서 잰 fast tier 시간 → unit별 예산 max(60, ceil(실측 × 2)). 실측이 없는 unit은 뺀다(개편 Phase 3.2)."""
    import math

    out = {}
    for u in cfg["units"]:
        times = [r["seconds"] for r in results if r["unit"] == u["id"] and str(r["kind"]).startswith("fast.")
                 and r.get("code") is not None]  # 건너뛴 명령(확인 거절)은 실측이 아니다
        if times:
            out[u["id"]] = max(60, math.ceil(sum(times) * 2))
    return out


def write_measured_budgets(root: pathlib.Path, cfg: dict, results: list[dict]) -> pathlib.Path | None:
    b = measured_budgets(cfg, results)
    if not b:
        return None
    p = root / "doc" / "bootstrap" / "fast-budget.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rule": "max(60, ceil(DoD fast 실측 × 2))", "units": b}, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")
    return p


def budget_warnings(cfg: dict, results: list[dict]) -> list[str]:
    """fast tier 총 시간이 verification.fast_budget_sec를 넘은 unit — 경고만(DoD 실패 아님, OQ6)."""
    budget = (cfg.get("verification") or {}).get("fast_budget_sec")
    if not budget:
        return []
    out = []
    for u in cfg["units"]:
        total = sum(r["seconds"] for r in results if r["unit"] == u["id"] and str(r["kind"]).startswith("fast."))
        if total > budget:
            out.append(f"[{u['id']}] fast tier {total:.0f}초 — 예산 {budget}초 초과. "
                       "관련 테스트만 도는 fast.test(예: `$CHANGED_FILES` 사용)로 줄이는 것을 권장합니다")
    return out


def run_verify(cfg: dict, yes: bool, timeout: int) -> list[dict]:
    plan = [(u, kind, cmd) for u in cfg["units"] for kind, cmd in verify_plan(u)]
    print("  다음 verify 명령을 **원본 레포 경로에서** 실행합니다 (빌드 산출물이 생길 수 있습니다):")
    for u, kind, cmd in plan:
        print(f"    [{u['id']}] {kind}: {cmd}   ({u['path']})")
    if not _confirm("  계속할까요? [Y/n] ", yes):
        return [{"unit": u["id"], "kind": k, "cmd": c, "cwd": u["path"], "code": None, "seconds": 0,
                 "tail": "사용자가 실행을 건너뛰었습니다"} for u, k, c in plan]
    results = []
    for u in cfg["units"]:
        hint = install_hint(u)
        if hint and _confirm(f"  [{u['id']}] 의존성이 설치되지 않은 것 같습니다. `{hint}` 를 실행할까요? [Y/n] ", yes):
            r = run_cmd(hint, u["path"], timeout)
            results.append({"unit": u["id"], "kind": "install", **r})
            print(f"    {'✓' if r['code'] == 0 else '✗'} [{u['id']}] {hint}")
        for kind, cmd in verify_plan(u):
            r = run_cmd(cmd, u["path"], timeout)
            results.append({"unit": u["id"], "kind": kind, **r})
            print(f"    {'✓' if r['code'] == 0 else '✗'} [{u['id']}] {kind}: {cmd} ({r['seconds']}s)")
    return results


def write_report(root: pathlib.Path, results: list[dict], status: str,
                 warnings: list[str] | None = None) -> pathlib.Path:
    lines = ["# verify 리포트", "", f"- 상태: **{status}**", f"- 실행: {dt.datetime.now():%Y-%m-%d %H:%M}", ""]
    if warnings:
        lines += ["## ⚠ 경고", ""] + [f"- {w}" for w in warnings] + [""]
    lines += ["| unit | 종류 | 명령 | 결과 | 시간 |", "|---|---|---|---|---|"]
    for r in results:
        res = "건너뜀" if r["code"] is None else ("✅ 통과" if r["code"] == 0 else f"❌ 실패({r['code']})")
        lines.append(f"| {r['unit']} | {r['kind']} | `{r['cmd']}` | {res} | {r['seconds']}s |")
    for r in results:
        if r["code"] not in (0, None):
            lines += ["", f"## ❌ [{r['unit']}] {r['kind']}: `{r['cmd']}`", "", f"경로: `{r['cwd']}`", "",
                      "```", r["tail"] or "(출력 없음)", "```"]
    if status != "ready":
        lines += ["", "## 다음 단계", "",
                  "1. 위 실패 원인을 해결합니다(명령이 틀렸다면 `factory.yaml` 의 `units[].verify` 를 고칩니다)",
                  "2. `bin/factory-check` 로 다시 검사합니다"]
    out = root / "doc" / "bootstrap" / "verify-report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        from . import console

        console.build(mode="doc", out=out.with_suffix(".html"), title="verify 리포트",
                      body_md=out.read_text(encoding="utf-8"), meta={"path": "doc/bootstrap/verify-report.md"})
    except Exception as e:  # noqa: BLE001 — HTML 실패가 DoD 판정을 막지 않게
        print(f"  ⚠ verify 리포트 HTML 생성 실패: {e}", file=sys.stderr)
    return out


def check_factory(root: pathlib.Path, *, verify: bool, yes: bool) -> int:
    from .common import read_yaml

    print(f"  팩토리: {root}")
    hits = find_placeholders(root)
    errors, warnings = check_structure(root)
    for w in warnings:
        print(f"  ⚠ {w}")
    ok = True
    if hits:
        ok = False
        print(f"  ✗ placeholder {len(hits)}개:")
        for h in hits[:30]:
            print(f"    {h}")
    else:
        print("  ✓ placeholder 0")
    if errors:
        ok = False
        print(f"  ✗ 구조 오류 {len(errors)}개:")
        for e in errors:
            print(f"    - {e}")
    else:
        print("  ✓ 구조 검사")
    if not verify:
        return 0 if ok else 1
    status_file = root / "doc" / "bootstrap" / "STATUS"
    status_file.parent.mkdir(parents=True, exist_ok=True)
    if not ok:
        status_file.write_text("incomplete\n", encoding="utf-8")
        write_report(root, [], "incomplete")
        return 1
    cfg = read_yaml(root / "factory.yaml")
    timeout = int(os.environ.get("FACTORY_VERIFY_TIMEOUT", "900"))
    results = run_verify(cfg, yes, timeout)
    passed = all(r["code"] == 0 for r in results if r["kind"] != "install")
    status = "ready" if passed else "incomplete"
    status_file.write_text(status + "\n", encoding="utf-8")
    warns = budget_warnings(cfg, results)
    bp = write_measured_budgets(root, cfg, results)
    if bp:
        print(f"  ✓ unit별 fast 예산(DoD 실측 × 2, 최소 60초) → {bp.relative_to(root)}")
    for w in warns:
        print(f"  ⚠ {w}")
    report = write_report(root, results, status, warns)
    print(f"  {'✓' if passed else '✗'} STATUS = {status} → {report.relative_to(root)}")
    return 0 if passed else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="check")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run", help="staging 검사 (--staged와 함께)")
    g.add_argument("--factory", type=pathlib.Path)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    if a.run:
        root = work_dir(a.run) / "staging"
        if not root.is_dir():
            raise BootstrapError("staging이 없습니다")
        return check_factory(root, verify=False, yes=a.yes)
    root = a.factory.expanduser().resolve()
    if not (root / "factory.yaml").exists():
        raise BootstrapError(f"팩토리 디렉토리가 아닙니다(factory.yaml 없음): {root}")
    return check_factory(root, verify=a.verify, yes=a.yes)
