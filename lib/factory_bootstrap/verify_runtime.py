"""bin/verify 런타임 — tier 실행·실패 요약·고정 환경·flaky 판별·red 기대·예산 (agentic-verification-loop §3)

생성된 팩토리의 bin/verify가 런타임 사본(.factory/lib)으로 쓴다.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET

from . import evidence
from .check import run_cmd
from .common import BootstrapError
from .compose import FALLBACK_KEY, commands_for

# 결정성: 기존 환경은 보존하고 아래 값만 덮어쓴다(비밀 변수를 지우거나 새로 넣지 않는다)
FIXED_ENV = {"CI": "1", "TZ": "UTC", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PYTHONHASHSEED": "0",
             "NO_COLOR": "1", "FORCE_COLOR": "0"}
TIMEOUTS = {"fast": 300, "gate": 1800}
FAIL_LINE = re.compile(r"(\bFAIL(?:ED)?\b|\bERROR\b|\bError\b|error:|AssertionError|\bassert\b|Expected|✗|×|"
                       r"BUILD FAILED|Traceback|panicked|Exception)")
TEST_NAME_PATTERNS = [
    re.compile(r"^FAILED\s+(\S+::\S+)"),                         # pytest -q 요약
    re.compile(r"^\s*(?:FAIL|✗|×)\s+(\S.*?)(?:\s+\[\d+.*)?$"),  # vitest/jest
    re.compile(r"^(\S+ > .+?) FAILED$"),                          # gradle
    re.compile(r"^\[ERROR\]\s+(\S+\.\S+:\d*)"),                   # surefire
]
SECRET_PATTERNS = [
    re.compile(r"(\b[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)\b\s*[=:]\s*)(\S+)"),
    re.compile(r"(Bearer\s+)([A-Za-z0-9._~+/=-]{8,})"),
]
BUDGET_FILE = "_budget.json"


# ------------------------------------------------------------------ 출력 처리

def mask(text: str) -> str:
    for pat in SECRET_PATTERNS:
        text = pat.sub(lambda m: m.group(1) + "***", text)
    return text


def failure_names(output: str) -> list[str]:
    names = []
    for ln in output.splitlines():
        for pat in TEST_NAME_PATTERNS:
            m = pat.match(ln.rstrip())
            if m:
                name = m.group(1).strip()
                if name not in names:
                    names.append(name)
                break
    return names


def summarize(output: str, max_lines: int = 40, max_bytes: int = 4096) -> str:
    """실패 신호 줄과 그 뒤 3줄만 남긴다. 신호가 없으면 마지막 max_lines줄. 비밀 값은 먼저 마스킹."""
    lines = mask(output).splitlines()
    keep: list[int] = []
    for i, ln in enumerate(lines):
        if FAIL_LINE.search(ln):
            keep.extend(range(i, min(i + 4, len(lines))))
    idx = sorted(dict.fromkeys(keep)) if keep else list(range(max(0, len(lines) - max_lines), len(lines)))
    out, prev = [], None
    for i in idx[: max_lines * 3]:
        if prev is not None and i != prev + 1:
            out.append("…")
        out.append(lines[i])
        prev = i
    text = "\n".join(out[: max_lines if not keep else max_lines * 3])
    data = text.encode()
    if len(data) > max_bytes:
        text = data[:max_bytes].decode(errors="ignore") + "\n…(잘림)"
    return text


def parse_junit(path: pathlib.Path) -> list[dict]:
    """JUnit XML(여러 파일 glob 가능)에서 실패·오류 테스트 이름과 메시지 첫 줄."""
    out = []
    for p in sorted(path.parent.glob(path.name)) if any(c in path.name for c in "*?") else [path]:
        try:
            tree = ET.parse(p)
        except (ET.ParseError, OSError):
            continue
        for tc in tree.iter("testcase"):
            for tag in ("failure", "error"):
                el = tc.find(tag)
                if el is not None:
                    name = ".".join(x for x in (tc.get("classname"), tc.get("name")) if x)
                    msg = (el.get("message") or el.text or "").strip().splitlines()
                    out.append({"test": name, "msg": mask(msg[0] if msg else tag)[:300]})
    return out


# ------------------------------------------------------------------ 파일·glob

def glob_to_re(glob: str) -> re.Pattern:
    """`**/` = 0개 이상 디렉토리, `**` = 무엇이든, `*` = 경로 구분자 제외. `/`가 없는 glob은 어느 깊이든 basename에 맞춘다."""
    i, out = 0, ""
    while i < len(glob):
        if glob.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif glob.startswith("**", i):
            out += r".*"
            i += 2
        elif glob[i] == "*":
            out += r"[^/]*"
            i += 1
        elif glob[i] == "?":
            out += r"[^/]"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return re.compile(rf"^(?:.*/)?{out}$" if "/" not in glob else rf"^{out}$")


def match_any(path: str, globs: list[str]) -> bool:
    return any(glob_to_re(g).match(path) for g in globs)


def git_out(cwd: pathlib.Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise BootstrapError(f"git {' '.join(args)} 실패: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def changed_files(cwd: pathlib.Path, base_sha: str | None) -> list[str]:
    """base 대비 변경(삭제 제외) + untracked. 경로는 cwd 기준 상대 경로."""
    files: list[str] = []
    if base_sha:
        files += git_out(cwd, "diff", "--name-only", "--diff-filter=d", "--relative", base_sha).splitlines()
    files += git_out(cwd, "ls-files", "--others", "--exclude-standard").splitlines()
    return [f for f in dict.fromkeys(files) if f.strip()]


# ------------------------------------------------------------------ worktree 해석

def resolve_workdir(root: pathlib.Path, unit: dict, slug: str) -> tuple[pathlib.Path, str | None]:
    """bin/wt index에서 (unit 작업 경로, base_sha)."""
    idx_path = root / ".worktrees" / "index.json"
    if not idx_path.is_file():
        raise BootstrapError(f"worktree가 없습니다: {unit['id']}/{slug} (먼저 bin/wt create {unit['id']} {slug})")
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    slug = evidence.norm_slug(slug)
    repo = pathlib.Path(unit["repo"]).expanduser().resolve()
    for e in idx.get("worktrees", []):
        if e["repo"] == str(repo) and e["slug"] == slug and pathlib.Path(e["path"]).is_dir():
            sub = pathlib.Path(unit["path"]).expanduser().resolve().relative_to(repo)
            wd = pathlib.Path(e["path"]) / sub if str(sub) != "." else pathlib.Path(e["path"])
            return wd, e.get("base_sha")
    raise BootstrapError(f"worktree가 없습니다: {unit['id']}/{slug} (먼저 bin/wt create {unit['id']} {slug})")


# ------------------------------------------------------------------ 실행

def build_env(seed_key: str, changed: list[str], tests: list[str]) -> dict:
    import hashlib

    env = dict(os.environ)
    env.update(FIXED_ENV)
    env["FACTORY_SEED"] = str(int(hashlib.sha1(seed_key.encode()).hexdigest()[:8], 16))
    env["CHANGED_FILES"] = " ".join(changed)
    env["CHANGED_TESTS"] = " ".join(tests)
    return env


def _run(cmd: str, cwd: pathlib.Path, env: dict, timeout: int) -> dict:
    return run_cmd(cmd, str(cwd), timeout, env=env)


def _full_output(r: dict) -> str:
    return r.get("output") or r.get("tail", "")


def run_command(name: str, cmd: str, cwd: pathlib.Path, env: dict, *, timeout: int, reruns: int,
                out_cfg: dict, junit: pathlib.Path | None, quarantined: set[str]) -> dict:
    r = _run(cmd, cwd, env, timeout)
    rec = {"name": name, "cmd": cmd, "code": r["code"], "duration_s": r["seconds"]}
    if r["code"] == 0:
        rec["status"] = "pass"
        return rec
    out = _full_output(r)
    fails = parse_junit(junit) if junit else []
    if not fails:
        fails = [{"test": n} for n in failure_names(out)]
    rec["failures"] = fails[:50]
    rec["excerpt"] = summarize(out, out_cfg.get("max_lines_per_failure", 40), out_cfg.get("max_bytes_per_command", 4096))
    if r["code"] == 124:
        rec["status"] = "timeout"
        return rec
    names = {f["test"] for f in fails}
    if names and quarantined and names <= quarantined:
        rec["status"] = "quarantined"
        return rec
    # 같은 코드로 재실행해 결과가 바뀌면 flaky — 통과로 치지 않는다(retry-as-fix 차단)
    for _ in range(reruns):
        rr = _run(cmd, cwd, env, timeout)
        rec.setdefault("reruns", []).append({"code": rr["code"], "duration_s": rr["seconds"]})
        if rr["code"] == 0:
            rec["status"] = "flaky"
            return rec
    rec["status"] = "fail"
    return rec


def _target(root: pathlib.Path, unit: dict, slug: str, task: str | None, workdir: pathlib.Path | None,
            base_sha: str | None, prefer_task_base: bool) -> tuple[pathlib.Path, str | None]:
    if workdir is None:
        workdir, base_sha = resolve_workdir(root, unit, slug)
    if task and prefer_task_base:
        tb = evidence.task_base(evidence.load(evidence.evidence_path(root, slug, task)))
        if tb:
            base_sha = tb
    return workdir, base_sha


def reusable_green(root: pathlib.Path, unit: dict, slug: str, task: str, *, red_check: bool,
                   workdir: pathlib.Path | None = None, base_sha: str | None = None,
                   prefer_task_base: bool = True) -> dict | None:
    """같은 코드(head·diff 지문)·같은 명령으로 이미 통과한 마지막 fast green 시도. 없으면 None.

    verify loop의 L0가 engineer의 마지막 green을 다시 돌리지 않게 한다. 실패한 시도와,
    red-check가 요구되는데 그 결과가 없는 시도는 재사용하지 않는다."""
    data = evidence.load(evidence.evidence_path(root, slug, task)) or {}
    last = next((a for a in reversed(data.get("attempts") or [])
                 if a.get("tier") == "fast" and a.get("expect", "green") == "green"), None)
    if not last or not last.get("diff_sha") or exit_code(last) != 0:
        return None
    if red_check and not last.get("red_check"):
        return None
    workdir, base_sha = _target(root, unit, slug, task, workdir, base_sha, prefer_task_base)
    changed = changed_files(workdir, base_sha)
    if last.get("head_sha") != _head(workdir) or last["diff_sha"] != diff_sha(workdir, base_sha, changed):
        return None
    globs = (unit.get("tests") or {}).get("globs") or []
    tier_map = (unit.get("verify") or {}).get("fast") or {}
    cmds = commands_for(tier_map, changed={"CHANGED_FILES": bool(changed),
                                           "CHANGED_TESTS": any(match_any(f, globs) for f in changed)})
    if [c.get("cmd") for c in last.get("commands") or []] != [c for _, c in cmds]:
        return None
    return last


def verify_tier(root: pathlib.Path, cfg: dict, unit: dict, slug: str, tier: str, *, task: str | None = None,
                expect: str = "green", only: str | None = None, workdir: pathlib.Path | None = None,
                base_sha: str | None = None, prefer_task_base: bool = True) -> dict:
    """한 tier를 실행해 attempt dict를 돌려준다(저장은 호출자).

    변경 파일의 기준은 task가 있으면 task 시작 시점(evidence.task_base) — 같은 worktree에서 앞 task가
    커밋된 뒤에도 이번 task의 변경만 본다. 없으면 worktree 생성 시점(bin/wt base_sha).
    """
    workdir, base_sha = _target(root, unit, slug, task, workdir, base_sha, prefer_task_base)
    vcfg = cfg.get("verification") or {}
    tests_cfg = unit.get("tests") or {}
    globs = tests_cfg.get("globs") or []
    changed = changed_files(workdir, base_sha) if (workdir / ".git").exists() or _in_git(workdir) else []
    changed_tests = [f for f in changed if match_any(f, globs)]
    env = build_env(f"{slug}:{task or unit['id']}", changed, changed_tests)
    tier_map = (unit.get("verify") or {}).get(tier) or {}
    cmds = commands_for(tier_map, changed={"CHANGED_FILES": bool(changed), "CHANGED_TESTS": bool(changed_tests)})
    if expect == "red":
        cmds = [(n, c) for n, c in cmds if n == "test"]
        if not cmds:
            raise BootstrapError(f"units.{unit['id']}.verify.{tier}.test 가 없어 red를 확인할 수 없습니다")
    if only:
        cmds = [(n, c) for n, c in cmds if n == only]
        if not cmds:
            raise BootstrapError(f"verify.{tier}에 '{only}' 명령이 없습니다")
    junit = (workdir / tests_cfg["junit"]) if tests_cfg.get("junit") else None
    quarantined = evidence.open_quarantine(root, unit["id"])
    flaky_cfg = vcfg.get("flaky") or {"reruns": 1}
    reruns = 0 if expect == "red" else int(flaky_cfg.get("reruns", 1))
    t0 = time.monotonic()
    results = [run_command(n, c, workdir, env, timeout=TIMEOUTS[tier], reruns=reruns, out_cfg=vcfg.get("output") or {},
                           junit=junit, quarantined=quarantined) for n, c in cmds]
    attempt = {"tier": tier, "expect": expect, "base_sha": base_sha, "head_sha": _head(workdir),
               "changed_files": changed[:200], "commands": results,
               "duration_s": round(time.monotonic() - t0, 1),
               "flaky": [f["test"] for r in results if r["status"] == "flaky" for f in r.get("failures", [])]
                        or [r["name"] for r in results if r["status"] == "flaky" and not r.get("failures")],
               "quarantined": [f["test"] for r in results if r["status"] == "quarantined" for f in r.get("failures", [])]}
    if expect == "red":
        attempt["red"] = "ok" if any(r["status"] != "pass" for r in results) else "unexpected-pass"
    in_git = (workdir / ".git").exists() or _in_git(workdir)
    if in_git:
        attempt["diff_sha"] = diff_sha(workdir, base_sha, changed)
    if tier == "fast" and expect == "green" and vcfg.get("test_integrity", True) and in_git:
        from . import test_integrity

        attempt["test_integrity"] = test_integrity.run(workdir, base_sha, globs)
    budget = vcfg.get("fast_budget_sec")
    if tier == "fast" and expect == "green" and budget:
        attempt["budget_exceeded"] = attempt["duration_s"] > budget
    return attempt


def diff_sha(workdir: pathlib.Path, base_sha: str | None, changed: list[str]) -> str:
    """작업 내용 지문 — base 대비 diff + 변경 파일 내용. 같은 지문에서 같은 실패면 진전 없음(NO_PROGRESS)."""
    import hashlib

    h = hashlib.sha256()
    if base_sha:
        h.update(subprocess.run(["git", "diff", "--no-color", base_sha], cwd=workdir, capture_output=True).stdout)
    for f in sorted(changed):
        h.update(f.encode("utf-8"))
        try:
            h.update((workdir / f).read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:16]


def _in_git(p: pathlib.Path) -> bool:
    return subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=p, capture_output=True).returncode == 0


def _head(p: pathlib.Path) -> str | None:
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=p, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def exit_code(attempt: dict) -> int:
    """0 통과 · 1 실패(fail/timeout, red unexpected-pass, red-check 실패) · 5 flaky만."""
    if attempt.get("expect") == "red":
        return 0 if attempt.get("red") == "ok" else 1
    st = [c["status"] for c in attempt["commands"]]
    if any(s in ("fail", "timeout") for s in st):
        return 1
    rc = (attempt.get("red_check") or {}).get("result")
    if rc in ("non-discriminating", "no-tests", "error"):
        return 1
    if "flaky" in st:
        return 5
    return 0


# ------------------------------------------------------------------ 예산 (OQ6)

def update_budget(root: pathlib.Path, unit_id: str, exceeded: bool, alert_after: int) -> tuple[int, bool]:
    """unit별 연속 초과 횟수 갱신. (현재 연속 횟수, 알림 여부)"""
    path = root / evidence.EVIDENCE_DIR / BUDGET_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        data = {}
    n = data.get(unit_id, 0) + 1 if exceeded else 0
    data[unit_id] = n
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return n, exceeded and n >= alert_after


# ------------------------------------------------------------------ 출력 표

STATUS_MARK = {"pass": "✓", "fail": "✗", "flaky": "≈", "quarantined": "⊘", "timeout": "⏱", "skipped": "-"}


def render_table(unit_id: str, attempt: dict) -> str:
    lines = [f"[{unit_id}] {attempt['tier']}{' (red 기대)' if attempt.get('expect') == 'red' else ''} "
             f"— {attempt['duration_s']}s"]
    for c in attempt["commands"]:
        lines.append(f"  {STATUS_MARK.get(c['status'], '?')} {c['name']:<10} {c['status']:<11} {c['duration_s']}s  `{c['cmd']}`")
        for f in c.get("failures", [])[:10]:
            lines.append(f"      - {f['test']}" + (f": {f['msg']}" if f.get("msg") else ""))
        if c["status"] in ("fail", "timeout") and c.get("excerpt"):
            lines += ["      " + x for x in c["excerpt"].splitlines()]
    if attempt.get("expect") == "red":
        lines.append(f"  red: {attempt['red']}" + ("  ← check가 구현 없이도 통과합니다(아직 아무것도 검사하지 않음)"
                                                   if attempt["red"] == "unexpected-pass" else ""))
    rc = attempt.get("red_check")
    if rc:
        lines.append(f"  red-check: {rc['result']}" + (f" ({rc.get('failure_kind')})" if rc.get("failure_kind") else "")
                     + (f" — {rc['note']}" if rc.get("note") else ""))
    ti = attempt.get("test_integrity")
    if ti and ti.get("result") == "weakened":
        from .test_integrity import describe

        lines.append("  ⚠ 테스트 약화 감지 — dark로 통과하지 못하고 L2 리뷰로 갑니다")
        lines += [f"      - {describe(f)}" for f in ti["findings"][:10]]
    if attempt.get("flaky"):
        lines.append(f"  flaky:{', '.join(attempt['flaky'])} — 통과로 치지 않습니다(doc/quarantine.md 등록 대상)")
    if attempt.get("budget_exceeded"):
        lines.append("  ⚠ fast tier 예산 초과")
    return "\n".join(lines)


__all__ = ["FIXED_ENV", "FALLBACK_KEY", "verify_tier", "exit_code", "update_budget", "render_table", "summarize",
           "mask", "parse_junit", "failure_names", "match_any", "changed_files", "build_env"]
