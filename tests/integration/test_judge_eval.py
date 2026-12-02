"""하네스 보강 1.3: 판정자 설정이 바뀌면 eval(evals/judge)을 통과해야 쓴다 — 지문·bin/judge escalate 강제·factory-sync 게이트."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import textwrap

import pytest
import yaml

from conftest import ROOT, sample_analysis
from factory_bootstrap import judge_eval, render

# 가짜 bin/judge: state 파일 이름(state-<질문>-<사례>.json)에서 사례 id를 읽어 정답표(FAKE_ANSWERS)대로 답한다.
# 정답표에 없으면 사례의 expect를 그대로 맞힌다.
FAKE_JUDGE = textwrap.dedent('''\
    import json, os, re, sys
    args = sys.argv[1:]
    state = args[args.index("--state") + 1]
    q, cid = re.match(r".*state-(.+)-([^-]+)\\.json$", state).groups()
    table = json.loads(os.environ.get("FAKE_ANSWERS", "{}"))
    import yaml
    cases = yaml.safe_load(open(os.path.join(os.environ["FACTORY_ROOT"], "evals/judge", q + ".yaml"), encoding="utf-8"))["cases"]
    expect = str(next(c["expect"] for c in cases if c["id"] == cid))
    ans = table.get(cid) or (["escalate", "unclear"] if expect == "escalate" else ["pass", expect])
    assert os.environ.get("FACTORY_JUDGE_EVAL") == "1"
    print(json.dumps({"verdict": ans[0], "answer": ans[1], "p": 0.9}))
''')


@pytest.fixture
def factory(tmp_path, factory_sample):
    root = tmp_path / "f"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={"api": sample_analysis()})
    render.install_runtime(root)
    (root / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    fake = tmp_path / "fake_judge.py"
    fake.write_text(FAKE_JUDGE, encoding="utf-8")
    return root, fake


def cfg_of(root):
    return yaml.safe_load((root / "factory.yaml").read_text())


def edit_cfg(root, fn):
    cfg = cfg_of(root)
    fn(cfg)
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))


def test_render_writes_baseline_matching_runtime_config(factory):
    # 목적: 생성 직후 baseline 지문 = factory.yaml(검증·정규화 후) 지문 — 갓 만든 팩토리에서 judge가 escalate 강제되지 않음
    root, _ = factory
    sys.path.insert(0, str(root / ".factory/lib"))
    from factory_bootstrap.compose import load_and_validate

    cfg, _ = load_and_validate(root / "factory.yaml")
    base = json.loads((root / "evals/judge/baseline.json").read_text())
    assert base["verified_by"] == "bootstrap"
    assert judge_eval.status(root, cfg)[0], (base, judge_eval.fingerprint(root, cfg))
    assert sorted(p.stem for p in (root / "evals/judge").glob("*.yaml")) == sorted(
        p.stem for p in (ROOT / "templates/factory/prompts/judge").glob("*.md"))


def test_fingerprint_sensitivity(factory):
    # 목적: 판정 결과에 영향을 주는 설정만 지문에 들어간다 — 사례 추가·무관한 설정은 지문을 바꾸지 않음
    root, _ = factory
    cfg = cfg_of(root)
    fp = judge_eval.fingerprint(root, cfg)
    c2 = json.loads(json.dumps(cfg))
    c2["models"]["wrappers"]["judge"]["model"] = "other-model"
    assert judge_eval.fingerprint(root, c2) != fp
    c3 = json.loads(json.dumps(cfg))
    c3["judge"]["accept_threshold"] = 0.95
    assert judge_eval.fingerprint(root, c3) != fp
    c4 = json.loads(json.dumps(cfg))
    c4["models"]["roles"]["api-engineer"]["model"] = "opus"
    c4["project"]["purpose"] = "다른 목적"
    assert judge_eval.fingerprint(root, c4) == fp
    with open(root / "evals/judge/scope-drift.yaml", "a", encoding="utf-8") as f:
        f.write('  - {id: s99, expect: "no", state: {request: "x", diff_summary: "x"}}\n')
    assert judge_eval.fingerprint(root, cfg) == fp
    p = root / "prompts/judge/scope-drift.md"
    p.write_text(p.read_text() + "\n추가 문구\n")
    assert judge_eval.fingerprint(root, cfg) != fp


def test_run_gate_confident_wrong_fails(factory, monkeypatch):
    # 목적: 일치율이 높아도 확신 오판(escalate 없이 틀림) 1건이면 실패, escalate로 틀린 것은 확신 오판이 아님
    root, fake = factory
    cfg = cfg_of(root)
    res = judge_eval.run(root, cfg, judge_bin=fake, questions=["scope-drift"])
    assert res["passed"] and res["questions"]["scope-drift"]["rate"] == 1.0
    monkeypatch.setenv("FAKE_ANSWERS", json.dumps({"s01": ["fail", "yes"]}))
    res = judge_eval.run(root, cfg, judge_bin=fake, questions=["scope-drift"])
    assert not res["passed"] and res["questions"]["scope-drift"]["confident_wrong"] == 1
    monkeypatch.setenv("FAKE_ANSWERS", json.dumps({"s01": ["escalate", "unclear"]}))
    res = judge_eval.run(root, cfg, judge_bin=fake, questions=["scope-drift"])
    assert res["passed"] and res["questions"]["scope-drift"]["confident_wrong"] == 0  # 9/10 = 90%
    assert "s01" in judge_eval.report_md(res)


def load_judge(root):
    loader = importlib.machinery.SourceFileLoader("factory_judge_t", str(root / "bin/judge"))
    spec = importlib.util.spec_from_loader("factory_judge_t", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_bin_judge_forces_escalate_when_unverified(factory, monkeypatch):
    # 목적: 지문이 baseline과 다르면 bin/judge는 pass/fail을 escalate로 바꾼다(검증 안 된 판정자는 통과시킬 수 없음)
    root, _ = factory
    monkeypatch.setenv("FACTORY_ROOT", str(root))
    monkeypatch.delenv("FACTORY_JUDGE_EVAL", raising=False)
    j = load_judge(root)
    j._bootstrap_runtime(root)
    calls = []

    def fake_adapter(pconf, model, prompt, spec, timeout):
        calls.append(model)
        return {"answer": "no", "confidence": 0.95, "reasons": ["ok"]}

    for k in list(j.ADAPTERS):
        monkeypatch.setitem(j.ADAPTERS, k, fake_adapter)
    st = root / "state.json"
    st.write_text(json.dumps({"request": "x", "diff_summary": "y"}))
    args = ["--question", "prompts/judge/scope-drift.md", "--state", str(st)]
    assert j.main(args) == 0  # 생성 직후: 그대로 통과
    edit_cfg(root, lambda c: c["judge"].__setitem__("accept_threshold", 0.7))
    assert j.main(args) == 3  # 설정 변경 후 eval 전: escalate 강제
    monkeypatch.setenv("FACTORY_JUDGE_EVAL", "1")
    assert j.main(args) == 0  # eval 실행 중에는 강제하지 않음
    monkeypatch.delenv("FACTORY_JUDGE_EVAL")
    edit_cfg(root, lambda c: c["judge"].__setitem__("eval", {"on_change": "off"}))
    assert j.main(args) == 0


def sync(root, fake, *args, answers=None):
    shutil.copy(ROOT / "templates/factory/bin/factory-sync", root / "bin/factory-sync")
    env = {**os.environ, "FACTORY_ROOT": str(root), "FACTORY_JUDGE_BIN": str(fake),
           "FAKE_ANSWERS": json.dumps(answers or {})}
    return subprocess.run([sys.executable, str(root / "bin/factory-sync"), *args], capture_output=True, text=True, env=env)


def test_factory_sync_gate(factory):
    # 목적: 판정자 설정 변경 → sync가 eval을 돌리고 통과해야 baseline 갱신, 실패면 아무것도 바꾸지 않음, --skip-eval은 기록만
    root, fake = factory
    base0 = json.loads((root / "evals/judge/baseline.json").read_text())
    agent = root / ".claude/agents/api-engineer.md"
    before = agent.read_text()

    def change(c):
        c["judge"]["accept_threshold"] = 0.7
        c["models"]["roles"]["api-engineer"] = {"model": "opus", "effort": "high"}

    edit_cfg(root, change)
    r = sync(root, fake, answers={"s01": ["fail", "yes"]})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "판정자 eval 실패" in r.stderr and agent.read_text() == before
    assert json.loads((root / "evals/judge/baseline.json").read_text()) == base0
    assert list((root / "doc/reports/judge-eval").glob("*.md"))

    r = sync(root, fake, "--skip-eval", answers={"s01": ["fail", "yes"]})
    assert r.returncode == 0 and "--skip-eval" in r.stderr and agent.read_text() != before
    assert json.loads((root / "evals/judge/baseline.json").read_text()) == base0
    runs = "".join(p.read_text() for p in (root / "logs/runs").glob("*.jsonl"))
    assert "judge_eval_skipped" in runs

    r = sync(root, fake)
    assert r.returncode == 0, r.stdout + r.stderr
    base = json.loads((root / "evals/judge/baseline.json").read_text())
    assert base["verified_by"] == "judge-eval" and base["fingerprint"] != base0["fingerprint"]
    assert base["rates"]["scope-drift"] == 1.0
    r = sync(root, fake)
    assert r.returncode == 0 and "변경 없음" in r.stdout and "judge-eval" not in r.stdout
