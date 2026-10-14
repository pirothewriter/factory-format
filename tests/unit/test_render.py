"""render: 템플릿 엔진 규칙(StrictUndefined, 경로 토큰, when 조건, 실행 권한, 이동)."""
import json
import os
import shutil

import pytest
import yaml

from conftest import SAMPLES
from factory_bootstrap import render
from factory_bootstrap.common import BootstrapError


def tpl(root, rel, text):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)


@pytest.fixture
def tdir(tmp_path):
    t = tmp_path / "tpl"
    tpl(t, "README.md.j2", "# {{ project.name }}\n")
    tpl(t, ".claude/agents/__role__.md.j2", "---\nname: {{ role.role }}\nmodel: {{ role.model | model_id(models.pins) }}\n---\n")
    tpl(t, "AGENTS.md.j2", "{# when: harness.codex #}\ncodex {{ project.slug }}\n")
    tpl(t, "bin/tool", "#!/bin/sh\necho hi\n")
    tpl(t, "static.txt", "{{ not rendered }}")
    return t


def test_render_tree_rules(tdir, tmp_path, factory_sample):
    # 목적: .j2 렌더·확장자 제거, 비템플릿 원본 복사, __role__ 펼치기, bin 실행 권한
    out = tmp_path / "stage"
    written = render.render_tree(factory_sample, out, "/tmp/f", "r1", tdir)
    assert (out / "README.md").read_text() == "# acme-shop\n"
    agents = sorted(p.name for p in (out / ".claude/agents").iterdir())
    assert agents == sorted(f"{r['role']}.md" for r in factory_sample["roster"])
    assert "model: claude-opus-5-5" in (out / ".claude/agents/senior-reviewer.md").read_text()
    assert (out / "static.txt").read_text() == "{{ not rendered }}"
    assert os.access(out / "bin/tool", os.X_OK)
    assert "AGENTS.md" in written and (out / "AGENTS.md").read_text() == "codex acme-shop\n"


def test_when_false_skips_file(tdir, tmp_path, factory_sample):
    # 목적: harness.codex=false면 Codex 파일을 아예 만들지 않음
    factory_sample["harness"]["codex"] = False
    render.render_tree(factory_sample, tmp_path / "s", "/tmp/f", "r1", tdir)
    assert not (tmp_path / "s" / "AGENTS.md").exists()


def test_missing_variable_fails(tdir, tmp_path, factory_sample):
    # 목적: 템플릿 변수 누락이 placeholder로 남지 않고 즉시 실패(StrictUndefined)
    tpl(tdir, "broken.md.j2", "{{ project.nonexistent }}")
    with pytest.raises(BootstrapError, match="broken.md"):
        render.render_tree(factory_sample, tmp_path / "s", "/tmp/f", "r1", tdir)


def test_unit_token(tdir, tmp_path, factory_sample):
    # 목적: __unit__ 토큰이 unit마다 파일을 만들고 unit 컨텍스트를 넘김
    tpl(tdir, "doc/units/__unit__.md.j2", "{{ unit.id }}: {{ unit.verify.gate.test }}")
    render.render_tree(factory_sample, tmp_path / "s", "/tmp/f", "r1", tdir)
    assert (tmp_path / "s/doc/units/api.md").read_text() == "api: pnpm test"


def prepare_run(tmp_path, factory_sample, target):
    wd = tmp_path / "work" / "r1"
    wd.mkdir(parents=True)
    (wd / "factory.yaml").write_text("# header\n" + yaml.safe_dump(factory_sample, allow_unicode=True))
    (wd / "intake.json").write_text(json.dumps({"factory_path": str(target)}))
    (wd / "decisions.json").write_text("{}")
    (wd / "analysis").mkdir()
    (wd / "analysis" / "api.json").write_text("{}")
    (wd / "analysis-report.html").write_text("<html></html>")
    return wd


def test_stage_installs_runtime_and_history(tdir, tmp_path, factory_sample, monkeypatch):
    # 목적: staging에 런타임 사본(.factory/lib)·스키마·콘솔·부트스트랩 이력·원본 factory.yaml이 들어감
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    wd = prepare_run(tmp_path, factory_sample, tmp_path / "factory")
    st = render.stage("r1", tdir)
    lib = st / ".factory/lib/factory_bootstrap"
    assert (lib / "compose.py").exists() and "SEED_SENTINEL = False" in (lib / "__init__.py").read_text()
    assert (st / ".factory/schemas/factory.schema.json").exists() and (st / ".factory/console/console-template.html").exists()
    assert (st / "doc/bootstrap/decisions.json").exists() and (st / "doc/bootstrap/analysis/api.json").exists()
    assert (st / "doc/reports/analysis-report.html").exists()
    assert (st / "factory.yaml").read_text().startswith("# header")


def test_runtime_copy_is_importable(tdir, tmp_path, factory_sample, monkeypatch):
    # 목적: 팩토리 안 런타임 사본만으로 load_and_validate·console이 동작(bin/* 전제)
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    prepare_run(tmp_path, factory_sample, tmp_path / "factory")
    st = render.stage("r1", tdir)
    import subprocess, sys
    code = ("import sys, pathlib; sys.path.insert(0, sys.argv[1]);"
            "from factory_bootstrap.compose import load_and_validate;"
            "from factory_bootstrap import console;"
            "cfg, w = load_and_validate(pathlib.Path(sys.argv[2])); print(cfg['project']['slug'], console.TEMPLATE.exists())")
    r = subprocess.run([sys.executable, "-I", "-c", code, str(st / ".factory/lib"), str(st / "factory.yaml")],
                       capture_output=True, text=True, env={"PATH": os.environ["PATH"]})
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "acme-shop True"


def test_move_refuses_if_target_appeared(tdir, tmp_path, factory_sample, monkeypatch):
    # 목적: staging 이후 대상 경로가 생겼다면 덮어쓰지 않고 중단(#5b)
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    target = tmp_path / "factory"
    prepare_run(tmp_path, factory_sample, target)
    render.stage("r1", tdir)
    target.mkdir()
    with pytest.raises(BootstrapError, match="그 사이에 생겼습니다"):
        render.move("r1")
    shutil.rmtree(target)
    assert render.move("r1") == target and (target / "README.md").exists()


def test_stage_writes_factory_overview(tmp_path, factory_sample, monkeypatch):
    # 목적: 부트스트랩 staging에 팩토리 개요 md+html(loop SVG 포함)이 생성됨(Task 3.6)
    monkeypatch.setenv("FACTORY_WORK_ROOT", str(tmp_path / "work"))
    prepare_run(tmp_path, factory_sample, tmp_path / "factory")
    st = render.stage("r1")
    html = (st / "doc/reports/factory-overview.html").read_text()
    assert (st / "doc/reports/factory-overview.md").exists() and "\\u003csvg" in html
