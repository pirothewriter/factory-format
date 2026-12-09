"""Task 3.3: 교훈 고정 — feedback-resolve 마지막 단계, doc/lessons.md, run-log lesson 이벤트, 증거·PR 표시."""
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


def test_feedback_resolve_has_lesson_step(tmp_path, factory_sample):
    # 목적: feedback-resolve가 재발 조건 → 테스트 > rule > hook 우선순위, hook은 제안만(🚧), 불가 시 doc/lessons.md
    out = rendered(tmp_path, factory_sample)
    s = (out / ".claude/skills/feedback-resolve/SKILL.md").read_text()
    step = s[s.index("교훈 고정"):]
    assert step.index("회귀 테스트") < step.index("rule") < step.index("hook")
    assert "🚧" in step and "doc/lessons.md" in step and "bin/run-log lesson" in step and "반드시" in step
    assert (out / "doc/lessons.md").is_file() and check.find_placeholders(out) == []


def test_lessons_optional_mode(tmp_path, factory_sample):
    # 목적: verification.lessons=optional이면 의무가 아니라 권장으로 지시
    cfg = copy.deepcopy(factory_sample)
    cfg["verification"]["lessons"] = "optional"
    s = (rendered(tmp_path, cfg) / ".claude/skills/feedback-resolve/SKILL.md").read_text()
    step = s[s.index("교훈 고정"):]
    assert "권장" in step and "반드시" not in step[:400]


def test_run_log_lesson_and_render(tmp_path):
    # 목적: run-log가 lesson 이벤트를 받고, 05-evidence·PR 요약이 그 교훈을 보여줌
    root = tmp_path / "f"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for n in ("evidence", "run-log", "console"):
        (root / "bin" / n).write_bytes((ROOT / "templates/factory/bin" / n).read_bytes())
    (root / "factory.yaml").write_text((SAMPLES / "factory.yaml").read_text())
    r = subprocess.run([sys.executable, str(root / "bin/run-log"), "lesson",
                        json.dumps({"slug": "cart", "kind": "test", "ref": "tests/cart.test.ts › rejects negative",
                                    "condition": "음수 금액이 합계에 들어가면 재발"})],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    assert r.returncode == 0, r.stderr
    evidence.render(root, "cart")
    md = (root / "doc/specs/cart/05-evidence.md").read_text()
    assert "rejects negative" in md and "음수 금액이 합계에" in md
    assert "**고정된 교훈:** 1건" in evidence.pr_body(root, "cart")


def test_lesson_order_static_before_rule_and_kind_validated(tmp_path, factory_sample):
    # 목적: 고정 순서 테스트 > 정적 규칙 > rule > hook(개편 5.1), run-log는 알 수 없는 lesson kind를 거부
    s = (rendered(tmp_path, factory_sample) / ".claude/skills/feedback-resolve/SKILL.md").read_text()
    step = s[s.index("교훈 고정"):]
    assert step.index("회귀 테스트") < step.index("정적 규칙(static)") < step.index("**rule**") < step.index("**hook**")
    assert "test|static|rule|hook|note" in step and "어떻게 고치는지" in step
    root = tmp_path / "g"
    (root / "bin").mkdir(parents=True)
    (root / "bin/run-log").write_bytes((ROOT / "templates/factory/bin/run-log").read_bytes())
    run = lambda k: subprocess.run([sys.executable, str(root / "bin/run-log"), "lesson",  # noqa: E731
                                    json.dumps({"slug": "s", "kind": k, "ref": "r", "condition": "c"})],
                                   capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    assert run("static").returncode == 0
    bad = run("lint")
    assert bad.returncode == 2 and "정적 규칙" in bad.stderr
