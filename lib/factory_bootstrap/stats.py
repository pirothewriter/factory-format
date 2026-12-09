"""팩토리 사용 지표 사후 집계 — run 로그(logs/runs/*.jsonl)와 Claude Code 세션 transcript를 읽는다.

hook으로 실시간 집계하지 않고 이미 남은 기록을 나중에 읽는다. 그래서 세션을 막을 일이 없고, 지난 기록도 소급해 잰다.

transcript 위치: ~/.claude/projects/<팩토리 절대경로의 영숫자 외 문자를 '-'로 바꾼 이름>/
  - <session>.jsonl                      리드(main) 세션
  - <session>/subagents/<agent>.jsonl    subagent (같은 이름의 .meta.json 에 agentType)
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re
import statistics

BOOKKEEPING = ("run-log", "console", "evidence", "judge")
FAST_LOOPS = ("quick", "issue-run")
HUMAN_KINDS = {
    "continue": re.compile(r"(계속|쭉쭉|이어서|마저|다시\s*진행|^\s*진행해|^\s*진행하렴|^\s*ㅇㅇ)"),
    "progress": re.compile(r"(진행\s*상황|현재\s*상황|진척)"),
    "check": re.compile(r"(싱크|sync|화면\s*확인|정상\b|정상\.)", re.I),
    "slow": re.compile(r"(느리|느림|절망|속도)"),
}
NOISE_PREFIX = ("<bash-input>", "<bash-stdout>", "<local-command", "<task-notification", "<command-name>/clear",
                "<command-name>/login", "<command-name>/mcp")
COMPACT_MARK = "This session is being continued"
BIN_RE = re.compile(r"\bbin/([a-z][a-z-]*)")


def project_dir_name(path: pathlib.Path | str) -> str:
    """Claude Code가 transcript 폴더 이름으로 쓰는 경로 인코딩(영숫자 외 문자 → '-')."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def default_transcripts(root: pathlib.Path) -> pathlib.Path:
    return pathlib.Path.home() / ".claude" / "projects" / project_dir_name(root.resolve())


