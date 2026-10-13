#!/usr/bin/env python3
"""doc/specs 산출물(md)을 사람이 읽기 쉬운 HTML로 변환하는 임시 빌더.

Task 2.3의 lib/factory_bootstrap/console.py가 생기면 그것으로 교체한다.

사용법:
  python3 doc/tools/build_html.py doc   <file.md> [--decisions d.json] [--hero hero.html] [--out x.html]
  python3 doc/tools/build_html.py tasks <03-tasks.md> [--out x.html]
  python3 doc/tools/build_html.py all   <spec-dir>     # 디렉토리 안 md 전부 (0N-*.md)

--decisions JSON: {"meta": {...promptHeader, promptIntro}, "decisions": [...], "info": [...]}
"""
import argparse
import datetime as dt
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
TPL = ROOT / "templates"


def _guard(text: str) -> str:
    # <script> 블록 안에 넣으므로 닫는 태그를 이스케이프한다(브라우저에서 복원).
    return re.sub(r"</(script)", r"<\\/\1", text, flags=re.I)


def _now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def _rel(path: pathlib.Path) -> str:
    try:
        return str(path.resolve().relative_to(pathlib.Path.cwd()))
    except ValueError:
        return str(path)


def _fill(tpl: str, mapping: dict) -> str:
    for key, val in mapping.items():
        if tpl.count(key) != 1:
            raise SystemExit(f"템플릿 마커 {key!r}가 정확히 1개가 아닙니다 ({tpl.count(key)}개)")
    # 본문(md)은 마지막에 치환해 본문 안의 마커 문자열이 재치환되지 않게 한다.
    for key, val in mapping.items():
        tpl = tpl.replace(key, val, 1)
    return tpl


def build_doc(md_path: pathlib.Path, out: pathlib.Path, decisions: pathlib.Path | None, hero: pathlib.Path | None):
    """결정 카드가 없으면 시드 console.py(doc 모드, 오프라인)로, 있으면 결정 콘솔 템플릿으로 빌드한다."""
    has_decisions = bool(decisions and json.loads(decisions.read_text(encoding="utf-8")).get("decisions"))
    if not has_decisions:
        return _build_doc_seed(md_path, out)
    md = md_path.read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", md, re.M)
    title = m.group(1).strip() if m else md_path.stem
    status = re.search(r"^\*\*Status:\*\*\s*(.+)$", md, re.M)
    date = re.search(r"^\*\*Date:\*\*\s*(.+)$", md, re.M)
    meta, dec, info = {}, [], []
    if decisions:
        d = json.loads(decisions.read_text(encoding="utf-8"))
        meta, dec, info = d.get("meta", {}), d.get("decisions", []), d.get("info", [])
    meta.setdefault("key", md_path.stem)
    meta.setdefault("path", _rel(md_path))
    hero_html = hero.read_text(encoding="utf-8") if hero else (
        f"<h1>{html.escape(title)}</h1>"
        f"<p><code>{html.escape(_rel(md_path))}</code>"
        + (f" · Status: {html.escape(status.group(1))}" if status else "")
        + (f" · {html.escape(date.group(1))}" if date else "")
        + f" · HTML 생성 {_now()}</p>"
    )
    tpl = (TPL / "doc.html").read_text(encoding="utf-8")
    page = _fill(tpl, {
        "__TITLE__": html.escape(_short_title(title)),
        "__HERO__": hero_html,
        "/*__META__*/{}": json.dumps(meta, ensure_ascii=False),
        "/*__DECISIONS__*/[]": json.dumps(dec, ensure_ascii=False),
        "/*__INFO__*/[]": json.dumps(info, ensure_ascii=False),
        "__DOC_MD__": _guard(md),
    })
    out.write_text(page, encoding="utf-8")
    return out


def _build_doc_seed(md_path: pathlib.Path, out: pathlib.Path) -> pathlib.Path:
    seed_lib = ROOT.parents[1] / "lib"
    if str(seed_lib) not in sys.path:
        sys.path.insert(0, str(seed_lib))
    from factory_bootstrap import console  # 시드 빌더 — CDN 없이 오프라인 동작

    md = md_path.read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", md, re.M)
    title = m.group(1).strip() if m else md_path.stem
    status = re.search(r"^\*\*Status:\*\*\s*(.+)$", md, re.M)
    subtitle = f"Status: {status.group(1)}" if status else ""
    return console.build(mode="doc", out=out, title=_short_title(title), body_md=md,
                         meta={"path": _rel(md_path), "subtitle": subtitle, "key": md_path.stem})


