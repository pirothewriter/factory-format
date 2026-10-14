"""bin/judge: provider 응답 정규화, 임계값, 폴백, pass_on, run-log 기록 (Task 2.9)."""
import importlib.machinery
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import render
from factory_bootstrap.common import validate

BIN = ROOT / "templates" / "factory" / "bin"
PROMPTS = ROOT / "templates" / "factory" / "prompts" / "judge"


def load_judge():
    loader = importlib.machinery.SourceFileLoader("factory_judge", str(BIN / "judge"))
    spec = importlib.util.spec_from_loader("factory_judge", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def judge():
    return load_judge()


@pytest.fixture
def factory(tmp_path, monkeypatch):
    """런타임 사본 + factory.yaml + bin/judge·run-log + prompts를 갖춘 임시 팩토리."""
    root = tmp_path / "factory"
    render.install_runtime(root)
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    (root / "bin").mkdir()
    for name in ("judge", "run-log"):
        shutil.copy2(BIN / name, root / "bin" / name)
    shutil.copytree(PROMPTS, root / "prompts" / "judge")
    (root / "state.json").write_text(json.dumps({"request": "로그인 버튼 색 변경", "diff_summary": "button.css 1줄"}),
                                     encoding="utf-8")
    monkeypatch.setenv("FACTORY_ROOT", str(root))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    return root


def log_lines(root):
    files = list((root / "logs" / "runs").glob("*.jsonl"))
    return [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]


def norm(judge, raw, **kw):
    base = dict(qtype="yesno", options=["yes", "no", "unclear"], pass_on="yes", threshold=0.8,
                provider="claude", model="haiku", latency_ms=12, fallback_used=False, question="q")
    return judge.normalize(raw, **{**base, **kw})


def run(judge, root, *args):
    return judge.main(["--question", str(root / "prompts/judge/task-done.md"), "--state", str(root / "state.json"), *args])


# ---------------------------------------------------------------- 정규화 단위

def test_threshold_boundary(judge):
    # 목적: 임계값 경계에서 0.79는 escalate, 0.8은 수용(pass)인지
    assert norm(judge, {"answer": "yes", "confidence": 0.79, "reasons": []})["verdict"] == "escalate"
    v = norm(judge, {"answer": "yes", "confidence": 0.8, "reasons": ["ok"]})
    assert v["verdict"] == "pass" and v["p"] == 0.8 and v["reasons"] == ["ok"]
    validate(v, "verdict")


def test_unclear_always_escalates(judge):
    # 목적: answer가 unclear면 p가 1.0이어도 escalate인지
    assert norm(judge, {"answer": "unclear", "confidence": 1.0, "reasons": []})["verdict"] == "escalate"
    assert norm(judge, {"answer": "UNCLEAR", "confidence": 0.99, "reasons": []}, qtype="choice",
                options=["a", "b", "unclear"])["verdict"] == "escalate"


def test_yesno_no_is_fail_and_pass_on_no_inverts(judge):
    # 목적: yesno 기본은 no=fail, pass_on:no(scope-drift)면 no=pass·yes=fail로 뒤집히는지
    assert norm(judge, {"answer": "no", "confidence": 0.9, "reasons": []})["verdict"] == "fail"
    assert norm(judge, {"answer": "no", "confidence": 0.9, "reasons": []}, pass_on="no")["verdict"] == "pass"
    assert norm(judge, {"answer": "yes", "confidence": 0.9, "reasons": []}, pass_on="no")["verdict"] == "fail"


def test_choice_and_score_return_answer(judge):
    # 목적: choice는 원래 표기의 선택지, score는 숫자 answer로 pass를 돌려주는지
    v = norm(judge, {"answer": "Bugfix", "confidence": 0.95, "reasons": []}, qtype="choice",
             options=["feature", "bugfix", "unclear"])
    assert (v["verdict"], v["answer"]) == ("pass", "bugfix")
    v = norm(judge, {"answer": "4", "confidence": 0.9, "reasons": []}, qtype="score", options=["1", "2", "3", "4", "5"])
    assert (v["verdict"], v["answer"]) == ("pass", 4)
    validate(v, "verdict")


def test_invalid_answer_is_schema_mismatch(judge):
    # 목적: 선택지 밖 answer·범위 밖 confidence는 폴백 대상(ProviderError)으로 처리되는지
    with pytest.raises(judge.ProviderError):
        norm(judge, {"answer": "maybe", "confidence": 0.9, "reasons": []})
    with pytest.raises(judge.ProviderError):
        norm(judge, {"answer": "yes", "confidence": 1.5, "reasons": []})


def test_front_matter_parsing(judge):
    # 목적: 질문 템플릿 front matter(type/options/pass_on)를 읽고 본문만 남기는지
    meta, body = judge.parse_front_matter((PROMPTS / "scope-drift.md").read_text(encoding="utf-8"))
    assert meta == {"type": "yesno", "pass_on": "no"} and "`diff_summary`" in body and "---" not in body[:3]
    meta, _ = judge.parse_front_matter((PROMPTS / "review-needed.md").read_text(encoding="utf-8"))
    assert meta["options"] == "none,l2,l3,human"


def test_all_templates_have_valid_meta(judge):
    # 목적: 판정 질문 템플릿 6종이 표의 타입·선택지와 일치하는지
    expected = {"intake-type": ("choice", "feature,bugfix,refactor,migration,chore"), "intake-risk": ("choice", "low,medium,high"),
                "task-done": ("yesno", None), "scope-drift": ("yesno", None), "review-needed": ("choice", "none,l2,l3,human"),
                "criteria-coverage": ("yesno", None)}
    for name, (typ, opts) in expected.items():
        meta, body = judge.parse_front_matter((PROMPTS / f"{name}.md").read_text(encoding="utf-8"))
        assert meta["type"] == typ and meta.get("options") == opts and "`" in body


# ---------------------------------------------------------------- provider mock

def test_jev_probability_normalized(judge, factory, monkeypatch, capsys):
    # 목적: openrouter+jev 응답의 확률 필드를 p로 쓰고 choice에 unclear가 자동 추가되는지
    seen = {}

    def fake_post(url, payload, headers, timeout):
        seen.update(url=url, payload=payload, headers=headers)
        return {"choices": [{"message": {"content": json.dumps({"answer": "bugfix", "confidence": 0.5})},
                             "probability": 0.91}]}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    code = judge.main(["--question", "prompts/judge/intake-type.md", "--state", str(factory / "state.json"),
                       "--role", "classify"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["verdict"] == "pass" and out["answer"] == "bugfix" and out["p"] == 0.91
    assert out["provider"] == "openrouter" and out["model"] == "typesafe/jev-latest" and out["fallback_used"] is False
    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer test-key"
    enum = seen["payload"]["response_format"]["json_schema"]["schema"]["properties"]["answer"]["enum"]
    assert enum == ["feature", "bugfix", "refactor", "migration", "chore", "unclear"]
    validate(out, "verdict")


def test_openai_compatible_uses_confidence(judge, factory, monkeypatch, capsys):
    # 목적: jev가 아닌 openai-compatible 모델은 response_format=verdict_llm, confidence→p인지
    seen = {}

    def fake_post(url, payload, headers, timeout):
        seen["payload"] = payload
        return {"choices": [{"message": {"content": json.dumps({"answer": "yes", "confidence": 0.85, "reasons": ["통과"]})}}]}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    code = run(judge, factory, "--provider", "openrouter", "--model", "openai/gpt-x")
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["p"] == 0.85 and out["model"] == "openai/gpt-x" and out["reasons"] == ["통과"]
    assert seen["payload"]["response_format"]["json_schema"]["schema"]["required"] == ["answer", "confidence", "reasons"]


def test_claude_adapter_parses_structured_output(judge, factory, monkeypatch, capsys):
    # 목적: claude 어댑터가 올바른 CLI 인자(--bare 없음)로 호출되고 structured_output을 정규화하는지
    seen = {}

    def fake_run(cmd, stdin, timeout):
        seen.update(cmd=cmd, stdin=stdin)
        body = {"type": "result", "is_error": False,
                "structured_output": {"answer": "no", "confidence": 0.92, "reasons": ["테스트 실패"]}}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(body), "")

    monkeypatch.setattr(judge, "_run", fake_run)
    code = run(judge, factory, "--provider", "claude", "--model", "haiku")
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and out["verdict"] == "fail" and out["provider"] == "claude"
    cmd = seen["cmd"]
    assert cmd[:2] == ["claude", "-p"] and "--bare" not in cmd and cmd[cmd.index("--max-turns") + 1] == "3"
    schema = json.loads(cmd[cmd.index("--json-schema") + 1])
    assert "$schema" not in schema and "$id" not in schema and schema["required"] == ["answer", "confidence", "reasons"]
    assert "`checklist`" in seen["stdin"] and "로그인 버튼" in seen["stdin"]


def test_ollama_adapter(judge, factory, monkeypatch, capsys):
    # 목적: ollama 어댑터가 /api/chat에 format=스키마, stream=false로 요청하고 정규화하는지
    seen = {}

    def fake_post(url, payload, headers, timeout):
        seen.update(url=url, payload=payload)
        return {"message": {"content": json.dumps({"answer": "yes", "confidence": 0.7, "reasons": []})}}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    code = run(judge, factory, "--provider", "ollama")
    out = json.loads(capsys.readouterr().out)
    assert code == 3 and out["verdict"] == "escalate" and out["model"] == "qwen3:8b"
    assert seen["url"] == "http://localhost:11434/api/chat" and seen["payload"]["stream"] is False
    assert seen["payload"]["format"]["required"] == ["answer", "confidence", "reasons"]


def test_fallback_on_primary_failure(judge, factory, monkeypatch, capsys):
    # 목적: 1차(openrouter) 실패 시 fallback(claude/haiku)으로 1회 재시도하고 fallback_used=true인지
    def boom(*a, **k):
        raise judge.ProviderError("HTTP 503")

    monkeypatch.setattr(judge, "_http_post", boom)
    monkeypatch.setitem(judge.ADAPTERS, "claude-code",
                        lambda *a: {"answer": "yes", "confidence": 0.9, "reasons": []})
    code = run(judge, factory)
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["fallback_used"] is True and out["provider"] == "claude" and out["model"] == "haiku"


def test_schema_mismatch_triggers_fallback(judge, factory, monkeypatch, capsys):
    # 목적: 1차 응답이 스키마에 안 맞으면(선택지 밖 answer) fallback으로 넘어가는지
    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible",
                        lambda *a: {"answer": "아마도", "confidence": 0.9, "reasons": []})
    monkeypatch.setitem(judge.ADAPTERS, "claude-code",
                        lambda *a: {"answer": "no", "confidence": 0.9, "reasons": []})
    assert run(judge, factory) == 1
    assert json.loads(capsys.readouterr().out)["fallback_used"] is True


def test_both_fail_exit_4(judge, factory, monkeypatch, capsys):
    # 목적: 1차·fallback 모두 실패하면 종료 코드 4, stdout은 비고 run-log에는 error로 남는지
    def boom(*a, **k):
        raise judge.ProviderError("down")

    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible", boom)
    monkeypatch.setitem(judge.ADAPTERS, "claude-code", boom)
    assert run(judge, factory) == 4
    assert capsys.readouterr().out == ""
    assert log_lines(factory)[-1]["verdict"] == "error"


def test_scope_drift_pass_on_no(judge, factory, monkeypatch, capsys):
    # 목적: scope-drift 템플릿에서 yes(범위 밖 변경 있음)는 fail, no는 pass로 해석되는지
    answer = {"v": "yes"}
    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible",
                        lambda *a: {"answer": answer["v"], "confidence": 0.95, "reasons": []})
    args = ["--question", "prompts/judge/scope-drift.md", "--state", str(factory / "state.json")]
    assert judge.main(args) == 1
    answer["v"] = "no"
    assert judge.main(args) == 0


