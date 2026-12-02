"""테스트 무결성 — 이번 task가 기존 테스트를 약화했는지 결정적으로 본다 (L0', 하네스 보강 1.1)

red-check는 **새 테스트가 구현을 구별하는지**를 본다. 이 모듈은 반대쪽, **기존 테스트가 약해졌는지**를 본다:
테스트 파일 삭제, assertion·테스트 수 감소, skip·only 마커 추가, snapshot 대량 갱신.
모델 판단 없이 base 커밋 대비 diff만 쓴다. 결과는 green 시도의 `test_integrity` 에 기록되고,
bin/evidence check가 `weakened` 면 dark 통과를 막고 L2 리뷰로 올린다.
"""
from __future__ import annotations

import pathlib
import re
import subprocess

# 언어 공통의 보수적 패턴 — 정확한 파서가 아니라 "줄었는가"를 보는 지표다
ASSERT_PATTERNS = [
    r"\bassert\b", r"\bassert[A-Z]\w*\s*\(", r"\bexpect\s*\(", r"\bassertThat\s*\(",
    r"\bpytest\.raises\s*\(", r"\bself\.assert\w*\s*\(", r"\bassert_\w+!?\s*\(", r"\bverify\s*\(",
]
TEST_DEF_PATTERNS = [
    r"^\s*(?:async\s+)?def\s+test_?\w*\s*\(", r"\b[xf]?(?:it|test)(?:\.\w+)?\s*\(\s*['\"`]", r"@Test\b", r"@ParameterizedTest\b",
    r"^\s*fun\s+`", r"#\[test\]", r"^\s*func\s+Test\w+\s*\(",
]
SKIP_PATTERNS = [
    r"@pytest\.mark\.(?:skip|xfail)\b", r"\bpytest\.skip\s*\(", r"@unittest\.skip\w*", r"\.skip\s*\(",
    r"\bx(?:it|test|describe)\s*\(", r"@Disabled\b", r"@Ignore\b", r"#\[ignore\]", r"\bt\.Skip\w*\s*\(",
]
ONLY_PATTERNS = [r"\.only\s*\(", r"\bf(?:it|describe)\s*\("]
SNAPSHOT_RE = re.compile(r"(__snapshots__/|\.snap$|\.ambr$|/snapshots/)")
SNAPSHOT_FILES_LIMIT = 5


def _count(patterns: list[str], text: str) -> int:
    return sum(len(re.findall(p, text, re.M)) for p in patterns)


def _git(cwd: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def _base_text(cwd: pathlib.Path, base: str, path: str) -> str | None:
    r = _git(cwd, "show", f"{base}:./{path}")
    return r.stdout if r.returncode == 0 else None


def _now_text(cwd: pathlib.Path, path: str) -> str | None:
    try:
        return (cwd / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def metrics(text: str) -> dict:
    return {"asserts": _count(ASSERT_PATTERNS, text), "tests": _count(TEST_DEF_PATTERNS, text),
            "skips": _count(SKIP_PATTERNS, text), "only": _count(ONLY_PATTERNS, text)}


def compare(before: str | None, after: str | None, path: str) -> list[dict]:
    """한 테스트 파일의 전후 비교 → 약화 발견 목록."""
    if before is None:
        # 새 파일: 약화할 기존 내용이 없다. 다만 새로 넣은 .only/skip은 다른 테스트를 끄거나 자신을 끈다
        if after is None:
            return []
        m = metrics(after)
        out = []
        if m["only"]:
            out.append({"kind": "only-added", "file": path, "before": 0, "after": m["only"]})
        if m["skips"]:
            out.append({"kind": "skip-added", "file": path, "before": 0, "after": m["skips"]})
        return out
    if after is None:
        return [{"kind": "test-file-deleted", "file": path, "before": metrics(before)["tests"], "after": 0}]
    b, a = metrics(before), metrics(after)
    out = []
    if a["tests"] < b["tests"]:
        out.append({"kind": "tests-removed", "file": path, "before": b["tests"], "after": a["tests"]})
    if a["asserts"] < b["asserts"]:
        out.append({"kind": "asserts-reduced", "file": path, "before": b["asserts"], "after": a["asserts"]})
    if a["skips"] > b["skips"]:
        out.append({"kind": "skip-added", "file": path, "before": b["skips"], "after": a["skips"]})
    if a["only"] > b["only"]:
        out.append({"kind": "only-added", "file": path, "before": b["only"], "after": a["only"]})
    return out


def run(workdir: pathlib.Path, base_sha: str | None, test_globs: list[str]) -> dict:
    """base 대비 테스트 무결성. {result: ok|weakened|unsupported, findings: [...], note?}"""
    from .verify_runtime import match_any

    if not base_sha:
        return {"result": "unsupported", "findings": [], "note": "기준 커밋이 없어 비교할 수 없습니다"}
    if not test_globs:
        return {"result": "unsupported", "findings": [], "note": "tests.globs가 없어 테스트 파일을 판별할 수 없습니다"}
    r = _git(workdir, "diff", "--name-status", "--relative", "--no-renames", base_sha)
    if r.returncode != 0:
        return {"result": "unsupported", "findings": [], "note": f"git diff 실패: {(r.stderr or '').strip()[:200]}"}
    entries = [ln.split("\t", 1) for ln in r.stdout.splitlines() if "\t" in ln]
    untracked = _git(workdir, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
    entries += [["A", f] for f in untracked if f.strip()]
    findings: list[dict] = []
    snapshots = 0
    for status, path in entries:
        if SNAPSHOT_RE.search(path) and status[0] in "MD":
            snapshots += 1
            continue
        if not match_any(path, test_globs):
            continue
        before = None if status[0] == "A" else _base_text(workdir, base_sha, path)
        after = None if status[0] == "D" else _now_text(workdir, path)
        findings += compare(before, after, path)
    if snapshots > SNAPSHOT_FILES_LIMIT:
        findings.append({"kind": "snapshots-rewritten", "file": "*", "before": 0, "after": snapshots})
    return {"result": "weakened" if findings else "ok", "findings": findings}


def describe(f: dict) -> str:
    k = f["kind"]
    if k == "test-file-deleted":
        return f"테스트 파일 삭제: {f['file']} (테스트 {f['before']}개)"
    if k == "tests-removed":
        return f"테스트 수 감소: {f['file']} {f['before']} → {f['after']}"
    if k == "asserts-reduced":
        return f"assertion 감소: {f['file']} {f['before']} → {f['after']}"
    if k == "skip-added":
        return f"skip/xfail/disabled 추가: {f['file']} {f['before']} → {f['after']}"
    if k == "only-added":
        return f".only/fit 추가(다른 테스트가 꺼짐): {f['file']}"
    if k == "snapshots-rewritten":
        return f"snapshot 파일 {f['after']}개 갱신/삭제"
    return f"{k}: {f['file']}"


__all__ = ["run", "compare", "metrics", "describe"]