def _short_title(title: str) -> str:
    base = re.sub(r"\s*\(.*?\)\s*", " ", title).strip()
    return base[:40]


TASK_RE = re.compile(r"^### Task (\d+\.\d+):\s*(.+?)\s*(?:\[(MVP|P2|P3)\])?\s*(⏳ NEW)?\s*$")
STATUS_MAP = {"pending": "pending", "in_progress": "in_progress", "completed": "completed"}


def parse_tasks(md: str) -> dict:
    lines = md.splitlines()
    title = re.sub(r"^#\s+", "", lines[0]).strip() if lines else "Tasks"
    meta = dict(re.findall(r"^\*\*(Spec|Created|Last Updated|Last Decompose):\*\*\s*(.+)$", md, re.M))
    note_m = re.search(r"^(> .*(?:\n>.*)*)", md, re.M)
    phases, tasks, parallel = [], [], []
    cur_phase, cur, mode = None, None, None
    for ln in lines:
        if ln.startswith("## "):
            if cur:
                tasks.append(cur); cur = None
            name = ln[3:].strip()
            if name.startswith("Parallelization"):
                mode = "parallel"; continue
            mode = "phase" if name.startswith("Phase") else None
            if mode == "phase":
                cur_phase = name; phases.append({"name": name})
            continue
        if mode == "parallel":
            parallel.append(ln); continue
        mt = TASK_RE.match(ln)
        if mt and mode == "phase":
            if cur:
                tasks.append(cur)
            cur = {"id": mt.group(1), "title": mt.group(2), "milestone": mt.group(3) or "-",
                   "phase": cur_phase, "status": "pending", "priority": "-", "depends": [], "body": []}
            continue
        if cur is not None:
            s = re.match(r"^\*\*Status:\*\*\s*\S+\s*(\w+)", ln)
            p = re.match(r"^\*\*Priority:\*\*\s*(\w+)", ln)
            d = re.match(r"^\*\*Depends On:\*\*\s*(.+)$", ln)
            if s:
                cur["status"] = STATUS_MAP.get(s.group(1), s.group(1)); continue
            if p:
                cur["priority"] = p.group(1); continue
            if d:
                cur["depends"] = re.findall(r"(\d+\.\d+)", d.group(1)); continue
            if ln.strip() == "---":
                continue
            cur["body"].append(ln)
    if cur:
        tasks.append(cur)
    for t in tasks:
        t["body"] = _guard("\n".join(t["body"]).strip())
    return {"title": title, "meta": meta, "note": _guard(note_m.group(1)) if note_m else "",
            "phases": phases, "tasks": tasks, "parallel": _guard("\n".join(parallel).strip())}


def build_tasks(md_path: pathlib.Path, out: pathlib.Path):
    data = parse_tasks(md_path.read_text(encoding="utf-8"))
    if not data["tasks"]:
        raise SystemExit("태스크를 하나도 파싱하지 못했습니다")
    ids = {t["id"] for t in data["tasks"]}
    missing = sorted({d for t in data["tasks"] for d in t["depends"] if d not in ids})
    if missing:
        raise SystemExit(f"존재하지 않는 선행 태스크 참조: {missing}")
    data["path"] = _rel(md_path)
    data["generated"] = _now()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    tpl = (TPL / "tasks.html").read_text(encoding="utf-8")
    page = _fill(tpl, {"__TITLE__": html.escape(_short_title(data["title"])), "__TASKS_JSON__": payload})
    out.write_text(page, encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["doc", "tasks", "all"])
    ap.add_argument("src", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--decisions", type=pathlib.Path)
    ap.add_argument("--hero", type=pathlib.Path)
    a = ap.parse_args(argv)
    built = []
    if a.mode == "all":
        for md in sorted(a.src.glob("0*-*.md")):
            out = md.with_suffix(".html")
            dec = md.with_suffix(".decisions.json")
            hero = md.with_suffix(".hero.html")
            if md.name.endswith("-tasks.md"):
                built.append(build_tasks(md, out))
            else:
                built.append(build_doc(md, out, dec if dec.exists() else None, hero if hero.exists() else None))
    elif a.mode == "tasks":
        built.append(build_tasks(a.src, a.out or a.src.with_suffix(".html")))
    else:
        built.append(build_doc(a.src, a.out or a.src.with_suffix(".html"), a.decisions, a.hero))
    for b in built:
        print("wrote", _rel(b))


if __name__ == "__main__":
    sys.exit(main())
