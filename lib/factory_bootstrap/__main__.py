"""python -m factory_bootstrap <step> [...]

각 단계 모듈은 main(argv: list[str]) -> int 를 제공한다.
단계는 .work/<runId>/ 의 파일만 읽고 쓴다(단계 간 계약은 schemas/*.json).
"""
from __future__ import annotations

import importlib
import sys

from .common import BootstrapError

STEPS = {
    "preflight": "환경 확인, 선택 도구 감지 → env.json",
    "intake": "프로젝트명·목적·대상 경로·팩토리 경로 입력 → intake.json",
    "scan": "결정론적 스택/모노레포/CI 감지 → manifest.json",
    "analyze": "claude -p 헤드리스 분석 → analysis/*.json, proposal.json",
    "decide": "결정 콘솔 HTML 생성·결과 회수 → decisions.json",
    "compose": "factory.yaml 생성·의미 검증",
    "render": "템플릿 렌더 → staging → 팩토리 경로",
    "check": "DoD 검사(placeholder·구조·verify 실행)",
    "console": "결정 콘솔/문서 HTML 빌드",
}


def usage() -> str:
    lines = ["사용법: python -m factory_bootstrap <step> [옵션]", "", "단계:"]
    lines += [f"  {k:<10} {v}" for k, v in STEPS.items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(usage())
        return 0
    step, rest = argv[0], argv[1:]
    if step not in STEPS:
        print(f"알 수 없는 단계: {step}\n", file=sys.stderr)
        print(usage(), file=sys.stderr)
        return 2
    mod = importlib.import_module(f".{step}", __package__)
    try:
        return int(mod.main(rest) or 0)
    except BootstrapError as e:
        print(f"오류: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