def test_every_call_logged(judge, factory, monkeypatch, capsys):
    # 목적: 판정 호출마다 run-log에 judge 이벤트가 정확히 1줄씩 기록되는지
    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible",
                        lambda *a: {"answer": "yes", "confidence": 0.81, "reasons": []})
    for _ in range(3):
        run(judge, factory)
    lines = log_lines(factory)
    assert len(lines) == 3 and all(x["event"] == "judge" for x in lines)
    rec = lines[0]
    assert {"ts", "question", "answer", "p", "verdict", "latency_ms", "provider", "model", "fallback_used"} <= rec.keys()
    assert rec["question"] == "task-done" and rec["verdict"] == "pass"


def test_choice_inline_question_adds_unclear(judge, factory, monkeypatch, capsys):
    # 목적: 인라인 질문 + --options에도 unclear가 자동 추가되어 unclear 응답이 escalate되는지
    seen = {}

    def fake(pconf, model, prompt, spec, timeout):
        seen["options"] = spec["options"]
        return {"answer": "unclear", "confidence": 0.99, "reasons": []}

    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible", fake)
    code = judge.main(["--question", "어느 쪽인가요?", "--type", "choice", "--options", "a,b",
                       "--state", str(factory / "state.json")])
    assert code == 3 and seen["options"] == ["a", "b", "unclear"]


