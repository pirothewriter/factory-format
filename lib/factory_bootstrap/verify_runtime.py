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
EXIT_TIMEOUT = 6  # 시간 초과 — 판정 불가(실패 카운트·시도 예산에 넣지 않는다)
# 러너가 남긴 항목별 소요 시간(시간 초과 때 느린 곳을 가리키는 용도)
DURATION_LINE = re.compile(r"^\s*(?:[✓✔√×✗❯↓·-]\s+)?(\S.*?)\s+\(?(\d+(?:\.\d+)?)\s*(ms|s)\)?\s*$")  # vitest/jest
PYTEST_DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s+(?:call|setup|teardown)\s+(\S+)")           # pytest --durations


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


def slowest(output: str, n: int = 5) -> list[dict]:
    """출력에 남은 항목별 소요 시간 상위 n개 — [{"item", "seconds"}]. 시간 초과로 끊긴 실행에서도 끝난 항목까지는 남는다."""
    best: dict[str, float] = {}
    for ln in mask(output).splitlines():
        m = PYTEST_DURATION.match(ln)
        if m:
            item, secs = m.group(2), float(m.group(1))
        else:
            m = DURATION_LINE.match(ln)
            if not m or m.group(1).startswith(("Duration", "Start", "타임아웃")):
                continue
            item, secs = m.group(1).strip(), float(m.group(2)) / (1000 if m.group(3) == "ms" else 1)
        if len(item) > 200:
            item = item[:200] + "…"
        best[item] = max(secs, best.get(item, 0.0))
    top = sorted(best.items(), key=lambda kv: -kv[1])[:n]
    return [{"item": k, "seconds": round(v, 1)} for k, v in top if v > 0]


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


# ------------------------------------------------------------------ 무거운 실행 lock (개편 Phase 3.1)

LOCK_DIR = "logs/.locks"
STALE_LOCK_SEC = 3 * 3600


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":  # Windows의 os.kill(pid, 0)은 프로세스를 종료시키므로 쓰지 않는다
        import ctypes

        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stale(slot: pathlib.Path) -> bool:
    import socket

    try:
        owner = json.loads((slot / "owner.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        try:  # owner.json을 쓰기 전 순간일 수 있다 — 오래된 빈 lock만 회수
            return time.time() - slot.stat().st_mtime > 60
        except OSError:
            return True
    if time.time() - float(owner.get("started", 0)) > STALE_LOCK_SEC:
        return True
    return owner.get("host") == socket.gethostname() and not _pid_alive(int(owner.get("pid", 0)))


class HeavyLock:
    """무거운 실행(gate tier·test_all 대체·재실행) 동시 상한. 원자적 mkdir(`logs/.locks/heavy-N`)이라 OS를 가리지 않는다.

    `execution.heavy_concurrency`(기본 1)개 슬롯. 프로세스가 없거나 3시간 넘은 lock은 회수한다.
    """

    def __init__(self, root: pathlib.Path, slots: int = 1, label: str = "", poll: float = 1.0):
        self.dir, self.slots, self.label, self.poll = root / LOCK_DIR, max(1, int(slots or 1)), label, poll
        self.slot: pathlib.Path | None = None
        self.waited_s = 0.0

    def __enter__(self):
        import socket
        import sys

        self.dir.mkdir(parents=True, exist_ok=True)
        t0, told = time.monotonic(), False
        while True:
            for i in range(self.slots):
                slot = self.dir / f"heavy-{i}"
                try:
                    slot.mkdir()
                except FileExistsError:
                    if _stale(slot):
                        import shutil

                        shutil.rmtree(slot, ignore_errors=True)
                    continue
                (slot / "owner.json").write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(),
                                                             "started": time.time(), "label": self.label}),
                                                 encoding="utf-8")
                self.slot = slot
                self.waited_s = round(time.monotonic() - t0, 1)
                return self
            if not told:
                print(f"  ⏳ 무거운 검증 대기 — 다른 실행이 끝나면 시작합니다(동시 {self.slots}개, {self.dir})", file=sys.stderr)
                told = True
            time.sleep(self.poll)

    def __exit__(self, *exc):
        if self.slot:
            import shutil

            shutil.rmtree(self.slot, ignore_errors=True)
            self.slot = None
        return False


