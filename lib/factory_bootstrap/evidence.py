"""task 검증 증거(logs/evidence/<slug>/<task>.json) — 파싱·저장·판정·렌더 (agentic-verification-loop)

생성된 팩토리의 bin/evidence·bin/verify가 런타임 사본(.factory/lib)으로 쓴다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import tempfile

from .common import BootstrapError, validate

# spec 디렉토리 이름 = slug: <intake 연월일>-<한글 요약> (예: 20261016-채팅-스크롤-버그-수정). 예전 영문 slug도 허용
SLUG_RE = re.compile(r"^[0-9A-Za-z가-힣][0-9A-Za-z가-힣._-]{0,79}$")
# task id(1.2) 또는 unit 단위 tier 증거 키(api-gate)
KEY_RE = re.compile(r"^(?:\d+(?:\.\d+){0,3}|[a-z0-9][a-z0-9-]{0,63}-(?:fast|gate))$")
CHECK_KINDS = ("unit", "integration", "e2e", "property", "model", "differential", "refactor", "n/a")
STRENGTHS = ("S0", "S1", "S2", "S3", "S4")
EVIDENCE_DIR = "logs/evidence"
_DASH = r"\s*[—–-]{1,2}\s*"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ 경로

def norm_slug(slug: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", slug or "")


def evidence_path(root: pathlib.Path, slug: str, key: str) -> pathlib.Path:
    """slug·key를 검증하고 logs/evidence/<slug>/<key>.json 경로를 돌려준다(경로 탈출 방지)."""
    slug = norm_slug(slug)
    if not SLUG_RE.match(slug or "") or ".." in slug:
        raise BootstrapError(f"잘못된 slug: {slug!r}")
    if not KEY_RE.match(key or ""):
        raise BootstrapError(f"잘못된 task/key: {key!r} (예: 1.2 또는 api-gate)")
    base = (root / EVIDENCE_DIR).resolve()
    path = (base / slug / f"{key}.json").resolve()
    if base not in path.parents:
        raise BootstrapError(f"증거 경로가 {EVIDENCE_DIR} 밖입니다: {path}")
    return path


# ------------------------------------------------------------------ 03-tasks.md 파싱

def _task_block(md: str, task: str) -> tuple[str, str]:
    lines = md.splitlines()
    head = re.compile(rf"^###\s+Task\s+{re.escape(task)}:\s*(.+?)\s*$")
    for i, ln in enumerate(lines):
        m = head.match(ln)
        if not m:
            continue
        body = []
        for nxt in lines[i + 1:]:
            if nxt.startswith("### ") or nxt.startswith("## "):
                break
            body.append(nxt)
        title = re.sub(r"\s*\[(MVP|P\d)\]\s*", " ", m.group(1)).strip()
        return title, "\n".join(body)
    raise BootstrapError(f"03-tasks.md에 Task {task}가 없습니다")


def parse_check(value: str | None) -> dict:
    """`unit: <ref>` · `n/a — 사유` · `refactor — 사유` · (없음 → missing)."""
    v = (value or "").strip().strip("`")
    if not v:
        return {"kind": "missing", "ref": None, "reason": None}
    m = re.match(rf"^(n/a|refactor)(?:{_DASH}|\s*[:(]\s*)?(.*?)\)?$", v, re.I)
    if m:
        return {"kind": m.group(1).lower(), "ref": None, "reason": m.group(2).strip() or None}
    m = re.match(r"^([a-z/]+)\s*:\s*(.+)$", v, re.I)
    if m and m.group(1).lower() in CHECK_KINDS:
        return {"kind": m.group(1).lower(), "ref": m.group(2).strip().strip("`"), "reason": None}
    return {"kind": "unit", "ref": v, "reason": None}  # 종류 생략 = 단위 테스트 참조


def _field(body: str, name: str) -> str | None:
    m = re.search(rf"^\*\*{re.escape(name)}:\*\*\s*(.*)$", body, re.M)
    return m.group(1).strip() if m else None


def _criteria_table(body: str) -> list[dict]:
    m = re.search(r"^\*\*Criteria→Check:\*\*\s*$", body, re.M)
    if not m:
        return []
    rows = []
    for ln in body[m.end():].lstrip("\n").splitlines():
        if not ln.strip().startswith("|"):
            break
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 2 or set(cells[0]) <= set("-: ") or cells[0] in ("기준", "Criterion", "Criteria"):
            continue
        rows.append({"id": f"AC{len(rows) + 1}", "text": cells[0], "check_ref": cells[1].strip("`") or None})
    return rows


def _criteria_checkboxes(body: str) -> list[dict]:
    m = re.search(r"^\*\*Acceptance Criteria:\*\*\s*$", body, re.M)
    if not m:
        return []
    out = []
    for ln in body[m.end():].lstrip("\n").splitlines():
        c = re.match(r"^\s*-\s*\[[ xX]\]\s*(.+)$", ln)
        if not c:
            if ln.strip():
                break
            continue
        out.append({"id": f"AC{len(out) + 1}", "text": c.group(1).strip(), "check_ref": None})
    return out


def _paths_field(body: str) -> list[str]:
    """task가 바꿀 경로 — `**Paths:**` 한 줄(쉼표·공백 구분) 또는 `**Files to Modify:**` 목록의 백틱 경로."""
    line = _field(body, "Paths")
    if line:
        return [x.strip().strip("`") for x in re.split(r"[,·\s]+", line) if x.strip().strip("`")]
    m = re.search(r"^\*\*Files to Modify:\*\*\s*$", body, re.M)
    if not m:
        return []
    out = []
    for ln in body[m.end():].lstrip("\n").splitlines():
        if not ln.strip().startswith("-"):
            if ln.strip():
                break
            continue
        c = re.search(r"`([^`]+)`", ln)
        if c and not c.group(1).startswith(("path/to/", "{")):
            out.append(c.group(1).strip())
    return out


def _visual_field(body: str) -> list[str]:
    """사람이 눈으로 확인할 항목 — `**Visual:** a; b` 한 줄 또는 그 아래 `- 항목` 목록(개편 Phase 4.2)."""
    m = re.search(r"^\*\*Visual:\*\*[ 	]*(\S.*)$", body, re.M)
    line = m.group(1).strip() if m else None
    if line:
        return [x.strip() for x in re.split(r"\s*;\s*", line) if x.strip()]
    m = re.search(r"^\*\*Visual:\*\*\s*$", body, re.M)
    if not m:
        return []
    out = []
    for ln in body[m.end():].lstrip("\n").splitlines():
        c = re.match(r"^\s*-\s*(?:\[[ xX]\]\s*)?(.+)$", ln)
        if not c:
            if ln.strip():
                break
            continue
        out.append(c.group(1).strip())
    return out


# unit에 tests.globs가 없을 때 테스트 파일로 보는 경로(범위 이탈 검사에서 제외)
TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|\.(test|spec)\.[^/]+$|(^|/)test_[^/]+\.py$|_test\.(py|go)$")


def scope_drift(data: dict, unit: dict) -> list[str]:
    """task 경로(Paths·Files to Modify) 밖에서 바뀐 비테스트 파일. 경로를 적지 않은 task는 검사하지 않는다.

    경로 항목은 glob(`src/a/**`)이나 파일·디렉토리 접두어로 맞춘다.
    """
    from .verify_runtime import match_any

    allowed = data.get("paths") or []
    if not allowed:
        return []
    globs = (unit.get("tests") or {}).get("globs") or []
    out = []
    for f in _changed(data):
        if (globs and match_any(f, globs)) or (not globs and TEST_PATH_RE.search(f)):
            continue
        if match_any(f, allowed) or any(f == a.rstrip("/") or f.startswith(a.rstrip("/") + "/") for a in allowed):
            continue
        out.append(f)
    return out


def _strength_field(value: str | None) -> str | None:
    """'요구 S3 · 목표 S4 — 사유' → 'S3' (요구 강도). 표기가 없으면 첫 S등급."""
    if not value:
        return None
    m = re.search(r"요구\s*(S[0-4])", value) or re.search(r"\b(S[0-4])\b", value)
    return m.group(1) if m else None


def _budget_field(value: str | None) -> int | None:
    """'attempts 5' · '5' · 'fast 시도 5회' → 5 (task의 fast green 시도 상한)."""
    m = re.search(r"(\d+)", value or "")
    return int(m.group(1)) if m else None


def parse_task(md: str, task: str) -> dict:
    title, body = _task_block(md, task)
    gates = [g.strip().strip("`") for g in re.split(r"[,·\s]+", _field(body, "Gates") or "") if g.strip().strip("`")]
    author = (_field(body, "Check Author") or "").strip().strip("`") or None
    return {"title": title, "unit": _field(body, "Unit"), "check": parse_check(_field(body, "Check")),
            "criteria": _criteria_table(body) or _criteria_checkboxes(body),
            "required_strength": _strength_field(_field(body, "Strength")), "gates": gates, "check_author": author,
            "budget": _budget_field(_field(body, "Budget")), "paths": _paths_field(body),
            "visual": _visual_field(body) or (["화면 변경 확인"] if (_field(body, "Kind") or "").strip().strip("`").lower() == "ui" else [])}


# ------------------------------------------------------------------ 저장

def load(path: pathlib.Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: pathlib.Path, data: dict) -> pathlib.Path:
    """스키마 검증 후 원자적으로 쓴다(병렬 verify에서 반쯤 쓴 파일을 읽지 않게)."""
    validate(data, "evidence")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ev-", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return path


def empty(slug: str, key: str, unit: str | None = None) -> dict:
    return {"slug": slug, "task": key, "unit": unit, "check": {"kind": "missing", "ref": None, "reason": None},
            "criteria": [], "attempts": [], "judgments": []}


def init(root: pathlib.Path, slug: str, task: str, task_base: str | None = None) -> dict:
    path = evidence_path(root, slug, task)
    tasks_md = root / "doc" / "specs" / slug / "03-tasks.md"
    if not tasks_md.is_file():
        raise BootstrapError(f"태스크 파일이 없습니다: {tasks_md.relative_to(root)}")
    t = parse_task(tasks_md.read_text(encoding="utf-8"), task)
    data = load(path) or empty(slug, task)
    data.update({k: t[k] for k in ("unit", "title", "check", "criteria", "required_strength", "gates", "check_author", "budget", "paths", "visual")})
    if task_base and not data.get("task_base"):  # 재실행해도 처음 기록한 task 시작 시점을 유지
        data["task_base"] = task_base
    save(path, data)
    return data


def task_base(data: dict | None) -> str | None:
    """task 시작 시점 커밋: init이 기록한 값, 없으면 첫 red 시도의 HEAD(테스트만 쓰고 커밋 전)."""
    if not data:
        return None
    if data.get("task_base"):
        return data["task_base"]
    first_red = next((a for a in data.get("attempts") or [] if a.get("expect") == "red" and a.get("head_sha")), None)
    return first_red["head_sha"] if first_red else None


def add_judgment(root: pathlib.Path, slug: str, key: str, judgment: dict) -> dict:
    path = evidence_path(root, slug, key)
    data = load(path)
    if data is None:
        raise BootstrapError(f"증거 파일이 없습니다(먼저 bin/evidence init {slug} {key}): {path}")
    data["judgments"].append({**judgment, "at": judgment.get("at") or now_iso()})
    save(path, data)
    return data


def append_attempt(root: pathlib.Path, slug: str, key: str, attempt: dict, unit: str | None = None) -> dict:
    path = evidence_path(root, slug, key)
    data = load(path) or empty(slug, key, unit)
    if unit and not data.get("unit"):
        data["unit"] = unit
    data["attempts"].append({**attempt, "at": attempt.get("at") or now_iso()})
    save(path, data)
    return data


# ------------------------------------------------------------------ 예산·진전 없음 (하네스 보강 2.1)

DEFAULT_ATTEMPT_BUDGET = 8


def attempt_budget(data: dict, vcfg: dict) -> int | None:
    """task의 fast green 시도 상한 — task `**Budget:**` > verification.attempt_budget(기본 8, null이면 없음)."""
    if data.get("budget"):
        return int(data["budget"])
    v = vcfg.get("attempt_budget", DEFAULT_ATTEMPT_BUDGET)
    return int(v) if v else None


def _timed_out(a: dict) -> bool:
    """실패 없이 시간 초과만 있는 시도 — 판정 불가라 시도 예산·진전 없음 판단에 넣지 않는다."""
    st = {c["status"] for c in a.get("commands") or []}
    return ("timeout" in st or (a.get("red_check") or {}).get("result") == "timeout") and "fail" not in st


def _fail_sig(a: dict) -> tuple:
    return tuple(sorted((c["name"], c["status"]) for c in a.get("commands") or [] if c["status"] != "pass"))


def loop_guard(data: dict, vcfg: dict) -> list[dict]:
    """방금 기록한 fast green 시도 기준으로 멈춰야 할 이유 — [{code: BUDGET_STOP|NO_PROGRESS|TIMEOUT_REPEAT, line}]."""
    all_greens = [a for a in data.get("attempts") or [] if a.get("tier") == "fast" and a.get("expect", "green") == "green"]
    out = []
    if len(all_greens) >= 2 and all(_timed_out(a) for a in all_greens[-2:]):
        out.append({"code": "TIMEOUT_REPEAT",
                    "line": "fast가 연속으로 시간 초과됐습니다. 다시 돌리지 말고 느린 항목·선택 범위·동시 실행 여부를 보고하세요"})
    greens = [a for a in all_greens if not _timed_out(a)]
    budget = attempt_budget(data, vcfg)
    if budget and len(greens) > budget:
        out.append({"code": "BUDGET_STOP",
                    "line": f"fast 시도 {len(greens)}회 — task 예산 {budget}회를 넘었습니다. 더 시도하지 말고 지금까지의 실패와 가설을 보고하세요"})
    if len(greens) >= 2:
        prev, last = greens[-2], greens[-1]
        same_diff = bool(last.get("diff_sha")) and last.get("diff_sha") == prev.get("diff_sha")
        if _fail_sig(last) and _fail_sig(last) == _fail_sig(prev) and same_diff:
            out.append({"code": "NO_PROGRESS",
                        "line": "코드 변경 없이 같은 실패가 반복됐습니다(같은 diff·같은 실패). 재실행으로는 바뀌지 않습니다 — 접근을 바꾸거나 보고하세요"})
    return out


# ------------------------------------------------------------------ zone 지도 (하네스 보강 2.5)

def zone_of(unit: dict, path: str) -> str:
    """red(risk_paths) > yellow > green > zones.default(기본 green)."""
    from .verify_runtime import match_any

    z = unit.get("zones") or {}
    if unit.get("risk_paths") and match_any(path, unit["risk_paths"]):
        return "red"
    if z.get("yellow") and match_any(path, z["yellow"]):
        return "yellow"
    if z.get("green") and match_any(path, z["green"]):
        return "green"
    return z.get("default") or "green"


def touched_zones(unit: dict, files: list[str]) -> dict[str, list[str]]:
    """{zone: [파일]} — 테스트 파일은 zone 판정에서 뺀다(테스트를 고치는 것은 동작 변경이 아님)."""
    from .verify_runtime import match_any

    globs = (unit.get("tests") or {}).get("globs") or []
    out: dict[str, list[str]] = {}
    for f in files:
        if globs and match_any(f, globs):
            continue
        out.setdefault(zone_of(unit, f), []).append(f)
    return out


def characterized(data: dict, unit: dict) -> bool:
    """현재 동작을 고정한 기록 — 테스트 파일만 바뀐 상태에서 fast green이 통과한 시도가 있는가."""
    from .verify_runtime import match_any

    globs = (unit.get("tests") or {}).get("globs") or []
    for a in data.get("attempts") or []:
        files = a.get("changed_files") or []
        if a.get("tier") == "fast" and a.get("expect", "green") == "green" and files and globs \
                and all(match_any(f, globs) for f in files) and all(c["status"] == "pass" for c in a.get("commands") or []):
            return True
    return False


# ------------------------------------------------------------------ 리뷰 라운드·rework (하네스 보강 2.3)

DEFAULT_MAX_REVIEW_ROUNDS = 3
REVIEW_PASS = ("mergeable", "pass", "yes")
REWORK_CAUSES = {"context": "맥락 부족(문서·계약·예시가 없었음)", "capability": "능력 부족(모델·도구로 안 됨)",
                 "structure": "구조 문제(코드 구조가 변경을 어렵게 함)", "spec": "명세 문제(기준이 틀렸거나 모호함)"}


def review_rounds(data: dict) -> int:
    """이번 시도(마지막 rework 이후)에서 L2·L3 리뷰가 통과시키지 않은 횟수."""
    return sum(1 for j in data.get("judgments") or []
               if j.get("level") in ("L2", "L3") and str(j.get("answer", "")).lower() not in REVIEW_PASS)


def rework(root: pathlib.Path, slug: str, task: str, *, cause: str, reason: str, workdir: pathlib.Path) -> dict:
    """task를 처음부터 다시 — worktree를 task 시작 시점으로 되돌리고, 시도·판정을 보관한 뒤 비운다.

    다른 task의 커밋이 task_base 뒤에 있으면 거부한다(그것까지 지우지 않게).
    """
    import subprocess

    if cause not in REWORK_CAUSES:
        raise BootstrapError(f"--cause는 {', '.join(REWORK_CAUSES)} 중 하나입니다")
    if not reason.strip():
        raise BootstrapError("--reason(무엇이 없어서 실패했나)이 필요합니다")
    path = evidence_path(root, slug, task)
    data = load(path)
    if data is None:
        raise BootstrapError(f"증거 파일이 없습니다: {slug}/{task}")
    base = task_base(data)
    if not base:
        raise BootstrapError("task 시작 시점(task_base)을 몰라 되돌릴 수 없습니다 — bin/evidence init을 먼저 실행했어야 합니다")

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=workdir, capture_output=True, text=True)

    head = git("rev-parse", "HEAD").stdout.strip() or None
    later = git("rev-list", f"{base}..HEAD").stdout.split()
    if later:
        raise BootstrapError(f"task 시작 뒤에 커밋 {len(later)}개가 있습니다 — 다른 task의 작업일 수 있어 자동으로 되돌리지 않습니다. "
                             "사용자에게 확인하세요")
    for args in (("reset", "--hard", base), ("clean", "-fd")):
        r = git(*args)
        if r.returncode != 0:
            raise BootstrapError(f"git {' '.join(args)} 실패: {(r.stderr or r.stdout).strip()}")
    data.setdefault("reworks", []).append({"at": now_iso(), "cause": cause, "reason": reason.strip(), "from_head": head,
                                           "attempts": data.get("attempts") or [], "judgments": data.get("judgments") or []})
    data["attempts"], data["judgments"] = [], []
    data.pop("strength", None)
    save(path, data)
    fb = root / "doc" / "specs" / slug / "05-feedback.md"
    fb.parent.mkdir(parents=True, exist_ok=True)
    text = fb.read_text(encoding="utf-8") if fb.is_file() else f"# Feedback — {slug}\n"
    if "## Rework 기록" not in text:
        text = text.rstrip("\n") + "\n\n## Rework 기록\n\n| 일시 | task | 원인 | 무엇이 없어서 실패했나 | 다음 조치 |\n|---|---|---|---|---|\n"
    nxt = {"context": "doc·계약·예시 보강 후 재시도", "capability": "역할 모델·도구 변경 또는 사람에게",
           "structure": "선행 리팩터링 task 추가", "spec": "plan-refine으로 명세 수정"}[cause]
    text = text.rstrip("\n") + f"\n| {now_iso()} | {task} | {REWORK_CAUSES[cause]} | {_cell(reason.strip())} | {nxt} |\n"
    fb.write_text(text, encoding="utf-8")
    return data


# ------------------------------------------------------------------ 격리 목록 (doc/quarantine.md)

QUARANTINE_DOC = "doc/quarantine.md"
QUARANTINE_COLS = ("id", "test", "unit", "found", "task", "evidence", "status", "note")


def read_quarantine(root: pathlib.Path) -> list[dict]:
    """doc/quarantine.md 표 → 행 목록. 표가 없으면 빈 목록."""
    path = root / QUARANTINE_DOC
    if not path.is_file():
        return []
    rows = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("| Q-"):
            continue
        cells = [c.strip().strip("`") for c in ln.strip().strip("|").split("|")]
        if len(cells) >= len(QUARANTINE_COLS) - 1:
            rows.append(dict(zip(QUARANTINE_COLS, cells + [""] * (len(QUARANTINE_COLS) - len(cells)))))
    return rows


def open_quarantine(root: pathlib.Path, unit_id: str) -> set[str]:
    return {r["test"] for r in read_quarantine(root) if r["unit"] == unit_id and r["status"] == "open"}


# ------------------------------------------------------------------ 결정적 task-done 판정 (L0', 사양 §5)


def _last(attempts: list[dict], **match) -> dict | None:
    for a in reversed(attempts):
        if all(a.get(k) == v for k, v in match.items()):
            return a
    return None


def _rank(s: str | None) -> int:
    return STRENGTHS.index(s) if s in STRENGTHS else -1


def strength(data: dict, ctx: dict | None = None) -> dict:
    """oracle 강도 — 달성(achieved)·요구(required)·권장(recommended). 재정립 사양 §2.

    ctx: {"unit": unit 설정, "gates": {gate id: gate}, "gate_evidence": <unit>-gate 증거}
    """
    from .verify_runtime import match_any

    ctx = ctx or {}
    unit = ctx.get("unit") or {}
    kind = (data.get("check") or {}).get("kind", "missing")
    green = _last(data.get("attempts") or [], tier="fast", expect="green") or {}
    rc = (green.get("red_check") or {}).get("result")
    ran_test = any(c["name"] in ("test", "test_all") and c["status"] in ("pass", "quarantined")
                   for c in green.get("commands") or [])
    reasons: list[str] = []
    if kind == "e2e" and any(e.get("status") == "pass" and e.get("api") for e in data.get("e2e") or []):
        achieved = "S4"
    elif kind == "differential" and ((ctx.get("gate_evidence") or {}).get("differential") or {}).get("unapproved") == 0 \
            and ((ctx.get("gate_evidence") or {}).get("differential") or {}).get("mismatches") is not None:
        achieved = "S4"
    elif kind in ("e2e", "differential", "property", "model", "integration") and rc == "ok":
        achieved = "S3"
    elif kind == "unit" and rc == "ok":
        achieved = "S2"
    elif ran_test and kind not in ("n/a", "missing"):
        achieved = "S1"
    else:
        achieved = "S0"
    floor = "S2"
    changed = green.get("changed_files") or []
    if unit.get("risk_paths") and any(match_any(f, unit["risk_paths"]) for f in changed):
        floor = "S3"
        reasons.append("risk_paths 접촉 → 요구 S3")
    for gid in data.get("gates") or []:
        g = (ctx.get("gates") or {}).get(gid) or {}
        if _rank(g.get("required_strength")) > _rank(floor):
            floor = g["required_strength"]
            reasons.append(f"gate {gid} → 요구 {floor}")
    declared = data.get("required_strength")
    required = declared if _rank(declared) > _rank(floor) else floor
    recommended = None
    if (unit.get("run") or {}).get("start") and (unit.get("tests") or {}).get("e2e_tool") and changed:
        recommended = "S4"
        if _rank(achieved) < _rank("S4"):
            if ui_check(data) == "human":
                reasons.append(f"화면 변경 권장 S4 미달(달성 {achieved}) — 사람 실기 확인 pass로 대신함")
            else:
                reasons.append(f"화면 변경 권장 S4 미달(달성 {achieved}) — E2E check를 권장합니다(경고만)")
    return {"required": required, "achieved": achieved, "recommended": recommended, "reasons": reasons}


def ui_check(data: dict) -> str | None:
    """화면을 바꾸는 task(`**Visual:**`·`**Kind:** ui`)의 실기 확인 상태 — None(UI task 아님) · e2e · human · fail · stale · none.

    stale: 사람 확인 뒤에 코드가 바뀌어(새 fast green) 다시 확인해야 한다."""
    if not data.get("visual"):
        return None
    if any(e.get("status") == "pass" for e in data.get("e2e") or []):
        return "e2e"
    hc = (data.get("human_checks") or [])[-1:] or [None]
    hc = hc[0]
    if not hc:
        return "none"
    attempts = data.get("attempts") or []
    green = _last(attempts, tier="fast", expect="green") or {}
    newer = any(a.get("tier") == "fast" and a.get("expect", "green") == "green" for a in attempts[hc.get("after_attempts", 0):])
    if hc["result"] == "fail":
        return "stale" if "after_attempts" in hc and newer else "fail"
    if hc.get("diff_sha") and green.get("diff_sha") and hc["diff_sha"] != green["diff_sha"]:
        return "stale"
    return "human"


UI_CHECK_LABEL = {"e2e": "E2E 통과", "human": "사람 확인 pass", "fail": "사람 확인 fail", "stale": "확인 뒤 코드 변경",
                  "none": "실기 확인 없음"}


def decide(data: dict, vcfg: dict, ctx: dict | None = None) -> dict:
    """증거 → {code, verdict, line, reasons, next, strength}. 판정표 1~9행 다음 10행(강도 라우팅).

    code: 0 통과 후보 · 1 실패 · 3 escalate · 5 flaky
    red zone(risk_paths) 변경은 리뷰를 L2 대신 L3로 보낸다.
    UI task의 사람 실기 확인 fail은 실패(execute로), 확인 없음·확인 뒤 변경은 경고만(결정 3).
    """
    r = _decide(data, vcfg, ctx)
    uc = ui_check(data)
    if uc == "fail":
        note = (data.get("human_checks") or [{}])[-1].get("note") or ""
        return {**r, "code": 1, "verdict": "fail", "next": ["EXECUTE: human-check fail"],
                "reasons": r["reasons"] + [f"사람 실기 확인 fail: {note}".rstrip(": ")],
                "line": "fail — 사람 실기 확인이 fail입니다: 지적을 고치고 다시 green을 만든 뒤 재확인합니다"}
    if uc in ("none", "stale"):
        r = {**r, "reasons": r["reasons"] + [f"⚠ {UI_CHECK_LABEL[uc]} — 묶음이 끝나면 `bin/evidence visual-batch` 로 사람 확인을 받습니다(경고만)"]}
    if "red" in touched_zones((ctx or {}).get("unit") or {}, _changed(data)):
        nxt = ["L3" + n[2:] if n.startswith(("L2:", "L2_REQUIRED:")) else n for n in r["next"]]
        if nxt != r["next"]:
            r = {**r, "next": nxt, "reasons": r["reasons"] + ["red zone(risk_paths) 접촉 → 리뷰는 L2 대신 L3"]}
        elif r["code"] == 0:  # 통과 후보라도 red zone 변경은 L3 리뷰 없이 통과하지 않는다
            r = {**r, "code": 3, "verdict": "escalate", "next": ["L3_REQUIRED: red-zone"],
                 "reasons": r["reasons"] + ["red zone(risk_paths) 접촉 → L3 리뷰 필수"],
                 "line": "escalate — 증거는 충분하지만 red zone(risk_paths) 변경이라 L3 리뷰가 필요합니다"}
    return r


def _decide(data: dict, vcfg: dict, ctx: dict | None = None) -> dict:
    st = strength(data, ctx)
    r = _decide_rows(data, vcfg)
    r["strength"] = st
    rounds, max_rounds = review_rounds(data), int(vcfg.get("max_review_rounds") or DEFAULT_MAX_REVIEW_ROUNDS)
    if rounds >= max_rounds:  # 하네스 보강 2.3 — 고치기를 반복하지 말고 접근을 바꾼다
        return {**r, "code": 3, "verdict": "escalate", "next": ["REWORK_REQUIRED: review-rounds"],
                "reasons": r["reasons"] + [f"L2·L3 리뷰 미통과 {rounds}회(상한 {max_rounds})"],
                "line": f"escalate — 리뷰를 {rounds}번 통과하지 못했습니다: 더 고치지 말고 rework "
                        f"(bin/evidence rework {data.get('slug')} {data.get('task')} --cause … --reason …)"}
    r["reasons"] += [x for x in st["reasons"] if x not in r["reasons"]]
    kind = (data.get("check") or {}).get("kind")
    ti = (_last(data.get("attempts") or [], tier="fast", expect="green") or {}).get("test_integrity") or {}
    if ti.get("result") == "weakened" and vcfg.get("test_integrity", True):
        from .test_integrity import describe

        found = [describe(f) for f in ti["findings"]]
        if r["code"] == 0 and kind != "refactor":
            return {**r, "code": 3, "verdict": "escalate",
                    "reasons": r["reasons"] + found,
                    "next": ["L2_REQUIRED: test-integrity", "LIT: test-integrity"],
                    "line": f"escalate — 기존 테스트 약화 감지 {len(found)}건: dark 통과 불가, L2 리뷰가 사유를 확인합니다"}
        r["reasons"] += [f"테스트 약화(경고): {x}" for x in found]
    if r["code"] != 0:
        return r
    unit = (ctx or {}).get("unit") or {}
    drift = scope_drift(data, unit)
    if drift:  # (이전 L1 scope-drift 질문을 대신하는) 결정적 검사 — 범위 밖 변경은 리뷰어가 사유를 본다
        return {**r, "code": 3, "verdict": "escalate", "next": ["L2_REQUIRED: scope-drift"],
                "reasons": r["reasons"] + [f"task 경로 밖 변경: {', '.join(drift[:5])}" + (f" 외 {len(drift) - 5}개" if len(drift) > 5 else "")],
                "line": f"escalate — task 경로(Paths·Files to Modify) 밖 파일 {len(drift)}개를 바꿨습니다: L2가 범위 이탈인지 확인합니다"}
    if kind == "refactor":
        return r
    zones = touched_zones(unit, _changed(data))
    if "yellow" in zones and not characterized(data, unit):  # 하네스 보강 2.5
        return {**r, "code": 3, "verdict": "escalate",
                "next": ["CHARACTERIZE: zone-yellow", "LIT: zone-yellow"],
                "reasons": r["reasons"] + [f"yellow zone 접촉: {', '.join(zones['yellow'][:5])}"],
                "line": "escalate — yellow zone을 바꿨는데 현재 동작을 고정한 기록(characterization: 테스트만 바꾼 green)이 없습니다"}
    gap = _rank(st["required"]) - _rank(st["achieved"])
    if gap <= 0:
        return r
    nxt = ["L2_REQUIRED: strength", "LIT: strength"]
    if gap >= 2:
        nxt.append("HUMAN_REQUIRED: strength")
    return {**r, "code": 3, "verdict": "escalate", "next": nxt,
            "line": f"escalate — oracle 강도 부족: 달성 {st['achieved']} < 요구 {st['required']}"
                    + (" (2단계 이상 — 사람이 증거 확인)" if gap >= 2 else " (L2 리뷰 후 사용자 확인)")}


def _decide_rows(data: dict, vcfg: dict) -> dict:
    """판정표 1~9행(실행 증거 무결성)."""
    kind = (data.get("check") or {}).get("kind", "missing")
    attempts = data.get("attempts") or []
    green = _last(attempts, tier="fast", expect="green")

    def out(code, line, reasons=(), nxt=()):
        verdict = {0: "pass", 1: "fail", 3: "escalate", 5: "flaky"}[code]
        return {"code": code, "verdict": verdict, "line": line, "reasons": list(reasons), "next": list(nxt)}

    if not green:
        return out(1, "fail — fast tier green 기록이 없습니다(bin/verify --tier fast 를 먼저 실행)")
    statuses = {c["name"]: c["status"] for c in green["commands"]}
    failed = [n for n, s in statuses.items() if s == "fail"]
    if failed:
        return out(1, f"fail — fast 명령 실패: {', '.join(failed)}")
    timed_out = [n for n, s in statuses.items() if s == "timeout"]
    if timed_out:
        return out(1, f"fail — fast 명령 시간 초과: {', '.join(timed_out)} — 판정 불가(실패 카운트는 올리지 않음). "
                      "범위를 확인하고 다시 실행")
    flaky = [n for n, s in statuses.items() if s == "flaky"]
    if flaky:
        return out(5, f"flaky — {', '.join(flaky)}: 재실행으로 결과가 바뀌었습니다. 통과로 치지 않습니다",
                   green.get("flaky") or [], ["격리: bin/evidence quarantine add", "사람에게 3지선다 보고"])
    quarantined = [n for n, s in statuses.items() if s == "quarantined"]
    notes = [f"quarantined(격리 목록의 실패는 판정에서 제외): {', '.join(quarantined)}"] if quarantined else []
    required = vcfg.get("check_first", "required") == "required"
    if kind == "missing":
        if required:
            return out(1, "fail — task에 Check가 없습니다(03-tasks.md **Check:** — 실행할 수 없으면 n/a — 사유)")
        return out(3, "escalate — Check가 없습니다(advisory)", notes, ["L2_REQUIRED: task-done"])
    if kind == "n/a":
        return out(3, "escalate — Check가 n/a입니다: 리뷰어가 완료 여부를 판정합니다", notes + [data["check"].get("reason") or ""],
                   ["L2_REQUIRED: task-done"])
    if kind == "refactor":
        baseline = any(a.get("tier") == "fast" and a.get("expect", "green") == "green" and not a.get("changed_files")
                       and all(c["status"] == "pass" for c in a["commands"]) for a in attempts)
        if not baseline:
            return out(3, "escalate — refactor인데 변경 전 기준선(green) 기록이 없습니다", notes,
                       ["L2: 리뷰어가 외부 동작 동일성을 확인"])
        return out(0, "pass 후보 — refactor: 기준선 green → 변경 후 green", notes)
    if required and not any(a.get("expect") == "red" and a.get("red") == "ok" for a in attempts):
        return out(1, "fail — check-first 위반: 구현 전 red 기록이 없습니다(bin/verify --expect red)", notes)
    author = data.get("check_author")
    if author and not any(a.get("expect") == "red" and a.get("red") == "ok" and a.get("by") == author for a in attempts):
        by = sorted({a.get("by", "unknown") for a in attempts if a.get("expect") == "red"})
        return out(1, f"fail — check 작성자 분리 위반: {author}의 red 기록이 없습니다(red 기록 작성자: {', '.join(by) or '없음'})",
                   notes)
    rc = (green.get("red_check") or {}).get("result")
    if rc == "unsupported":
        return out(3, "escalate — red-check unsupported(테스트·구현이 같은 파일)", notes + [green["red_check"].get("note", "")],
                   ["L2_REQUIRED: reviewer-q1"])
    if vcfg.get("red_check", True):
        if rc is None:
            return out(1, "fail — red-check 기록이 없습니다(bin/verify --red-check)", notes)
        if rc != "ok":
            return out(1, f"fail — red-check {rc}: {(green.get('red_check') or {}).get('note', '')}".rstrip(": "), notes)
    return out(0, "pass 후보 — red → green, red-check ok", notes)


# ------------------------------------------------------------------ 렌더 (05-evidence, 리뷰 brief, PR 본문)

LEVEL_RANK = {"L0'": 0, "L1": 1,  # L1: 이전 판정 기록 호환
              "L2": 2, "L3": 3, "human": 4}


def _cell(text) -> str:
    """표 셀에 넣을 데이터 텍스트 — 줄바꿈·파이프·템플릿 구분자를 무력화한다."""
    s = str(text if text is not None else "-").replace("\n", " ").replace("|", "\\|")
    return s.replace("{{", "{ {").replace("{%", "{ %").replace("}}", "} }") or "-"


def _task_sort(key: str):
    return [int(x) for x in key.split(".")] if re.match(r"^\d+(\.\d+)*$", key) else [10 ** 6]


def collect(root: pathlib.Path, slug: str) -> tuple[list[dict], list[dict]]:
    """(task 증거 목록, unit tier 증거 목록)."""
    d = evidence_path(root, slug, "1").parent
    tasks, tiers = [], []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        data = load(p)
        if not data:
            continue
        (tiers if re.search(r"-(fast|gate)$", data["task"]) else tasks).append(data)
    tasks.sort(key=lambda x: _task_sort(x["task"]))
    return tasks, tiers


def summary(data: dict) -> dict:
    attempts = data.get("attempts") or []
    kind = data["check"]["kind"]
    green = _last(attempts, tier="fast", expect="green")
    red_ok = any(a.get("expect") == "red" and a.get("red") == "ok" for a in attempts)
    if not green:
        rg = "기록 없음"
    else:
        bad = [c["name"] for c in green["commands"] if c["status"] in ("fail", "timeout")]
        flaky = [c["name"] for c in green["commands"] if c["status"] == "flaky"]
        if bad:
            rg = f"✗ 실패({', '.join(bad)})"
        elif flaky:
            rg = "≈ flaky"
        elif kind in ("n/a", "refactor"):
            rg = f"✓ green ({kind})"
        else:
            rg = "✓ red → green" if red_ok else "△ green (red 기록 없음)"
    rc = (green or {}).get("red_check") or {}
    rc_txt = (rc.get("result", "-") + (f" ({rc['failure_kind']})" if rc.get("failure_kind") else "")) if rc else "-"
    js = sorted(data.get("judgments") or [], key=lambda j: (LEVEL_RANK.get(j["level"], -1), j.get("at", "")))
    if js:
        j = js[-1]
        judgment = f"{j['level']} {j['answer']}" + (f" ({j['p']:.2f})" if isinstance(j.get("p"), (int, float)) else "")
    else:
        judgment = "-"
    st = data.get("strength") or {}
    strength_txt = "-"
    if st:
        warn = (st.get("recommended") and _rank(st["achieved"]) < _rank(st["recommended"])) or _rank(st["achieved"]) < _rank(st["required"])
        strength_txt = f"{st['achieved']}/{st['required']}" + (" ⚠" if warn else "")
    return {"strength": strength_txt, "task": data["task"], "title": data.get("title", ""), "check": kind + (f": {data['check']['ref']}" if data["check"].get("ref") else ""),
            "red_green": rg, "red_check": rc_txt, "fast_s": f"{green['duration_s']}s" if green and "duration_s" in green else "-",
            "judgment": judgment, "flaky": ", ".join((green or {}).get("flaky") or []) or "-", "green": green}


LESSON_KINDS = ("test", "static", "rule", "hook", "note")  # 고정 순서: 테스트 > 정적 규칙 > rule > hook (개편 Phase 5.1)
LESSON_LABEL = {"test": "회귀 테스트", "static": "정적 규칙", "rule": "rule", "hook": "hook", "note": "기록만"}


def _lessons(root: pathlib.Path, slug: str) -> list[dict]:
    out = []
    for f in sorted((root / "logs" / "runs").glob("*.jsonl")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if e.get("event") == "lesson" and e.get("slug") == slug:
                out.append(e)
    return out


def gate_status(t: dict) -> tuple[bool, str]:
    """(통과 여부, 표시 문자열) — 마지막 gate 시도의 명령 + differential 미승인."""
    a = t["attempts"][-1] if t.get("attempts") else None
    bad = [c["name"] for c in a["commands"] if c["status"] != "pass"] if a else []
    d = t.get("differential") or {}
    if d.get("unapproved"):
        bad.append(f"differential 미승인 {d['unapproved']}")
    if not a and not d:
        return False, "기록 없음"
    return (not bad), ("✓ 통과" if not bad else f"✗ {', '.join(bad)}")


def _gate_rows(tiers: list[dict]) -> list[str]:
    rows = []
    for t in tiers:
        if not t["task"].endswith("-gate") and not t.get("attempts"):
            continue
        a = t["attempts"][-1] if t["attempts"] else {}
        _, res = gate_status(t)
        d = t.get("differential")
        extra = f" · differential {d['mismatches']}건 중 승인 {d['approved']}" if d else ""
        rows.append(f"| {_cell(t['unit'])} | {a.get('tier', 'gate')} | {res}{extra} | {a.get('duration_s', '-')}s | "
                    f"`{_cell(a.get('head_sha') or '-')}` |")
    return rows


# 사람이 diff에서 직접 봐야 하는 표면 — 되돌리기 어렵거나 다른 시스템과 맞물리는 변경 (하네스 보강 2.2)
CONTRACT_PATTERNS = [
    ("migration", re.compile(r"(^|/)(migrations?|db/migrate|alembic/versions|flyway|liquibase)/|(^|/)V\d+__.+\.sql$|\.sql$")),
    ("schema", re.compile(r"(^|/)schema\.prisma$|\.proto$|\.graphqls?$|\.gql$|(^|/)schemas?/.+\.(json|ya?ml)$")),
    ("public-api", re.compile(r"(^|/)(openapi|swagger)[^/]*\.(json|ya?ml)$|(^|/)api/.+\.(ya?ml|json)$")),
    ("dependency", re.compile(r"(^|/)(package\.json|pyproject\.toml|requirements[^/]*\.txt|build\.gradle(\.kts)?|pom\.xml|go\.mod|Cargo\.toml)$")),
    ("ci-config", re.compile(r"(^|/)\.github/workflows/|(^|/)\.gitlab-ci\.yml$|(^|/)Dockerfile$|(^|/)docker-compose[^/]*\.ya?ml$")),
]
SURFACE_LABEL = {"migration": "DB 마이그레이션", "schema": "스키마·계약", "public-api": "공개 API 정의",
                 "dependency": "의존성", "ci-config": "CI·배포 설정"}


def _changed(t: dict) -> list[str]:
    g = _last(t.get("attempts") or [], tier="fast", expect="green") or {}
    return g.get("changed_files") or []


def surfaces(tasks: list[dict]) -> list[tuple[str, str, str]]:
    """(task, 파일, 종류) — 계약·스키마·마이그레이션·의존성·CI 변경."""
    out = []
    for t in tasks:
        for f in _changed(t):
            kind = next((k for k, rx in CONTRACT_PATTERNS if rx.search(f)), None)
            if kind:
                out.append((t["task"], f, kind))
    return out


def top_level(t: dict) -> str | None:
    js = sorted(t.get("judgments") or [], key=lambda j: LEVEL_RANK.get(j["level"], -1))
    return js[-1]["level"] if js else None


def unreviewed(tasks: list[dict]) -> list[tuple[str, str | None, list[str]]]:
    """(task, 최고 판정 단계, 변경 파일) — 리뷰어(L2 이상)·사람이 보지 않고 결정적 검사만 거친 task."""
    return [(t["task"], top_level(t), _changed(t)) for t in tasks
            if LEVEL_RANK.get(top_level(t) or "", -1) < LEVEL_RANK["L2"] and _changed(t)]


def trajectory(t: dict) -> str:
    """시도 순서를 한 줄로 — red ✓ → fast ✗✗✓ → red-check ok → 🛑 … (작성자 서술 없이 실행 기록만)."""
    parts, fast = [], ""
    for a in t.get("attempts") or []:
        if a.get("expect") == "red":
            if fast:
                parts.append(f"fast {fast}")
                fast = ""
            parts.append("red " + ("✓" if a.get("red") == "ok" else "✗(통과해 버림)"))
        elif a.get("tier") == "fast":
            st = {c["status"] for c in a.get("commands") or []}
            fast += "✗" if st & {"fail", "timeout"} else "≈" if "flaky" in st else "✓"
            rc = (a.get("red_check") or {}).get("result")
            if rc:
                parts.append(f"fast {fast}")
                fast = ""
                parts.append(f"red-check {rc}")
            if (a.get("test_integrity") or {}).get("result") == "weakened":
                parts.append("⚠ 테스트 약화")
    if fast:
        parts.append(f"fast {fast}")
    lv = top_level(t)
    if lv:
        parts.append(f"판정 {lv}")
    return " → ".join(parts) or "기록 없음"


def render_md(root: pathlib.Path, slug: str) -> str:
    tasks, tiers = collect(root, slug)
    sums = [summary(t) for t in tasks]
    lines = [f"# 검증 증거 — {slug}", "", f"- 생성: {dt.datetime.now():%Y-%m-%d %H:%M}",
             f"- task {len(sums)}개 · 원본: `{EVIDENCE_DIR}/{slug}/`", "",
             "사람은 diff 대신 이 표를 검토합니다. 각 행은 실행 기록(증거 JSON)에서 만들어졌습니다.", "",
             "## 출하 판단 전에 적기", "",
             "결과 표를 보기 전에 한 줄 적습니다 — 이 변경이 **여전히 실패할 수 있는 곳**은 어디인가? "
             "아래 표가 그 지점을 검사하는지 확인합니다.", "",
             "- 예상 실패 지점: ", "",
             "## 사람이 직접 볼 곳", ""]
    sf = surfaces(tasks)
    if sf:
        lines += ["되돌리기 어렵거나 다른 시스템과 맞물리는 변경입니다. 테스트 통과와 별개로 **diff를 직접 읽습니다**.", "",
                  "| 종류 | 파일 | task |", "|---|---|---|"]
        lines += [f"| {SURFACE_LABEL[k]} | `{_cell(f)}` | {tk} |" for tk, f, k in sf]
    else:
        lines.append("- 스키마·마이그레이션·공개 API·의존성·CI 변경: 없음")
    weak = [(t["task"], f) for t in tasks
            for f in ((_last(t.get("attempts") or [], tier="fast", expect="green") or {}).get("test_integrity") or {}).get("findings") or []]
    if weak:
        from .test_integrity import describe

        lines += ["", "**테스트 약화** — 삭제·약화된 기존 테스트입니다. 사유가 리뷰에서 확인됐는지 봅니다.", ""]
        lines += [f"- {tk}: {_cell(describe(f))}" for tk, f in weak]
    nr = unreviewed(tasks)
    lines += ["", "**사람·리뷰어가 읽지 않은 변경** — 결정적 검사만 거쳐 통과한 task입니다. "
              "여기의 코드는 아무도 읽지 않았습니다.", ""]
    if nr:
        lines += ["| task | 최고 판정 | 변경 파일 |", "|---|---|---|"]
        lines += [f"| {tk} | {lv or '-'} | " + _cell(", ".join(fs[:8]) + (f" 외 {len(fs) - 8}개" if len(fs) > 8 else "")) + " |"
                  for tk, lv, fs in nr]
    else:
        lines.append("- 없음 — 모든 변경 task가 L2 리뷰 이상을 거쳤습니다")
    lines += ["", "## task별 요약", "",
             "| task | 제목 | Check | red → green | red-check | 강도 | fast 시간 | 판정 단계 | flaky |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s in sums:
        lines.append(f"| {s['task']} | {_cell(s['title'])} | `{_cell(s['check'])}` | {s['red_green']} | {s['red_check']} | "
                     f"{s['strength']} | {s['fast_s']} | {_cell(s['judgment'])} | {_cell(s['flaky'])} |")
    if tasks:
        lines += ["", "## 진행 궤적", "", "에이전트의 설명이 아니라 실행 기록에서 만든 순서입니다. ✗가 길면 같은 접근을 반복한 것입니다.", "",
                  "| task | 궤적 |", "|---|---|"]
        lines += [f"| {t['task']} | {_cell(trajectory(t))} |" for t in tasks]
    lines += ["", "## unit별 gate", ""]
    gate = _gate_rows(tiers)
    lines += (["| unit | tier | 결과 | 시간 | 커밋 |", "|---|---|---|---|---|"] + gate) if gate else ["gate 기록이 없습니다."]
    flows = [(t["task"], e) for t in tasks for e in t.get("e2e") or []]
    if flows:
        lines += ["", "## E2E 흐름", "", "| task | 흐름 | 결과 | API | 스크린샷·trace |", "|---|---|---|---|---|"]
        for task, e in flows:
            api = ", ".join(f"{a.get('req', '?')} → {a.get('status', '?')}" for a in e.get("api") or []) or "⚠ 기록 없음"
            shots = len(e.get("screenshots") or []) + (1 if e.get("trace") else 0)
            lines.append(f"| {task} | {_cell(e['flow'])} | {'✓' if e['status'] == 'pass' else '✗'} {e['status']} | "
                         f"`{_cell(api)}` | {shots}개 |")
    ui = [(t, ui_check(t)) for t in tasks if t.get("visual")]
    if ui:
        lines += ["", "## 실기 확인", "", "화면을 바꾸는 task입니다. 확인 없음은 통과를 막지 않지만 사람이 직접 볼 곳입니다.", "",
                  "| task | 확인 항목 | 상태 | 메모 |", "|---|---|---|---|"]
        for t, uc in ui:
            hc = (t.get("human_checks") or [{}])[-1]
            mark = "✓" if uc in ("e2e", "human") else ("✗" if uc == "fail" else "⚠")
            lines.append(f"| {t['task']} | {_cell('; '.join(t['visual']))} | {mark} {UI_CHECK_LABEL[uc]} | {_cell(hc.get('note', ''))} |")
    q = [r for r in read_quarantine(root) if r["status"] == "open"]
    lines += ["", "## 격리 목록 (open)", ""]
    lines += (["| id | 테스트 | unit | 발견 | task |", "|---|---|---|---|---|"]
              + [f"| {r['id']} | `{_cell(r['test'])}` | {r['unit']} | {r['found']} | {_cell(r['task'])} |" for r in q]) if q else ["없음"]
    les = _lessons(root, slug)
    lines += ["", "## 고정된 교훈", ""]
    lines += [f"- {LESSON_LABEL.get(e.get('kind'), _cell(e.get('kind')))}: `{_cell(e.get('ref'))}` — {_cell(e.get('condition', ''))}"
              for e in les] if les else ["없음"]
    fails = [(s, c) for s in sums if s["green"] for c in s["green"]["commands"] if c["status"] in ("fail", "timeout", "flaky")]
    if fails:
        lines += ["", "## 실패 요약 발췌", ""]
        for s, c in fails:
            lines += [f"### {s['task']} · {c['name']} ({c['status']})", ""]
            lines += [f"- `{_cell(f['test'])}`" + (f": {_cell(f.get('msg'))}" if f.get("msg") else "") for f in c.get("failures", [])[:10]]
            if c.get("excerpt"):
                lines += ["", "```", c["excerpt"].replace("```", "ˋˋˋ"), "```"]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render(root: pathlib.Path, slug: str) -> tuple[pathlib.Path, pathlib.Path]:
    from . import console

    md = render_md(root, slug)
    out = root / "doc" / "specs" / slug / "05-evidence.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    html = console.build(mode="doc", out=out.with_suffix(".html"), title=f"검증 증거 {slug}"[:40], body_md=md,
                         meta={"path": f"doc/specs/{slug}/05-evidence.md", "key": f"evidence-{slug}"})
    return out, html


def brief(root: pathlib.Path, slug: str, task: str) -> str:
    """리뷰 dispatch용 요약 — 수용 기준·check·실행 증거만(작성자 서술 없음, 사양 §12)."""
    data = load(evidence_path(root, slug, task))
    if not data:
        raise BootstrapError(f"증거 파일이 없습니다: {slug}/{task}")
    s = summary(data)
    g = s["green"] or {}
    lines = [f"task {task}: {data.get('title', '')} (unit {data.get('unit')})", "",
             f"Check: {s['check']}" + (f" — 사유: {data['check']['reason']}" if data["check"].get("reason") else ""), "",
             "수용 기준 → check:"]
    lines += [f"  - {c['id']} {c['text']} → {c['check_ref'] or '(지정 없음)'}" for c in data["criteria"]] or ["  (없음)"]
    lines += ["", f"red → green: {s['red_green']}", f"red-check: {s['red_check']}"]
    st = data.get("strength")
    if st:
        lines.append(f"강도: 달성 {st['achieved']} · 요구 {st['required']}" + (f" · 권장 {st['recommended']}" if st.get("recommended") else ""))
        lines += [f"  - {r}" for r in st.get("reasons") or []]
    lines.append("fast 명령:")
    lines += [f"  - {c['name']}: {c['status']} ({c.get('duration_s', '-')}s)" for c in g.get("commands", [])]
    tests = [f["test"] for c in g.get("commands", []) for f in c.get("failures", [])]
    if tests:
        lines += ["실패 테스트:"] + [f"  - {t}" for t in tests[:20]]
    lines += ["", "변경 파일:"] + [f"  - {f}" for f in g.get("changed_files", [])[:50]] or ["  (없음)"]
    js = [j for j in data.get("judgments") or [] if j["level"] in ("L0'", "L1")]
    if js:
        lines += ["", "판정:"] + [f"  - {j['level']} {j.get('question', '')}: {j['answer']}" for j in js]
    return "\n".join(lines) + "\n"


def pr_body(root: pathlib.Path, slug: str) -> str:
    tasks, tiers = collect(root, slug)
    sums = [summary(t) for t in tasks]
    lines = ["## 검증 증거", "", "| task | Check | red → green | red-check | 강도(달성/요구) | 판정 | flaky |",
             "|---|---|---|---|---|---|---|"]
    lines += [f"| {s['task']} | `{_cell(s['check'])}` | {s['red_green']} | {s['red_check']} | {s['strength']} | "
              f"{_cell(s['judgment'])} | {_cell(s['flaky'])} |" for s in sums]
    gate = []
    for t in tiers:
        if t["task"].endswith("-gate"):
            ok, res = gate_status(t)
            gate.append(f"{t['unit']} {'✓' if ok else res}")
    lines += ["", f"- **gate:** {' · '.join(gate) if gate else '기록 없음'}"]
    flaky = [s["flaky"] for s in sums if s["flaky"] != "-"]
    lines.append(f"- **flaky:** {', '.join(flaky) if flaky else '없음'}")
    les = _lessons(root, slug)
    lines.append(f"- **고정된 교훈:** {len(les)}건" if les else "- **고정된 교훈:** 없음")
    sf = surfaces(tasks)
    lines.append("- **직접 볼 곳(스키마·마이그레이션·API·의존성·CI):** "
                 + (", ".join(f"`{f}`" for _, f, _ in sf[:10]) + (f" 외 {len(sf) - 10}개" if len(sf) > 10 else "") if sf else "없음"))
    nr = unreviewed(tasks)
    lines.append("- **사람·리뷰어가 읽지 않은 변경:** "
                 + (", ".join(f"task {tk}" for tk, _, _ in nr) + " — 결정적 검사만 거침" if nr else "없음"))
    lines += ["", f"증거 전문(팩토리): `{root}/doc/specs/{slug}/05-evidence.html`"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ 격리 목록 쓰기·skip 패치 제안 (사양 §7, OQ3)

EMPTY_LINE = "아직 격리된 테스트가 없습니다."


def _q_row(r: dict) -> str:
    return (f"| {r['id']} | `{_cell(r['test'])}` | {r['unit']} | {r['found']} | {_cell(r['task'])} | "
            f"`{_cell(r['evidence'])}` | {r['status']} | {_cell(r.get('note') or '')} |")


def _write_quarantine(root: pathlib.Path, rows: list[dict]) -> None:
    path = root / QUARANTINE_DOC
    text = path.read_text(encoding="utf-8") if path.is_file() else (
        "# 격리된 테스트 (flaky)\n\n| id | 테스트 | unit | 발견 | slug·task | 증거 | 상태 | 메모 |\n"
        "|---|---|---|---|---|---|---|---|\n")
    kept = [ln for ln in text.splitlines() if not ln.startswith("| Q-") and ln.strip() != EMPTY_LINE]
    sep = max(i for i, ln in enumerate(kept) if ln.startswith("|---"))
    body = kept[: sep + 1] + [_q_row(r) for r in rows] + kept[sep + 1:]
    while body and not body[-1].strip():
        body.pop()
    if not rows:
        body += ["", EMPTY_LINE]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(body) + "\n", encoding="utf-8")


def quarantine_add(root: pathlib.Path, *, unit: str, test: str, slug: str, task: str, evidence_ref: str,
                   note: str = "") -> str:
    rows = read_quarantine(root)
    for r in rows:
        if r["unit"] == unit and r["test"] == test and r["status"] == "open":
            return r["id"]
    day = dt.datetime.now().strftime("%Y%m%d")
    n = 1 + sum(1 for r in rows if r["id"].startswith(f"Q-{day}-"))
    qid = f"Q-{day}-{n}"
    rows.append({"id": qid, "test": test, "unit": unit, "found": dt.datetime.now().strftime("%Y-%m-%d"),
                 "task": f"{slug}/{task}", "evidence": evidence_ref, "status": "open", "note": note})
    _write_quarantine(root, rows)
    return qid


def quarantine_resolve(root: pathlib.Path, qid: str, status: str, note: str = "") -> dict:
    rows = read_quarantine(root)
    for r in rows:
        if r["id"] == qid:
            r["status"] = status
            if note:
                r["note"] = note
            _write_quarantine(root, rows)
            return r
    raise BootstrapError(f"격리 목록에 {qid}가 없습니다")


SKIP_REASON = 'quarantined: doc/quarantine.md#{qid}'


def _split_test(test: str) -> tuple[str | None, list[str]]:
    """테스트 이름 → (파일 후보, 이름 경로). pytest `a.py::C::f`, vitest/jest `a.test.ts > d > name`, JUnit `pkg.C.m`."""
    if "::" in test:
        f, *rest = test.split("::")
        return f, [re.sub(r"\[.*\]$", "", x) for x in rest]
    if " > " in test:
        parts = [p.strip() for p in test.split(" > ")]
        return (parts[0] if re.search(r"\.\w+$", parts[0]) else None), parts[1:] if re.search(r"\.\w+$", parts[0]) else parts
    m = re.match(r"^((?:[\w$]+\.)*)([A-Z][\w$]*)\.(\w+)$", test)
    if m:
        return None, [m.group(2), m.group(3)]
    return None, [test]


def _patch_python(text: str, names: list[str], reason: str) -> str | None:
    func = names[-1]
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        m = re.match(rf"^(\s*)(?:async\s+)?def\s+{re.escape(func)}\s*\(", ln)
        if m:
            lines.insert(i, f'{m.group(1)}@pytest.mark.skip(reason="{reason}")\n')
            if not re.search(r"^import pytest\b|^from pytest\b", text, re.M):
                lines.insert(0, "import pytest\n")
            return "".join(lines)
    return None


def _patch_js(text: str, names: list[str], reason: str) -> str | None:
    name = names[-1]
    pat = re.compile(rf"""^(\s*)(it|test)(\.only)?\((['"`]){re.escape(name)}\4""", re.M)
    m = pat.search(text)
    if not m:
        return None
    start = text.rfind("\n", 0, m.start()) + 1
    repl = f"{m.group(1)}// {reason}\n{m.group(1)}{m.group(2)}.skip({m.group(4)}{name}{m.group(4)}"
    return text[:start] + repl + text[m.end():]


def _patch_junit(text: str, names: list[str], reason: str) -> str | None:
    method = names[-1]
    lines = text.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if re.search(rf"\b(?:void|fun)\s+`?{re.escape(method)}`?\s*\(", ln):
            j = i
            while j > 0 and lines[j - 1].strip().startswith("@"):
                j -= 1
            indent = re.match(r"^(\s*)", ln).group(1)
            lines.insert(j, f'{indent}@Disabled("{reason}")\n')
            if "org.junit.jupiter.api.Disabled" not in text:
                for k, l2 in enumerate(lines):
                    if l2.startswith("import "):
                        lines.insert(k, "import org.junit.jupiter.api.Disabled" + (";" if l2.rstrip().endswith(";") else "") + "\n")
                        break
                else:
                    pk = next((k for k, l2 in enumerate(lines) if l2.startswith("package ")), -1)
                    lines.insert(pk + 1, "import org.junit.jupiter.api.Disabled;\n")
            return "".join(lines)
    return None


def _patch_kotest(text: str, names: list[str], reason: str) -> str | None:
    name = names[-1]
    m = re.search(rf'^(\s*)test\("{re.escape(name)}"\)', text, re.M)
    if not m:
        return None
    start = text.rfind("\n", 0, m.start()) + 1
    return text[:start] + f'{m.group(1)}// {reason}\n{m.group(1)}xtest("{name}")' + text[m.end():]


PATCHERS = {".py": _patch_python, ".ts": _patch_js, ".tsx": _patch_js, ".js": _patch_js, ".jsx": _patch_js,
            ".mjs": _patch_js, ".java": _patch_junit, ".kt": None}


def _candidates(workdir: pathlib.Path, file_hint: str | None, names: list[str]) -> list[pathlib.Path]:
    if file_hint and (workdir / file_hint).is_file():
        return [workdir / file_hint]
    needle = names[-1]
    cls = names[0] if len(names) > 1 and names[0][:1].isupper() else None
    out = []
    for p in workdir.rglob("*"):
        if not p.is_file() or p.suffix not in PATCHERS or any(x in p.parts for x in ("node_modules", ".git", "build", ".venv")):
            continue
        if cls and p.stem != cls:
            continue
        try:
            if needle in p.read_text(encoding="utf-8"):
                out.append(p)
        except (OSError, UnicodeDecodeError):
            continue
    return out


def propose_skip(root: pathlib.Path, qid: str, workdir: pathlib.Path) -> pathlib.Path | None:
    """제안 diff를 logs/evidence/<slug>/quarantine-<id>.patch에 쓴다. 위치를 특정 못 하면 None."""
    import difflib

    row = next((r for r in read_quarantine(root) if r["id"] == qid), None)
    if not row:
        raise BootstrapError(f"격리 목록에 {qid}가 없습니다")
    slug = row["task"].split("/")[0]
    file_hint, names = _split_test(row["test"])
    reason = SKIP_REASON.format(qid=qid)
    for path in _candidates(workdir, file_hint, names):
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".kt":
            new = _patch_kotest(text, names, reason) or _patch_junit(text, names, reason)
        else:
            new = PATCHERS[path.suffix](text, names, reason)
        if new and new != text:
            rel = path.relative_to(workdir).as_posix()
            diff = "".join(difflib.unified_diff(text.splitlines(keepends=True), new.splitlines(keepends=True),
                                                fromfile=f"a/{rel}", tofile=f"b/{rel}"))
            out = evidence_path(root, slug, "1").parent / f"quarantine-{qid}.patch"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(diff, encoding="utf-8")
            return out
    return None


# ------------------------------------------------------------------ differential (사양 §9, D10)

DIFF_DOC = "differential.md"


def _diff_doc(root: pathlib.Path, slug: str) -> pathlib.Path:
    evidence_path(root, slug, "1")  # slug 검증
    return root / "doc" / "specs" / slug / DIFF_DOC


def read_differential(root: pathlib.Path, slug: str) -> list[dict]:
    path = _diff_doc(root, slug)
    rows = []
    if path.is_file():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if not ln.startswith("| `"):
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) >= 4:
                rows.append({"input": cells[0].strip("`"), "old": cells[1].strip("`"), "new": cells[2].strip("`"),
                             "reason": cells[3]})
    return rows


def differential_approve(root: pathlib.Path, slug: str, *, input_id: str, reason: str, old: str = "", new: str = "") -> dict:
    if not (reason or "").strip():
        raise BootstrapError("승인 차이에는 사유가 필요합니다(--reason) — 사유 없는 차이는 승인으로 치지 않습니다")
    if not (input_id or "").strip():
        raise BootstrapError("--input(입력 식별자)이 필요합니다")
    path = _diff_doc(root, slug)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# 승인된 차이 — {slug}\n\n옛 시스템과 새 시스템의 **의도한** 차이입니다. 행마다 사유가 있어야 하며, "
                        "여기 없는 불일치는 gate 실패입니다(`bin/evidence differential record`).\n\n"
                        "| 입력 | 옛 결과 | 새 결과 | 사유 | 승인일 |\n|---|---|---|---|---|\n", encoding="utf-8")
    row = {"input": input_id.strip(), "old": old, "new": new, "reason": reason.strip()}
    with path.open("a", encoding="utf-8") as f:
        f.write(f"| `{_cell(row['input'])}` | `{_cell(old or '-')}` | `{_cell(new or '-')}` | {_cell(row['reason'])} | "
                f"{dt.datetime.now():%Y-%m-%d} |\n")
    return row


def differential_record(root: pathlib.Path, slug: str, unit: str, report: dict) -> dict:
    """하네스 결과를 승인 목록과 대조해 <unit>-gate 증거에 기록한다."""
    approved = {r["input"] for r in read_differential(root, slug) if r["reason"].strip()}
    mism = report.get("mismatches") or []
    unapproved = [m for m in mism if str(m.get("input")) not in approved]
    summary_ = {"total": int(report.get("total") or len(mism)), "mismatches": len(mism),
                "approved": len(mism) - len(unapproved), "unapproved": len(unapproved),
                "ref": f"doc/specs/{slug}/{DIFF_DOC}"}
    path = evidence_path(root, slug, f"{unit}-gate")
    data = load(path) or empty(slug, f"{unit}-gate", unit)
    data["differential"] = summary_
    save(path, data)
    return {**summary_, "unapproved_items": unapproved}


# ------------------------------------------------------------------ 루프 건강도 (사양 §11)

HEALTH_THRESHOLDS = {"red_check_fail_rate": 0.2, "redispatch_avg": 1.5, "human_ratio": 0.1, "na_ratio": 0.3, "flawed_ratio": 0.3}


def _pct(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    if q == 50:
        n = len(s)
        return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    import math

    return s[min(len(s) - 1, max(0, math.ceil(q / 100 * len(s)) - 1))]


def health(root: pathlib.Path, vcfg: dict, slug: str | None = None, since_days: float | None = None) -> dict:
    base = root / EVIDENCE_DIR
    cutoff = None
    if since_days:
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=since_days)).isoformat(timespec="seconds")
    tasks, units = [], {}
    for p in sorted(base.glob("*/*.json")) if base.is_dir() else []:
        if slug and p.parent.name != slug:
            continue
        data = load(p)
        if not data or re.search(r"-(fast|gate)$", data.get("task", "")):
            continue
        data["attempts"] = [a for a in data.get("attempts") or [] if not cutoff or str(a.get("at", "")) >= cutoff]
        tasks.append(data)
    rc_total = rc_fail = 0
    redispatch, levels, na = [], {}, 0
    for t in tasks:
        greens = [a for a in t["attempts"] if a.get("tier") == "fast" and a.get("expect", "green") == "green"]
        u = units.setdefault(t.get("unit") or "-", [])
        u += [a["duration_s"] for a in greens if isinstance(a.get("duration_s"), (int, float))]
        for a in greens:
            r = (a.get("red_check") or {}).get("result")
            if r and r != "exempt":
                rc_total += 1
                rc_fail += r in ("non-discriminating", "no-tests")
        redispatch.append(max(0, len(greens) - 1))
        js = sorted(t.get("judgments") or [], key=lambda j: LEVEL_RANK.get(j["level"], -1))
        if js:
            top = js[-1]["level"]
            levels[top] = levels.get(top, 0) + 1
        na += t["check"]["kind"] == "n/a"
    budget = vcfg.get("fast_budget_sec")
    try:
        streak = json.loads((base / "_budget.json").read_text(encoding="utf-8")) if (base / "_budget.json").is_file() else {}
    except json.JSONDecodeError:
        streak = {}
    out = {"tasks": len(tasks),
           "units": {k: {"fast_p50": _pct(v, 50), "fast_p95": _pct(v, 95), "runs": len(v)} for k, v in units.items()},
           "flaky_open": sum(1 for r in read_quarantine(root) if r["status"] == "open"),
           "red_check_fail_rate": (rc_fail / rc_total) if rc_total else None,
           "redispatch_avg": (sum(redispatch) / len(redispatch)) if redispatch else None,
           "levels": levels, "na_ratio": (na / len(tasks)) if tasks else None,
           "budget_streak": {k: v for k, v in streak.items() if v}, "warnings": [], "suggestions": []}
    w, sug = out["warnings"], out["suggestions"]
    for uid, m in out["units"].items():
        if budget and m["fast_p95"] is not None and m["fast_p95"] > budget:
            w.append(f"[{uid}] fast p95 {m['fast_p95']:.0f}초 — 예산 {budget}초 초과")
            sug.append(f"[{uid}] fast.test를 변경 파일 관련 테스트만 돌도록 바꾸는 task(`$CHANGED_FILES`, 러너의 related/관련 테스트 옵션)")
    alert = vcfg.get("fast_budget_alert_after") or 2
    for uid, n in out["budget_streak"].items():
        if n >= alert:
            w.append(f"[{uid}] fast 예산 {n}회 연속 초과")
    if out["flaky_open"]:
        w.append(f"flaky open {out['flaky_open']}건 — doc/quarantine.md")
        sug.append("격리된 flaky의 비결정성 원인(시계·난수·순서·네트워크) 수정 task")
    T = HEALTH_THRESHOLDS
    if out["red_check_fail_rate"] is not None and out["red_check_fail_rate"] > T["red_check_fail_rate"]:
        w.append(f"red-check 실패율 {out['red_check_fail_rate']:.0%} — 구현을 구별하지 못하는 테스트가 많습니다")
        sug.append("decompose의 Check 품질 점검: 기준마다 경계값·오류 경로를 검사하는 check")
    if out["redispatch_avg"] is not None and out["redispatch_avg"] > T["redispatch_avg"]:
        w.append(f"task당 재dispatch 평균 {out['redispatch_avg']:.1f}회")
        sug.append("반복 실패 task의 공통 원인을 교훈 고정(feedback-resolve 7b)으로 남기기")
    human = levels.get("human", 0)
    if tasks and human / len(tasks) > T["human_ratio"]:
        w.append(f"사람까지 간 판정 {human / len(tasks):.0%}")
    if out["na_ratio"] is not None and out["na_ratio"] > T["na_ratio"]:
        w.append(f"Check n/a 비율 {out['na_ratio']:.0%} — 실행 가능한 check가 없는 task가 많습니다")
    out["runs"] = run_metrics(root, tasks, slug, cutoff)
    r = out["runs"]
    done = sum(r["outcomes"].values())
    if done and r["outcomes"].get("flawed", 0) / done > T["flawed_ratio"]:
        w.append(f"flawed로 끝난 런 {r['outcomes']['flawed'] / done:.0%} — 통과했지만 결함이 나온 변경이 많습니다")
        sug.append("flawed 런의 결함을 회귀 테스트·eval 사례로 고정하고(feedback-resolve 7b), 해당 질문의 판정자 eval을 다시 돌리기")
    if r["budget_stops"] or r["no_progress"]:
        w.append(f"예산 초과 {r['budget_stops']}회 · 진전 없음 {r['no_progress']}회 — 같은 접근을 반복한 task가 있습니다")
    return out


