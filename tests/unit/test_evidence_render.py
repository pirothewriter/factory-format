"""Task 2.4: bin/evidence render — 05-evidence.md·HTML, 리뷰용 --brief, PR 본문 --pr-body."""
import json
import re
import subprocess
import sys

import pytest

from conftest import ROOT, SAMPLES
from factory_bootstrap import check, evidence, render


def cmd(name, status, **kw):
    return {"name": name, "cmd": f"run {name}", "status": status, "duration_s": 1.5, **kw}


@pytest.fixture
def factory(tmp_path):
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log", "console"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    base = {"slug": "cart", "unit": "api", "judgments": []}
    evidence.save(evidence.evidence_path(root, "cart", "1.1"), {
        **base, "task": "1.1", "title": "합계 계산",
        "check": {"kind": "unit", "ref": "tests/cart.test.ts › total", "reason": None},
        "criteria": [{"id": "AC1", "text": "합계는 항목의 합", "check_ref": "tests/cart.test.ts › total"}],
        "attempts": [{"at": "t0", "tier": "fast", "expect": "red", "commands": [cmd("test", "fail")], "red": "ok"},
                     {"at": "t1", "tier": "fast", "expect": "green", "commands": [cmd("lint", "pass"), cmd("test", "pass")],
                      "changed_files": ["src/cart.ts", "tests/cart.test.ts"], "duration_s": 3.0,
                      "red_check": {"result": "ok", "failure_kind": "assertion"}}],
        "judgments": [{"level": "L0'", "answer": "pass", "verdict": "pass", "at": "t2"},
                      {"level": "L1", "question": "criteria-coverage", "answer": "yes", "p": 0.93, "at": "t3"}]})
    evidence.save(evidence.evidence_path(root, "cart", "1.2"), {
        **base, "task": "1.2", "title": "할인 {{ 적용 }}",
        "check": {"kind": "unit", "ref": "tests/discount.test.ts", "reason": None}, "criteria": [],
        "attempts": [{"at": "t1", "tier": "fast", "expect": "green", "duration_s": 2.0,
                      "commands": [cmd("test", "fail", failures=[{"test": "discount > rounds"}],
                                       excerpt="Error: expected 10 got 9\n</script><script>alert(1)</script>")]}]})
    evidence.save(evidence.evidence_path(root, "cart", "1.3"), {
        **base, "task": "1.3", "title": "가끔 실패", "check": {"kind": "unit", "ref": "x", "reason": None}, "criteria": [],
        "attempts": [{"at": "t1", "tier": "fast", "expect": "green", "duration_s": 1.0, "flaky": ["cart > sometimes"],
                      "commands": [cmd("test", "flaky")]}]})
    evidence.save(evidence.evidence_path(root, "cart", "api-gate"), {
        **base, "task": "api-gate", "check": {"kind": "missing", "ref": None, "reason": None}, "criteria": [],
        "attempts": [{"at": "t4", "tier": "gate", "duration_s": 40.0, "commands": [cmd("build", "pass"), cmd("test", "pass")]}]})
    return root


def run(root, *args):
    return subprocess.run([sys.executable, str(root / "bin/evidence"), *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})


def test_render_md_tables(factory):
    # 목적: task별 요약 표(check·red→green·red-check·시간·판정 단계·flaky)와 unit gate 표가 증거와 일치
    r = run(factory, "render", "cart")
    assert r.returncode == 0, r.stderr
    md = (factory / "doc/specs/cart/05-evidence.md").read_text()
    row = next(l for l in md.split("## task별 요약")[1].splitlines() if l.startswith("| 1.1 "))
    assert "✓ red → green" in row and "ok (assertion)" in row and "3.0s" in row and "L1 yes (0.93)" in row
    assert "✗" in next(l for l in md.split("## task별 요약")[1].splitlines() if l.startswith("| 1.2 "))
    assert "cart > sometimes" in next(l for l in md.split("## task별 요약")[1].splitlines() if l.startswith("| 1.3 "))
    gate = next(l for l in md.splitlines() if l.startswith("| api "))
    assert "✓ 통과" in gate and "40.0s" in gate
    assert "discount > rounds" in md and "expected 10 got 9" in md
    assert "## 고정된 교훈" in md and "없음" in md.split("## 고정된 교훈")[1][:80]


def test_rendered_files_pass_placeholder_scan_and_offline(factory):
    # 목적: 데이터 속 {{ 와 </script 가 placeholder 검사·HTML을 깨뜨리지 않고, HTML은 외부 리소스 없이 열린다
    run(factory, "render", "cart")
    spec = factory / "doc/specs/cart"
    assert check.find_placeholders(spec) == []
    html = (spec / "05-evidence.html").read_text()
    assert "<script>alert(1)</script>" not in html
    assert not re.search(r'(?:src|href)="https?://', html)


def test_brief_has_no_narrative_fields(factory):
    # 목적: 리뷰 dispatch용 --brief는 기준·check·증거만 담고 서술 필드(보고·의도)를 담지 않는다
    r = run(factory, "render", "cart", "--task", "1.1", "--brief")
    assert r.returncode == 0
    out = r.stdout
    assert "합계는 항목의 합" in out and "tests/cart.test.ts › total" in out and "red-check: ok" in out
    for banned in ("report", "보고", "의도", "narrative"):
        assert banned not in out


def test_pr_body(factory):
    # 목적: --pr-body는 PR 본문용 요약 표와 팩토리 증거 경로 안내를 출력
    r = run(factory, "render", "cart", "--pr-body")
    assert r.returncode == 0
    assert r.stdout.startswith("## 검증 증거") and "| 1.1 |" in r.stdout and "05-evidence.html" in r.stdout
    assert "flaky" in r.stdout and "gate" in r.stdout


def test_strength_column_and_brief(factory):
    # 목적: 05-evidence·PR 요약에 강도(달성/요구) 열, 권장 미달이면 ⚠, brief에 강도와 사유
    d = evidence.load(evidence.evidence_path(factory, "cart", "1.1"))
    d["strength"] = {"required": "S3", "achieved": "S2", "recommended": "S4", "reasons": ["risk_paths 접촉 → 요구 S3"]}
    evidence.save(evidence.evidence_path(factory, "cart", "1.1"), d)
    md = evidence.render_md(factory, "cart")
    assert "| 강도 |" in md.split("## task별 요약")[1].splitlines()[2]
    row = next(l for l in md.split("## task별 요약")[1].splitlines() if l.startswith("| 1.1 "))
    assert "S2/S3 ⚠" in row
    assert "S2/S3 ⚠" in evidence.pr_body(factory, "cart")
    b = evidence.brief(factory, "cart", "1.1")
    assert "강도: 달성 S2 · 요구 S3 · 권장 S4" in b and "risk_paths 접촉" in b
    row2 = next(l for l in md.split("## task별 요약")[1].splitlines() if l.startswith("| 1.3 "))
    assert "| - |" in row2  # 강도 기록 없음