MEASURED_BUDGET = "doc/bootstrap/fast-budget.json"


def fast_budget(root: pathlib.Path, cfg: dict, unit: dict) -> int | None:
    """fast tier 예산(초): units[].fast_budget_sec(수동) → DoD 실측(doc/bootstrap/fast-budget.json) → verification.fast_budget_sec."""
    if unit.get("fast_budget_sec"):
        return int(unit["fast_budget_sec"])
    p = root / MEASURED_BUDGET
    if p.is_file():
        try:
            v = (json.loads(p.read_text(encoding="utf-8")).get("units") or {}).get(unit["id"])
            if v:
                return int(v)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass
    return (cfg.get("verification") or {}).get("fast_budget_sec")


class _NoLock:
    waited_s = 0.0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def run_command(name: str, cmd: str, cwd: pathlib.Path, env: dict, *, timeout: int, reruns: int,
                out_cfg: dict, junit: pathlib.Path | None, quarantined: set[str], rerun_lock=None) -> dict:
    """rerun_lock: 재실행 전에 잡을 lock(이미 무거운 lock 안이면 None). flaky 판정은 단독 재실행으로만 한다.

    시간 초과는 재실행하지 않는다 — 같은 범위를 다시 돌려도 대개 또 넘고(실측 39건 중 28건), 판정 정보도 늘지 않는다.
    대신 끊기기 전까지 끝난 항목 중 느린 것을 남긴다(`slowest`).
    """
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
        rec.update(status="timeout", timeout_s=timeout, slowest=slowest(out))
        return rec
    names = {f["test"] for f in fails}
    if names and quarantined and names <= quarantined:
        rec["status"] = "quarantined"
        return rec
    # 같은 코드로 재실행해 결과가 바뀌면 flaky — 통과로 치지 않는다(retry-as-fix 차단). 재실행은 단독(lock 안)으로
    with (rerun_lock or _NoLock()):
        for _ in range(reruns):
            rr = _run(cmd, cwd, env, timeout)
            rec.setdefault("reruns", []).append({"code": rr["code"], "duration_s": rr["seconds"], "alone": True})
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
    slots = int((cfg.get("execution") or {}).get("heavy_concurrency") or 1)
    fallback = tier_map.get(FALLBACK_KEY)
    heavy = tier == "gate" or bool(fallback and any(c == fallback for _, c in cmds))
    label = f"{slug}:{task or unit['id']}:{tier}"
    lock = HeavyLock(root, slots, label) if heavy else _NoLock()
    t0 = time.monotonic()
    with lock:
        results = [run_command(n, c, workdir, env, timeout=TIMEOUTS[tier], reruns=reruns, out_cfg=vcfg.get("output") or {},
                               junit=junit, quarantined=quarantined,
                               rerun_lock=None if heavy else HeavyLock(root, slots, label + ":rerun")) for n, c in cmds]
    attempt = {"tier": tier, "expect": expect, "base_sha": base_sha, "head_sha": _head(workdir),
               **({"heavy": True, "lock_wait_s": lock.waited_s} if heavy else {}),
               "changed_files": changed[:200], "commands": results,
               "duration_s": round(time.monotonic() - t0, 1),
               "flaky": [f["test"] for r in results if r["status"] == "flaky" for f in r.get("failures", [])]
                        or [r["name"] for r in results if r["status"] == "flaky" and not r.get("failures")],
               "quarantined": [f["test"] for r in results if r["status"] == "quarantined" for f in r.get("failures", [])]}
    if expect == "red":
        # 시간 초과는 red가 아니다 — check가 구현을 요구해서 실패했는지 알 수 없다
        attempt["red"] = ("ok" if any(r["status"] not in ("pass", "timeout") for r in results)
                          else "timeout" if any(r["status"] == "timeout" for r in results) else "unexpected-pass")
    in_git = (workdir / ".git").exists() or _in_git(workdir)
    if in_git:
        attempt["diff_sha"] = diff_sha(workdir, base_sha, changed)
    if tier == "fast" and expect == "green" and vcfg.get("test_integrity", True) and in_git:
        from . import test_integrity

        attempt["test_integrity"] = test_integrity.run(workdir, base_sha, globs)
    budget = fast_budget(root, cfg, unit)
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
    """0 통과 · 1 실패(fail, red unexpected-pass, red-check 실패) · 6 시간 초과(판정 불가) · 5 flaky만.

    실패와 시간 초과가 함께 있으면 실패(1)다 — 실패에는 고칠 정보가 있다."""
    if attempt.get("expect") == "red":
        return {"ok": 0, "timeout": EXIT_TIMEOUT}.get(attempt.get("red"), 1)
    st = [c["status"] for c in attempt["commands"]]
    if "fail" in st:
        return 1
    rc = (attempt.get("red_check") or {}).get("result")
    if rc in ("non-discriminating", "no-tests", "error"):
        return 1
    if "timeout" in st or rc == "timeout":
        return EXIT_TIMEOUT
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
        if c["status"] == "timeout" and c.get("slowest"):
            lines.append("      끊기기 전까지 느렸던 항목:")
            lines += [f"        {s['seconds']}s  {s['item']}" for s in c["slowest"]]
        if c["status"] in ("fail", "timeout") and c.get("excerpt"):
            lines += ["      " + x for x in c["excerpt"].splitlines()]
    if attempt.get("expect") == "red":
        lines.append(f"  red: {attempt['red']}" + RED_NOTE.get(attempt["red"], ""))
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
    if exit_code(attempt) == EXIT_TIMEOUT:
        lines += timeout_advice(attempt)
    return "\n".join(lines)