OUTCOMES = ("success", "flawed", "blocked", "manual")


def _run_events(root: pathlib.Path, cutoff: str | None) -> list[dict]:
    out = []
    for f in sorted((root / "logs" / "runs").glob("*.jsonl")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if cutoff and str(e.get("ts", "")) < cutoff[:10]:
                continue
            out.append(e)
    return out


def run_metrics(root: pathlib.Path, tasks: list[dict], slug: str | None = None, cutoff: str | None = None) -> dict:
    """런 단위 지표(하네스 보강 2.1) — 결과 분류·성공 변경당 dispatch/시도·사람 개입 간격·gate 차단."""
    ev = [e for e in _run_events(root, cutoff) if not slug or e.get("slug") in (slug, None)]
    last_outcome: dict[str, str] = {}
    for e in ev:
        if e.get("event") == "outcome" and e.get("slug") and e.get("outcome") in OUTCOMES:
            last_outcome[e["slug"]] = e["outcome"]
    outcomes = {k: 0 for k in OUTCOMES}
    for o in last_outcome.values():
        outcomes[o] += 1
    ok_slugs = {s for s, o in last_outcome.items() if o == "success"}
    dispatch = sum(1 for e in ev if e.get("event") == "dispatch" and e.get("slug") in ok_slugs)
    attempts = sum(1 for t in tasks if t.get("slug") in ok_slugs for a in t.get("attempts") or []
                   if a.get("tier") == "fast" and a.get("expect", "green") == "green")
    human = sorted(str(e["ts"]) for e in ev if e.get("event") == "escalation" and e.get("to") == "human" and e.get("ts"))
    stamps = sorted(str(e["ts"]) for e in ev if e.get("ts"))
    mtbi = None
    if human and len(stamps) >= 2:
        try:
            span = dt.datetime.fromisoformat(stamps[-1]) - dt.datetime.fromisoformat(stamps[0])
            mtbi = round(span.total_seconds() / 3600 / len(human), 2)
        except ValueError:
            mtbi = None
    n_ok = len(ok_slugs)
    reasons = [e.get("reason") for e in ev if e.get("event") == "escalation"]
    return {"outcomes": outcomes,
            "dispatch_per_success": round(dispatch / n_ok, 2) if n_ok else None,
            "attempts_per_success": round(attempts / n_ok, 2) if n_ok else None,
            "human_interventions": len(human), "mtbi_hours": mtbi,
            "gate_blocks": sum(1 for e in ev if e.get("event") == "gate_block"),
            "budget_stops": reasons.count("budget_stop"), "no_progress": reasons.count("no_progress")}


def health_md(h: dict) -> str:
    lines = ["## 루프 건강도", ""]
    if not h["tasks"]:
        return "\n".join(lines + ["데이터 없음 — 아직 증거가 쌓이지 않았습니다(`logs/evidence/`)."]) + "\n"
    f = lambda x, fmt="{:.1f}": "-" if x is None else fmt.format(x)  # noqa: E731
    lines += ["| unit | fast p50 | fast p95 | 실행 수 |", "|---|---|---|---|"]
    lines += [f"| {u} | {f(m['fast_p50'])}s | {f(m['fast_p95'])}s | {m['runs']} |" for u, m in h["units"].items()]
    lines += ["", f"- task {h['tasks']}개 · red-check 실패율 {f(h['red_check_fail_rate'], '{:.0%}')} · "
              f"재dispatch 평균 {f(h['redispatch_avg'])} · Check n/a 비율 {f(h['na_ratio'], '{:.0%}')} · flaky open {h['flaky_open']}",
              "- 판정 단계(task별 최고 단계): " + (" · ".join(f"{k} {v}" for k, v in sorted(h["levels"].items(), key=lambda kv: LEVEL_RANK.get(kv[0], 9))) or "-")]
    r = h.get("runs")
    if r:
        lines += ["- 런 결과: " + " · ".join(f"{k} {v}" for k, v in r["outcomes"].items())
                  + f" · 성공 변경당 dispatch {f(r['dispatch_per_success'])} · 성공 변경당 fast 시도 {f(r['attempts_per_success'])}",
                  f"- 사람 개입 {r['human_interventions']}회(평균 간격 {f(r['mtbi_hours'])}시간) · gate 차단 {r['gate_blocks']}회"
                  f" · 예산 초과 {r['budget_stops']} · 진전 없음 {r['no_progress']}"]
    if h["warnings"]:
        lines += ["", "**경고**", ""] + [f"- ⚠ {x}" for x in h["warnings"]]
    if h["suggestions"]:
        lines += ["", "**개선 task 제안**", ""] + [f"- {x}" for x in h["suggestions"]]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ 사람 실기 확인 (개편 Phase 4.2)

def add_human_check(root: pathlib.Path, slug: str, task: str, *, items: list[str], result: str, note: str = "",
                    by: str = "human") -> dict:
    if result not in ("pass", "fail"):
        raise BootstrapError("--result 는 pass 또는 fail 입니다")
    path = evidence_path(root, slug, task)
    data = load(path)
    if data is None:
        raise BootstrapError(f"증거 파일이 없습니다: {path.relative_to(root)}")
    green = _last(data.get("attempts") or [], tier="fast", expect="green") or {}
    rec = {"items": list(items) or list(data.get("visual") or []), "result": result, "at": now_iso(), "by": by,
           "after_attempts": len(data.get("attempts") or [])}
    if note:
        rec["note"] = note
    if green.get("diff_sha"):
        rec["diff_sha"] = green["diff_sha"]
    data.setdefault("human_checks", []).append(rec)
    save(path, data)
    return rec


def visual_batch(root: pathlib.Path, cfg: dict, slug: str) -> dict:
    """묶음이 끝났을 때 사람에게 한 번에 물을 실기 확인 목록 — green인 UI task 중 확인이 없거나 낡은 것.

    {"apply": [unit별 run.apply 명령], "tasks": [{task, title, unit, items, state}]}"""
    d = root / EVIDENCE_DIR / slug
    out, units = [], []
    for p in sorted(d.glob("*.json"), key=lambda p: _task_sort(p.stem)) if d.is_dir() else []:
        if p.name.startswith("_") or p.stem.endswith(("-gate", "-fast")):
            continue
        data = load(p) or {}
        uc = ui_check(data)
        green = _last(data.get("attempts") or [], tier="fast", expect="green")
        if uc not in ("none", "stale") or not green or exit_code_of(green) != 0:
            continue
        out.append({"task": data.get("task"), "title": data.get("title"), "unit": data.get("unit"),
                    "items": data["visual"], "state": uc})
        if data.get("unit") not in units:
            units.append(data.get("unit"))
    applies = []
    for u in cfg.get("units", []):
        cmd = (u.get("run") or {}).get("apply")
        if u["id"] in units and cmd:
            applies.append({"unit": u["id"], "cmd": cmd, "cwd": f"$(bin/wt path {u['id']} {slug})"})
    return {"slug": slug, "apply": applies, "tasks": out}


def exit_code_of(attempt: dict) -> int:
    return 1 if any(c["status"] in ("fail", "timeout", "flaky") for c in attempt.get("commands") or []) else 0


# ------------------------------------------------------------------ E2E 기록 (사양 §8)

def add_e2e(root: pathlib.Path, slug: str, key: str, item: dict) -> list[str]:
    """E2E 흐름 결과를 증거에 추가하고 경고 목록을 돌려준다(스키마 위반은 BootstrapError)."""
    if not isinstance(item, dict):
        raise BootstrapError("E2E 기록은 JSON 객체여야 합니다")
    path = evidence_path(root, slug, key)
    data = load(path)
    if data is None:
        raise BootstrapError(f"증거 파일이 없습니다(먼저 bin/evidence init {slug} {key})")
    data.setdefault("e2e", []).append({**item, "at": item.get("at") or now_iso()})
    save(path, data)
    warn = []
    if not item.get("api"):
        warn.append("API 요청·응답 기록이 없습니다 — UI가 성공처럼 보여도 백엔드가 실패했을 수 있습니다")
    if not item.get("screenshots") and not item.get("trace"):
        warn.append("스크린샷·trace가 없습니다")
    return warn


def unit_vcfg(cfg: dict, unit_id: str | None) -> dict:
    """unit별 check_first를 반영한 verification 설정. advisory이고 테스트 명령이 없는 unit은 red-check도 끈다."""
    v = dict((cfg or {}).get("verification") or {})
    u = next((x for x in (cfg or {}).get("units", []) if x["id"] == unit_id), None)
    if u and u.get("check_first"):
        v["check_first"] = u["check_first"]
        if u["check_first"] == "advisory" and "test" not in ((u.get("verify") or {}).get("fast") or {}):
            v["red_check"] = False
    return v


# ------------------------------------------------------------------ 검증 설계 승인 (V0, 재정립 사양 §6)

DESIGN_JSON = "03-design.json"
TASK_HEAD_RE = re.compile(r"^###\s+Task\s+(\d+(?:\.\d+)*):", re.M)


def task_ids(md: str) -> list[str]:
    return TASK_HEAD_RE.findall(md)


def task_hash(md: str, task: str) -> str:
    """task 블록(제목+본문)의 해시 — 상태 줄(Status·Started·Completed·Verify Failures·Completion Summary)은 제외."""
    import hashlib

    title, body = _task_block(md, task)
    keep = [ln for ln in body.splitlines()
            if not re.match(r"^\*\*(Status|Started|Completed|Verify Failures|Completion Summary):\*\*", ln)]
    return hashlib.sha1((title + "\n" + "\n".join(keep).strip()).encode()).hexdigest()[:16]


def _design_path(root: pathlib.Path, slug: str) -> pathlib.Path:
    evidence_path(root, slug, "1")
    return root / "doc" / "specs" / norm_slug(slug) / DESIGN_JSON


def load_design(root: pathlib.Path, slug: str) -> dict:
    p = _design_path(root, slug)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"slug": norm_slug(slug), "tasks": {}}


