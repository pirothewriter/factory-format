"""Claude Code hook 처리 — lead가 손으로 쓰던 장부를 hook이 대신 쓴다(개편 Phase 2.1).

SubagentStop: subagent가 끝나면
  - dispatch 기록(역할·slug·task·소요 시간)을 run 로그에 남긴다 — lead의 `bin/run-log dispatch` 를 대신한다
  - 리뷰어 보고 끝의 ```verdict``` 블록을 증거 판정으로 붙인다 — lead의 `bin/evidence add-judgment` 를 대신한다

slug·task는 dispatch brief 첫 줄 `[<slug>/<task>]` 에서 읽는다. 어떤 실패도 세션을 막지 않는다(호출자가 종료 코드 0을 보장).
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re

BRIEF_TAG_RE = re.compile(r"^\s*\[([0-9A-Za-z가-힣][0-9A-Za-z가-힣_-]*)(?:/([0-9A-Za-z][0-9A-Za-z._-]*))?\]")
VERDICT_RE = re.compile(r"```verdict\s*\n(\{.*?\})\s*\n```", re.S)
REVIEW_ANSWERS = ("mergeable", "fix-then-merge", "rework")


def agent_transcript(payload: dict) -> pathlib.Path | None:
    p = payload.get("agent_transcript_path")
    if p:
        return pathlib.Path(p)
    tp, aid = payload.get("transcript_path"), payload.get("agent_id")
    if tp and aid:
        base = pathlib.Path(tp)
        return base.with_suffix("") / "subagents" / f"agent-{aid}.jsonl"
    return None


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def read_transcript(path: pathlib.Path) -> dict:
    """{brief, last, start, end} — 첫 user 메시지(brief), 마지막 assistant 텍스트, 첫·마지막 시각."""
    brief, last, ts = "", "", []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if e.get("timestamp"):
            ts.append(e["timestamp"])
        msg = e.get("message") or {}
        if e.get("type") == "user" and not brief and isinstance(msg.get("content"), str):
            brief = msg["content"]
        elif e.get("type") == "assistant":
            t = _text(msg.get("content"))
            if t.strip():
                last = t
    return {"brief": brief, "last": last, "start": ts[0] if ts else None, "end": ts[-1] if ts else None}


def parse_tag(brief: str) -> tuple[str | None, str | None]:
    m = BRIEF_TAG_RE.match(brief or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def parse_verdict(text: str) -> dict | None:
    """보고 끝의 마지막 ```verdict``` 블록 → 판정 dict. 형식이 틀리면 None."""
    blocks = VERDICT_RE.findall(text or "")
    if not blocks:
        return None
    try:
        j = json.loads(blocks[-1])
    except json.JSONDecodeError:
        return None
    if not isinstance(j, dict) or j.get("answer") not in REVIEW_ANSWERS:
        return None
    level = j.get("level") if j.get("level") in ("L2", "L3") else "L2"
    out = {"level": level, "answer": j["answer"]}
    if j.get("note"):
        out["note"] = str(j["note"])[:500]
    return out


def _seconds(a: str | None, b: str | None) -> float | None:
    try:
        return round((dt.datetime.fromisoformat(b.replace("Z", "+00:00"))
                      - dt.datetime.fromisoformat(a.replace("Z", "+00:00"))).total_seconds(), 1)
    except (AttributeError, ValueError):
        return None


def subagent_stop(root: pathlib.Path, payload: dict) -> dict:
    """run 로그에 남길 dispatch 레코드를 돌려주고, 판정 블록이 있으면 증거에 붙인다."""
    rec = {"role": payload.get("agent_type") or "?", "agent_id": payload.get("agent_id"), "auto": True}
    path = agent_transcript(payload)
    info = read_transcript(path) if path and path.is_file() else {"brief": "", "last": payload.get("last_assistant_message") or ""}
    if not info.get("last") and payload.get("last_assistant_message"):
        info["last"] = payload["last_assistant_message"]
    slug, task = parse_tag(info.get("brief", ""))
    if slug:
        rec["slug"] = slug
    if task:
        rec["task"] = task
    dur = _seconds(info.get("start"), info.get("end"))
    if dur is not None:
        rec["duration_s"] = dur
    verdict = parse_verdict(info.get("last", ""))
    if verdict:
        rec["verdict"] = verdict["answer"]
        if slug and task:
            from . import evidence

            try:
                if evidence.evidence_path(root, slug, task).exists():
                    evidence.add_judgment(root, slug, task, {**verdict, "by": rec["role"]})
                    rec["judgment_recorded"] = True
            except Exception as e:  # noqa: BLE001 — hook은 세션을 막지 않는다
                rec["judgment_error"] = str(e)[:200]
    return rec