RED_NOTE = {"unexpected-pass": "  ← check가 구현 없이도 통과합니다(아직 아무것도 검사하지 않음)",
            "timeout": "  ← 시간 초과는 red가 아닙니다(check가 구현을 요구하는지 알 수 없음)"}


def timeout_advice(attempt: dict) -> list[str]:
    """시간 초과(종료 코드 6) 안내 — 실패로 세지 않고, 같은 범위를 그대로 다시 돌리지 않게."""
    n = len(attempt.get("changed_files") or [])
    lim = next((c.get("timeout_s") for c in attempt["commands"] if c["status"] == "timeout"), None)
    rc = (attempt.get("red_check") or {}).get("result") == "timeout"
    return [f"  ⏱ 시간 초과{f'({lim}초)' if lim else ''}{' — red-check 사본' if rc else ''} — 판정 불가입니다. "
            "실패 카운트·시도 예산에 넣지 않습니다",
            f"    같은 범위를 그대로 다시 돌리지 마세요. 위 느린 항목과 선택 범위(변경 파일 {n}개 → `$CHANGED_FILES`)를 보고, "
            "다른 검증이 동시에 돌고 있지 않았는지 확인하세요"]


# ------------------------------------------------------------------ fast lane 전달 전 확인 (개편 Phase 1.1)

LOCK_FILE_RE = re.compile(r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|poetry\.lock|uv\.lock|Cargo\.lock|go\.sum|"
                          r"Gemfile\.lock|composer\.lock|Pipfile\.lock|[^/]+\.lock)$")
DEFAULT_FAST_LANE_DIFF_MAX = 400


def diff_lines(workdir: pathlib.Path, base_sha: str | None) -> int:
    """base 대비 추가+삭제 줄 수(lock 파일·바이너리 제외, untracked 파일은 줄 수를 더한다)."""
    total = 0
    if base_sha:
        out = git_out(workdir, "diff", "--numstat", "--relative", base_sha)
        for ln in out.splitlines():
            parts = ln.split("\t")
            if len(parts) == 3 and parts[0].isdigit() and not LOCK_FILE_RE.search(parts[2]):
                total += int(parts[0]) + int(parts[1])
    for f in git_out(workdir, "ls-files", "--others", "--exclude-standard").splitlines():
        if f.strip() and not LOCK_FILE_RE.search(f):
            try:
                total += (workdir / f).read_text(encoding="utf-8", errors="ignore").count("\n")
            except OSError:
                pass
    return total


