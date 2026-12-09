"""경계를 기계 규칙으로 — 개편 계획 Phase 5.2 (경계 도구 감지·architecture 열·CLAUDE.md 첫 작업 후보)."""
import copy
import json

from conftest import sample_analysis
from factory_bootstrap import render
from factory_bootstrap.detectors.runtime import jvm_boundary_tools, node_boundary_tools, python_boundary_tools


def test_detect_boundary_tools(tmp_path):
    # 목적: 경계 도구가 있는 픽스처·없는 픽스처를 구분
    a = tmp_path / "a"
    a.mkdir()
    assert node_boundary_tools(a, {"react": "18"}) == []
    assert node_boundary_tools(a, {"eslint-plugin-boundaries": "4", "dependency-cruiser": "16"}) == [
        "eslint-plugin-boundaries", "dependency-cruiser"]
    (a / "eslint.config.js").write_text("export default [{rules: {'import/no-restricted-paths': ['error', {}]}}]")
    assert node_boundary_tools(a, {}) == ["eslint(no-restricted-paths·imports)"]
    p = tmp_path / "p"
    p.mkdir()
    assert python_boundary_tools(p, "fastapi") == []
    (p / "pyproject.toml").write_text("[tool.importlinter]\nroot_package = 'app'\n")
    assert python_boundary_tools(p, "") == ["import-linter"]
    assert jvm_boundary_tools('testImplementation("com.tngtech.archunit:archunit-junit5:1.2.1")') == ["ArchUnit"]
    assert jvm_boundary_tools("implementation 'org.springframework:spring-web'") == []


def test_architecture_machine_rule_column_and_first_task(tmp_path, factory_sample):
    # 목적: architecture 경계 표에 "기계 규칙?" 열, 도구 없는 unit은 CLAUDE.md 첫 작업 후보로
    an = sample_analysis()
    an["structure"]["boundaries"] = ["ui → api client만", "db 직접 접근 금지"]
    an["structure"]["boundary_machine"] = [{"boundary": "ui → api client만", "enforceable": True, "how": "eslint no-restricted-imports"}]
    out = tmp_path / "f"
    render.render_tree(factory_sample, out, str(out), "r1", analyses={u["id"]: an for u in factory_sample["units"]})
    arch = (out / "doc/architecture.md").read_text()
    assert "| 경계 | 기계 규칙? |" in arch and "가능 — eslint no-restricted-imports" in arch
    claude = (out / "CLAUDE.md").read_text()
    assert "경계 규칙이 기계로 검사되지 않는 unit" in claude
    cfg = copy.deepcopy(factory_sample)
    for u in cfg["units"]:
        u["boundary_tools"] = ["dependency-cruiser"]
    out2 = tmp_path / "g"
    render.render_tree(cfg, out2, str(out2), "r1", analyses={u["id"]: an for u in cfg["units"]})
    assert "경계 규칙이 기계로 검사되지 않는 unit" not in (out2 / "CLAUDE.md").read_text()
    assert "도구 있음(dependency-cruiser)" in (out2 / "doc/architecture.md").read_text()
