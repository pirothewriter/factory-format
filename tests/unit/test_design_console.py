"""재정립 Task 3.1: 검증 설계 콘솔(V0) — task 카드, accept 저장, 바뀐 task만 재승인."""
import json
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import console, evidence, render

MD = """# Tasks

### Task 1.1: 결제 수수료 [MVP]
**Unit:** api
**Check:** property: 수수료는 0 이상, 금액보다 작다
**Strength:** 요구 S3 · 목표 S3 — risk_paths 결제
**Gates:** payment-change
**Check Author:** qa-engineer

**Criteria→Check:**
| 기준 | Check |
|---|---|
| 수수료는 3% | tests/fee.test.ts › 3 percent |

### Task 1.2: 주문 화면 문구 [MVP]
**Unit:** web
**Check:** unit: tests/label.test.ts › label
"""


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "f"
    render.install_runtime(r)
    (r / "bin").mkdir()
    for n in ("evidence", "console"):
        (r / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text())
    cfg["units"][1]["run"] = {"start": "pnpm dev", "health": "curl -fsS http://localhost:5173"}
    cfg["units"][1]["tests"]["e2e_tool"] = "playwright"
    (r / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    (r / "doc/specs/s").mkdir(parents=True)
    (r / "doc/specs/s/03-tasks.md").write_text(MD)
    return r


def ev(root, *args):
    return subprocess.run([sys.executable, str(root / "bin/evidence"), *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})


def result(decisions):
    return json.dumps({"runId": "design-s", "decided_at": "2026-10-16T00:00:00Z", "decisions": decisions})


def test_cards_and_html(root):
    # 목적: task마다 카드(기준↔check 표·강도·작성자·gate·화면 변경 자동 판별), 콘솔 스키마 통과, HTML 생성
    data = evidence.design_console(root, "s")
    console.check_console_data(data)
    items = {it["id"]: it for g in data["groups"] for it in g["items"]}
    assert set(items) == {"task.1.1", "task.1.2"}
    c1 = items["task.1.1"]["context_md"]
    for x in ("수수료는 3%", "tests/fee.test.ts › 3 percent", "S3", "qa-engineer", "payment-change"):
        assert x in c1, x
    assert "S4 권장" in items["task.1.2"]["context_md"]          # web = 프론트엔드 unit(run+E2E)
    assert [o["value"] for o in items["task.1.1"]["options"]] == ["approve", "revise"]
    r = ev(root, "design", "s")
    assert r.returncode == 0, r.stderr
    assert (root / "doc/specs/s/03-design.html").is_file()


def test_accept_and_only_changed_reappear(root, tmp_path):
    # 목적: accept로 승인 저장 → 다음 콘솔에는 미승인·수정요청·내용이 바뀐 task만 카드로(OQ4)
    res = tmp_path / "r.json"
    res.write_text(result({"task.1.1": {"value": "approve"}, "task.1.2": {"value": "revise", "note": "E2E check로 바꿔주세요"}}))
    assert ev(root, "design", "s", "--accept", str(res)).returncode == 0
    saved = json.loads((root / "doc/specs/s/03-design.json").read_text())
    assert saved["tasks"]["1.1"]["status"] == "approve" and saved["tasks"]["1.2"]["note"] == "E2E check로 바꿔주세요"
    assert evidence.design_status(root, "s", "1.1") == "approved"
    assert evidence.design_status(root, "s", "1.2") == "revise"
    ids = {it["id"] for g in evidence.design_console(root, "s")["groups"] for it in g["items"]}
    assert ids == {"task.1.2"}
    md = (root / "doc/specs/s/03-tasks.md")
    md.write_text(md.read_text().replace("수수료는 3%", "수수료는 2.5%"))
    assert evidence.design_status(root, "s", "1.1") == "changed"
    ids = {it["id"] for g in evidence.design_console(root, "s")["groups"] for it in g["items"]}
    assert ids == {"task.1.1", "task.1.2"}


def test_accept_rejects_bad_result(root, tmp_path):
    # 목적: 스키마에 맞지 않는 결과·없는 task는 거부(종료 2)
    bad = tmp_path / "b.json"
    bad.write_text(json.dumps({"decisions": {}}))
    assert ev(root, "design", "s", "--accept", str(bad)).returncode == 2
    bad.write_text(result({"task.9.9": {"value": "approve"}}))
    assert ev(root, "design", "s", "--accept", str(bad)).returncode == 2
