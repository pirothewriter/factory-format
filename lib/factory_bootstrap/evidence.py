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

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
# task id(1.2) 또는 unit 단위 tier 증거 키(api-gate)
KEY_RE = re.compile(r"^(?:\d+(?:\.\d+){0,3}|[a-z0-9][a-z0-9-]{0,63}-(?:fast|gate))$")
CHECK_KINDS = ("unit", "integration", "e2e", "property", "differential", "refactor", "n/a")
EVIDENCE_DIR = "logs/evidence"
_DASH = r"\s*[—–-]{1,2}\s*"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ 경로

def evidence_path(root: pathlib.Path, slug: str, key: str) -> pathlib.Path:
    """slug·key를 검증하고 logs/evidence/<slug>/<key>.json 경로를 돌려준다(경로 탈출 방지)."""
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


def parse_task(md: str, task: str) -> dict:
    title, body = _task_block(md, task)
    return {"title": title, "unit": _field(body, "Unit"), "check": parse_check(_field(body, "Check")),
            "criteria": _criteria_table(body) or _criteria_checkboxes(body)}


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


def init(root: pathlib.Path, slug: str, task: str) -> dict:
    path = evidence_path(root, slug, task)
    tasks_md = root / "doc" / "specs" / slug / "03-tasks.md"
    if not tasks_md.is_file():
        raise BootstrapError(f"태스크 파일이 없습니다: {tasks_md.relative_to(root)}")
    t = parse_task(tasks_md.read_text(encoding="utf-8"), task)
    data = load(path) or empty(slug, task)
    data.update({"unit": t["unit"], "title": t["title"], "check": t["check"], "criteria": t["criteria"]})
    save(path, data)
    return data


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
