"""사람용 리포트: 팩토리 개요(부트스트랩 시) · 런 요약(loop 종료 시). console.build(doc) 로 HTML이 된다.

LLM이 만든 텍스트는 md 본문으로만 들어가고(렌더러가 이스케이프), extra_html 에는 이 모듈이 만든 SVG만 넣는다.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import pathlib
from collections import Counter

LOOP_ORDER = ["intake", "plan", "execute", "verify", "pr", "feedback", "docs-sync"]


def loop_svg(loops: dict) -> str:
    """loop 그래프 SVG. lit 노드는 사람 표시·강조색, 비활성은 점선, verify→execute 실패 edge."""
    w, h, nw, nh, gap, y = 980, 156, 112, 46, 22, 24
    xs = {name: 16 + i * (nw + gap) for i, name in enumerate(LOOP_ORDER)}
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="loop 그래프" '
             'style="max-width:980px;font-family:inherit">',
             '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
             '<path class="lg-arrow" d="M0,0 L10,5 L0,10 z" fill="#6e7681"/></marker></defs>']
    main = LOOP_ORDER[:5]
    for a, b in zip(main, main[1:]):
        parts.append(f'<line class="lg-edge" x1="{xs[a] + nw}" y1="{y + nh / 2}" x2="{xs[b] - 3}" y2="{y + nh / 2}" '
                     'stroke="#6e7681" stroke-width="1.6" marker-end="url(#arr)"/>')
    for tail in ("feedback", "docs-sync"):
        parts.append(f'<line class="lg-edge" x1="{xs["pr"] + nw}" y1="{y + nh / 2}" x2="{xs[tail] - 3}" y2="{y + nh / 2}" '
                     'stroke="#6e7681" stroke-width="1.2" stroke-dasharray="3 3" marker-end="url(#arr)"/>')
    vx, ex = xs["verify"] + nw / 2, xs["execute"] + nw / 2
    parts.append(f'<path class="lg-fail" d="M{vx},{y + nh} C{vx},{y + nh + 44} {ex},{y + nh + 44} {ex},{y + nh + 4}" fill="none" '
                 'stroke="#f85149" stroke-width="1.4" stroke-dasharray="5 3" marker-end="url(#arr)"/>')
    parts.append(f'<text x="{(vx + ex) / 2}" y="{y + nh + 58}" text-anchor="middle" font-size="12" class="lg-fail" fill="#f85149">'
                 '실패 → 수정 (2회 L3 · 3회 사람)</text>')
    for name in LOOP_ORDER:
        lp = loops.get(name, {"enabled": False, "mode": "dark"})
        lit = lp["mode"] == "lit"
        fill = "#2a2414" if lit else "#16263a"  # 기본은 다크 팔레트 — 콘솔 CSS(.lg-*)가 테마에 맞게 덮어쓴다
        stroke = "#d29922" if lit else "#58a6ff"
        dash = "" if lp["enabled"] else ' stroke-dasharray="4 3"'
        x = xs[name]
        parts.append(f'<rect class="lg-node{" lit" if lit else ""}" x="{x}" y="{y}" width="{nw}" height="{nh}" rx="9" fill="{fill}" stroke="{stroke}" '
                     f'stroke-width="1.6"{dash}/>')
        parts.append(f'<text x="{x + nw / 2}" y="{y + 20}" text-anchor="middle" font-size="13" font-weight="700" '
                     f'class="lg-name" fill="#f0f6fc">{html.escape(name)}</text>')
        label = ("🔆 lit · 사람" if lit else "🌑 dark · 자동") + ("" if lp["enabled"] else " (비활성)")
        parts.append(f'<text x="{x + nw / 2}" y="{y + 37}" text-anchor="middle" font-size="11" class="lg-sub" fill="#8b949e">'
                     f'{html.escape(label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def overview_md(cfg: dict, proposal: dict | None = None) -> str:
    p = cfg["project"]
    lines = [f"# {p['name']} — 팩토리 개요", "", f"**목적:** {p['purpose']}", "",
             f"**위험 등급:** {p['risk_level']} · **하네스:** Claude" + (" + Codex" if cfg["harness"]["codex"] else ""), "",
             "## 경계 단위", "", "| unit | 경로 | 스택 | verify | risk_paths |", "|---|---|---|---|---|"]
    for u in cfg["units"]:
        v = "<br>".join(f"{t}.{k}: `{c}`" for t in ("fast", "gate") for k, c in (u["verify"].get(t) or {}).items())
        rp = ", ".join(f"`{x}`" for x in u.get("risk_paths", [])) or "-"
        lines.append(f"| {u['id']} | `{u['path']}` | {u['stack']['lang']} ({u['stack'].get('pm') or '-'}) | {v} | {rp} |")
    vf = cfg.get("verification") or {}
    if vf:
        lines += ["", "## 검증 루프", "",
                  f"- check-first: {vf.get('check_first')} · red-check: {'on' if vf.get('red_check') else 'off'}"
                  f" · flaky: 재실행 {vf.get('flaky', {}).get('reruns')}회 후 {vf.get('flaky', {}).get('action')}",
                  f"- fast 예산: {vf.get('fast_budget_sec') or '없음'}초 (연속 {vf.get('fast_budget_alert_after')}회 초과 시 알림)",
                  "- 판정: L0 `bin/verify` → L0' `bin/evidence check` → L2 → L3 → 사람"]
    lines += ["", "## 역할과 모델", "", "| 역할 | 종류 | 담당 | 모델 / effort |", "|---|---|---|---|",
              f"| lead (메인 세션) | lead | 전체 | {cfg['models']['lead']['model']} |"]
    for r in cfg.get("roster", []):
        m = cfg["models"]["roles"].get(r["role"], {})
        lines.append(f"| {r['role']} | {r['kind']} | {', '.join(r['units'])} | {m.get('model', '-')} / {m.get('effort', '-')} |")
    for name, w in cfg["models"]["wrappers"].items():
        if name == "xreview" and not cfg["harness"]["codex"]:
            continue
        lines.append(f"| bin/{name} | wrapper | - | {w['provider']}/{w.get('model') or '기본'} |")
    if proposal and proposal.get("cost_estimate", {}).get("per_role"):
        lines += ["", "## 비용 추정 (모델 배정별 상대 비용)", "", "| 역할 | 모델 | 상대 비용 |", "|---|---|---|"]
        lines += [f"| {c['role']} | {c['model']} | {c['relative_cost']} |" for c in proposal["cost_estimate"]["per_role"]]
        if proposal["cost_estimate"].get("note"):
            lines += ["", f"> {proposal['cost_estimate']['note']}"]
    j = cfg["verification"]["escalation"]
    lines += ["", "## 판정 cascade", "",
              "| 단계 | 판정자 | 언제 |", "|---|---|---|",
              "| L0 | unit verify 명령 | 항상 먼저 |",
              "| L0' | bin/evidence check (모델 없음) | L0 직후 — 실행 증거·강도·범위 이탈 |",
              "| L2 | reviewer | 강도 부족·범위 이탈·리뷰가 필요한 변경 |",
              f"| L3 | senior-reviewer{' + bin/xreview(Codex)' if cfg['harness']['codex'] else ''} | 같은 실패 {j['l3_after_failures']}회 · red zone |",
              f"| 사람 | 사용자 | 같은 실패 {j['human_after_failures']}회 |",
              "", "## 🚧 사람 승인 gate", ""]
    lines += [f"- **{g['title']}**{' (도메인)' if g.get('source') == 'domain' else ''} — {g['trigger']}" for g in cfg["gates"]]
    lines += ["", "## loop", "", "그래프는 위 그림을 보세요. dark loop라도 risk_paths 접촉·큰 diff면 lit로 승격합니다."]
    return "\n".join(lines) + "\n"


def load_runs(paths: list[pathlib.Path]) -> list[dict]:
    events = []
    for p in paths:
        for ln in p.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if isinstance(e, dict):
                events.append(e)
    return events


def _ts(e: dict) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(e.get("ts")))
    except ValueError:
        return None


def max_concurrent_dispatch(events: list[dict], window_s: int = 60) -> int:
    times = sorted(t for t in (_ts(e) for e in events if e.get("event") == "dispatch") if t)
    best, j = 0, 0
    for i, t in enumerate(times):
        while (t - times[j]).total_seconds() > window_s:
            j += 1
        best = max(best, i - j + 1)
    return best


def run_summary_md(events: list[dict], slug: str | None, cfg: dict | None = None, root=None) -> str:
    ev = [e for e in events if not slug or e.get("slug") == slug]
    title = f"런 요약 — {slug}" if slug else "런 요약"
    counts = Counter(e.get("event") for e in ev)
    lines = [f"# {title}", "", f"- 생성: {dt.datetime.now():%Y-%m-%d %H:%M}", f"- 이벤트 {len(ev)}개 · " +
             " · ".join(f"{k} {v}" for k, v in sorted(counts.items())), ""]
    dark = {k for k, v in (cfg or {}).get("loops", {}).items() if v.get("mode") == "dark"}
    verifies = [e for e in ev if e.get("event") == "verify"]
    passed_dark = [e for e in verifies if e.get("result") == "pass" and ("verify" in dark)]
    lines += ["## 사람이 읽어야 할 것: dark로 통과한 변경", ""]
    if passed_dark:
        lines += ["| task | unit | 판정 단계 |", "|---|---|---|"]
        lines += [f"| {e.get('task', '-')} | {e.get('unit', '-')} | {e.get('level', '-')} |" for e in passed_dark]
    else:
        lines.append("- 없음" + ("" if "verify" in dark else " (verify loop가 lit — 통과 건은 모두 사람이 확인했습니다)"))
    esc = [e for e in ev if e.get("event") == "escalation" or (e.get("event") == "verify" and e.get("result") == "fail")]
    lines += ["", "## 실패·escalation", ""]
    if esc:
        lines += ["| 이벤트 | task | 단계/대상 | 실패 횟수 |", "|---|---|---|---|"]
        lines += [f"| {e['event']} | {e.get('task', '-')} | {e.get('to') or e.get('level') or '-'} | {e.get('failures', '-')} |"
                  for e in esc]
    else:
        lines.append("- 없음")
    dispatches = [e for e in ev if e.get("event") == "dispatch"]
    lines += ["", "## dispatch", "", f"- dispatch {len(dispatches)}회 · 60초 창 기준 동시 dispatch 최대 "
              f"{max_concurrent_dispatch(ev)}건"]
    roles = Counter(e.get("role") for e in dispatches if e.get("role"))
    if roles:
        lines += [f"- 역할별: " + " · ".join(f"{r} {n}" for r, n in roles.most_common())]
    prs = [e for e in ev if e.get("event") == "pr"]
    lines += ["", "## PR", ""]
    lines += [f"- [{e.get('unit', '-')}] {e.get('url')}" for e in prs] or ["- 없음"]
    if root is not None:
        from . import evidence

        lines += ["", evidence.health_md(evidence.health(root, (cfg or {}).get("verification") or {}, slug)).rstrip()]
    return "\n".join(lines) + "\n"