def _ts(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


def load_runs(runs_dir: pathlib.Path, since: dt.datetime | None = None) -> list[dict]:
    out = []
    for p in sorted(runs_dir.glob("*.jsonl")):
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = _ts(e.get("ts"))
            if since and t and t < since:
                continue
            out.append(e)
    return out


def run_metrics(events: list[dict]) -> dict:
    by = collections.defaultdict(list)
    for e in events:
        by[e.get("event")].append(e)
    slugs = collections.defaultdict(list)
    for e in events:
        if e.get("slug"):
            slugs[e["slug"]].append(e)
    routes = collections.defaultdict(list)
    for slug, es in slugs.items():
        loops = {e.get("loop") for e in es if e.get("event") == "loop_start"}
        route = "fast" if loops & set(FAST_LOOPS) else "plan" if "plan" in loops else "other"
        ts = [t for t in (_ts(e.get("ts")) for e in es) if t]
        if len(ts) >= 2:
            routes[route].append((max(ts) - min(ts)).total_seconds() / 60)
    judge_final = sum(1 for e in by["verify"] if str(e.get("level", "")).startswith("L1") and e.get("result") == "pass")
    return {
        "slugs": len(slugs),
        "outcomes": dict(collections.Counter(e.get("outcome") for e in by["outcome"])),
        "verify_runs": sum(1 for e in by["verify"] if e.get("tier")),
        "escalations": dict(collections.Counter(f"{e.get('to')}:{e.get('reason') or '-'}" for e in by["escalation"])),
        "human_escalations": sum(1 for e in by["escalation"] if e.get("to") == "human"),
        "judge_calls": len(by["judge"]),
        "judge_final_pass": judge_final,
        "gate_blocks": len(by["gate_block"]),
        "lessons": len(by["lesson"]),
        "route_minutes": {r: {"n": len(v), "median": round(statistics.median(v), 1)} for r, v in routes.items() if v},
    }


def _agent_type(path: pathlib.Path) -> str:
    meta = path.with_suffix(".meta.json")
    if meta.is_file():
        try:
            return json.loads(meta.read_text(encoding="utf-8")).get("agentType") or "?"
        except (json.JSONDecodeError, OSError):
            return "?"
    return "?"


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def transcript_metrics(tdir: pathlib.Path, since: dt.datetime | None = None) -> dict | None:
    if not tdir.is_dir():
        return None
    files = [(p, None) for p in sorted(tdir.glob("*.jsonl"))]
    files += [(p, _agent_type(p)) for p in sorted(tdir.glob("*/subagents/*.jsonl"))]
    tokens: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    seen: set[str] = set()
    seen_tools: set[str] = set()
    bins: collections.Counter = collections.Counter()
    human: collections.Counter = collections.Counter()
    compactions = 0
    for path, agent in files:
        scope = f"sub:{agent}" if agent else "main"
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if since:
                t = _ts(e.get("timestamp"))
                if t and t < since:
                    continue
            msg = e.get("message") or {}
            if e.get("type") == "assistant":
                mid, usage = msg.get("id"), msg.get("usage") or {}
                if mid and usage and mid not in seen:
                    seen.add(mid)
                    c = tokens[scope]
                    c["input"] += usage.get("input_tokens") or 0
                    c["output"] += usage.get("output_tokens") or 0
                    c["cache_read"] += usage.get("cache_read_input_tokens") or 0
                    c["cache_write"] += usage.get("cache_creation_input_tokens") or 0
                for block in msg.get("content") or []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                        if block.get("id") in seen_tools:
                            continue
                        if block.get("id"):
                            seen_tools.add(block["id"])
                        for name in BIN_RE.findall((block.get("input") or {}).get("command", "")):
                            bins[name] += 1
            elif e.get("type") == "user" and agent is None:
                txt = _text(msg.get("content"))
                if COMPACT_MARK in txt[:200]:
                    compactions += 1
                    continue
                human_turn = (e.get("origin") or {}).get("kind") == "human" or isinstance(msg.get("content"), str)
                if not human_turn or e.get("isMeta") or not txt.strip() or txt.lstrip().startswith(NOISE_PREFIX):
                    continue
                human["total"] += 1
                for kind, rx in HUMAN_KINDS.items():
                    if rx.search(txt[:300]):
                        human[kind] += 1
    total = collections.Counter()
    for c in tokens.values():
        total.update(c)
    main_cr = tokens["main"]["cache_read"] if "main" in tokens else 0
    book = sum(n for k, n in bins.items() if k in BOOKKEEPING)
    return {
        "tokens": {k: dict(v) for k, v in sorted(tokens.items(), key=lambda kv: -sum(kv[1].values()))},
        "tokens_total": dict(total),
        "main_share": round(main_cr / total["cache_read"], 2) if total["cache_read"] else None,
        "bin_calls": dict(bins.most_common()),
        "bookkeeping_per_verify": round(book / bins["verify"], 2) if bins["verify"] else None,
        "human": dict(human),
        "compactions": compactions,
    }


def collect(root: pathlib.Path, runs_dir: pathlib.Path, transcripts: pathlib.Path | None = None,
            since_days: int | None = None) -> dict:
    since = dt.datetime.now().astimezone() - dt.timedelta(days=since_days) if since_days else None
    return {"factory": str(root), "since_days": since_days,
            "runs": run_metrics(load_runs(runs_dir, since)),
            "transcripts": transcript_metrics(transcripts or default_transcripts(root), since)}


def _fmt(n) -> str:
    return f"{n:,}" if isinstance(n, int) else ("-" if n is None else str(n))


def to_md(s: dict) -> str:
    r, t = s["runs"], s["transcripts"]
    lines = [f"# 팩토리 사용 지표 — {pathlib.Path(s['factory']).name}",
             f"기간: {'최근 ' + str(s['since_days']) + '일' if s['since_days'] else '전체'}", "",
             "## 흐름", "", "| 지표 | 값 |", "|---|---|",
             f"| 작업(slug) | {r['slugs']} |",
             f"| 런 결과 | {', '.join(f'{k} {v}' for k, v in r['outcomes'].items()) or '-'} |",
             f"| verify 실행 | {r['verify_runs']} |",
             f"| 사람 escalation | {r['human_escalations']} |",
             f"| gate 차단 | {r['gate_blocks']} |",
             f"| 고정된 교훈 | {r['lessons']} |"]
    for route, v in sorted(r["route_minutes"].items()):
        lines.append(f"| 경로 {route} 소요(중앙, 분) | {v['median']} (n={v['n']}) |")
    if r["judge_calls"]:
        lines.append(f"| (이전) L1 judge 호출 / L1만으로 통과 | {r['judge_calls']} / {r['judge_final_pass']} |")
    if r["escalations"]:
        lines += ["", "escalation 사유: " + ", ".join(f"{k} {v}" for k, v in sorted(r["escalations"].items(), key=lambda kv: -kv[1]))]
    if not t:
        lines += ["", "transcript를 찾지 못해 토큰·사람 메시지 지표는 건너뜁니다."]
        return "\n".join(lines) + "\n"
    h, tot = t["human"], t["tokens_total"]
    lines += ["", "## 리드 부담", "", "| 지표 | 값 |", "|---|---|",
              f"| 장부성 호출 / verify | {_fmt(t['bookkeeping_per_verify'])} |",
              f"| 리드 토큰 비중(cache read) | {_fmt(t['main_share'])} |",
              f"| 컨텍스트 압축 | {t['compactions']} |",
              f"| 사람 메시지 | {h.get('total', 0)} (계속 {h.get('continue', 0)} · 진행상황 {h.get('progress', 0)} · 실기 확인 {h.get('check', 0)} · 느림 {h.get('slow', 0)}) |",
              "", "## 토큰", "", "| 범위 | output | cache read | cache write |", "|---|---|---|---|"]
    for scope, c in t["tokens"].items():
        lines.append(f"| {scope} | {_fmt(c.get('output', 0))} | {_fmt(c.get('cache_read', 0))} | {_fmt(c.get('cache_write', 0))} |")
    lines.append(f"| **합계** | {_fmt(tot.get('output', 0))} | {_fmt(tot.get('cache_read', 0))} | {_fmt(tot.get('cache_write', 0))} |")
    return "\n".join(lines) + "\n"
