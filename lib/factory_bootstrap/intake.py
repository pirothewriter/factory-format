"""[1] intake: 프로젝트명·목적·대상 경로·팩토리 경로 → .work/<runId>/intake.json"""
from __future__ import annotations

import argparse
import os
import pathlib
import re


from .common import BootstrapError, read_yaml, work_dir, write_json

EXISTS_MSG = "이미 존재하는 경로입니다. 다른 경로를 입력하거나 기존 디렉토리를 직접 정리한 뒤 다시 실행해주세요."


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s[:48].strip("-")


def norm_path(raw: str, base: pathlib.Path | None = None) -> pathlib.Path:
    p = pathlib.Path(os.path.expanduser(raw.strip()))
    if not p.is_absolute():
        p = (base or pathlib.Path.cwd()) / p
    return pathlib.Path(os.path.normpath(p))


def _contains(a: pathlib.Path, b: pathlib.Path) -> bool:
    """a가 b와 같거나 b의 상위 경로인가."""
    try:
        b.relative_to(a)
        return True
    except ValueError:
        return False


def check_target(p: pathlib.Path) -> str | None:
    if not p.exists():
        return f"존재하지 않는 경로입니다: {p}"
    if not p.is_dir():
        return f"디렉토리가 아닙니다: {p}"
    return None


def check_factory_path(p: pathlib.Path, targets: list[pathlib.Path]) -> str | None:
    if p.exists():
        return EXISTS_MSG
    if not p.parent.is_dir():
        return f"부모 디렉토리가 없습니다: {p.parent}"
    for t in targets:
        if _contains(t, p) or _contains(p, t):
            return f"팩토리 경로는 대상 경로({t})의 상위나 하위일 수 없습니다."
    return None


def validate_answers(ans: dict, base: pathlib.Path | None = None) -> dict:
    """비대화형/대화형 공통 검증. 실패 시 BootstrapError."""
    name = str(ans.get("name") or "").strip()
    purpose = str(ans.get("purpose") or "").strip()
    if not name:
        raise BootstrapError("프로젝트 이름이 비어 있습니다.")
    if not purpose:
        raise BootstrapError("목적 한 줄이 비어 있습니다.")
    slug = slugify(str(ans.get("slug") or "")) or slugify(name)
    if not slug:
        raise BootstrapError("프로젝트 slug를 만들 수 없습니다 (영문 slug를 지정해주세요).")
    targets: list[pathlib.Path] = []
    for raw in ans.get("targets") or []:
        p = norm_path(str(raw), base)
        if err := check_target(p):
            raise BootstrapError(err)
        if p not in targets:
            targets.append(p)
    if not targets:
        raise BootstrapError("대상 경로가 최소 1개 필요합니다.")
    raw_factory = str(ans.get("factory_path") or "").strip()
    if not raw_factory:
        raise BootstrapError("팩토리 생성 경로가 비어 있습니다.")
    factory = norm_path(raw_factory, base)
    if err := check_factory_path(factory, targets):
        raise BootstrapError(err)
    return {"name": name, "slug": slug, "purpose": purpose,
            "targets": [str(t) for t in targets], "factory_path": str(factory)}


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise BootstrapError("입력이 끊겼습니다.") from None


def interactive() -> dict:
    name = ""
    while not name:
        name = _ask("  프로젝트 이름: ").strip()
    slug = slugify(name)
    while not slug:
        slug = slugify(_ask("  영문 slug (예: acme-shop): "))
    purpose = ""
    while not purpose:
        purpose = _ask("  목적 한 줄: ").strip()
    print("  대상 경로 (한 줄에 하나, 빈 줄로 종료):")
    targets: list[pathlib.Path] = []
    while True:
        raw = _ask("    > ").strip()
        if not raw:
            if targets:
                break
            print("    최소 1개가 필요합니다.")
            continue
        p = norm_path(raw)
        if err := check_target(p):
            print(f"    {err}")
        elif p in targets:
            print("    이미 입력한 경로입니다.")
        else:
            targets.append(p)
    while True:
        raw = _ask("  팩토리 생성 경로: ").strip()
        if not raw:
            continue
        factory = norm_path(raw)
        if err := check_factory_path(factory, targets):
            print(f"  {err}")
            continue
        break
    return validate_answers({"name": name, "slug": slug, "purpose": purpose,
                             "targets": [str(t) for t in targets], "factory_path": str(factory)})


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="intake")
    ap.add_argument("--run", required=True)
    ap.add_argument("--answers", type=pathlib.Path)
    a = ap.parse_args(argv)
    if a.answers:
        ans = read_yaml(a.answers) or {}
        result = validate_answers(ans, base=a.answers.resolve().parent)
    else:
        result = interactive()  # 입력이 EOF로 끊기면 _ask가 BootstrapError
    write_json(work_dir(a.run) / "intake.json", result)
    print(f"  ✓ {result['name']} ({result['slug']}) · 대상 {len(result['targets'])}개 → {result['factory_path']}")
    return 0
