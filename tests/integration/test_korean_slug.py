"""spec 디렉토리 이름 규칙: <intake 연월일>-<한글 요약> (예: 20261016-채팅-스크롤-버그-수정)."""
import re
import unicodedata

import pytest

from conftest import ROOT, sample_analysis
from factory_bootstrap import evidence, render
from factory_bootstrap.common import BootstrapError
from test_wt import git, make_factory, make_repo, tool

SLUG = "20261016-채팅-스크롤-버그-수정"


@pytest.fixture
def single(tmp_path):
    repo = make_repo(tmp_path / "acme-api")
    return make_factory(tmp_path, [("api", repo, repo)]), repo


def test_wt_accepts_korean_slug(single):
    # 목적: 한글 slug로 worktree·브랜치(factory/<slug>)를 만들고 다시 찾을 수 있음
    root, repo = single
    r = tool(root, "wt", "create", "api", SLUG)
    assert r.returncode == 0, r.stderr
    wt = root / ".worktrees" / "acme-api" / SLUG
    assert git(wt, "rev-parse", "--abbrev-ref", "HEAD") == f"factory/{SLUG}"
    assert tool(root, "wt", "path", "api", SLUG).stdout.strip() == str(wt)


def test_wt_nfd_input_resolves_same_worktree(single):
    # 목적: macOS 등에서 NFD(자모 분리)로 들어온 slug도 NFC로 정규화해 같은 worktree를 가리킴
    root, repo = single
    tool(root, "wt", "create", "api", SLUG)
    nfd = unicodedata.normalize("NFD", SLUG)
    assert nfd != SLUG
    assert tool(root, "wt", "path", "api", nfd).stdout.strip().endswith(SLUG)


@pytest.mark.parametrize("bad", ["20261016 채팅 버그", "../20261016-x", "20261016-채팅/버그", "-20261016"])
def test_wt_rejects_bad_slug(single, bad):
    # 목적: 공백·경로 구분자·선행 하이픈은 거부
    root, _ = single
    assert tool(root, "wt", "create", "api", bad).returncode == 2


def test_evidence_path_korean(tmp_path):
    # 목적: 증거 경로도 한글 slug를 받고 NFC로 저장
    p = evidence.evidence_path(tmp_path, unicodedata.normalize("NFD", SLUG), "1.1")
    assert p.parent.name == SLUG
    with pytest.raises(BootstrapError):
        evidence.evidence_path(tmp_path, "20261016 채팅", "1.1")


def test_templates_state_naming_rule(tmp_path, factory_sample):
    # 목적: 생성물 지시문이 날짜-한글요약 규칙을 쓰고, 영문 URL-safe slug 예시가 남아 있지 않음
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={"api": sample_analysis(), "web": sample_analysis()})
    rule = (out / ".claude/rules/work-discipline.md").read_text()
    assert "YYYYMMDD" in rule and "한글" in rule
    intake = (out / ".claude/skills/intake/SKILL.md").read_text()
    assert "date +%Y%m%d" in intake and "work-discipline" in intake
    leftovers = [p for p in out.rglob("*.md") if re.search(r"fix-chat-scroll-bug|URL-safe slug", p.read_text())]
    assert leftovers == []


def test_evidence_saved_under_korean_slug(tmp_path):
    # 목적: 한글 slug로 증거 파일을 실제로 저장·검증할 수 있음(스키마 slug 패턴까지) — 경로 검증만 고치고 스키마를 빠뜨린 결함의 회귀
    (tmp_path / f"doc/specs/{SLUG}").mkdir(parents=True)
    (tmp_path / f"doc/specs/{SLUG}/03-tasks.md").write_text("### Task 1.1: a\n**Unit:** api\n**Check:** unit: x\n")
    d = evidence.init(tmp_path, SLUG, "1.1")
    assert d["slug"] == SLUG and evidence.evidence_path(tmp_path, SLUG, "1.1").is_file()
