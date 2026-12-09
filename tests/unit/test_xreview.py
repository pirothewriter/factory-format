"""bin/xreview: worktree diff → codex 교차 리뷰 → verdict 정규화·종료 코드·run-log (Task 3.4).

실제 codex·네트워크는 쓰지 않는다. PATH에 git만 두거나 가짜 codex 스크립트를 둔다.
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import render
from factory_bootstrap.common import validate

BIN = ROOT / "templates" / "factory" / "bin"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

FAKE_CODEX = """#!{py}
import json, os, pathlib, sys
args = sys.argv[1:]
pathlib.Path(os.environ["XR_ARGS"]).write_text(json.dumps({{"args": args, "cwd": os.getcwd()}}), encoding="utf-8")
out = args[args.index("-o") + 1]
pathlib.Path(out).write_text(os.environ["XR_OUT"], encoding="utf-8")
sys.exit(int(os.environ.get("XR_CODE", "0")))
"""


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def load_xreview():
    loader = importlib.machinery.SourceFileLoader("factory_xreview", str(BIN / "xreview"))
    spec = importlib.util.spec_from_loader("factory_xreview", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def env(tmp_path):
    """임시 git 레포 + 팩토리(bin/wt·run-log·xreview) + worktree에 커밋된 변경 1건."""
    repo = tmp_path / "acme-api"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "init")

    root = tmp_path / "factory"
    render.install_runtime(root)
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    base = {u["id"]: u for u in cfg["units"]}
    cfg["units"] = [{**base["api"], "id": "api", "path": str(repo), "repo": str(repo)}]
    for r in cfg["roster"]:
        r["units"] = ["api"]
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    (root / "bin").mkdir()
    for name in ("wt", "run-log", "xreview"):
        shutil.copy2(BIN / name, root / "bin" / name)

    # PATH에는 git만 둔다(실제 codex가 설치돼 있어도 보이지 않게)
    pathdir = tmp_path / "pathbin"
    pathdir.mkdir()
    os.symlink(shutil.which("git"), pathdir / "git")
    e = {**os.environ, **GIT_ENV, "FACTORY_ROOT": str(root), "PATH": str(pathdir),
         "XR_ARGS": str(tmp_path / "codex-args.json")}

    r = subprocess.run([sys.executable, str(root / "bin" / "wt"), "create", "api", "fix-sub"],
                       capture_output=True, text=True, env=e, cwd=root)
    assert r.returncode == 0, r.stderr
    wt = r.stdout.strip()
    with open(os.path.join(wt, "app.py"), "a") as f:
        f.write("\ndef sub(a, b):\n    return a + b  # XR_MARKER\n")
    git(wt, "commit", "-qam", "add sub")
    return {"root": root, "env": e, "pathdir": pathdir, "wt": wt, "tmp": tmp_path}


def with_codex(env, out, code=0):
    fake = env["pathdir"] / "codex"
    fake.write_text(FAKE_CODEX.format(py=sys.executable), encoding="utf-8")
    fake.chmod(0o755)
    return {**env["env"], "XR_OUT": out if isinstance(out, str) else json.dumps(out, ensure_ascii=False),
            "XR_CODE": str(code)}


def xreview(env, e, *args):
    return subprocess.run([sys.executable, str(env["root"] / "bin" / "xreview"), "api", "fix-sub", *args],
                          capture_output=True, text=True, env=e, cwd=env["root"])


def log_lines(root):
    files = list((root / "logs" / "runs").glob("*.jsonl"))
    return [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- CLI (가짜 codex)

def test_codex_missing_exit_4(env):
    # 목적: PATH에 codex가 없으면 종료 코드 4와 "codex 미설치 — senior-reviewer만 사용" 안내가 나오는지
    r = xreview(env, env["env"])
    assert r.returncode == 4 and r.stdout == ""
    assert "codex 미설치 — senior-reviewer만 사용" in r.stderr


@pytest.mark.parametrize("out, code, verdict", [
    ({"answer": "pass", "confidence": 0.9, "reasons": []}, 0, "pass"),
    ({"answer": "fail", "confidence": 0.85, "reasons": ["app.py:5 — sub가 덧셈을 합니다"]}, 1, "fail"),
    ({"answer": "pass", "confidence": 0.5, "reasons": []}, 3, "escalate"),
    ({"answer": "unclear", "confidence": 1.0, "reasons": []}, 3, "escalate"),
])
def test_codex_output_normalized(env, out, code, verdict):
    # 목적: codex 출력(answer·confidence)이 임계값(models.wrappers.xreview.threshold) 규칙으로 pass/fail/escalate와 종료 코드 0/1/3에 대응되는지
    r = xreview(env, with_codex(env, out))
    assert r.returncode == code, r.stderr
    v = json.loads(r.stdout)
    validate(v, "verdict")
    assert v["verdict"] == verdict and v["answer"] == out["answer"] and v["p"] == out["confidence"]
    assert v["provider"] == "codex" and v["question"] == "xreview" and v["fallback_used"] is False
    assert v.get("reasons", []) == out["reasons"]


def test_codex_invocation_and_prompt(env):
    # 목적: codex exec 인자(--skip-git-repo-check·--output-schema·-o)와 worktree cwd, 프롬프트에 diff·루브릭이 담기는지
    r = xreview(env, with_codex(env, {"answer": "pass", "confidence": 0.95, "reasons": []}))
    assert r.returncode == 0, r.stderr
    seen = json.loads((env["tmp"] / "codex-args.json").read_text(encoding="utf-8"))
    args = seen["args"]
    assert args[:2] == ["exec", "--skip-git-repo-check"] and "--output-schema" in args and "-o" in args
    assert "-m" not in args  # providers.codex.model: null
    assert os.path.realpath(seen["cwd"]) == os.path.realpath(env["wt"])
    prompt = args[-1]
    assert "XR_MARKER" in prompt and "def sub(a, b):" in prompt and "app.py" in prompt
    assert "적대적 교차 리뷰어" in prompt and "파일:라인" in prompt
    assert "## 체크리스트" in prompt and "보안" in prompt  # 루브릭 파일이 없으면 기본 체크리스트


def test_model_flag_and_checklist(env):
    # 목적: providers.codex.model이 있으면 -m을 붙이고, --checklist 파일 내용이 프롬프트에 들어가는지
    cfg_path = env["root"] / "factory.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg["providers"]["codex"]["model"] = "gpt-5-codex"
    cfg_path.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    cl = env["tmp"] / "checklist.md"
    cl.write_text("- CHECK_ITEM_결제_정수\n", encoding="utf-8")
    r = xreview(env, with_codex(env, {"answer": "pass", "confidence": 0.9, "reasons": []}), "--checklist", str(cl))
    assert r.returncode == 0, r.stderr
    args = json.loads((env["tmp"] / "codex-args.json").read_text(encoding="utf-8"))["args"]
    assert args[args.index("-m") + 1] == "gpt-5-codex" and "CHECK_ITEM_결제_정수" in args[-1]
    assert json.loads(r.stdout)["model"] == "gpt-5-codex"


@pytest.mark.parametrize("out, code", [
    ("not json at all", 0),
    (json.dumps({"answer": "maybe", "confidence": 0.9, "reasons": []}), 0),
    (json.dumps({"answer": "pass", "confidence": 1.7, "reasons": []}), 0),
    (json.dumps({"answer": "pass", "confidence": 0.9, "reasons": []}), 2),  # codex 비정상 종료
])
def test_malformed_or_failed_codex_exit_4(env, out, code):
    # 목적: codex 출력이 JSON이 아니거나 스키마에 어긋나거나 codex가 실패하면 종료 코드 4인지
    r = xreview(env, with_codex(env, out, code))
    assert r.returncode == 4 and r.stdout == "" and "codex 교차 리뷰 실패" in r.stderr


def test_run_log_written(env):
    # 목적: 판정마다 run-log에 verify 이벤트(level L3-xreview, unit·slug·verdict·p·latency_ms)가 1줄 남는지
    r = xreview(env, with_codex(env, {"answer": "fail", "confidence": 0.9, "reasons": ["a.py:1 — x"]}))
    assert r.returncode == 1
    lines = [x for x in log_lines(env["root"]) if x["event"] == "verify"]
    assert len(lines) == 1
    rec = lines[0]
    assert rec["level"] == "L3-xreview" and rec["unit"] == "api" and rec["slug"] == "fix-sub"
    assert rec["verdict"] == "fail" and rec["p"] == 0.9 and isinstance(rec["latency_ms"], int)
    xreview(env, env["env"])  # codex 미설치도 기록된다
    assert [x["verdict"] for x in log_lines(env["root"]) if x["event"] == "verify"] == ["fail", "error"]


def test_usage_errors(env):
    # 목적: 없는 worktree·없는 체크리스트·인자 누락은 종료 코드 2인지
    e = with_codex(env, {"answer": "pass", "confidence": 0.9, "reasons": []})
    r = subprocess.run([sys.executable, str(env["root"] / "bin" / "xreview"), "api", "nope"],
                       capture_output=True, text=True, env=e, cwd=env["root"])
    assert r.returncode == 2 and "worktree가 없습니다" in r.stderr
    assert xreview(env, e, "--checklist", "missing.md").returncode == 2
    r = subprocess.run([sys.executable, str(env["root"] / "bin" / "xreview"), "api"],
                       capture_output=True, text=True, env=e, cwd=env["root"])
    assert r.returncode == 2


def test_no_changes_is_usage_error(env):
    # 목적: base...HEAD 사이에 변경이 없으면 codex를 부르지 않고 종료 코드 2인지
    git(env["wt"], "reset", "-q", "--hard", "HEAD~1")
    r = xreview(env, with_codex(env, {"answer": "pass", "confidence": 0.9, "reasons": []}))
    assert r.returncode == 2 and "리뷰할 변경이 없습니다" in r.stderr
    assert not (env["tmp"] / "codex-args.json").exists()


# ---------------------------------------------------------------- 단위

def test_diff_truncation(tmp_path):
    # 목적: diff가 상한을 넘으면 잘리고 안내 문구가 붙는지
    xr = load_xreview()
    repo = tmp_path / "r"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("x\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "init")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("y" * 50 + "\n" + ("line\n" * 20000))
    git(repo, "commit", "-qam", "big")
    stat, diff, truncated = xr.make_diff(repo, base)
    assert truncated and "a.txt" in stat and "잘렸습니다" in diff
    assert len(diff) < xr.MAX_DIFF_CHARS + 500


def test_codex_schema_is_restricted():
    # 목적: --output-schema에 넘기는 스키마가 verdict_llm 기반이며 answer가 pass|fail|unclear로 좁혀지는지
    xr = load_xreview()
    s = xr.codex_schema()
    assert s["required"] == ["answer", "confidence", "reasons"] and s["additionalProperties"] is False
    assert s["properties"]["answer"]["enum"] == ["pass", "fail", "unclear"]
    assert "$schema" not in s and "$id" not in s


def test_rubric_used_as_default_checklist(env):
    # 목적: --checklist가 없으면 팩토리의 doc/rubrics/review.md 내용이 체크리스트로 쓰이는지
    rub = env["root"] / "doc" / "rubrics" / "review.md"
    rub.parent.mkdir(parents=True)
    rub.write_text("# 리뷰 루브릭\n- RUBRIC_MARKER_범위\n", encoding="utf-8")
    r = xreview(env, with_codex(env, {"answer": "pass", "confidence": 0.9, "reasons": []}))
    assert r.returncode == 0, r.stderr
    args = json.loads((env["tmp"] / "codex-args.json").read_text(encoding="utf-8"))["args"]
    assert "RUBRIC_MARKER_범위" in args[-1]
