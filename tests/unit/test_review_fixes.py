"""코드 리뷰 지적(#6 #8 #12 #13 #15)의 회귀 테스트."""
import json
import os
import re
import shutil
import subprocess
import time

import pytest

from conftest import ROOT, sample_console
from factory_bootstrap import check, console, decide, render
from factory_bootstrap.common import BootstrapError


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_safe_href_blocks_control_char_javascript(tmp_path):
    # 목적: 앞쪽 제어문자로 정규식을 우회한 javascript: 링크(LLM 출력 경유 XSS)를 막고 정상 링크는 유지(리뷰 #6)
    tpl = (ROOT / "console/console-template.html").read_text()
    fn = re.search(r"function safeHref\(href\) \{.*?\n  \}", tpl, re.S).group(0)
    js = fn + """
const cases = {"\\u0001javascript:alert(1)": false, " javascript:alert(1)": false, "JaVaScRiPt:x": false,
  "data:text/html,x": false, "vbscript:x": false, "https://a.com": true, "http://a": true, "mailto:x@y": true,
  "#sec": true, "./doc/a.md": true, "doc/a.md": true, "java\\tscript:x": false};
const bad = Object.entries(cases).filter(([h, ok]) => safeHref(h) !== ok);
console.log(JSON.stringify(bad));"""
    (tmp_path / "t.js").write_text(js)
    out = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == []


def test_verify_timeout_kills_process_group(tmp_path):
    # 목적: verify 타임아웃 시 셸뿐 아니라 자식(sleep)까지 종료하고 출력이 bytes repr가 아님(리뷰 #8)
    pidfile = tmp_path / "child.pid"
    r = check.run_cmd(f"echo start; sleep 30 & echo $! > {pidfile}; wait", str(tmp_path), timeout=1)
    assert r["code"] == 124 and "start" in r["tail"] and "b'" not in r["tail"]
    pid = int(pidfile.read_text())
    time.sleep(0.3)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_render_rejects_path_escape(tmp_path, factory_sample):
    # 목적: 경로 토큰으로 쓰이는 rule id에 ../ 가 들어가도 staging 밖에 쓰지 않음(리뷰 #12)
    factory_sample["rules"] = [{"id": "../../../../../escape", "title": "x", "body_md": "x"}]
    with pytest.raises(BootstrapError, match="staging 밖"):
        render.render_tree(factory_sample, tmp_path / "s", str(tmp_path / "s"), "r1", analyses={})
    assert not (tmp_path / "escape.md").exists()


def test_factory_schema_rejects_bad_rule_id(factory_sample):
    # 목적: 스키마 단계에서도 rules/skills/gates id 패턴을 강제
    from factory_bootstrap.common import validate
    factory_sample["rules"] = [{"id": "../x", "title": "x", "body_md": "x"}]
    with pytest.raises(BootstrapError):
        validate(factory_sample, "factory")


def test_download_skips_empty_then_picks_completed(tmp_path, monkeypatch):
    # 목적: 빈 placeholder 파일을 먼저 본 뒤 완성 파일이 와도 놓치지 않음(Firefox 방식, 리뷰 #13)
    monkeypatch.setenv("FACTORY_DOWNLOADS_DIR", str(tmp_path))
    since = time.time()
    f = tmp_path / "factory-decisions-r1.json"
    f.write_text("")
    tried = set()
    assert decide.find_download("r1", since, tried) is None  # 크기 0은 건너뜀
    f.write_text(json.dumps({"runId": "r1"}))
    assert decide.find_download("r1", since, tried) == f
    assert decide.find_download("r1", since, tried) is None  # 같은 (경로, mtime, 크기)는 재시도하지 않음


def test_comment_open_in_body_is_guarded(tmp_path):
    # 목적: 본문의 '<!--<script' 가 메인 스크립트를 삼키지 않음(리뷰 #15)
    body = "주석 예시 <!--<script> 와 닫히지 않은 주석"
    page = console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md=body).read_text()
    block = page.split('<script id="body-md" type="text/markdown">')[1].split("</script>")[0]
    assert "<!--" not in block
    d = sample_console()
    d["groups"][0]["items"][0]["q"] = "</script><!--<script>"
    page = console.build(mode="decide", out=tmp_path / "y.html", title="t", data=d).read_text()
    data = page.split('<script id="console-data" type="application/json">')[1].split("</script>")[0]
    assert "<" not in data and json.loads(data)["groups"][0]["items"][0]["q"] == "</script><!--<script>"