def test_usage_errors(judge, factory, tmp_path, capsys):
    # 목적: 타입 누락·choice 선택지 누락·큰 state는 종료 코드 2와 안내 메시지인지
    st = factory / "state.json"
    assert judge.main(["--question", "인라인", "--state", str(st)]) == 2
    assert judge.main(["--question", "인라인", "--type", "choice", "--state", str(st)]) == 2
    big = tmp_path / "big.json"
    big.write_text(json.dumps({"diff": "x" * 120_000}), encoding="utf-8")
    assert judge.main(["--question", "인라인", "--type", "yesno", "--state", str(big)]) == 2
    assert "diff 요약으로 줄여주세요" in capsys.readouterr().err
    assert judge.main(["--question", "인라인", "--type", "bogus", "--state", str(st)]) == 2


def test_cli_subprocess_runs_in_factory(factory, tmp_path):
    # 목적: 팩토리 안에서 실제 실행 파일로 돌 때 provider 오류(키 없음+claude 없음)는 종료 코드 4인지
    import os
    env = {"PATH": str(tmp_path / "nobin"), "FACTORY_ROOT": str(factory), "HOME": str(tmp_path)}
    r = subprocess.run([sys.executable, str(factory / "bin/judge"), "--question", "prompts/judge/task-done.md",
                        "--state", str(factory / "state.json"), "--timeout", "1"],
                       capture_output=True, text=True, env=env, cwd=factory)
    assert r.returncode == 4, r.stderr
    assert "OPENROUTER_API_KEY" in r.stderr and "claude CLI" in r.stderr
    assert log_lines(factory)[-1]["verdict"] == "error"
    assert os.access(BIN / "judge", os.X_OK)


