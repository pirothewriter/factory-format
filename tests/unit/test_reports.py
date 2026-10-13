"""reports: 팩토리 개요·런 요약 리포트와 HTML (Task 3.6)."""
import json
import re

import yaml

from conftest import sample_proposal
from factory_bootstrap import console, reports


def test_overview_md_contains_tables(factory_sample):
    # 목적: 개요에 unit·역할·모델·cascade·gate가 factory.yaml 값으로 들어감
    md = reports.overview_md(factory_sample, sample_proposal())
    assert "| api |" in md and "pnpm tsc --noEmit" in md and "senior-reviewer | senior-reviewer" in md
    assert "bin/judge (judge)" in md and "openrouter/typesafe/jev-latest" in md
    assert "같은 실패 2회" in md and "결제 로직 변경** (도메인)" in md and "상대 비용" in md


def test_loop_svg_marks_lit_dark_disabled(factory_sample):
    # 목적: loop 그래프가 lit/dark/비활성을 구분하고 실패 edge를 그림(신뢰된 SVG, 스크립트 없음)
    svg = reports.loop_svg(factory_sample["loops"])
    assert svg.startswith("<svg") and "<script" not in svg
    assert svg.count("🔆 lit") == 4 and "실패 → 수정" in svg
    factory_sample["loops"]["docs-sync"]["enabled"] = False
    assert "(비활성)" in reports.loop_svg(factory_sample["loops"])


def events():
    return [
        {"ts": "2026-10-13T10:00:00+09:00", "event": "dispatch", "slug": "s1", "role": "api-engineer"},
        {"ts": "2026-10-13T10:00:20+09:00", "event": "dispatch", "slug": "s1", "role": "web-engineer"},
        {"ts": "2026-10-13T10:05:00+09:00", "event": "dispatch", "slug": "s1", "role": "api-engineer"},
        {"ts": "2026-10-13T10:06:00+09:00", "event": "judge", "provider": "typesafe", "model": "jev-latest",
         "verdict": "pass", "latency_ms": 210, "fallback_used": False},
        {"ts": "2026-10-13T10:06:05+09:00", "event": "judge", "provider": "claude", "model": "haiku",
         "verdict": "escalate", "latency_ms": 5000, "fallback_used": True},
        {"ts": "2026-10-13T10:07:00+09:00", "event": "verify", "slug": "s1", "task": "1.1", "unit": "api",
         "result": "pass", "level": "L1"},
        {"ts": "2026-10-13T10:08:00+09:00", "event": "verify", "slug": "s1", "task": "1.2", "result": "fail", "failures": 2},
        {"ts": "2026-10-13T10:08:01+09:00", "event": "escalation", "slug": "s1", "task": "1.2", "to": "L3"},
        {"ts": "2026-10-13T10:09:00+09:00", "event": "pr", "slug": "s1", "unit": "api", "url": "https://github.com/a/b/pull/1"},
        {"ts": "2026-10-13T11:00:00+09:00", "event": "dispatch", "slug": "other", "role": "x"},
    ]


def test_run_summary_aggregates(factory_sample):
    # 목적: 런 요약이 dark 통과 목록·escalation·provider별 판정·동시 dispatch·PR을 정확히 집계
    md = reports.run_summary_md(events(), "s1", factory_sample)
    assert "| 1.1 | api | L1 |" in md  # verify loop가 dark → 사람이 읽어야 할 목록
    assert "| escalation | 1.2 | L3 |" in md and "| verify | 1.2 |" in md
    assert "| typesafe | jev-latest | 1 |" in md and "fallback 사용: 1회" in md and "평균 지연: 2605ms" in md
    assert "dispatch 3회" in md and "동시 dispatch 최대 2건" in md
    assert "https://github.com/a/b/pull/1" in md and "other" not in md


def test_run_summary_when_verify_is_lit(factory_sample):
    # 목적: verify가 lit면 dark 통과 목록은 비고 그 이유를 표시
    factory_sample["loops"]["verify"]["mode"] = "lit"
    md = reports.run_summary_md(events(), "s1", factory_sample)
    assert "verify loop가 lit" in md


def test_console_runs_cli(tmp_path, factory_sample, monkeypatch):
    # 목적: bin/console --runs 가 jsonl을 집계해 md+html 런 요약을 만든다
    log = tmp_path / "logs" / "runs" / "20261013.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text("\n".join(json.dumps(e) for e in events()) + "\nnot-json\n")
    (tmp_path / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "doc/reports/runs/20261013-s1.html"
    assert console.main(["--mode", "doc", "--runs", str(log), "--slug", "s1", "--out", str(out)]) == 0
    assert out.exists() and out.with_suffix(".md").read_text().startswith("# 런 요약 — s1")


def test_extra_html_only_from_meta(tmp_path):
    # 목적: extra_html(신뢰된 SVG)은 meta로만 들어가고 JSON 안에서 < 가 이스케이프됨
    page = console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md="# a",
                         meta={"extra_html": "<svg><text>x</text></svg>"}).read_text()
    meta = page.split('<script id="console-meta" type="application/json">')[1].split("</script>")[0]
    assert "<svg" not in meta and json.loads(meta)["extra_html"].startswith("<svg")
