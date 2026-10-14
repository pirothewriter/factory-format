"""decide: 결정 데이터 생성, OQ6 추천/기본값 분리, 결정 회수(붙여넣기·다운로드), 기본값 채우기."""
import json
import os
import threading
import time

import pytest

from conftest import sample_analysis, sample_proposal
from factory_bootstrap import analyze, decide
from factory_bootstrap.common import BootstrapError

RUN = "20261013-ab12"


def unit(uid="api"):
    return {"id": uid, "path": f"/tmp/{uid}", "repo": f"/tmp/{uid}", "ci_commands": [],
            "stacks": [{"lang": "typescript", "pm": "pnpm", "manifest_file": "package.json", "scripts": {},
                        "verify_candidates": [{"kind": "test", "cmd": "pnpm run test", "source": "scripts", "priority": 2}]}]}


def proposal(risk="medium", units=None):
    units = units or [unit()]
    p = sample_proposal()
    p["risk_level"] = risk
    return analyze.normalize_proposal(p, units, [])


def build(risk="medium", key=True, codex=False, analyses=None):
    units = [unit()]
    env = {"tools": {"openrouter_key": key, "codex": codex}}
    return decide.build_console_data(RUN, proposal(risk, units), units, analyses or {"api": sample_analysis()}, env)


def item(data, iid):
    return next(it for g in data["groups"] for it in g["items"] if it["id"] == iid)


def test_console_data_is_schema_valid():
    # 목적: 생성한 결정 데이터가 콘솔 스키마·의미 검사를 통과(빌드 단계에서 깨지지 않음)
    data, _ = build()
    from factory_bootstrap import console
    console.check_console_data(data)
    ids = {it["id"] for g in data["groups"] for it in g["items"]}
    assert {"risk", "units", "verify.api", "roster", "model.lead", "model.api-engineer", "judge.provider",
            "harness.codex", "loop.verify", "logging.hooks"} <= ids
    assert "loop.plan" not in ids and "loop.pr" not in ids  # 항상 lit


def test_high_risk_recommends_claude_but_defaults_to_jev():
    # 목적: OQ6 — high면 'claude 제한'에 추천 배지, 그러나 미응답 기본값은 Jev 유지
    data, defaults = build(risk="high")
    judge = item(data, "judge.provider")
    rec = [o["label"] for o in judge["options"] if o.get("recommended")]
    assert rec == ["judge provider를 claude로 제한 (Haiku)"]
    assert defaults["judge.provider"] == "Jev (OpenRouter)"
    final = decide.fill_defaults(data, {"runId": RUN, "decided_at": "x", "decisions": core_answers(data)}, defaults)
    assert final["decisions"]["judge.provider"]["value"] == {"provider": "openrouter", "model": "typesafe/jev-latest"}


def test_no_key_defaults_to_haiku():
    # 목적: OPENROUTER_API_KEY가 없으면 기본 judge를 Haiku로(실행 불가능한 기본값 방지)
    data, defaults = build(key=False)
    assert defaults["judge.provider"].startswith("judge provider를 claude")


def test_verify_options_from_analysis_and_scan():
    # 목적: verify 후보가 분석 확정값과 스캔 후보 두 세트로 제시되고 value가 2단계(fast/gate) dict인지
    data, _ = build()
    v = item(data, "verify.api")
    assert v["options"][0]["label"] == "분석 확정값"
    assert v["options"][0]["value"] == {"fast": {"test": "pnpm test"}, "gate": {"test": "pnpm test"}}
    assert v["options"][0]["recommended"] and v["custom"]


def test_failed_analysis_unit_requires_manual_input():
    # 목적: 분석 실패 + 후보 없음이면 '직접 입력 필요'와 경고를 보여 사람이 채우게 함
    u = unit()
    u["stacks"][0]["verify_candidates"] = []
    failed = analyze.empty_analysis(u, "타임아웃")
    data, _ = decide.build_console_data(RUN, proposal(), [u], {"api": failed}, {"tools": {}})
    v = item(data, "verify.api")
    assert v["options"][0]["label"] == "직접 입력 필요" and "분석 실패" in v["context_md"]


def core_answers(data):
    return {it["id"]: {"value": it["options"][0].get("value", it["options"][0]["label"])}
            for g in data["groups"] for it in g["items"] if it.get("core")}


