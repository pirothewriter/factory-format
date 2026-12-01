"""판정자 eval — L1 판정자(bin/judge) 설정이 바뀌면 라벨된 사례로 다시 재고, 통과해야 쓰게 한다 (하네스 보강 1.3)

- 지문(fingerprint): 판정 결과에 영향을 주는 설정만 해시한다 — models.wrappers.{judge,classify}(+fallback),
  쓰이는 providers의 kind·model·base_url, judge.accept_threshold·routes, prompts/judge/*.md 본문.
  사례(evals/judge/*.yaml)를 추가하는 것은 지문을 바꾸지 않는다(eval을 강화하는 일이므로).
- baseline: evals/judge/baseline.json {fingerprint, verified_by, at, rates?}
- 게이트: 질문별 일치율 ≥ threshold(기본 0.8) 그리고 **확신 오판 0건**(escalate하지 않고 틀림)
- bin/judge는 지문이 baseline과 다르면 모든 판정을 escalate로 바꾼다(검증 안 된 판정자는 통과시킬 수 없다)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import subprocess
import sys

EVALS_DIR = "evals/judge"
BASELINE = "evals/judge/baseline.json"
DEFAULT_THRESHOLD = 0.8
SKIP_ENV = "FACTORY_JUDGE_EVAL"  # bin/judge-eval이 bin/judge를 부를 때 지문 검사를 건너뛴다


def _wrapper_providers(cfg: dict) -> set[str]:
    names = set()
    wrappers = (cfg.get("models") or {}).get("wrappers") or {}
    for role in ("judge", "classify"):
        w = wrappers.get(role) or {}
        if w.get("provider"):
            names.add(w["provider"])
        fb = w.get("fallback") or {}
        if isinstance(fb, dict) and fb.get("provider"):
            names.add(fb["provider"])
    for r in ((cfg.get("judge") or {}).get("routes") or {}).values():
        if r.get("provider"):
            names.add(r["provider"])
    return names


def fingerprint(root: pathlib.Path, cfg: dict) -> str:
    wrappers = (cfg.get("models") or {}).get("wrappers") or {}
    providers = cfg.get("providers") or {}
    judge = cfg.get("judge") or {}
    material = {
        "wrappers": {k: wrappers.get(k) for k in ("judge", "classify")},
        "providers": {n: {k: (providers.get(n) or {}).get(k) for k in ("kind", "model", "base_url")}
                      for n in sorted(_wrapper_providers(cfg))},
        "accept_threshold": judge.get("accept_threshold"),
        "routes": judge.get("routes") or {},
        "prompts": {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                    for p in sorted((root / "prompts" / "judge").glob("*.md"))},
    }
    blob = json.dumps(material, ensure_ascii=False, sort_keys=True, default=str)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def read_baseline(root: pathlib.Path) -> dict | None:
    p = root / BASELINE
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def write_baseline(root: pathlib.Path, fp: str, verified_by: str, rates: dict | None = None,
                   report: str | None = None) -> pathlib.Path:
    p = root / BASELINE
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"fingerprint": fp, "verified_by": verified_by,
            "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    if rates is not None:
        data["rates"] = rates
    if report:
        data["report"] = report
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def status(root: pathlib.Path, cfg: dict) -> tuple[bool, str, dict | None]:
    """(지문 일치 여부, 현재 지문, baseline). baseline이 없으면 일치로 본다(이전 팩토리 호환 — 경고는 factory-check)."""
    fp = fingerprint(root, cfg)
    base = read_baseline(root)
    if base is None:
        return True, fp, None
    return base.get("fingerprint") == fp, fp, base


def policy(cfg: dict) -> dict:
    ev = (cfg.get("judge") or {}).get("eval") or {}
    return {"on_change": ev.get("on_change", "required"), "threshold": float(ev.get("threshold", DEFAULT_THRESHOLD))}


# ------------------------------------------------------------------ 실행

def load_cases(root: pathlib.Path) -> dict[str, list[dict]]:
    import yaml

    out = {}
    for f in sorted((root / EVALS_DIR).glob("*.yaml")):
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        q = data.get("question") or f.stem
        if (root / "prompts" / "judge" / f"{q}.md").is_file() and data.get("cases"):
            out[q] = data["cases"]
    return out


def correct(expect: str, res: dict) -> bool:
    if res["verdict"] == "error":
        return False
    if expect == "escalate":
        return res["verdict"] == "escalate"
    return res["verdict"] != "escalate" and str(res["answer"]).lower() == str(expect).lower()


def judge_once(root: pathlib.Path, judge_bin: pathlib.Path, question: str, case: dict, tmp: pathlib.Path,
               timeout: int = 60) -> dict:
    sp = tmp / f"state-{question}-{case['id']}.json"
    sp.write_text(json.dumps(case["state"], ensure_ascii=False), encoding="utf-8")
    role = "classify" if question.startswith("intake-") else "judge"
    try:
        r = subprocess.run([sys.executable, str(judge_bin), "--question", f"prompts/judge/{question}.md",
                            "--state", str(sp), "--role", role, "--timeout", str(timeout)],
                           capture_output=True, text=True, cwd=root, timeout=timeout * 3,
                           env={**os.environ, "FACTORY_ROOT": str(root), SKIP_ENV: "1"})
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    except (ValueError, IndexError, subprocess.TimeoutExpired):
        out = {}
    return {"id": case["id"], "expect": str(case["expect"]), "verdict": out.get("verdict", "error"),
            "answer": out.get("answer"), "p": out.get("p")}


def run(root: pathlib.Path, cfg: dict, *, judge_bin: pathlib.Path | None = None, questions: list[str] | None = None,
        workers: int = 4) -> dict:
    import concurrent.futures as cf
    import tempfile

    judge_bin = judge_bin or pathlib.Path(os.environ.get("FACTORY_JUDGE_BIN") or root / "bin" / "judge")
    pol = policy(cfg)
    suites = load_cases(root)
    if questions:
        suites = {k: v for k, v in suites.items() if k in questions}
    results: dict[str, list[dict]] = {q: [] for q in suites}
    with tempfile.TemporaryDirectory() as td, cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(judge_once, root, judge_bin, q, c, pathlib.Path(td)): q for q, cs in suites.items() for c in cs}
        for f in cf.as_completed(futs):
            res = f.result()
            res["ok"] = correct(res["expect"], res)
            results[futs[f]].append(res)
    per_q = {}
    passed = bool(suites)
    for q, rs in results.items():
        rs.sort(key=lambda r: r["id"])
        rate = sum(r["ok"] for r in rs) / len(rs) if rs else 0.0
        confident_wrong = sum(1 for r in rs if not r["ok"] and r["verdict"] not in ("escalate", "error"))
        ok = rate >= pol["threshold"] and confident_wrong == 0
        passed &= ok
        per_q[q] = {"rate": round(rate, 3), "n": len(rs), "confident_wrong": confident_wrong,
                    "errors": sum(1 for r in rs if r["verdict"] == "error"), "ok": ok}
    return {"passed": passed, "threshold": pol["threshold"], "fingerprint": fingerprint(root, cfg),
            "questions": per_q, "results": results}


def report_md(res: dict) -> str:
    lines = ["# 판정자 eval", "", f"- 실행: {dt.datetime.now():%Y-%m-%d %H:%M} · 지문 `{res['fingerprint']}`",
             f"- 게이트: 질문별 일치율 ≥ {res['threshold']:.0%} 그리고 확신 오판 0건 → "
             + ("**통과**" if res["passed"] else "**실패**"), "",
             "| 질문 | 결과 | 일치율 | 확신 오판 | 오류 |", "|---|---|---|---|---|"]
    for q, s in res["questions"].items():
        lines.append(f"| {q} | {'✅' if s['ok'] else '❌'} | {s['rate']:.0%} ({s['n']}건) | {s['confident_wrong']} | {s['errors']} |")
    wrong = [(q, r) for q, rs in res["results"].items() for r in rs if not r["ok"]]
    lines += ["", "## 틀린 사례", ""]
    if wrong:
        lines += ["| 질문 | 사례 | 정답 | 판정 | answer | p |", "|---|---|---|---|---|---|"]
        lines += [f"| {q} | {r['id']} | {r['expect']} | {r['verdict']} | {r['answer']} | {r['p']} |" for q, r in wrong]
    else:
        lines.append("- 없음")
    lines += ["", "> 정답이 `escalate` 인 사례는 근거가 부족한 입력입니다. 판정자가 확신하지 않고 상위로 넘겨야 정답입니다."]
    return "\n".join(lines) + "\n"


__all__ = ["fingerprint", "read_baseline", "write_baseline", "status", "policy", "run", "report_md", "SKIP_ENV"]
