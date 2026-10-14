"""Task 2.8: 시드 측 — 결정 콘솔 verify 카드 fast/gate, 직접 입력 파싱, DoD 구조 검사, 런타임 설치, 개요."""
import shutil
import subprocess
import sys

import pytest

from conftest import sample_analysis, sample_proposal
from factory_bootstrap import analyze, check, compose, decide, render, reports


def unit_with_hint():
    return {"id": "api", "path": "/tmp/api", "repo": "/tmp/api", "ci_commands": [],
            "stacks": [{"lang": "typescript", "pm": "pnpm", "manifest_file": "package.json", "scripts": {},
                        "verify_candidates": [{"kind": "test", "cmd": "pnpm run test", "source": "scripts", "priority": 2},
                                              {"kind": "build", "cmd": "pnpm run build", "source": "scripts", "priority": 2}],
                        "tests": {"globs": ["**/*.test.*"], "fast_test": "pnpm exec vitest related $CHANGED_FILES --run"}}]}


def console_item(units, analyses):
    p = analyze.normalize_proposal(sample_proposal(), units, [])
    data, _ = decide.build_console_data("r1", p, units, analyses, {"tools": {}})
    return next(it for g in data["groups"] for it in g["items"] if it["id"] == "verify.api")


def test_console_verify_card_split_fast_gate():
    # 목적: verify 카드 선택지 값이 fast/gate 2단계이고 설명에 두 tier가 모두 보임(감지 힌트의 관련 테스트 명령 반영)
    it = console_item([unit_with_hint()], {"api": {**sample_analysis(), "verify": {"evidence": []}}})
    v = it["options"][0]["value"]
    assert set(v) == {"fast", "gate"}
    assert v["fast"]["test"].startswith("pnpm exec vitest related") and v["fast"]["test_all"] == "pnpm run test"
    assert v["gate"] == {"build": "pnpm run build", "test": "pnpm run test"}
    assert "fast" in it["options"][0]["desc"] and "gate" in it["options"][0]["desc"]
    assert "fast:" in it["context_md"] and "gate:" in it["context_md"]


@pytest.mark.parametrize("text,expected", [
    ("fast: lint=pnpm lint, test=pnpm vitest related $CHANGED_FILES --run; gate: build=pnpm build",
     {"fast.lint": "pnpm lint", "fast.test": "pnpm vitest related $CHANGED_FILES --run", "gate.build": "pnpm build"}),
    ("test: make check; lint: make lint", {"test": "make check", "lint": "make lint"}),
    ("gate: e2e=pnpm exec playwright test --reporter=list,html", {"gate.e2e": "pnpm exec playwright test --reporter=list,html"}),
])
def test_parse_tiered_custom_text(text, expected):
    # 목적: 직접 입력의 2단계 형식·평면 형식을 모두 해석(명령 안의 쉼표는 이름= 앞에서만 끊음)
    assert compose.parse_verify_text(text) == expected


def test_custom_overrides_tiered_option():
    # 목적: 선택지(2단계 값) 위에 직접 입력을 덮어씀 — 평면 test는 fast·gate 모두 대체하고 test_all 대체는 버림
    base = {"fast": {"test": "x related $CHANGED_FILES", "test_all": "x run"}, "gate": {"test": "x run", "build": "b"}}
    out = compose.merge_verify(base, compose.parse_verify_text("test: make check; gate: e2e=pw"))
    assert out == {"fast": {"test": "make check"}, "gate": {"build": "b", "test": "make check", "e2e": "pw"}}


def test_structure_requires_verification_files(tmp_path, factory_sample):
    # 목적: DoD 구조 검사가 bin/verify·bin/evidence·격리 문서·테스트 표준·evidence 스키마 누락을 오류로 봄
    import yaml
    root = tmp_path / "f"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={"api": sample_analysis()})
    render.install_runtime(root)
    (root / "factory.yaml").write_text(yaml.safe_dump(factory_sample, allow_unicode=True))
    errors, _ = check.check_structure(root)
    assert not [e for e in errors if "검증 루프" in e]
    for rel in ("bin/verify", "doc/quarantine.md", ".factory/schemas/evidence.schema.json"):
        p = root / rel
        p.rename(p.with_suffix(".bak"))
        errors, _ = check.check_structure(root)
        assert any(rel in e for e in errors), rel
        p.with_suffix(".bak").rename(p)


def test_runtime_bins_help(tmp_path, factory_sample):
    # 목적: 생성된 팩토리에서 bin/verify·bin/evidence --help가 동작(런타임 모듈 설치 확인)
    root = tmp_path / "f"
    render.render_tree(factory_sample, root, str(root), "r1", analyses={"api": sample_analysis()})
    render.install_runtime(root)
    for name in ("verify", "evidence"):
        r = subprocess.run([sys.executable, str(root / "bin" / name), "--help"], capture_output=True, text=True)
        assert r.returncode == 0 and "종료 코드" in r.stdout, r.stderr


def test_overview_shows_verification(factory_sample):
    # 목적: 팩토리 개요에 verify tier·fast 예산·check_first가 보임
    md = reports.overview_md(factory_sample)
    assert "fast.test" in md and "gate.build" in md
    assert "check-first: required" in md and "fast 예산: 60초" in md