# ---------------------------------------------------------------- TypeSafe 직결 (docs.typesafe.ai/api, 2026-10-13 실측 형식)

def test_typesafe_noul_request_and_verdict(judge, factory, monkeypatch, capsys):
    # 목적: 직결 어댑터가 state·typed 질문(noul)을 /v1/systemone 형식으로 보내고 P(yes)를 판정으로 바꾸는지
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-key")
    sent = {}

    def fake_post(url, payload, headers, timeout):
        sent.update(url=url, payload=payload, headers=headers)
        return {"model": "jev-1.13.0", "answers": {"q": {"type": "choice", "choice": "yes", "confidence": 0.94,
                                                          "probabilities": {"yes": 0.95, "no": 0.04, "unclear": 0.01}}},
                "usage": {"input_tokens": 548}}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    assert run(judge, factory, "--provider", "typesafe", "--model", "jev-latest") == 0
    assert sent["url"] == "https://api.typesafe.ai/v1/systemone"
    assert sent["headers"]["Authorization"] == "Bearer ts-key"
    assert sent["payload"]["model"] == "jev-latest" and sent["payload"]["state"]["request"] == "로그인 버튼 색 변경"
    q = sent["payload"]["questions"]["q"]
    # yes/no는 unclear를 표현할 수 있게 choice로 보낸다(noul은 이진 — 회귀 실측 근거)
    assert q["type"] == "choice" and set(q["criteria"]) == {"yes", "no", "unclear"} and "checklist" in q["instructions"]
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "pass" and out["answer"] == "yes" and out["p"] == 0.94 and out["provider"] == "typesafe"


def test_typesafe_noul_low_prob_is_fail_and_middle_escalates(judge):
    # 목적: P(yes)=0.03 → no(확률 0.97) fail, P(yes)=0.6 → 확신 부족 escalate
    spec = {"type": "yesno", "options": ["yes", "no", "unclear"]}
    raw = judge._typesafe_parse({"type": "noul", "noul": 0.03}, spec)
    assert norm(judge, raw)["verdict"] == "fail"
    raw = judge._typesafe_parse({"type": "noul", "noul": 0.6}, spec)
    assert norm(judge, raw)["verdict"] == "escalate"


