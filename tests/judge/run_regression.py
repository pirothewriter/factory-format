#!/usr/bin/env python3
"""judge 판정 회귀 스위트 (Task 4.3) — 라벨링된 사례로 provider별 일치율을 측정한다.

  .venv/bin/python tests/judge/run_regression.py [--providers typesafe/jev-latest,claude/haiku] [--threshold 0.85]
                                                 [--questions task-done,...] [--out tests/judge/reports]

- 실제 bin/judge 를 임시 팩토리에서 실행한다(템플릿의 prompts/judge·bin/judge 그대로). API 키·네트워크가 필요하다
- 정답: label(yes/no/choice) 이면 answer 일치 + verdict≠escalate, `escalate` 면 판정기가 확신하지 않아야(verdict=escalate) 정답
- provider `routed` = 실제 팩토리 기본 설정(Jev 직결 + factory.yaml judge.routes 질문별 라우팅)
- 게이트(종료 코드 1): 질문별 일치율 < threshold, 또는 **확신 오판**(escalate 하지 않고 틀림) 1건 이상
- 결과: <out>/<YYYYMMDD-HHMM>.md + .html
promptfoo 대신 자체 실행기를 쓰는 이유: promptfoo에는 TypeSafe(Jev) 전용 provider가 없어 어차피 커스텀 provider가 필요하고,
bin/judge 를 그대로 호출해야 실제 팩토리와 같은 경로(질문 front matter·정규화·임계값)를 검증할 수 있기 때문이다.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from factory_bootstrap import console, render  # noqa: E402

CASES = ROOT / "templates" / "factory" / "evals" / "judge"  # 생성된 팩토리에도 evals/judge/ 로 복사된다(bin/judge-eval)
TEMPLATES = ROOT / "templates" / "factory"


def make_factory(tmp: pathlib.Path) -> pathlib.Path:
    root = tmp / "factory"
    render.install_runtime(root)
    cfg = yaml.safe_load((ROOT / "tests/fixtures/samples/factory.yaml").read_text(encoding="utf-8"))
    from factory_bootstrap.compose import JUDGE_ROUTES

    cfg["providers"]["typesafe"] = {"kind": "typesafe", "base_url": "https://api.typesafe.ai", "key_env": "TYPESAFE_API_KEY"}
    for role in ("judge", "classify"):  # provider 자체 성능을 재기 위해 폴백 없음
        cfg["models"]["wrappers"][role] = {"provider": "typesafe", "model": "jev-latest"}
    cfg["judge"]["routes"] = dict(JUDGE_ROUTES)
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    (root / "bin").mkdir()
    for name in ("judge", "run-log"):
        shutil.copy2(TEMPLATES / "bin" / name, root / "bin" / name)
    shutil.copytree(TEMPLATES / "prompts", root / "prompts")
    return root


def judge_once(root: pathlib.Path, question: str, state: dict, provider: str, model: str, tmp: pathlib.Path,
               case_id: str) -> dict:
    sp = tmp / f"state-{case_id}-{provider}.json"
    sp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    role = "classify" if question.startswith("intake-") else "judge"
    sel = [] if provider == "routed" else ["--provider", provider, "--model", model]
    r = subprocess.run([sys.executable, str(root / "bin/judge"), "--question", f"prompts/judge/{question}.md",
                        "--state", str(sp), "--role", role, *sel, "--timeout", "60"],
                       capture_output=True, text=True, cwd=root, env={**os.environ, "FACTORY_ROOT": str(root)},
                       timeout=180)
    try:
        out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    except (ValueError, IndexError):
        out = {}
    return {"code": r.returncode, "verdict": out.get("verdict", "error"), "answer": out.get("answer"),
            "used": f"{out.get('provider')}/{out.get('model')}",
            "p": out.get("p"), "latency_ms": out.get("latency_ms"), "stderr": r.stderr.strip()[-200:]}


def correct(expect: str, res: dict) -> bool:
    if res["verdict"] == "error":
        return False
    if expect == "escalate":
        return res["verdict"] == "escalate"
    return res["verdict"] != "escalate" and str(res["answer"]).lower() == str(expect).lower()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--providers", default="typesafe/jev-latest,claude/haiku")
    ap.add_argument("--questions", default="")
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent / "reports")
    a = ap.parse_args(argv)
    providers = [tuple(p.split("/", 1)) if "/" in p else (p, "") for p in a.providers.split(",") if p]
    suites = {f.stem: yaml.safe_load(f.read_text(encoding="utf-8")) for f in sorted(CASES.glob("*.yaml"))}
    if a.questions:
        suites = {k: v for k, v in suites.items() if k in a.questions.split(",")}
    results: dict = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        root = make_factory(tmp)
        jobs = [(q, c, pv, md) for q, s in suites.items() for c in s["cases"] for pv, md in providers]
        print(f"사례 {sum(len(s['cases']) for s in suites.values())}개 × provider {len(providers)}개 = 호출 {len(jobs)}회")
        workers = {pv: (16 if pv == "typesafe" else a.workers) for pv, _ in providers}
        with cf.ThreadPoolExecutor(max_workers=max(workers.values())) as ex:
            futs = {ex.submit(judge_once, root, q, c["state"], pv, md, tmp, c["id"]): (q, c, pv, md) for q, c, pv, md in jobs}
            for f in cf.as_completed(futs):
                q, c, pv, md = futs[f]
                res = f.result()
                res["ok"] = correct(str(c["expect"]), res)
                results.setdefault((pv, md), {}).setdefault(q, []).append({"id": c["id"], "expect": c["expect"], **res})
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    lines = [f"# judge 판정 회귀 리포트", "", f"- 실행: {stamp} · 임계 일치율: {a.threshold:.0%}",
             f"- provider: " + ", ".join(f"{p}/{m}" for p, m in providers), "",
             "## 질문별 일치율", "", "| 질문 | " + " | ".join(f"{p}/{m}" for p, m in providers) + " |",
             "|---|" + "---|" * len(providers)]
    failed = False
    for q in suites:
        row = [q]
        for pm in providers:
            rs = results.get(pm, {}).get(q, [])
            rate = sum(r["ok"] for r in rs) / len(rs) if rs else 0
            lat = [r["latency_ms"] for r in rs if isinstance(r.get("latency_ms"), int)]
            confident_wrong = sum(1 for r in rs if not r["ok"] and r["verdict"] not in ("escalate", "error"))
            esc = sum(1 for r in rs if r["verdict"] == "escalate")
            bad = rate < a.threshold or confident_wrong > 0
            failed |= bad
            row.append(f"{'❌' if bad else '✅'} {rate:.0%} ({sum(r['ok'] for r in rs)}/{len(rs)}) · 확신오판 {confident_wrong}"
                       f" · escalate {esc}" + (f" · {sum(lat) // len(lat)}ms" if lat else ""))
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "## 틀린 사례", ""]
    wrong = [(pm, q, r) for pm, qs in results.items() for q, rs in qs.items() for r in rs if not r["ok"]]
    if wrong:
        lines += ["| provider | 질문 | 사례 | 정답 | 판정 | answer | p | 실제 사용 |", "|---|---|---|---|---|---|---|---|"]
        for (p, m), q, r in sorted(wrong, key=lambda x: (x[0], x[1], x[2]["id"])):
            lines.append(f"| {p}/{m} | {q} | {r['id']} | {r['expect']} | {r['verdict']} | {r['answer']} | {r['p']} | {r.get('used')} |")
    else:
        lines.append("- 없음")
    lines += ["", "> 정답이 `escalate` 인 사례는 근거가 부족한 입력입니다. 판정기가 확신하지 않고(P<임계값 또는 unclear) 상위로 넘겨야 정답입니다."]
    a.out.mkdir(parents=True, exist_ok=True)
    md = a.out / f"{stamp}.md"
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    console.build(mode="doc", out=md.with_suffix(".html"), title="judge 판정 회귀", body_md=md.read_text(encoding="utf-8"),
                  meta={"path": str(md.relative_to(ROOT)) if md.is_relative_to(ROOT) else str(md)})
    i = lines.index("## 질문별 일치율")
    print("\n".join(lines[i:i + 4 + len(suites)]))
    print(f"\n리포트: {md} (+ .html)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