def fast_lane_check(root: pathlib.Path, cfg: dict, unit: dict, slug: str) -> dict:
    """fast lane(`/quick`) 전달 전 기계 확인. {code, line, reasons}.

    0 전달 가능 · 1 아직 안 됨(고치고 다시) · 3 정식 plan으로 승격.
    증거는 `bin/verify <unit> <slug> --tier fast`(task 없음)가 남긴 `logs/evidence/<slug>/<unit>-fast.json`.
    """
    fl = cfg.get("fast_lane") or {}
    diff_max = int(fl.get("diff_lines_max") or DEFAULT_FAST_LANE_DIFF_MAX)
    workdir, base_sha = resolve_workdir(root, unit, slug)
    data = evidence.load(evidence.evidence_path(root, slug, f"{unit['id']}-fast")) or {}
    reasons: list[str] = []

    def out(code: int, line: str) -> dict:
        return {"code": code, "line": line, "reasons": reasons, "unit": unit["id"]}

    dirty = [ln for ln in git_out(workdir, "status", "--porcelain").splitlines() if ln.strip()]
    if dirty:
        return out(1, f"worktree에 커밋하지 않은 변경 {len(dirty)}개 — 커밋한 뒤 다시 확인하세요")
    changed = changed_files(workdir, base_sha)
    if not changed:
        return out(1, "base 대비 변경이 없습니다")
    zones = evidence.touched_zones(unit, changed)
    if zones.get("red"):
        reasons.append(f"red zone(risk_paths): {', '.join(zones['red'][:5])}")
        return out(3, "red zone(risk_paths)을 바꿨습니다 — fast lane 대상이 아닙니다. 계획서를 /plan-spec 입력으로 승격하세요")
    n = diff_lines(workdir, base_sha)
    if n > diff_max:
        reasons.append(f"diff {n}줄 > 상한 {diff_max}줄(lock 파일 제외)")
        return out(3, f"diff가 {n}줄로 fast lane 상한({diff_max}줄)을 넘습니다 — 정식 plan으로 승격하세요")
    green = next((a for a in reversed(data.get("attempts") or [])
                  if a.get("tier") == "fast" and a.get("expect", "green") == "green"), None)
    if not green:
        return out(1, f"fast green 기록이 없습니다 — bin/verify {unit['id']} {slug} --tier fast")
    if exit_code(green) != 0:
        return out(1, "마지막 fast 실행이 통과하지 않았습니다")
    if green.get("diff_sha") != diff_sha(workdir, base_sha, changed):
        return out(1, f"fast green 이후 코드가 바뀌었습니다 — bin/verify {unit['id']} {slug} --tier fast 를 다시 실행하세요")
    ti = green.get("test_integrity") or {}
    if ti.get("result") == "weakened" and (cfg.get("verification") or {}).get("test_integrity", True):
        from .test_integrity import describe

        reasons += [describe(f) for f in ti.get("findings") or []]
        return out(3, "기존 테스트 약화가 감지됐습니다 — fast lane으로 넘길 수 없습니다(정식 plan의 L2 리뷰로)")
    if zones.get("yellow") and not evidence.characterized(data, unit):
        reasons.append(f"yellow zone: {', '.join(zones['yellow'][:5])}")
        return out(1, "yellow zone을 바꿨는데 현재 동작을 고정한 기록(테스트만 바꾼 fast green)이 없습니다 — "
                      "characterization 테스트를 먼저 커밋·green으로 남기세요")
    reasons.append(f"변경 {len(changed)}개 파일 · diff {n}줄 · fast green {green.get('duration_s', '-')}초")
    return out(0, "fast lane 전달 가능 — bin/wt push 후 gh pr create --draft")


__all__ = ["FIXED_ENV", "FALLBACK_KEY", "verify_tier", "exit_code", "update_budget", "render_table", "summarize",
           "mask", "parse_junit", "failure_names", "match_any", "changed_files", "build_env",
           "fast_lane_check", "diff_lines",
           "HeavyLock", "fast_budget"]
