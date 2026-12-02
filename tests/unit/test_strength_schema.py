"""재정립 Task 1.1: model check 종류, Strength·Gates·Check Author 파싱, gate 요구 강도 기본값, 스키마."""
import copy

import pytest

from factory_bootstrap import compose, evidence
from factory_bootstrap.common import BootstrapError, validate

MD = """### Task 1.1: 결제 상태 전이 [MVP]
**Unit:** api
**Check:** model: 결제 상태 모델 — 무작위 명령 시퀀스에서 종료 상태 재실행 없음
**Strength:** 요구 S3 · 목표 S4 — 결제 상태머신 gate
**Gates:** state-machine-change, payment-change
**Check Author:** qa-engineer

### Task 1.2: 문구 수정 [MVP]
**Unit:** web
**Check:** unit: tests/a.test.ts › label
"""


def test_parse_new_fields():
    # 목적: Strength(요구 강도)·Gates·Check Author·model 종류를 파싱, 없으면 null/빈 값
    t = evidence.parse_task(MD, "1.1")
    assert t["check"]["kind"] == "model" and t["required_strength"] == "S3"
    assert t["gates"] == ["state-machine-change", "payment-change"] and t["check_author"] == "qa-engineer"
    t2 = evidence.parse_task(MD, "1.2")
    assert t2["required_strength"] is None and t2["gates"] == [] and t2["check_author"] is None


def test_init_stores_fields_and_schema(tmp_path):
    # 목적: init이 새 필드를 증거에 저장하고 스키마를 통과, 잘못된 강도 값은 거부
    (tmp_path / "doc/specs/s").mkdir(parents=True)
    (tmp_path / "doc/specs/s/03-tasks.md").write_text(MD)
    d = evidence.init(tmp_path, "s", "1.1")
    assert d["required_strength"] == "S3" and d["check_author"] == "qa-engineer" and d["gates"][0] == "state-machine-change"
    bad = copy.deepcopy(d)
    bad["required_strength"] = "S5"
    with pytest.raises(BootstrapError):
        validate(bad, "evidence")


@pytest.mark.parametrize("gate,expected", [
    ({"id": "state-machine-change", "title": "상태 전이 변경", "trigger": "x"}, "S3"),
    ({"id": "pay", "title": "결제 로직 변경", "trigger": "src/payments/**"}, "S3"),
    ({"id": "auth-change", "title": "인증 변경", "trigger": "src/auth/**"}, "S3"),
    ({"id": "copy-change", "title": "문구 변경", "trigger": "i18n/**"}, None),
    ({"id": "sweeper", "title": "x", "trigger": "y", "required_strength": "S4"}, "S4"),   # 사람이 적은 값 유지
])
def test_gate_strength_default(gate, expected):
    # 목적: 상태머신·결제·인증 계열 gate는 기본 S3(D3), 그 밖은 없음, 명시값은 유지
    g = compose.default_gate_strength(dict(gate))
    assert g.get("required_strength") == expected


def test_factory_schema_gate_strength(factory_sample):
    # 목적: factory 스키마가 gate required_strength(S0~S4)를 받고 잘못된 값은 거부
    cfg = copy.deepcopy(factory_sample)
    cfg["gates"][1]["required_strength"] = "S3"
    validate(cfg, "factory")
    cfg["gates"][1]["required_strength"] = "S9"
    with pytest.raises(BootstrapError):
        validate(cfg, "factory")


def test_schema_accepts_korean_slug(tmp_path):
    # 목적: spec slug 규칙(<연월일>-<한글 요약>)을 증거 스키마가 받는다 — bin/wt·evidence.SLUG_RE와 같은 패턴
    slug = "20261202-채팅-스크롤-버그-수정"
    (tmp_path / f"doc/specs/{slug}").mkdir(parents=True)
    (tmp_path / f"doc/specs/{slug}/03-tasks.md").write_text(MD, encoding="utf-8")
    d = evidence.init(tmp_path, slug, "1.1")
    validate(d, "evidence")
    bad = copy.deepcopy(d)
    bad["slug"] = "../밖"
    with pytest.raises(BootstrapError):
        validate(bad, "evidence")