def test_fill_defaults_and_missing_core():
    # 목적: 비핵심 미결정은 추천안으로, 핵심 미결정은 오류로 처리
    data, defaults = build()
    res = {"runId": RUN, "decided_at": "x", "decisions": core_answers(data)}
    final = decide.fill_defaults(data, res, defaults)
    assert final["decisions"]["model.api-engineer"]["value"] == "sonnet"
    assert final["decisions"]["logging.hooks"]["value"] is False
    assert final["decisions"]["mcp"]["value"] == []
    assert "model.lead" in final["filled_by_default"]
    del res["decisions"]["roster"]
    with pytest.raises(BootstrapError, match="roster"):
        decide.fill_defaults(data, res, defaults)


def result_json(run=RUN):
    return json.dumps({"runId": run, "decided_at": "2026-10-13T12:00:00+09:00", "decisions": {"risk": {"value": "high"}}})


def test_parse_result_rejects_other_run():
    # 목적: 다른 실행의 결정 파일을 잘못 적용하지 않도록 runId 불일치 거부
    with pytest.raises(BootstrapError, match="runId 불일치"):
        decide.parse_result(result_json("other"), RUN)
    assert decide.parse_result(result_json() + "\n---END---", RUN)["decisions"]["risk"]["value"] == "high"


def test_wait_reads_pasted_json_until_end_marker(tmp_path, monkeypatch):
    # 목적: 터미널 붙여넣기(---END--- 종결)로 결정을 받는다
    monkeypatch.setenv("FACTORY_DOWNLOADS_DIR", str(tmp_path))
    r, w = os.pipe()
    os.write(w, (result_json() + "\n---END---\n").encode())
    os.close(w)
    with os.fdopen(r) as f:
        data = decide.wait_for_result(RUN, stdin=f, poll=0.05, max_wait=5)
    assert data["runId"] == RUN


def test_wait_picks_download_and_ignores_wrong_run(tmp_path, monkeypatch):
    # 목적: 다운로드 폴더 감시 경로 — 다른 runId 파일은 건너뛰고, 중복 이름(' (1)')도 인식
    monkeypatch.setenv("FACTORY_DOWNLOADS_DIR", str(tmp_path))
    r, w = os.pipe()  # 아무것도 오지 않는 stdin

    def drop():
        time.sleep(0.15)
        (tmp_path / "factory-decisions-other.json").write_text(result_json("other"))
        (tmp_path / f"factory-decisions-{RUN} (1).json").write_text(result_json())

    threading.Thread(target=drop).start()
    with os.fdopen(r) as f:
        data = decide.wait_for_result(RUN, stdin=f, poll=0.05, max_wait=5)
    os.close(w)
    assert data["decisions"]["risk"]["value"] == "high"


def test_bad_paste_then_retry(tmp_path, monkeypatch, capsys):
    # 목적: 깨진 JSON을 붙여넣어도 종료하지 않고 안내 후 다시 받는다
    monkeypatch.setenv("FACTORY_DOWNLOADS_DIR", str(tmp_path))
    r, w = os.pipe()
    os.write(w, ("{broken\n---END---\n" + result_json() + "\n---END---\n").encode())
    os.close(w)
    with os.fdopen(r) as f:
        assert decide.wait_for_result(RUN, stdin=f, poll=0.05, max_wait=5)["runId"] == RUN
    assert "JSON 파싱 실패" in capsys.readouterr().out


def test_main_with_decisions_file(tmp_path, monkeypatch):
    # 목적: 비대화형(--decisions) 경로로 콘솔·리포트 HTML과 decisions.json이 생성
    wd = tmp_path / RUN
    (wd / "analysis").mkdir(parents=True)
    units = [unit()]
    (wd / "intake.json").write_text(json.dumps({"name": "acme", "slug": "acme", "purpose": "p",
                                                "targets": ["/tmp/api"], "factory_path": "/tmp/f"}))
    (wd / "units.json").write_text(json.dumps(units))
    (wd / "proposal.json").write_text(json.dumps(proposal(units=units)))
    (wd / "analysis" / "api.json").write_text(json.dumps(sample_analysis()))
    data, _ = build()
    dec = tmp_path / "d.json"
    dec.write_text(json.dumps({"runId": RUN, "decided_at": "x", "decisions": core_answers(data)}))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path))
    assert decide.main(["--run", RUN, "--decisions", str(dec)]) == 0
    assert (wd / "bootstrap-decisions.html").exists() and (wd / "analysis-report.html").exists()
    final = json.loads((wd / "decisions.json").read_text())
    assert final["decisions"]["risk"]["value"] == "low"  # core_answers는 첫 옵션
