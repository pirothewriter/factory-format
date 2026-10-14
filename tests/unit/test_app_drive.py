"""Task 3.5: 실행 하네스 — app-drive skill(run 있을 때만), feature-map 템플릿, bin/evidence add-e2e."""
import copy
import json
import subprocess
import sys

from conftest import ROOT, SAMPLES, sample_analysis
from factory_bootstrap import check, evidence, render


def rendered(tmp_path, cfg):
    out = tmp_path / "f"
    render.render_tree(cfg, out, str(out), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    return out


def test_no_run_no_skill(tmp_path, factory_sample):
    # 목적: 어떤 unit에도 run이 없으면 app-drive skill을 만들지 않음(기동 방법 없이 E2E 지시 금지)
    out = rendered(tmp_path, factory_sample)
    assert not (out / ".claude/skills/app-drive").exists()
    assert (out / "doc/feature-map.md").is_file()


def test_run_renders_skill(tmp_path, factory_sample):
    # 목적: run이 있으면 app-drive가 기동·health·조작·증거(스크린샷·trace·API 응답)·종료와 운영 URL 🚧를 지시
    cfg = copy.deepcopy(factory_sample)
    cfg["units"][1]["run"] = {"start": "pnpm dev --port 5173", "health": "curl -fsS http://localhost:5173", "ready_timeout_s": 60}
    cfg["units"][1]["tests"]["e2e_tool"] = "playwright"
    out = rendered(tmp_path, cfg)
    s = (out / ".claude/skills/app-drive/SKILL.md").read_text()
    for x in ("pnpm dev --port 5173", "curl -fsS http://localhost:5173", "doc/feature-map.md", "add-e2e",
              "API 요청", "🚧", "run.stop"):
        assert x in s, x
    assert "web" in s and "playwright" in s
    assert check.find_placeholders(out) == []


def test_add_e2e(tmp_path):
    # 목적: add-e2e가 스키마를 검증해 증거 e2e에 남기고, API 기록이 없으면 경고
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    (root / "bin/evidence").write_bytes((ROOT / "templates/factory/bin/evidence").read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    evidence.save(evidence.evidence_path(root, "s", "1.1"), evidence.empty("s", "1.1", "web"))
    run = lambda *a: subprocess.run([sys.executable, str(root / "bin/evidence"), *a], capture_output=True, text=True,  # noqa: E731
                                    env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    ok = run("add-e2e", "s", "1.1", json.dumps({"flow": "checkout", "status": "pass", "screenshots": ["a.png"],
                                                 "api": [{"req": "POST /orders", "status": 201}]}))
    assert ok.returncode == 0 and "경고" not in ok.stdout
    warn = run("add-e2e", "s", "1.1", json.dumps({"flow": "login", "status": "pass"}))
    assert warn.returncode == 0 and "API" in warn.stdout
    assert run("add-e2e", "s", "1.1", json.dumps({"flow": "x"})).returncode == 2
    data = json.loads((root / "logs/evidence/s/1.1.json").read_text())
    assert [e["flow"] for e in data["e2e"]] == ["checkout", "login"]
    md = evidence.render_md(root, "s")
    assert "## E2E 흐름" in md and "POST /orders → 201" in md and "⚠ 기록 없음" in md
