"""Windows(Git Bash) 대응: venv 경로, bin/* 줄바꿈·shebang, bin/* 의 venv 재실행."""
import pathlib
import re

from factory_bootstrap import check, common, render

BIN = pathlib.Path(__file__).resolve().parents[2] / "templates" / "factory" / "bin"


def test_venv_python_posix(monkeypatch):
    monkeypatch.setattr(common.os, "name", "posix")
    assert common.venv_python(pathlib.PurePosixPath("/v")) == pathlib.PurePosixPath("/v/bin/python")


def test_venv_python_windows(monkeypatch):
    monkeypatch.setattr(common.os, "name", "nt")
    assert common.venv_python(pathlib.PurePosixPath("/v")) == pathlib.PurePosixPath("/v/Scripts/python.exe")


def test_bin_script_crlf_to_lf_keeps_python3_off_windows(tmp_path):
    f = tmp_path / "tool"
    f.write_bytes(b"#!/usr/bin/env python3\r\nprint(1)\r\n")
    render.normalize_bin_script(f, windows=False)
    assert f.read_bytes() == b"#!/usr/bin/env python3\nprint(1)\n"


def test_bin_script_windows_uses_python(tmp_path):
    f = tmp_path / "tool"
    f.write_bytes(b"#!/usr/bin/env python3\r\nprint(1)\r\n")
    render.normalize_bin_script(f, windows=True)
    assert f.read_bytes() == b"#!/usr/bin/env python\nprint(1)\n"


def test_bin_script_windows_leaves_other_shebang(tmp_path):
    f = tmp_path / "tool"
    f.write_bytes(b"#!/bin/sh\necho hi\n")
    render.normalize_bin_script(f, windows=True)
    assert f.read_bytes() == b"#!/bin/sh\necho hi\n"


def test_run_cmd_bash_syntax_and_exit_code(tmp_path):
    """Windows에서 shell=True + executable=bash는 '/c ...' 인자로 깨졌다(127). bash 문법·종료 코드가 그대로 와야 한다."""
    r = check.run_cmd('x=hi; [ -n "$x" ] && echo "$x"; exit 3', str(tmp_path), timeout=30)
    assert r["code"] == 3 and r["tail"] == "hi"


def test_every_bin_reexec_handles_windows():
    """bin/* 마다 venv 재실행이 Windows 경로(Scripts/python.exe)와 execv 대신 자식 실행을 쓴다."""
    for f in sorted(BIN.iterdir()):
        t = f.read_text(encoding="utf-8")
        body = re.search(r"def _reexec_into_factory_venv\(\) -> None:\n(.*?)\n\n\n", t, re.S)
        assert body, f.name
        assert '"Scripts/python.exe" if os.name == "nt"' in body.group(1), f.name
        assert "subprocess.run(" in body.group(1) and '"-X", "utf8"' in body.group(1), f.name
        assert re.search(r"^import subprocess$", t, re.M), f.name


def test_rendered_factory_keeps_bin_lf(tmp_path, factory_sample):
    """생성된 팩토리: bin/* 은 LF로 쓰고, .gitattributes가 checkout 때도 LF를 강제한다(Windows autocrlf 대비)."""
    root = tmp_path / "f"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={})
    assert "bin/* text eol=lf" in (root / ".gitattributes").read_text(encoding="utf-8")
    for f in (root / "bin").iterdir():
        assert b"\r\n" not in f.read_bytes(), f.name