def _tasks_md(root: pathlib.Path, slug: str) -> str:
    p = root / "doc" / "specs" / norm_slug(slug) / "03-tasks.md"
    if not p.is_file():
        raise BootstrapError(f"태스크 파일이 없습니다: doc/specs/{slug}/03-tasks.md")
    return p.read_text(encoding="utf-8")


def design_status(root: pathlib.Path, slug: str, task: str) -> str:
    """approved · changed(승인 후 내용이 바뀜) · revise(수정 요청) · unapproved."""
    rec = load_design(root, slug)["tasks"].get(task)
    if not rec:
        return "unapproved"
    if rec.get("status") == "revise":
        return "revise"
    return "approved" if rec.get("hash") == task_hash(_tasks_md(root, slug), task) else "changed"


def _frontend(unit: dict | None) -> bool:
    return bool(unit and (unit.get("run") or {}).get("start") and (unit.get("tests") or {}).get("e2e_tool"))


def design_console(root: pathlib.Path, slug: str) -> dict:
    """결정 콘솔 데이터 — 승인되지 않았거나 바뀐 task만 카드로(OQ4)."""
    from .common import read_yaml

    md = _tasks_md(root, slug)
    cfg = read_yaml(root / "factory.yaml") if (root / "factory.yaml").is_file() else {}
    units = {u["id"]: u for u in cfg.get("units", [])}
    gates = {g["id"]: g for g in cfg.get("gates", [])}
    items, approved = [], []
    for tid in task_ids(md):
        st = design_status(root, slug, tid)
        t = parse_task(md, tid)
        if st == "approved":
            approved.append(f"{tid} {t['title']}")
            continue
        unit = units.get(t["unit"] or "")
        floor = "S2"
        for g in t["gates"]:
            gs = (gates.get(g) or {}).get("required_strength")
            if _rank(gs) > _rank(floor):
                floor = gs
        req = t["required_strength"] if _rank(t["required_strength"]) > _rank(floor) else floor
        lines = [f"**Check:** `{_cell(t['check']['kind'])}" + (f": {_cell(t['check']['ref'])}" if t["check"].get("ref") else "")
                 + "`" + (f" — {_cell(t['check']['reason'])}" if t["check"].get("reason") else ""),
                 "", f"**요구 강도:** {req} (선언 {t['required_strength'] or '-'} · gate 하한 {floor} · risk_paths 접촉 시 S3)"]
        if _frontend(unit):
            lines.append("**화면 변경:** 프론트엔드 unit — S4 권장(E2E check)")
        if t["check_author"]:
            lines.append(f"**check 작성자:** {t['check_author']} (구현자와 분리)")
        if t["gates"]:
            lines.append("**걸린 gate:** " + ", ".join(f"`{g}`" + (f"({gates[g]['required_strength']})" if (gates.get(g) or {}).get("required_strength") else "")
                                                   for g in t["gates"]))
        lines += ["", "| 기준 | Check |", "|---|---|"] + [f"| {_cell(c['text'])} | `{_cell(c['check_ref'] or '(지정 없음)')}` |"
                                                       for c in t["criteria"]] if t["criteria"] else ["", "_수용 기준 표가 없습니다_"]
        note = {"changed": "⚠ 승인 후 내용이 바뀌었습니다 — 다시 확인해 주세요", "revise": "✎ 수정 요청을 반영한 버전입니다"}.get(st)
        items.append({"id": f"task.{tid}", "title": f"{tid} {t['title']} — unit {t['unit'] or '?'}", "type": "single", "core": True,
                      "q": "이 task의 성공 정의(어떤 check가 무엇을 얼마나 강하게 검사하는가)가 맞습니까?",
                      "context_md": (note + "\n\n" if note else "") + "\n".join(lines),
                      "options": [{"label": "승인", "value": "approve", "recommended": True},
                                  {"label": "수정 요청", "value": "revise", "desc": "메모에 무엇을 바꿀지 적어 주세요"}],
                      "custom": False})
    groups = [{"id": "design", "title": "검증 설계 (V0 — 성공 정의)",
               "desc": "사람이 diff 대신 검토하는 첫 지점입니다. 기준마다 check가 있는지, 강도가 위험에 맞는지 봅니다."
                       + (f" 이미 승인됨: {', '.join(approved)}" if approved else ""),
               "items": items}]
    return {"runId": f"design-{norm_slug(slug)}", "title": f"검증 설계 승인 — {slug}"[:60], "mode": "decide",
            "promptHeader": f"[검증 설계 결정] {slug}",
            "promptIntro": "아래는 검증 설계 승인 결과입니다. 승인된 task만 execute로 넘기고, 수정 요청 task는 plan-decompose로 고친 뒤 다시 승인받아 주세요.",
            "groups": groups, "actions": ["json", "download", "prompt"]}


