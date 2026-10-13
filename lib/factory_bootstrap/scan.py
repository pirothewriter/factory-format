"""[2] scan: 대상 경로별 결정론적 감지 → .work/<runId>/manifest.json (LLM 미사용)."""
from __future__ import annotations

import argparse
import os
import pathlib
import subprocess

from .common import read_json, validate, work_dir, write_json
from .detectors import candidate, ci, detect_stacks, monorepo, sort_candidates, vcs

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target",
             ".gradle", ".idea", ".turbo", "coverage"}
MAX_FILES = 10_000
MAX_FILE_BYTES = 1_000_000


def _list_files(path: pathlib.Path) -> list[pathlib.Path]:
    try:
        r = subprocess.run(["git", "-C", str(path), "ls-files"], capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            return [path / ln for ln in r.stdout.splitlines() if ln]
    except (OSError, subprocess.TimeoutExpired):
        pass
    out = []
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        out += [pathlib.Path(dirpath) / f for f in filenames]
    return out


def size_of(path: pathlib.Path) -> dict:
    files = _list_files(path)
    sampled = len(files) > MAX_FILES
    step = (len(files) // MAX_FILES + 1) if sampled else 1
    lines: dict[str, int] = {}
    for f in files[::step]:
        ext = f.suffix.lstrip(".").lower() or "(none)"
        try:
            if f.stat().st_size > MAX_FILE_BYTES:
                continue
            with f.open("rb") as fh:
                n = sum(1 for _ in fh)
        except OSError:
            continue
        lines[ext] = lines.get(ext, 0) + n * step
    return {"files": len(files), "lines_by_lang": dict(sorted(lines.items(), key=lambda kv: -kv[1])[:20]),
            "sampled": sampled}


def _pick_stack(stacks: list[dict], cmd: str) -> dict:
    for s in stacks:
        pm = s.get("pm") or ""
        if pm and (cmd == pm or cmd.startswith(pm + " ")):
            return s
        if s["lang"] == "python" and cmd.startswith(("python", "pytest", "ruff", "mypy", "pyright")):
            return s
        if s["lang"] in ("typescript", "javascript") and cmd.startswith(("npx ", "node ", "tsc")):
            return s
        if s["lang"] == "jvm" and cmd.startswith(("./gradlew", "gradle ", "./mvnw", "mvn ")):
            return s
    return stacks[0]


def _attach_ci(stacks: list[dict], ci_cmds: list[dict]) -> None:
    """분류된 CI 명령을 가장 잘 맞는 스택의 verify 후보로 붙인다(priority 3)."""
    if not stacks:
        return
    for c in ci_cmds:
        if c.get("kind"):
            _pick_stack(stacks, c["cmd"])["verify_candidates"].append(candidate(c["kind"], c["cmd"], "ci"))


def scan_target(path: pathlib.Path) -> dict:
    stacks = detect_stacks(path)
    ci_cmds = ci.extract(path)
    _attach_ci(stacks, ci_cmds)
    if not stacks:
        stacks = [{"lang": "unknown", "pm": None, "manifest_file": None, "scripts": {}, "verify_candidates": []}]
    for s in stacks:
        s["verify_candidates"] = sort_candidates(s["verify_candidates"])
    mono = monorepo.detect(path)
    if mono:
        for pkg in mono["packages"]:
            for s in pkg["stacks"]:
                s["verify_candidates"] = sort_candidates(s["verify_candidates"])
    return {
        "path": str(path),
        **vcs.info(path),
        "stacks": stacks,
        "monorepo": mono,
        "ci_commands": ci_cmds,
        "size": size_of(path),
        "ai_config": {
            "claude_md": (path / "CLAUDE.md").exists(),
            "agents_md": (path / "AGENTS.md").exists(),
            "dot_claude": (path / ".claude").is_dir(),
        },
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="scan")
    ap.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    wd = work_dir(a.run)
    intake = read_json(wd / "intake.json")
    targets = [scan_target(pathlib.Path(t)) for t in intake["targets"]]
    manifest = {"runId": a.run, "purpose": intake["purpose"], "targets": targets}
    validate(manifest, "manifest")
    write_json(wd / "manifest.json", manifest)
    for t in targets:
        langs = "/".join(f"{s['lang']}" + (f"({s['pm']})" if s.get("pm") else "") for s in t["stacks"])
        mono = f", monorepo {t['monorepo']['tool']} {len(t['monorepo']['packages'])}개 패키지" if t["monorepo"] else ""
        print(f"  {pathlib.Path(t['path']).name}: {langs}{mono} · 파일 {t['size']['files']}개")
    return 0
