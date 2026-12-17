"""console: 결정 콘솔/문서 HTML 빌더의 무결성 검증과 출력."""
import json
import re
import shutil
import subprocess

import pytest

from conftest import ROOT, sample_console
from factory_bootstrap import console
from factory_bootstrap.common import BootstrapError


def data_block(page, id_):
    raw = re.search(rf'<script id="{id_}" type="[^"]+">(.*?)</script>', page, re.S).group(1)
    return raw.replace("<\\/script", "</script").replace("<\\/SCRIPT", "</SCRIPT")


def test_decide_mode_embeds_data_and_body(tmp_path):
    # 목적: 결정 데이터와 본문이 각자 블록에 정확히 들어가 브라우저에서 복원 가능한지
    out = console.build(mode="decide", out=tmp_path / "d.html", title="결정", body_md="# 제목\n\n본문",
                        data=sample_console())
    page = out.read_text()
    assert json.loads(data_block(page, "console-data"))["runId"] == "20261013-ab12"
    assert data_block(page, "body-md") == "# 제목\n\n본문"
    assert "<title>결정</title>" in page


def test_schema_error_writes_nothing(tmp_path):
    # 목적: 잘못된 결정 데이터는 빈 페이지를 만들지 않고 쓰기 자체를 거부(과거 '빈 화면' 사고 방지)
    bad = sample_console()
    bad["groups"][0]["items"][0]["type"] = "ranked"
    out = tmp_path / "d.html"
    with pytest.raises(BootstrapError, match="스키마"):
        console.build(mode="decide", out=out, title="t", data=bad)
    assert not out.exists()


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d["groups"][0]["items"][0]["options"].append({"label": "low"}), "label 중복"),
    (lambda d: d["groups"][0]["items"].append(dict(d["groups"][0]["items"][0])), "id 중복"),
    (lambda d: [o.update(recommended=True) for o in d["groups"][0]["items"][0]["options"]], "추천이 2개"),
    (lambda d: d["groups"][0]["items"][0].update(decided="medium"), "decided"),
])
def test_semantic_checks(tmp_path, mutate, msg):
    # 목적: 스키마로 못 잡는 의미 오류(중복 label/id, 택1 추천 2개, 없는 decided)를 거부
    d = sample_console()
    mutate(d)
    with pytest.raises(BootstrapError, match=msg):
        console.build(mode="decide", out=tmp_path / "x.html", title="t", data=d)


def test_script_close_tag_in_body_is_guarded(tmp_path):
    # 목적: 본문에 </script>가 있어도 페이지가 깨지지 않고 원문이 복원되는지
    body = "코드 예: `</script>` 와 </SCRIPT> 태그"
    page = console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md=body).read_text()
    head = page.split('<script id="body-md"')[1].split("</script>")[0]
    assert "</script" not in head.lower()
    assert data_block(page, "body-md") == body


def test_doc_mode_has_no_data_and_needs_body(tmp_path):
    # 목적: doc 모드는 결정 데이터 없이(null) 본문만, 본문이 비면 거부
    page = console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md="# a\n## b",
                         data=sample_console()).read_text()
    assert data_block(page, "console-data") == "null"
    with pytest.raises(BootstrapError, match="본문"):
        console.build(mode="doc", out=tmp_path / "y.html", title="t", body_md="  ")


def test_no_external_requests(tmp_path):
    # 목적: 오프라인에서도 동작해야 하므로 외부 스크립트/스타일 로드가 없는지
    page = console.build(mode="decide", out=tmp_path / "x.html", title="t", data=sample_console()).read_text()
    assert not re.search(r'<script[^>]+src=|<link[^>]+href="https?:', page)
    assert "cdn." not in page


def test_marker_in_body_not_resubstituted(tmp_path):
    # 목적: 본문에 템플릿 마커 문자열이 있어도 데이터가 오염되지 않음
    body = "마커 /*__DATA__*/ 와 __TITLE__ 설명"
    page = console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md=body).read_text()
    assert data_block(page, "body-md") == body


def test_cli(tmp_path, capsys):
    # 목적: CLI 진입점이 파일 입력으로 동작(bin/console, decide 단계 재사용 경로)
    (tmp_path / "d.json").write_text(json.dumps(sample_console()))
    (tmp_path / "b.md").write_text("# 문서 제목\n본문")
    assert console.main(["--mode", "decide", "--data", str(tmp_path / "d.json"), "--body", str(tmp_path / "b.md"),
                         "--out", str(tmp_path / "o.html")]) == 0
    assert "<title>부트스트랩 결정</title>" in (tmp_path / "o.html").read_text()


def test_literal_script_tag_in_body_does_not_break_syntax_check(tmp_path):
    # 목적: 본문에 '<script>' 글자가 있어도 데이터 블록을 실행 스크립트로 오인하지 않음(실제 03-tasks.md 회귀)
    body = "설명: `<script id=\"x\">` 블록과 <script> 태그, `npm test` 형태"
    console.build(mode="doc", out=tmp_path / "x.html", title="t", body_md=body)


def test_actions_hide_buttons(tmp_path):
    # 목적: 부트스트랩 콘솔(터미널 회수)에서는 '프롬프트로 복사'를 숨길 수 있어야 함(사용자 혼동 방지)
    d = sample_console()
    d["actions"] = ["json", "download"]
    page = console.build(mode="decide", out=tmp_path / "x.html", title="t", data=d).read_text()
    assert json.loads(data_block(page, "console-data"))["actions"] == ["json", "download"]
    d["actions"] = ["bogus"]
    with pytest.raises(BootstrapError):
        console.build(mode="decide", out=tmp_path / "y.html", title="t", data=d)


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_mini_markdown_meta_tiles_table_recovery_and_br(tmp_path):
    # 목적: 가독성 개편(skill-atlas 스타일) — 연속 `**키:** 값` 줄은 한 문단으로 붙지 않고 메타 타일,
    #       셀 안 백틱 짝이 안 맞아도 표 칸이 뭉치지 않음, 표 셀의 <br> 은 줄바꿈(그 밖의 태그는 이스케이프)
    tpl = (ROOT / "console/console-template.html").read_text(encoding="utf-8")
    start, end = tpl.index("  const esc = "), tpl.index("  window.miniMarkdown = miniMarkdown;")
    js = tpl[start:end] + r"""
const out = {
  meta: miniMarkdown("**Status:** ⏳ pending\n**Unit:** api\n**Priority:** high"),
  single: miniMarkdown("**Status:** pending"),
  table: miniMarkdown("| a | b | c |\n|---|---|---|\n| `x | y | z |"),
  br: miniMarkdown("| a |\n|---|\n| p<br>q<script>x</script> |"),
};
console.log(JSON.stringify(out));"""
    (tmp_path / "t.js").write_text(js, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["meta"].count('class="kv') == 3 and 'data-k="Status"' in out["meta"] and "<p>" not in out["meta"]
    assert out["single"].startswith("<p>")
    assert out["table"].count("<td>") == 3
    assert "p<br>q" in out["br"] and "<script>" not in out["br"]
