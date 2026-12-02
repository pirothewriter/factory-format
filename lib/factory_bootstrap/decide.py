"""[4] decide: proposal → 부트스트랩 결정 콘솔 HTML + 분석 리포트 HTML → 결정 회수 → decisions.json

결정 항목의 option.value 는 compose 단계가 factory.yaml 에 병합할 구조화 값이다(label 문자열에 의존하지 않음).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import select
import subprocess
import sys
import time

from . import console, models
from .common import BootstrapError, read_json, validate, work_dir, write_json

PROMPT_HEADER = "[부트스트랩 결정 확정]"
LOOP_DESC = {
    "intake": "요청 분류·위험 태깅 (Jev classify)",
    "execute": "worktree 격리 구현",
    "verify": "L0 → L1 → L2 → L3 판정 cascade",
    "feedback": "구현 후 피드백 반영",
    "docs-sync": "변경 후 문서 갱신",
}
MODEL_CHOICES = [
    ("haiku", "Haiku 5.5 — $0.10/$0.50, 가장 빠르고 저렴"),
    ("sonnet", "Sonnet 5.5 — $2/$10, 구현 기본"),
    ("opus", "Opus 5.5 — $4/$20, 깊은 판단"),
    ("fable", "Fable 5.1 — $10/$50, 최고 난이도"),
]
MCP_CHOICES = [
    ("zent", "zent code-map — 로컬 코드 인덱스 MCP"),
    ("context7", "context7 — 라이브러리 문서 조회"),
    ("playwright", "playwright — 브라우저 E2E 조작"),
]


def _opt(label, desc="", recommended=False, value=None):
    o = {"label": label}
    if desc:
        o["desc"] = desc
    if recommended:
        o["recommended"] = True
    if value is not None:
        o["value"] = value
    return o


def _tier_desc(t: dict) -> str:
    return " / ".join(f"{tier}: " + " · ".join(f"{k} `{c}`" for k, c in t[tier].items()) for tier in ("fast", "gate") if t[tier])


def _verify_sets(unit: dict, analysis: dict) -> list[tuple[str, dict, str]]:
    """(label, 2단계 verify dict, desc) 후보 세트 — 분석 확정값 / 스캔 최상위 후보.

    평면 명령을 fast(매 사이클)·gate(PR 전)로 나누고, 감지된 관련 테스트 명령(stack.tests.fast_test)을 fast.test로 쓴다.
    """
    from .compose import tier_verify

    fast_test = next((s.get("tests", {}).get("fast_test") for s in unit.get("stacks", []) if s.get("tests", {}).get("fast_test")), None)
    sets = []
    av = {k: v for k, v in (analysis.get("verify") or {}).items() if k in ("build", "test", "lint", "typecheck") and v}
    if av and not analysis.get("analysis_failed"):
        t = tier_verify(av, fast_test=fast_test)
        sets.append(("분석 확정값", t, _tier_desc(t)))
    top: dict[str, str] = {}
    for s in unit.get("stacks", []):
        for c in s.get("verify_candidates", []):
            top.setdefault(c["kind"], c["cmd"])
    if top and top != av:
        t = tier_verify(top, fast_test=fast_test)
        sets.append(("스캔 최상위 후보", t, _tier_desc(t)))
    return sets


def build_console_data(run_id: str, proposal: dict, units: list[dict], analyses: dict[str, dict],
                       env: dict) -> tuple[dict, dict]:
    """(콘솔 데이터, 미응답 시 기본 label 맵)."""
    tools = env.get("tools", {})
    risk = proposal["risk_level"]
    defaults: dict[str, object] = {}
    groups = []

    # A. 프로젝트·경계
    ev = "\n".join(f"- {e}" for e in proposal.get("risk_evidence", [])) or "- (근거 없음)"
    a_items = [{
        "id": "risk", "title": "위험 등급", "type": "single", "core": True,
        "q": "분석이 추론한 위험 등급입니다. gate와 dark/lit 기본값에 영향을 줍니다.",
        "context_md": f"**근거**\n{ev}",
        "options": [_opt(x, {"low": "손실 위험 낮음", "medium": "외부 연동·데이터 저장 있음",
                              "high": "금전·인증·개인정보·운영 인프라"}[x], x == risk, x) for x in ("low", "medium", "high")],
    }, {
        "id": "units", "title": "경계 단위(unit) 확정", "type": "multi", "core": True,
        "q": "팩토리가 다룰 경계 단위를 고르세요. 각 unit은 담당 engineer와 verify 명령을 가집니다.",
        "options": [_opt(u["id"], f"`{u['path']}` — {u['rationale']}", u["include"], u["id"]) for u in proposal["units"]],
    }]
    groups.append({"id": "A", "title": "A. 프로젝트와 경계", "items": a_items})

    # B. verify 명령 (unit별)
    b_items = []
    for u in units:
        an = analyses.get(u["id"], {})
        sets = _verify_sets(u, an)
        failed = an.get("analysis_failed")
        opts = [_opt(lbl, desc, i == 0, v) for i, (lbl, v, desc) in enumerate(sets)]
        if not opts:
            opts = [_opt("직접 입력 필요", "감지된 명령이 없습니다. 아래 입력칸에 `fast: lint=명령, test=명령; gate: build=명령` 형식으로 입력해주세요.")]
        b_items.append({
            "id": f"verify.{u['id']}", "title": f"{u['id']} verify 명령", "type": "single", "core": True,
            "q": "부트스트랩 DoD에서 실제로 실행해 통과해야 하는 명령입니다. fast는 매 검증 사이클(예산 60초), gate는 PR 전에 돕니다.",
            "context_md": ("⚠ **분석 실패 unit** — 직접 확인해주세요.\n\n" if failed else "")
            + "직접 입력 형식: `fast: lint=명령, test=명령; gate: build=명령, e2e=명령` 또는 평면 `test: 명령; lint: 명령` "
              "(평면이면 lint·typecheck·test는 fast, build·test는 gate로 갑니다). "
              "`$CHANGED_FILES`·`$CHANGED_TESTS` 를 쓰면 변경 파일 관련 테스트만 돌고, 비면 `fast: test_all=…` 로 대체합니다.",
            "options": opts, "custom": True,
        })
    groups.append({"id": "B", "title": "B. verify 명령", "desc": "unit마다 L0 결정적 gate로 쓰입니다(fast = 매 사이클, gate = PR 전).", "items": b_items})

    # B2. 실행 하네스·E2E (unit별 run 후보 · E2E gate · feature map)
    h_items, flows = [], []
    for u in units:
        an = analyses.get(u["id"], {})
        cands = [c for s in u.get("stacks", []) for c in s.get("run_candidates", [])]
        arun = an.get("run") if not an.get("analysis_failed") else None
        e2e_cmd = next((s.get("tests", {}).get("e2e_cmd") for s in u.get("stacks", []) if s.get("tests", {}).get("e2e_cmd")), None)
        flows += [{**f, "unit": u["id"]} for f in an.get("feature_map") or []]
        if not (cands or arun or e2e_cmd):
            continue
        if cands or arun:
            fmt = lambda r: f"기동 `{r['start']}` · 준비 확인 `{r['health']}`" + (f" · 종료 `{r['stop']}`" if r.get("stop") else "")  # noqa: E731
            opts = []
            if arun:
                opts.append(_opt("분석 제안", fmt(arun) + (f" — {arun['note']}" if arun.get("note") else ""), True,
                                 {k: arun[k] for k in ("start", "health", "stop") if arun.get(k)}))
            for c in cands:
                if arun and (c["start"], c["health"]) == (arun["start"], arun["health"]):
                    continue
                opts.append(_opt(f"감지: {c['source']}", fmt(c), not opts, {k: c[k] for k in ("start", "health", "stop") if c.get(k)}))
            opts.append(_opt("실행 하네스 없음", "앱을 띄워 조작하는 검증(app-drive)을 쓰지 않습니다", False, "none"))
            h_items.append({
                "id": f"run.{u['id']}", "title": f"{u['id']} 앱 실행 방법", "type": "single",
                "q": "에이전트가 앱을 직접 띄우고 조작해 사용자 흐름을 확인할 때 쓰는 명령입니다(로컬 전용).",
                "context_md": "직접 입력 형식: `start: 명령; health: 명령; stop: 명령`. DB·외부 서비스가 필요하면 note를 메모에 남겨주세요.",
                "options": opts, "custom": True,
            })
        if e2e_cmd:
            h_items.append({
                "id": f"e2e.{u['id']}", "title": f"{u['id']} E2E를 gate에 추가", "type": "single",
                "q": "E2E는 소수의 고가치 흐름만, PR 전 gate tier에서 돕니다.",
                "context_md": "⚠ 부트스트랩 DoD가 gate 명령을 실제로 실행합니다. 브라우저·앱 기동 준비가 안 됐으면 나중에 `factory.yaml` 에서 추가하세요.",
                "options": [_opt("추가 안 함(나중에)", "DoD 실패 위험 없음", True, "skip"),
                            _opt("gate에 추가", f"`verify.gate.e2e: {e2e_cmd}`", False, "add")],
            })
    if flows:
        rows = "\n".join(f"| {f['feature']} | {f['unit']} | `{f['path']}` | {f.get('selector_api', '')} | {f['expected']} |" for f in flows)
        h_items.append({
            "id": "feature_map", "title": "기능 지도(feature map) 초안", "type": "single",
            "q": "분석이 찾은 사용자 흐름입니다. E2E check와 app-drive가 이 지도를 따릅니다(doc/feature-map.md).",
            "context_md": "| 기능 | unit | 도달 경로 | selector · API | 기대 결과 |\n|---|---|---|---|---|\n" + rows,
            "options": [_opt("채택", f"{len(flows)}개 흐름을 doc/feature-map.md에 넣습니다", True, "adopt"),
                        _opt("나중에(plan loop에서)", "빈 지도로 시작합니다", False, "later")],
        })
    if h_items:
        groups.append({"id": "B2", "title": "B2. 실행 하네스·E2E", "desc": "에이전트의 손과 눈 — 앱을 띄워 사용자 흐름을 직접 확인합니다.",
                       "items": h_items})

    # C. 역할·모델
    roster = proposal["roster"]
    c_items = [{
        "id": "roster", "title": "역할 구성(roster)", "type": "multi", "core": True,
        "q": "생성할 subagent 역할입니다. 공통 역할(explorer·qa·reviewer·senior-reviewer·doc-writer)은 cascade에 필요합니다.",
        "options": [_opt(r["role"], f"{r['kind']} · units: {', '.join(r['units'])} — {r.get('description') or r['rationale']}",
                         True, r["role"]) for r in roster],
    }, {
        "id": "model.lead", "title": "lead(메인 세션) 모델", "type": "single",
        "q": "사용자와 대화하며 loop를 지휘하는 메인 세션 모델입니다.",
        "options": [_opt("opusplan", "계획은 Opus, 실행은 Sonnet (권장)", True, "opusplan")]
        + [_opt(m, d, False, m) for m, d in MODEL_CHOICES],
        "custom": True,
    }]
    for r in roster:
        c_items.append({
            "id": f"model.{r['role']}", "title": f"{r['role']} 모델", "type": "single",
            "q": f"{r['kind']} 역할. subagent는 Claude 모델만 지정할 수 있습니다(직접 입력: 전체 모델 ID).",
            "options": [_opt(m, d, m == r["model"], m) for m, d in MODEL_CHOICES], "custom": True,
        })
    groups.append({"id": "C", "title": "C. 역할과 모델", "desc": "권장 배정이 추천으로 표시됩니다. 비용은 아래 본문의 비용 추정표를 참고하세요.",
                   "items": c_items})

    # D. 도메인 rule/gate/skill
    d_opts = ([_opt(f"[rule] {x['title']}", x["body_md"][:160], True, {"type": "rule", "id": x["id"]}) for x in proposal["rules"]]
              + [_opt(f"[gate] {x['title']}", f"트리거: {x['trigger']} — {x['rationale']}", True, {"type": "gate", "id": x["id"]})
                 for x in proposal["gates"]]
              + [_opt(f"[skill] {x['title']}", x["body_md"][:160], True, {"type": "skill", "id": x["id"]}) for x in proposal["skills"]])
    if d_opts:
        groups.append({"id": "D", "title": "D. 도메인 규칙·gate·skill 초안", "items": [{
            "id": "domain", "title": "채택할 도메인 초안", "type": "multi",
            "q": "분석이 실제 신호를 근거로 만든 초안입니다. 채택한 것만 생성됩니다.", "options": d_opts}]})

    # E. loop 운영
    e_items = []
    for name, info in proposal["loops"].items():
        if name in models.ALWAYS_LIT or not models.LOOP_DEFAULTS[name][0]:
            continue
        e_items.append({
            "id": f"loop.{name}", "title": f"{name} loop 모드", "type": "single",
            "q": LOOP_DESC.get(name, name), "context_md": f"제안 근거: {info['rationale']}",
            "options": [_opt("dark", "사람 확인 없이 진행 (런 요약에는 반드시 포함)", info["mode"] == "dark", "dark"),
                        _opt("lit", "사람 확인 후 진행", info["mode"] == "lit", "lit")],
        })
    groups.append({"id": "E", "title": "E. loop 운영 (dark / lit)",
                   "desc": "plan(계획 승인)과 pr(merge)은 항상 lit입니다. 야간 유지보수·CI triage는 비활성 템플릿으로 생성됩니다.",
                   "items": e_items})

    # F. 판정·하네스·옵션
    ts_key, or_key, has_codex = tools.get("typesafe_key"), tools.get("openrouter_key"), tools.get("codex")
    jev_direct = {"provider": "typesafe", "model": "jev-latest"}
    jev_or = {"provider": "openrouter", "model": "typesafe/jev-latest"}
    haiku = {"provider": "claude", "model": "haiku"}
    jev_label = "Jev (TypeSafe 직결)" if ts_key or not or_key else "Jev (OpenRouter)"
    judge_opts = [
        _opt("Jev (TypeSafe 직결)", "판단 전용 모델 · typed 질문·보정 확률 · 입력 $0.042/1M · 약 0.2초(실측). "
             "diff 요약·테스트 결과·체크리스트만 외부로 전송" + ("" if ts_key else " ⚠ TYPESAFE_API_KEY 없음"),
             bool(ts_key) and risk != "high", jev_direct),
        _opt("Jev (OpenRouter)", "같은 모델을 OpenRouter 경유로(chat 호환 경로)" + ("" if or_key else " ⚠ OPENROUTER_API_KEY 없음"),
             bool(or_key) and not ts_key and risk != "high", jev_or),
        _opt("judge provider를 claude로 제한 (Haiku)", "외부 전송을 Anthropic으로 한정 · $0.10/$0.50 · 약 5초",
             (not ts_key and not or_key) or risk == "high", haiku),
    ]
    # OQ6: high면 claude 제한을 '추천'하되, 미응답 기본값은 키가 있는 Jev 경로를 유지
    defaults["judge.provider"] = jev_label if (ts_key or or_key) else "judge provider를 claude로 제한 (Haiku)"
    f_items = [{
        "id": "judge.provider", "title": "L1 판정(judge) provider", "type": "single",
        "q": "완료 여부·분류·escalation 판단에 쓰는 L1 판정 모델입니다. 실패하면 Haiku로 폴백합니다.",
        "context_md": ("위험 등급이 **high**라 외부 전송 제한 옵션을 추천합니다. 답하지 않으면 Jev를 유지합니다.\n" if risk == "high" else ""),
        "options": judge_opts,
    }, {
        "id": "harness.codex", "title": "Codex 하네스 생성", "type": "single",
        "q": "AGENTS.md와 .codex/ 를 같은 출처에서 함께 생성합니다(듀얼 하네스). L3 교차 리뷰(bin/xreview)에도 씁니다.",
        "options": [_opt("생성", "Claude + Codex 듀얼 하네스", bool(has_codex), True),
                    _opt("생성 안 함", "Claude만" + ("" if has_codex else " (codex 미설치)"), not has_codex, False)],
    }, {
        "id": "mcp", "title": "선택 MCP (.mcp.json.example)", "type": "multi",
        "q": "예시 파일에 넣을 MCP 서버입니다. 실제 활성화는 팩토리에서 직접 합니다.",
        "options": [_opt(k, d, False, k) for k, d in MCP_CHOICES],
    }, {
        "id": "artifacts", "title": "claude.ai Artifact 게시 지침", "type": "single",
        "q": "사람용 HTML을 claude.ai Artifact로도 게시할 수 있다는 지침을 CLAUDE.md에 넣을까요?",
        "options": [_opt("넣지 않음", "기본은 로컬 파일", True, False), _opt("넣음", "요청 시에만 게시", False, True)],
    }, {
        "id": "logging.hooks", "title": "관측용 로그 hook", "type": "single",
        "q": "SubagentStop 비차단 hook으로 subagent 사용량을 자동 기록할까요? (판정·차단 없음)",
        "options": [_opt("끔", "지시문(bin/run-log)으로만 기록", True, False), _opt("켬", "관측 전용 async hook", False, True)],
    }]
    groups.append({"id": "F", "title": "F. 판정·하네스·옵션", "items": f_items})

    data = {"runId": run_id, "title": "부트스트랩 결정", "mode": "decide", "promptHeader": PROMPT_HEADER,
            "promptIntro": "부트스트랩 결정입니다.", "groups": groups,
            "actions": ["json", "download"]}  # 터미널(bootstrap.sh)이 회수하므로 프롬프트 복사는 숨김
    return data, defaults


def decide_body(intake: dict, proposal: dict, units: list[dict]) -> str:
    lines = [f"# {intake['name']} — 부트스트랩 결정", "",
             f"**목적:** {intake['purpose']}", "",
             f"**팩토리 경로:** `{intake['factory_path']}`", "", "## 경계 단위", "",
             "| unit | 경로 | 스택 |", "|---|---|---|"]
    for u in units:
        st = ", ".join(f"{s['lang']}({s.get('pm') or '-'})" for s in u["stacks"]) or "unknown"
        lines.append(f"| {u['id']} | `{u['path']}` | {st} |")
    lines += ["", f"## 위험 등급 제안: {proposal['risk_level']}", ""]
    lines += [f"- {e}" for e in proposal.get("risk_evidence", [])]
    lines += ["", "## 비용 추정 (모델 배정별)", "", "| 역할 | 모델 | 상대 비용 |", "|---|---|---|"]
    for c in proposal["cost_estimate"]["per_role"]:
        lines.append(f"| {c['role']} | {c['model']} | {c['relative_cost']} |")
    lines += ["", f"> {proposal['cost_estimate'].get('note', '')}", "",
              "## 판정 cascade", "",
              "1. **L0** unit verify 명령(테스트·린트·타입) — 비용 0, 최우선 oracle",
              "2. **L1** judge(Jev 또는 Haiku) — P ≥ 0.8이면 수용, 아니면 L2",
              "3. **L2** reviewer(Sonnet)",
              "4. **L3** 같은 실패 2회 → senior-reviewer(Opus) + (risk_paths 접촉 시) Codex 교차 리뷰",
              "5. **사람** 같은 실패 3회 → 보고 후 중단"]
    if proposal.get("dependency_patterns"):
        lines += ["", "## 의존 패턴", ""] + [f"- {d}" for d in proposal["dependency_patterns"]]
    return "\n".join(lines) + "\n"


def report_body(intake: dict, units: list[dict], analyses: dict[str, dict]) -> str:
    lines = [f"# {intake['name']} — 분석 리포트", "", f"**목적:** {intake['purpose']}", ""]
    for u in units:
        a = analyses.get(u["id"], {})
        lines += [f"## {u['id']}", "", f"`{u['path']}`", ""]
        if a.get("analysis_failed"):
            lines += [f"> ⚠ 분석 실패: {a.get('error', '')}", ""]
        st = a.get("stack", {})
        lines += [f"- **스택:** {st.get('lang', '?')} / {st.get('pm') or '-'}"
                  + (f" / {', '.join(st.get('frameworks', []))}" if st.get("frameworks") else ""),
                  f"- **소스:** `{a.get('structure', {}).get('source_glob') or '-'}`"]
        layers = a.get("structure", {}).get("layers", [])
        if layers:
            lines += ["", "| 레이어 | 경로 | 역할 |", "|---|---|---|"]
            lines += [f"| {x['name']} | `{x['path']}` | {x['role']} |" for x in layers]
        v = {k: x for k, x in (a.get("verify") or {}).items() if k != "evidence" and x}
        if v:
            lines += ["", "**verify**", ""] + [f"- {k}: `{x}`" for k, x in v.items()]
        sections = [
            ("위험 경로 (red zone)", [f"`{r['glob']}` — {r['reason']}" for r in a.get("risk_paths", [])]),
            ("주의 경로 (yellow zone — 바꾸기 전 현재 동작 고정)", [f"`{r['glob']}` — {r['reason']}" for r in a.get("yellow_paths", [])]),
            ("계약 지점", [f"{c['with_unit']} · {c['kind']} · `{c['location']}` — {c['note']}" for c in a.get("contracts", [])]),
            ("경계 규칙", list(a.get("structure", {}).get("boundaries", []))),
            ("함정 후보", list(a.get("gotcha_candidates", []))),
        ]
        for title, items in sections:
            if items:
                lines += ["", f"**{title}**", ""] + [f"- {x}" for x in items]
        lines.append("")
    return "\n".join(lines)


def open_browser(path: pathlib.Path) -> None:
    if os.environ.get("FACTORY_NO_BROWSER") == "1":
        return
    if os.name == "nt":
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]  # Windows 전용
        except OSError:
            pass
        return
    for cmd in (["open", str(path)], ["xdg-open", str(path)]):
        try:
            subprocess.run(cmd, capture_output=True, timeout=10, check=True)
            return
        except (OSError, subprocess.SubprocessError):
            continue


def parse_result(text: str, run_id: str) -> dict:
    text = text.replace("---END---", "").strip()
    try:
        data = json.loads(text)
    except ValueError as e:
        raise BootstrapError(f"JSON 파싱 실패: {e}") from None
    validate(data, "decisions", defs="result")
    if data["runId"] != run_id:
        raise BootstrapError(f"runId 불일치: {data['runId']} ≠ {run_id} (다른 실행의 결정입니다)")
    return data


def downloads_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("FACTORY_DOWNLOADS_DIR", pathlib.Path.home() / "Downloads"))


def find_download(run_id: str, since: float, tried: set | None = None) -> pathlib.Path | None:
    """다운로드 폴더의 결정 파일 중 아직 시도하지 않은 (경로, mtime, 크기) 조합을 찾는다.

    시각 기준을 옮기지 않고 시도 이력으로 거르므로, 빈 placeholder → rename 방식(Firefox)도 놓치지 않는다(리뷰 #13).
    중복 이름('name (1).json')도 포함한다."""
    d = downloads_dir()
    if not d.is_dir():
        return None
    cands = []
    for p in d.glob(f"factory-decisions-{run_id}*.json"):
        try:
            st = p.stat()
        except FileNotFoundError:
            continue
        key = (str(p), st.st_mtime, st.st_size)
        if st.st_size == 0 or st.st_mtime < since - 1 or (tried is not None and key in tried):
            continue
        cands.append((st.st_mtime, p, key))
    if not cands:
        return None
    _, p, key = max(cands)
    if tried is not None:
        tried.add(key)
    return p


def wait_for_result(run_id: str, *, stdin=None, poll: float = 1.0, max_wait: float | None = None) -> dict:
    """터미널 붙여넣기(---END--- 또는 EOF)와 다운로드 폴더 감시 중 먼저 도착한 쪽."""
    stdin = stdin or sys.stdin
    since, buf, stdin_open, tried = time.time(), [], True, set()
    while True:
        p = find_download(run_id, since, tried)
        if p:
            try:
                data = parse_result(p.read_text(encoding="utf-8"), run_id)
                print(f"  ✓ {p} 수신")
                return data
            except (BootstrapError, OSError) as e:
                print(f"  ⚠ {p.name}: {e} — 다시 기다립니다.")
        if stdin_open:
            try:
                ready = select.select([stdin], [], [], poll)[0]
            except (ValueError, OSError):
                ready, stdin_open = [], False
            if ready:
                line = stdin.readline()
                if line == "":
                    stdin_open = False
                if line.strip() == "---END---" or (not stdin_open and buf):
                    try:
                        data = parse_result("".join(buf), run_id)
                        print("  ✓ 붙여넣은 결정 수신")
                        return data
                    except BootstrapError as e:
                        print(f"  ⚠ {e} — 다시 붙여넣거나 [JSON 다운로드]를 눌러주세요.")
                        buf = []
                else:
                    buf.append(line)
        else:
            time.sleep(poll)
        if max_wait is not None and time.time() - since > max_wait:
            raise BootstrapError("결정 대기 시간 초과")


def fill_defaults(console_data: dict, result: dict, defaults: dict) -> dict:
    """핵심 미결정 → 오류, 비핵심 미결정 → (기본 label 또는 추천안)으로 채운다."""
    decided = dict(result["decisions"])
    filled, missing_core = [], []
    for g in console_data["groups"]:
        for it in g["items"]:
            if it["id"] in decided:
                continue
            if it.get("core"):
                missing_core.append(it["id"])
                continue
            label = defaults.get(it["id"])
            opts = [o for o in it["options"] if (o["label"] == label if label else o.get("recommended"))]
            vals = [o.get("value", o["label"]) for o in opts]
            if it["type"] == "multi":
                decided[it["id"]] = {"value": vals}
            elif vals:
                decided[it["id"]] = {"value": vals[0]}
            else:
                continue
            filled.append(it["id"])
    if missing_core:
        raise BootstrapError(f"핵심 항목이 결정되지 않았습니다: {', '.join(missing_core)}")
    return {**result, "decisions": decided, "notes": result.get("notes", ""), "filled_by_default": filled}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="decide")
    ap.add_argument("--run", required=True)
    ap.add_argument("--decisions", type=pathlib.Path)
    a = ap.parse_args(argv)
    wd = work_dir(a.run)
    intake, proposal = read_json(wd / "intake.json"), read_json(wd / "proposal.json")
    units = read_json(wd / "units.json")
    env = read_json(wd / "env.json") if (wd / "env.json").exists() else {}
    analyses = {p.stem: read_json(p) for p in sorted((wd / "analysis").glob("*.json"))}
    data, defaults = build_console_data(a.run, proposal, units, analyses, env)
    write_json(wd / "decisions-console.json", {"console": data, "defaults": defaults})
    html = console.build(mode="decide", out=wd / "bootstrap-decisions.html", title=f"{intake['name']} 부트스트랩 결정",
                         body_md=decide_body(intake, proposal, units), data=data,
                         meta={"path": str(wd / "bootstrap-decisions.html"), "key": "bootstrap"})
    console.build(mode="doc", out=wd / "analysis-report.html", title=f"{intake['name']} 분석 리포트",
                  body_md=report_body(intake, units, analyses), meta={"path": str(wd / "analysis-report.html")})
    if a.decisions:
        result = parse_result(a.decisions.read_text(encoding="utf-8"), a.run)
    else:
        open_browser(html)
        print(f"  결정 콘솔: {html}")
        print(f"  분석 리포트: {wd / 'analysis-report.html'}")
        print("  결정 후 [JSON 복사] 결과를 여기에 붙여넣거나(---END--- 로 끝남), [JSON 다운로드]를 눌러주세요…")
        result = wait_for_result(a.run)
    final = fill_defaults(data, result, defaults)
    write_json(wd / "decisions.json", final)
    if final["filled_by_default"]:
        print(f"  미결정 {len(final['filled_by_default'])}개 항목은 기본값/추천안으로 채웠습니다.")
    return 0
