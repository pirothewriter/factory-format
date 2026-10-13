#!/usr/bin/env python3
"""03-tasks.md 태스크 상태 갱신 + Summary 재계산 + HTML 재생성.

사용법:
  python3 doc/tools/task_status.py <03-tasks.md> start <id> [<id>...]
  python3 doc/tools/task_status.py <03-tasks.md> done  <id> [--note "완료 요약"]
"""
import argparse
import datetime as dt
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_html  # noqa: E402

MARK = {"start": ("🔄 in_progress", "Started"), "done": ("✅ completed", "Completed")}


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def set_status(md: str, tid: str, action: str, note: str | None) -> str:
    head = re.search(rf"^### Task {re.escape(tid)}:.*$", md, re.M)
    if not head:
        raise SystemExit(f"Task {tid}를 찾을 수 없습니다")
    start = head.end()
    nxt = re.search(r"^(### Task |## )", md[start:], re.M)
    end = start + (nxt.start() if nxt else len(md) - start)
    block = md[start:end]
    label, stamp = MARK[action]
    block, n = re.subn(r"^\*\*Status:\*\*.*$", f"**Status:** {label}\n**{stamp}:** {now()}", block, count=1, flags=re.M)
    if not n:
        raise SystemExit(f"Task {tid}에 Status 줄이 없습니다")
    if action == "done" and note:
        sep = block.rstrip().rfind("\n---")
        insert = f"\n**Completion Summary:**\n{note.strip()}\n"
        block = (block[:sep] + insert + block[sep:]) if sep != -1 else block.rstrip() + "\n" + insert + "\n"
    return md[:start] + block + md[end:]


def recount(md: str) -> str:
    st = re.findall(r"^\*\*Status:\*\*\s*(⏳|🔄|✅)", md, re.M)
    c = {k: st.count(k) for k in ("⏳", "🔄", "✅")}
    md = re.sub(r"^\| ⏳ Pending \| \d+ \|", f"| ⏳ Pending | {c['⏳']} |", md, flags=re.M)
    md = re.sub(r"^\| 🔄 In Progress \| \d+ \|", f"| 🔄 In Progress | {c['🔄']} |", md, flags=re.M)
    md = re.sub(r"^\| ✅ Completed \| \d+ \|", f"| ✅ Completed | {c['✅']} |", md, flags=re.M)
    md = re.sub(r"^\| \*\*Total\*\* \| \*\*\d+\*\* \|", f"| **Total** | **{len(st)}** |", md, flags=re.M)
    md = re.sub(r"^\*\*Last Updated:\*\*.*$", f"**Last Updated:** {now()}", md, count=1, flags=re.M)
    return md


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=pathlib.Path)
    ap.add_argument("action", choices=["start", "done"])
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--note")
    a = ap.parse_args(argv)
    md = a.file.read_text(encoding="utf-8")
    for tid in a.ids:
        md = set_status(md, tid, a.action, a.note)
    md = recount(md)
    a.file.write_text(md, encoding="utf-8")
    build_html.build_tasks(a.file, a.file.with_suffix(".html"))
    print(f"{a.action}: {', '.join(a.ids)} → {a.file} (+html)")


if __name__ == "__main__":
    sys.exit(main())
