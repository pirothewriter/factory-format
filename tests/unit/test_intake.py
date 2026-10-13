"""intake: 입력 검증 규칙(#5, #5b, 경로 정규화)."""
import json
import pathlib

import pytest
import yaml

from factory_bootstrap import intake
from factory_bootstrap.common import BootstrapError


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "api").mkdir()
    (tmp_path / "web").mkdir()
    return tmp_path


def ans(ws, **kw):
    base = {"name": "Acme Shop", "purpose": "주문 서비스", "targets": [str(ws / "api"), str(ws / "web")],
            "factory_path": str(ws / "acme-factory")}
    base.update(kw)
    return base


def test_existing_factory_path_is_refused(ws):
    # 목적: #5b — 이미 있는 팩토리 경로는 덮어쓰지 않고 거부
    (ws / "acme-factory").mkdir()
    with pytest.raises(BootstrapError, match="이미 존재하는 경로"):
        intake.validate_answers(ans(ws))


def test_factory_inside_target_is_refused(ws):
    # 목적: 팩토리가 대상 레포 안에 생기면 대상 레포를 오염시키므로 거부
    #       (대상의 상위 경로는 반드시 이미 존재하므로 '이미 존재' 규칙이 먼저 막는다)
    with pytest.raises(BootstrapError, match="상위나 하위"):
        intake.validate_answers(ans(ws, factory_path=str(ws / "api" / "inner-factory")))
    with pytest.raises(BootstrapError, match="이미 존재"):
        intake.validate_answers(ans(ws, factory_path=str(ws)))


def test_paths_are_normalized_and_deduplicated(ws, monkeypatch):
    # 목적: ~, 상대경로, 중복 입력이 절대경로 1개로 정리되는지
    monkeypatch.setenv("HOME", str(ws))
    monkeypatch.chdir(ws)
    r = intake.validate_answers(ans(ws, targets=["~/api", "./api", "web"], factory_path="~/f"))
    assert r["targets"] == [str(ws / "api"), str(ws / "web")]
    assert r["factory_path"] == str(ws / "f")


def test_missing_target_and_empty_fields(ws):
    # 목적: 잘못된 입력이 늦은 단계까지 전파되지 않고 intake에서 멈추는지
    with pytest.raises(BootstrapError, match="존재하지 않는"):
        intake.validate_answers(ans(ws, targets=[str(ws / "nope")]))
    with pytest.raises(BootstrapError, match="목적"):
        intake.validate_answers(ans(ws, purpose=" "))


def test_korean_name_requires_explicit_slug(ws):
    # 목적: 한글 이름만으로 slug를 못 만들 때 명시 slug를 요구하는지
    with pytest.raises(BootstrapError, match="slug"):
        intake.validate_answers(ans(ws, name="쇼핑몰"))
    assert intake.validate_answers(ans(ws, name="쇼핑몰", slug="shop"))["slug"] == "shop"


def test_answers_file_relative_to_file_dir(ws, tmp_path, monkeypatch):
    # 목적: answers.yaml의 상대경로는 파일 위치 기준으로 해석되어 E2E가 어디서 실행돼도 동일
    f = ws / "answers.yaml"
    f.write_text(yaml.safe_dump({"name": "acme", "purpose": "p", "targets": ["api"], "factory_path": "out"}))
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    monkeypatch.chdir("/")
    assert intake.main(["--run", "r", "--answers", str(f)]) == 0
    data = json.loads((tmp_path / "work" / "r" / "intake.json").read_text())
    assert data["targets"] == [str(ws / "api")] and data["factory_path"] == str(ws / "out")


def test_interactive_reprompts_on_existing_path(ws, monkeypatch, capsys):
    # 목적: 대화형에서 존재하는 경로를 넣으면 종료하지 않고 안내 후 다시 묻는지
    (ws / "taken").mkdir()
    inputs = iter(["acme", "목적", str(ws / "api"), "", str(ws / "taken"), str(ws / "fresh")])
    monkeypatch.setattr("builtins.input", lambda _="": next(inputs))
    r = intake.interactive()
    assert r["factory_path"] == str(ws / "fresh")
    assert intake.EXISTS_MSG in capsys.readouterr().out


def test_interactive_eof_raises(monkeypatch):
    # 목적: 입력 스트림이 끊기면 무한 대기 대신 명확한 오류
    def eof(_=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", eof)
    with pytest.raises(BootstrapError, match="끊겼"):
        intake.interactive()
