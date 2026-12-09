"""preflight: 필수 도구 확인과 선택 도구 감지."""
import json
import shutil

import pytest

from factory_bootstrap import preflight
from factory_bootstrap.common import BootstrapError


def test_parse_version():
    # 목적: `claude --version` 출력 형식이 바뀌어도 숫자 3개만 뽑아 비교할 수 있는지
    assert preflight.parse_version("2.1.293 (Claude Code)") == (2, 1, 293)
    assert preflight.parse_version("jq-1.7.1-apple") == (1, 7, 1)
    assert preflight.parse_version("garbage") is None


def test_missing_required_tools_reported_together(monkeypatch):
    # 목적: 필수 도구가 여러 개 없을 때 한 번에 모두 안내해 재시도 왕복을 줄이는지
    real = shutil.which
    monkeypatch.setattr(preflight.shutil, "which", lambda t: None if t in ("jq", "git", "claude") else real(t))
    with pytest.raises(BootstrapError) as e:
        preflight.check_required()
    msg = str(e.value)
    assert "jq" in msg and "git" in msg and "claude" in msg.lower()


def test_old_claude_or_missing_flags(monkeypatch):
    # 목적: 버전이 낮거나 헤드리스 플래그가 없는 CLI를 미리 걸러 분석 단계에서 깨지지 않게
    class R:
        def __init__(self, out):
            self.stdout, self.stderr, self.returncode = out, "", 0

    def fake_run(cmd, timeout=15):
        return R("2.0.1 (Claude Code)") if cmd[-1] == "--version" else R("--model --tools")

    monkeypatch.setattr(preflight.shutil, "which", lambda t: "/bin/" + t)
    monkeypatch.setattr(preflight, "_run", fake_run)
    ver, problems = preflight.check_claude()
    assert ver == "2.0.1"
    assert any("최소" in p for p in problems)
    assert any("--json-schema" in p for p in problems)


def test_env_json_never_contains_key_value(tmp_path, monkeypatch):
    # 목적: API 키 값이 .work/env.json(디스크)에 남지 않는지 — 존재 여부(bool)만 기록
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-value")  # 더 이상 읽지 않지만 어디에도 남지 않아야 한다
    monkeypatch.setenv("FACTORY_SKIP_CLAUDE_CHECK", "1")
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path))
    assert preflight.main(["--run", "r1"]) == 0
    raw = (tmp_path / "r1" / "env.json").read_text()
    assert "sk-or-secret-value" not in raw
    assert "openrouter_key" not in json.loads(raw)["tools"]


def test_warnings_for_missing_optional_tools():
    # 목적: 선택 도구가 없을 때 실패가 아니라 기본값 변경 안내만 하는지
    w = preflight.warnings({"gh_authed": False, "codex": False})
    assert len(w) == 2 and any("codex" in x for x in w)
