"""CI 설정에서 실행 명령 추출: GitHub Actions, GitLab CI."""
from __future__ import annotations

import pathlib

import yaml

from . import classify

_SKIP_PREFIX = ("#", "echo ", "cd ", "export ", "if ", "fi", "then", "else", "set ")


def _lines(run: str) -> list[str]:
    out = []
    for ln in str(run).splitlines():
        ln = ln.strip().rstrip("\\").strip()
        if ln and not ln.startswith(_SKIP_PREFIX):
            out.append(ln)
    return out


def _load(path: pathlib.Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None


def extract(root: pathlib.Path) -> list[dict]:
    cmds: list[dict] = []
    wf_dir = root / ".github" / "workflows"
    for wf in sorted([*wf_dir.glob("*.yml"), *wf_dir.glob("*.yaml")]) if wf_dir.is_dir() else []:
        data = _load(wf) or {}
        for job in (data.get("jobs") or {}).values():
            for st in (job or {}).get("steps") or []:
                if isinstance(st, dict) and st.get("run"):
                    for ln in _lines(st["run"]):
                        cmds.append({"file": str(wf.relative_to(root)), "cmd": ln, "kind": classify(ln)})
    gl = root / ".gitlab-ci.yml"
    if gl.exists():
        data = _load(gl) or {}
        for name, job in data.items():
            if isinstance(job, dict) and not str(name).startswith("."):
                for key in ("script", "before_script"):
                    for ln in job.get(key) or []:
                        for x in _lines(ln):
                            cmds.append({"file": ".gitlab-ci.yml", "cmd": x, "kind": classify(x)})
    return cmds
