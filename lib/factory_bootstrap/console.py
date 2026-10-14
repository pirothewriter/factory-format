"""결정 콘솔 / 문서 HTML 빌더 (claude-default-settings build-plan-html.py 일반화, node 의존 제거).

  python -m factory_bootstrap console --mode decide|doc [--data d.json] [--body b.md] --out x.html [--title T]

- decide: md 본문 + 결정 카드(decisions 스키마 console 형태)
- doc:    md 본문 + 목차만
쓰기 전 무결성 검증에 실패하면 아무것도 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import pathlib
import re
import shutil
import subprocess
import tempfile

from .common import CONSOLE, BootstrapError, read_json, validate

TEMPLATE = CONSOLE / "console-template.html"
MARKERS = ("__TITLE__", "/*__META__*/", "/*__DATA__*/", "/*__BODY__*/")
REQUIRED_IDS = ("hero", "toc", "doc", "decide", "groups", "actionbar", "copyPrompt", "copyJson", "downloadJson",
                "globalNote", "preview", "console-meta", "console-data", "body-md")


def guard(text: str) -> str:
    """<script> 블록 안에 넣을 텍스트 이스케이프(브라우저에서 unguard).

    `</script` 뿐 아니라 `<!--` 도 막는다 — `<!--<script` 가 있으면 파서가 double-escaped 상태가 되어
    실제 닫는 태그를 놓친다(리뷰 #15)."""
    return re.sub(r"</(script)", r"<\\/\1", text, flags=re.I).replace("<!--", "<\\!--")


def check_console_data(data: dict) -> None:
    validate(data, "decisions", defs="console")
    ids = set()
    for g in data["groups"]:
        for it in g["items"]:
            if it["id"] in ids:
                raise BootstrapError(f"결정 항목 id 중복: {it['id']}")
            ids.add(it["id"])
            labels = [o["label"] for o in it["options"]]
            if len(labels) != len(set(labels)):
                raise BootstrapError(f"항목 {it['id']}: option label 중복")
            if it["type"] == "single" and sum(1 for o in it["options"] if o.get("recommended")) > 1:
                raise BootstrapError(f"항목 {it['id']}: 택1 항목에 추천이 2개 이상")
            if "decided" in it and it["decided"] is not None and not it.get("custom"):
                vals = it["decided"] if isinstance(it["decided"], list) else [it["decided"]]
                bad = [v for v in vals if v not in labels]
                if bad:
                    raise BootstrapError(f"항목 {it['id']}: decided 값 {bad}가 option label에 없음")


def _node_check(page: str) -> None:
    """node가 있으면 인라인 스크립트 문법 검사(없으면 생략)."""
    if not shutil.which("node"):
        return
    # 데이터 블록(type 지정, guard 처리됨)을 먼저 제거해야 본문 속 '<script>' 글자를 실행 스크립트로 오인하지 않는다
    code_only = re.sub(r'<script id="[^"]+" type="[^"]+">.*?</script>', "", page, flags=re.S)
    scripts = re.findall(r"<script>(.*?)</script>", code_only, flags=re.S)
    for i, js in enumerate(scripts):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write(js)
        r = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        pathlib.Path(f.name).unlink(missing_ok=True)
        if r.returncode != 0:
            raise BootstrapError(f"인라인 스크립트 {i} 문법 오류: {r.stderr[:300]}")


def build(*, mode: str, out: pathlib.Path, title: str, body_md: str = "", data: dict | None = None,
          meta: dict | None = None, template: pathlib.Path = TEMPLATE) -> pathlib.Path:
    if mode not in ("decide", "doc"):
        raise BootstrapError(f"알 수 없는 mode: {mode}")
    if mode == "decide":
        if data is None:
            raise BootstrapError("decide 모드에는 --data가 필요합니다")
        check_console_data(data)
    else:
        data = None
        if not body_md.strip():
            raise BootstrapError("doc 모드에는 본문(md)이 필요합니다")
    tpl = template.read_text(encoding="utf-8")
    for m in MARKERS:
        if tpl.count(m) != 1:
            raise BootstrapError(f"템플릿 마커 {m}가 정확히 1개가 아닙니다 ({tpl.count(m)}개)")
    missing = [i for i in REQUIRED_IDS if f'id="{i}"' not in tpl]
    if missing:
        raise BootstrapError(f"템플릿에 필수 element id 없음: {missing}")
    meta = {"title": title, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), **(meta or {})}
    to_json = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")  # noqa: E731 — JSON 안의 < 전부 무력화
    page = tpl.replace("__TITLE__", html.escape(title[:60]), 1)
    page = page.replace("/*__META__*/", to_json(meta), 1)
    page = page.replace("/*__DATA__*/", to_json(data), 1)
    page = page.replace("/*__BODY__*/", guard(body_md), 1)  # 본문은 마지막(본문 속 마커 문자열 재치환 방지)
    if any(m in page.split('<script id="body-md"')[0] for m in MARKERS):
        raise BootstrapError("치환되지 않은 템플릿 마커가 남았습니다")
    _node_check(page)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(page, encoding="utf-8")
    tmp.replace(out)
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="console")
    ap.add_argument("--mode", choices=["decide", "doc"], required=True)
    ap.add_argument("--data", type=pathlib.Path)
    ap.add_argument("--body", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--title")
    ap.add_argument("--path", help="hero에 표시할 원본 경로")
    ap.add_argument("--runs", type=pathlib.Path, nargs="+", help="런 요약: logs/runs/*.jsonl 집계 (doc 모드)")
    ap.add_argument("--slug", help="--runs 와 함께: 이 slug의 이벤트만")
    a = ap.parse_args(argv)
    if a.runs:
        from . import reports

        cfg, root = None, None
        for cand in (pathlib.Path.cwd() / "factory.yaml", pathlib.Path(__file__).resolve().parents[3] / "factory.yaml"):
            if cand.exists():
                from .common import read_yaml

                cfg, root = read_yaml(cand), cand.parent
                break
        body = reports.run_summary_md(reports.load_runs(a.runs), a.slug, cfg, root=root)
        md_out = a.out.with_suffix(".md")
        md_out.parent.mkdir(parents=True, exist_ok=True)
        md_out.write_text(body, encoding="utf-8")
        build(mode="doc", out=a.out, title=a.title or (f"런 요약 — {a.slug}" if a.slug else "런 요약"), body_md=body,
              meta={"path": str(md_out)})
        print(f"  ✓ {a.out} (+ {md_out.name})")
        return 0
    body = a.body.read_text(encoding="utf-8") if a.body else ""
    data = read_json(a.data) if a.data else None
    title = a.title or (data or {}).get("title") or (re.search(r"^#\s+(.+)$", body, re.M) or [None, a.out.stem])[1]
    meta = {"path": a.path or (str(a.body) if a.body else "")}
    build(mode=a.mode, out=a.out, title=title, body_md=body, data=data, meta=meta)
    print(f"  ✓ {a.out}")
    return 0
