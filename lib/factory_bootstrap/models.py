"""모델 배정 기본값과 단가표 — 권장 배정(#11)의 단일 정의.

단가(USD / 1M tokens, input/output)는 2026-10-13 공식 가격 기준. 상대 비용 계산에만 쓴다.
"""
from __future__ import annotations

PRICES = {
    "fable": (10.0, 50.0),
    "opus": (4.0, 20.0),
    "opusplan": (4.0, 20.0),  # 계획은 opus, 실행은 sonnet — 보수적으로 opus 단가
    "sonnet": (2.0, 10.0),
    "haiku": (0.10, 0.50),
    "jev": (0.042, 0.0),
}

# 역할 종류 → (model alias, effort)
DEFAULTS_BY_KIND = {
    "engineer": ("sonnet", "medium"),
    "explorer": ("haiku", "low"),
    "qa": ("sonnet", "medium"),
    "reviewer": ("sonnet", "high"),
    "senior-reviewer": ("opus", "high"),
    "doc-writer": ("haiku", "low"),
    "other": ("sonnet", "medium"),
}
LEAD_MODEL = "opusplan"

PINS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}

CLAUDE_ALIASES = {"opus", "sonnet", "haiku", "fable", "opusplan", "best", "inherit"}

# 모든 팩토리에 항상 존재하는 공통 역할 (role, kind, tools, description)
READ_TOOLS = ["Read", "Grep", "Glob"]
WRITE_TOOLS = ["Read", "Edit", "Write", "Grep", "Glob", "Bash"]
COMMON_ROLES = [
    ("explorer", "explorer", READ_TOOLS, "광범위 탐색 담당. 결론과 file:line만 보고한다. 파일을 수정하지 않는다."),
    ("qa-engineer", "qa", WRITE_TOOLS, "테스트 작성·실행 담당. 제품 코드는 수정하지 않는다. assertion을 약화하지 않는다."),
    ("reviewer", "reviewer", READ_TOOLS + ["Bash"], "L2 리뷰어. 루브릭 기반 읽기 전용 리뷰. 판정은 mergeable / fix-then-merge / rework."),
    ("senior-reviewer", "senior-reviewer", READ_TOOLS + ["Bash"], "L3 리뷰어. 반복 실패·고위험(risk_paths) 변경을 깊게 리뷰한다. 읽기 전용."),
    ("doc-writer", "doc-writer", ["Read", "Edit", "Write", "Grep", "Glob"], "문서 동기화 담당. 코드 변경에 맞춰 문서 갱신안을 만든다."),
]

# loop 기본값 (#8, #9): enabled, mode
LOOP_DEFAULTS = {
    "intake": (True, "dark"),
    "plan": (True, "lit"),
    "execute": (True, "lit"),
    "verify": (True, "dark"),
    "pr": (True, "lit"),
    "feedback": (True, "lit"),
    "docs-sync": (True, "dark"),
    "nightly-maintenance": (False, "dark"),
    "ci-triage": (False, "dark"),
}
ALWAYS_LIT = {"plan", "pr"}


def price_key(model: str) -> str:
    """alias·pin·전체 ID를 단가표 키로. 모르는 모델은 sonnet 단가로 본다."""
    m = (model or "").lower()
    if m in PRICES:
        return m
    if "jev" in m:
        return "jev"
    if m.startswith("claude-"):
        family = m.split("-")[1]
        if family in PRICES:
            return family
    return "sonnet"


def relative_cost(model: str) -> float:
    """대표 호출(입력 10k, 출력 2k 토큰) 1회의 USD 비용 × 1000 — 역할 간 비교용."""
    pin, pout = PRICES[price_key(model)]
    return round((10_000 * pin + 2_000 * pout) / 1_000_000 * 1000, 3)