def design_build(root: pathlib.Path, slug: str) -> tuple[pathlib.Path, int]:
    from . import console

    data = design_console(root, slug)
    n = sum(len(g["items"]) for g in data["groups"])
    d = root / "doc" / "specs" / norm_slug(slug)
    (d / "03-design-console.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out = console.build(mode="decide", out=d / "03-design.html", title=data["title"], data=data,
                        body_md=_tasks_md(root, slug), meta={"path": f"doc/specs/{slug}/03-tasks.md", "key": f"design-{slug}"})
    return out, n


def design_accept(root: pathlib.Path, slug: str, result: dict) -> dict:
    validate(result, "decisions", defs="result")
    md = _tasks_md(root, slug)
    ids = set(task_ids(md))
    design = load_design(root, slug)
    for key, dec in result["decisions"].items():
        tid = key.removeprefix("task.")
        if tid not in ids:
            raise BootstrapError(f"03-tasks.md에 없는 task입니다: {key}")
        if dec.get("value") not in ("approve", "revise"):
            raise BootstrapError(f"{key}: value는 approve 또는 revise여야 합니다")
        design["tasks"][tid] = {"status": dec["value"], "hash": task_hash(md, tid), "at": now_iso(),
                                **({"note": dec["note"]} if dec.get("note") else {})}
    p = _design_path(root, slug)
    p.write_text(json.dumps(design, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return design


# ------------------------------------------------------------------ 중복 작업 확인 (개편 Phase 1.3)

OVERLAP_STOPWORDS = {"수정", "추가", "변경", "개선", "기능", "버그", "문제", "작업", "요청", "처리", "해줘", "고쳐줘", "만들어줘",
                     "하기", "구현", "적용", "관련", "부분", "화면", "the", "and", "for", "fix", "add", "with"}
_TOKEN_RE = re.compile(r"[0-9A-Za-z가-힣_]{2,}")
_KO_PARTICLE_RE = re.compile(r"(이|가|을|를|은|는|에|의|로|으로|와|과|도|만|에서|에게|까지|부터)$")


def _tokens(text: str) -> set[str]:
    out = set()
    for t in _TOKEN_RE.findall(text or ""):
        t = t.lower()
        if len(t) >= 3:
            t = _KO_PARTICLE_RE.sub("", t) or t
        if len(t) >= 2 and t not in OVERLAP_STOPWORDS:
            out.add(t)
    return out


def _hits(tokens: set[str], text: str) -> list[str]:
    low = (text or "").lower()
    return sorted(t for t in tokens if t in low)


def _path_hits(paths: list[str], files: list[str]) -> list[str]:
    from .verify_runtime import match_any

    hits = []
    for f in files:
        for p in paths:
            p = p.strip().strip("/")
            if p and (f == p or f.startswith(p + "/") or p.startswith(f.rstrip("/") + "/") or match_any(f, [p])):
                hits.append(f)
                break
    return sorted(set(hits))


def _open_tasks(md: str) -> list[tuple[str, str, list[str]]]:
    """(task id, 제목, Files to Modify) — 완료(✅)가 아닌 task."""
    out = []
    for m in re.finditer(r"^###\s+Task\s+(\S+?):\s*(.+?)\s*$", md, re.M):
        tid, title = m.group(1), m.group(2)
        try:
            _, body = _task_block(md, tid)
        except BootstrapError:
            continue
        status = _field(body, "Status") or ""
        if "✅" in status or "completed" in status.lower():
            continue
        out.append((tid, title, _paths_field(body)))
    return out


def overlap(root: pathlib.Path, request: str, paths: list[str] | None = None, *, min_hits: int = 2) -> list[dict]:
    """요청과 겹칠 수 있는 기존 작업 후보 — spec(00-intake·01-brainstorm), 열린 worktree, 미완료 task.

    키워드(요청 단어가 slug·제목·요약에 나오는 수)와 경로(변경 파일·task 경로) 겹침만 결정적으로 센다.
    의미가 같은지는 lead가 판단한다. 점수 높은 순.
    """
    from .verify_runtime import changed_files

    toks, paths = _tokens(request), list(paths or [])
    found: list[dict] = []
    specs = root / "doc" / "specs"
    for d in sorted(specs.iterdir() if specs.is_dir() else []):
        if not d.is_dir():
            continue
        text = d.name.replace("-", " ")
        for name in ("00-intake.md", "01-brainstorm.md"):
            f = d / name
            if f.is_file():
                text += "\n" + "\n".join(f.read_text(encoding="utf-8", errors="ignore").splitlines()[:30])
        kw = _hits(toks, text)
        tasks_md = d / "03-tasks.md"
        open_tasks = _open_tasks(tasks_md.read_text(encoding="utf-8", errors="ignore")) if tasks_md.is_file() else []
        if len(kw) >= min_hits:
            found.append({"kind": "spec", "ref": f"doc/specs/{d.name}", "keywords": kw, "paths": [],
                          "open_tasks": len(open_tasks), "score": len(kw)})
        for tid, title, tpaths in open_tasks:
            tkw = _hits(toks, title)
            ph = _path_hits(paths, tpaths) if paths else []
            if len(tkw) >= min_hits or ph:
                found.append({"kind": "task", "ref": f"{d.name} Task {tid}: {title}", "keywords": tkw, "paths": ph,
                              "score": len(tkw) + 2 * len(ph)})
    idx = root / ".worktrees" / "index.json"
    entries = json.loads(idx.read_text(encoding="utf-8")).get("worktrees", []) if idx.is_file() else []
    for e in entries:
        wt = pathlib.Path(e.get("path", ""))
        if not wt.is_dir():
            continue
        kw = _hits(toks, e.get("slug", "").replace("-", " "))
        files = changed_files(wt, e.get("base_sha")) if paths else []
        ph = _path_hits(paths, files) if paths else []
        if len(kw) >= min_hits or ph:
            found.append({"kind": "worktree", "ref": f"{e.get('branch')} ({', '.join(e.get('units') or [])})",
                          "keywords": kw, "paths": ph, "score": len(kw) + 2 * len(ph)})
    return sorted(found, key=lambda x: -x["score"])


# ------------------------------------------------------------------ L0' 판정 실행·기록 (bin/evidence check · bin/verify --red-check 공용)

def check_task(root: pathlib.Path, cfg: dict, slug: str, task: str) -> dict:
    """증거를 판정(decide)하고 강도·L0' 판정을 증거에 남긴다. 결과 dict(decide와 같은 형식)."""
    path = evidence_path(root, slug, task)
    data = load(path)
    if data is None:
        raise BootstrapError(f"증거 파일이 없습니다: {path.relative_to(root)} (bin/verify --task {task} 가 만듭니다)")
    unit = next((u for u in cfg.get("units", []) if u["id"] == data.get("unit")), None)
    gate_path = evidence_path(root, slug, f"{data['unit']}-gate") if data.get("unit") else None
    ctx = {"unit": unit, "gates": {g["id"]: g for g in cfg.get("gates", [])},
           "gate_evidence": load(gate_path) if gate_path else None}
    r = decide(data, unit_vcfg(cfg, data.get("unit")), ctx)
    try:
        if design_status(root, slug, task) != "approved":
            r["reasons"].append("design: unapproved")  # 경고만 — 판정 코드는 바꾸지 않는다(OQ5)
    except BootstrapError:
        pass
    data = load(path)
    data["strength"] = r["strength"]
    save(path, data)
    add_judgment(root, slug, task, {"level": "L0'", "question": "task-done(evidence)", "answer": r["verdict"],
                                    "verdict": r["verdict"] if r["verdict"] in ("pass", "fail", "escalate") else "fail",
                                    "by": "bin/evidence check", "note": r["line"]})
    return r


def check_lines(task: str, r: dict) -> list[str]:
    st = r["strength"]
    out = [f"[{task}] {r['line']}",
           f"  강도: 달성 {st['achieved']} · 요구 {st['required']}" + (f" · 권장 {st['recommended']}" if st.get("recommended") else "")]
    out += [f"  - {x}" for x in r["reasons"] if x]
    out += [f"  → {x}" for x in r["next"]]
    return out


# ------------------------------------------------------------------ 진행 상황 (개편 Phase 2.1 — "진행상황 보고"를 기억 대신 증거로)

def _task_ids(md: str) -> list[tuple[str, str, str]]:
    """(task id, 제목, **Status:** 값) — 03-tasks.md 순서대로."""
    out = []
    for m in re.finditer(r"^###\s+Task\s+(\S+?):\s*(.+?)\s*$", md, re.M):
        try:
            _, body = _task_block(md, m.group(1))
        except BootstrapError:
            continue
        out.append((m.group(1), re.sub(r"\s*\[(MVP|P\d)\]\s*", " ", m.group(2)).strip(), _field(body, "Status") or ""))
    return out


def _last_failure(a: dict) -> str:
    for c in a.get("commands") or []:
        if c.get("status") in ("fail", "timeout"):
            f = (c.get("failures") or [{}])[0]
            return f"{c['name']}: {f.get('test') or c['status']}" + (f" — {f['message'][:80]}" if f.get("message") else "")
    rc = (a.get("red_check") or {})
    if rc.get("result") not in (None, "ok", "exempt"):
        return f"red-check {rc['result']}"
    return ""


def task_state(data: dict | None, md_status: str = "") -> tuple[str, str]:
    """(상태, 마지막 실패 한 줄). 상태: 대기 · red · 실패 · green · 리뷰 <판정> · 통과 · 막힘."""
    if "✅" in md_status:
        return "통과", ""
    if "⛔" in md_status or "blocked" in md_status:
        return "막힘", md_status
    if not data or not data.get("attempts"):
        return "대기", ""
    reviews = [j for j in data.get("judgments") or [] if j.get("level") in ("L2", "L3", "human")]
    last = data["attempts"][-1]
    if last.get("expect") == "red":
        return ("red", "") if last.get("red") == "ok" else ("실패", "red 기대인데 통과(check가 아무것도 검사하지 않음)")
    if any(c.get("status") == "flaky" for c in last.get("commands") or []):
        return "막힘", "flaky: " + ", ".join(last.get("flaky") or [])
    fail = _last_failure(last)
    if fail or any(c.get("status") in ("fail", "timeout") for c in last.get("commands") or []):
        return "실패", fail
    if reviews and reviews[-1].get("at", "") >= last.get("at", ""):
        ans = reviews[-1].get("answer")
        return ("통과" if ans == "mergeable" else f"리뷰 {ans}"), reviews[-1].get("note", "")[:100]
    l0 = [j for j in data.get("judgments") or [] if j.get("level") == "L0'"]
    if l0 and l0[-1].get("at", "") >= last.get("at", "") and l0[-1].get("answer") == "escalate":
        return "리뷰 대기", (l0[-1].get("note") or "")[:100]
    return "green", ""


def status(root: pathlib.Path, slug: str | None = None) -> list[dict]:
    """slug별 task 상태. slug가 없으면 미완료 task가 있는 spec 전부."""
    specs = root / "doc" / "specs"
    slugs = [norm_slug(slug)] if slug else sorted(p.name for p in specs.iterdir() if p.is_dir()) if specs.is_dir() else []
    out = []
    for s in slugs:
        tasks_md = specs / s / "03-tasks.md"
        rows = []
        ids = _task_ids(tasks_md.read_text(encoding="utf-8")) if tasks_md.is_file() else []
        for tid, title, st in ids:
            data = load(evidence_path(root, s, tid))
            state, note = task_state(data, st)
            fails = len([a for a in (data or {}).get("attempts") or [] if a.get("expect", "green") == "green"
                         and a.get("tier") == "fast" and any(c.get("status") in ("fail", "timeout") for c in a.get("commands") or [])])
            rows.append({"task": tid, "title": title, "state": state, "note": note, "fast_failures": fails})
        edir = root / EVIDENCE_DIR / s
        for f in sorted(edir.glob("*-fast.json")) if edir.is_dir() else []:  # fast lane(/quick)
            data = load(f)
            state, note = task_state(data)
            rows.append({"task": f.stem, "title": "fast lane", "state": state, "note": note, "fast_failures": 0})
        if not rows or (not slug and all(r["state"] == "통과" for r in rows)):
            continue
        out.append({"slug": s, "tasks": rows})
    return out