def test_typesafe_choice_uses_confidence_and_unclear(judge):
    # 목적: choice는 Jev confidence로 임계값 판정, criteria에 unclear 포함, unclear 선택 시 escalate
    spec = {"type": "choice", "options": ["none", "l2", "l3", "unclear"], "instructions": "리뷰 수준?"}
    q = judge._typesafe_question(spec)
    assert q["type"] == "choice" and set(q["criteria"]) == {"none", "l2", "l3", "unclear"}
    raw = judge._typesafe_parse({"type": "choice", "choice": "l2", "confidence": 0.68,
                                 "probabilities": {"none": 0.23, "l2": 0.76}}, spec)
    assert norm(judge, raw, qtype="choice", options=spec["options"])["verdict"] == "escalate"  # 0.68 < 0.8
    raw = judge._typesafe_parse({"type": "choice", "choice": "unclear", "confidence": 0.99, "probabilities": {}}, spec)
    assert norm(judge, raw, qtype="choice", options=spec["options"])["verdict"] == "escalate"


def test_typesafe_malformed_answer_falls_back(judge, factory, monkeypatch, capsys):
    # 목적: 직결 응답 형식이 어긋나면 provider 오류로 보고 fallback(claude)으로 재시도
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-key")
    cfg = yaml.safe_load((factory / "factory.yaml").read_text())
    cfg["models"]["wrappers"]["judge"] = {"provider": "typesafe", "model": "jev-latest",
                                          "fallback": {"provider": "claude", "model": "haiku"}}
    (factory / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    monkeypatch.setattr(judge, "_http_post", lambda *a: {"answers": {}})
    monkeypatch.setitem(judge.ADAPTERS, "claude-code", lambda *a: {"answer": "yes", "confidence": 0.9, "reasons": []})
    assert run(judge, factory) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["fallback_used"] is True and out["provider"] == "claude"


# ---------------------------------------------------------------- 어댑터 직접 호출 (Task 3.4)

def test_openai_compatible_adapter_custom_base_url(judge, monkeypatch):
    # 목적: openrouter 외 openai-compatible(base_url 지정, key_env 없음)도 /chat/completions에 response_format json_schema로 요청하는지
    seen = {}

    def fake_post(url, payload, headers, timeout):
        seen.update(url=url, payload=payload, headers=headers, timeout=timeout)
        return {"choices": [{"message": {"content": "```json\n{\"answer\": \"no\", \"confidence\": 0.9, \"reasons\": [\"x\"]}\n```"}}]}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    schema = {"type": "object", "required": ["answer", "confidence", "reasons"]}
    raw = judge.call_openai({"kind": "openai-compatible", "base_url": "http://llm.local/v1/"}, "local-model", "질문",
                            {"type": "yesno", "options": judge.YESNO, "schema": schema}, 7)
    assert raw == {"answer": "no", "confidence": 0.9, "reasons": ["x"]}
    assert seen["url"] == "http://llm.local/v1/chat/completions" and seen["headers"] == {} and seen["timeout"] == 7
    rf = seen["payload"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["schema"] is schema and rf["json_schema"]["strict"] is True
    assert seen["payload"]["messages"] == [{"role": "user", "content": "질문"}] and seen["payload"]["temperature"] == 0
    v = norm(judge, raw, provider="local", model="local-model")
    assert v["verdict"] == "fail" and v["p"] == 0.9


def test_openai_compatible_adapter_errors(judge, monkeypatch):
    # 목적: base_url 누락·key_env 미설정·choices 없는 응답은 ProviderError(폴백 대상)인지
    spec = {"type": "yesno", "options": judge.YESNO, "schema": {}}
    with pytest.raises(judge.ProviderError):
        judge.call_openai({}, "m", "q", spec, 5)
    monkeypatch.delenv("NOPE_KEY", raising=False)
    with pytest.raises(judge.ProviderError):
        judge.call_openai({"base_url": "http://x", "key_env": "NOPE_KEY"}, "m", "q", spec, 5)
    monkeypatch.setattr(judge, "_http_post", lambda *a, **k: {"error": "bad"})
    with pytest.raises(judge.ProviderError):
        judge.call_openai({"base_url": "http://x"}, "m", "q", spec, 5)


def test_ollama_adapter_direct(judge, monkeypatch):
    # 목적: ollama 어댑터가 기본 base_url의 /api/chat에 format·stream:false·temperature 0으로 요청하고, message.content가 없으면 ProviderError인지
    seen = {}

    def fake_post(url, payload, headers, timeout):
        seen.update(url=url, payload=payload, headers=headers)
        return {"message": {"role": "assistant", "content": json.dumps({"answer": "yes", "confidence": 0.95, "reasons": []})}}

    monkeypatch.setattr(judge, "_http_post", fake_post)
    schema = {"type": "object"}
    raw = judge.call_ollama({}, "llama3", "질문", {"schema": schema}, 3)
    assert seen["url"] == "http://localhost:11434/api/chat" and seen["headers"] == {}
    p = seen["payload"]
    assert p["model"] == "llama3" and p["stream"] is False and p["format"] is schema and p["options"] == {"temperature": 0}
    assert norm(judge, raw, provider="ollama", model="llama3")["verdict"] == "pass"
    monkeypatch.setattr(judge, "_http_post", lambda *a, **k: {"done": True})
    with pytest.raises(judge.ProviderError):
        judge.call_ollama({"base_url": "http://h:1"}, "m", "q", {"schema": schema}, 3)


def test_judge_routes_send_question_to_llm(judge, factory, monkeypatch, capsys):
    # 목적: judge.routes에 지정된 질문(review-needed)은 기본 provider(Jev) 대신 라우팅된 LLM으로 판정
    cfg = yaml.safe_load((factory / "factory.yaml").read_text())
    cfg["judge"]["routes"] = {"review-needed": {"provider": "claude", "model": "haiku"}}
    (factory / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True))
    called = []
    monkeypatch.setitem(judge.ADAPTERS, "claude-code", lambda p, m, *a: called.append(m) or {"answer": "l2", "confidence": 0.9, "reasons": []})
    monkeypatch.setitem(judge.ADAPTERS, "openai-compatible", lambda *a: pytest.fail("Jev로 가면 안 됨"))
    code = judge.main(["--question", "prompts/judge/review-needed.md", "--state", str(factory / "state.json")])
    assert code == 0 and called == ["haiku"] and json.loads(capsys.readouterr().out)["provider"] == "claude"


def test_criteria_coverage_template_and_typesafe_shape(judge):
    # 목적: criteria-coverage(Task 2.6)는 yes가 pass인 yesno이고, state 키 4종과 unclear 기준을 본문에 명시하며
    #       TypeSafe로는 yes/no/unclear choice로 보낸다(noul은 '판단 불가'를 표현 못 함)
    meta, body = judge.parse_front_matter((PROMPTS / "criteria-coverage.md").read_text(encoding="utf-8"))
    assert meta == {"type": "yesno", "pass_on": "yes"}
    for key in ("`criteria`", "`checks`", "`test_names`", "`diff_summary`", "`unclear`"):
        assert key in body
    q = judge._typesafe_question({"type": "yesno", "instructions": body, "options": []})
    assert q["type"] == "choice" and set(q["criteria"]) == {"yes", "no", "unclear"}


def test_task_done_limited_to_na_checks(judge):
    # 목적: task-done은 Check가 n/a인 task 전용임을 front matter 주석으로 명시하고(D6), 모델에 보내는 본문에는 넣지 않음
    #       (본문에 넣었을 때 회귀 실측 Jev 92%→75%로 떨어짐)
    text = (PROMPTS / "task-done.md").read_text(encoding="utf-8")
    meta, body = judge.parse_front_matter(text)
    head = text[: text.index(body[:20])]
    assert "n/a" in head and "bin/evidence check" in head
    assert "bin/evidence" not in body and meta == {"type": "yesno", "pass_on": "yes"}



def test_criteria_coverage_routed_to_haiku_by_measurement():
    # 목적: OQ5 기준(Jev 85% 미만이면 Haiku)에 따라 criteria-coverage가 Haiku로 라우팅됨(2026-10-15 실측 Jev 75~88%)
    from factory_bootstrap import compose
    r = compose.JUDGE_ROUTES["criteria-coverage"]
    assert (r["provider"], r["model"]) == ("claude", "haiku") and "Jev" in r["reason"]
