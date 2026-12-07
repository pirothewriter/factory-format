import sys
sys.dont_write_bytecode = True  # templates/factory/bin 스크립트 import 시 __pycache__ 생성 방지

import copy
import pathlib

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "tests" / "fixtures" / "samples"


def sample_manifest():
    return {
        "runId": "20261013-ab12",
        "purpose": "테스트용 서비스",
        "targets": [{
            "path": "/tmp/api", "git_root": "/tmp/api", "default_branch": "main",
            "remote_url": "git@github.com:acme/api.git", "is_github": True,
            "stacks": [{
                "lang": "typescript", "pm": "pnpm", "manifest_file": "package.json",
                "scripts": {"test": "vitest"},
                "verify_candidates": [{"kind": "test", "cmd": "pnpm test", "source": "scripts", "priority": 2}],
            }],
            "monorepo": None, "ci_commands": [],
            "size": {"files": 10, "lines_by_lang": {"ts": 100}},
            "ai_config": {"claude_md": False, "agents_md": False, "dot_claude": False},
        }],
    }


def sample_analysis():
    return {
        "unit": "api", "path": "/tmp/api",
        "stack": {"lang": "typescript", "pm": "pnpm"},
        "structure": {"layers": [{"name": "routes", "path": "src/routes", "role": "HTTP 핸들러"}],
                      "source_glob": "src/**/*.ts", "boundaries": ["src/routes → src/services"]},
        "contracts": [], "verify": {"test": "pnpm test", "evidence": ["package.json:5"]},
        "test_harness": {"runner": "vitest", "limitations": []},
        "risk_paths": [{"glob": "src/auth/**", "reason": "인증"}],
        "domain_signals": ["주문"], "gotcha_candidates": [],
    }


def sample_proposal():
    return {
        "risk_level": "medium", "risk_evidence": ["결제 연동 없음"],
        "units": [{"id": "api", "path": "/tmp/api", "include": True, "rationale": "단일 레포"}],
        "roster": [{"role": "api-engineer", "kind": "engineer", "units": ["api"],
                    "tools": ["Read", "Edit"], "model": "sonnet", "effort": "medium", "rationale": "api 담당"}],
        "rules": [], "gates": [], "skills": [],
        "loops": {"plan": {"mode": "lit", "rationale": "사람 승인"}},
        "dependency_patterns": [],
        "cost_estimate": {"per_role": [{"role": "api-engineer", "model": "sonnet", "relative_cost": 20.0}]},
    }


def sample_console():
    return {
        "runId": "20261013-ab12", "title": "부트스트랩 결정", "mode": "decide",
        "groups": [{"id": "A", "title": "전제", "items": [{
            "id": "risk", "title": "위험 등급", "type": "single", "core": True,
            "options": [{"label": "low"}, {"label": "high", "recommended": True, "value": "high"}],
        }]}],
    }


def sample_result():
    return {"runId": "20261013-ab12", "decided_at": "2026-10-13T12:00:00+09:00",
            "decisions": {"risk": {"value": "high"}}, "notes": ""}


def sample_verdict():
    return {"verdict": "pass", "answer": "yes", "p": 0.93, "provider": "openrouter",
            "model": "typesafe/jev-latest", "latency_ms": 160, "fallback_used": False}


@pytest.fixture
def factory_sample():
    return yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def _rendered_once(tmp_path_factory):
    from factory_bootstrap import render
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    out = tmp_path_factory.mktemp("rendered") / "f"
    analyses = {"api": sample_analysis(), "web": {**sample_analysis(), "unit": "web", "path": "/abs/path/acme-web"}}
    render.render_tree(cfg, out, str(out), "r1", analyses=analyses)
    return out, cfg


@pytest.fixture
def rendered(_rendered_once):
    """sample factory.yaml로 렌더한 팩토리 트리(세션당 1회). 트리는 읽기 전용으로 쓴다 — 고치려면 사본을 만든다."""
    out, cfg = _rendered_once
    return out, copy.deepcopy(cfg)


@pytest.fixture
def clone():
    return copy.deepcopy
