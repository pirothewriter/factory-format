"""단계 공통 유틸: 경로, runId, JSON/YAML 입출력, 스키마 검증."""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import secrets
from typing import Any

SEED_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMAS = SEED_ROOT / "schemas"
PROMPTS = SEED_ROOT / "prompts"
TEMPLATES = SEED_ROOT / "templates" / "factory"
CONSOLE = SEED_ROOT / "console"


def venv_python(venv: pathlib.Path) -> pathlib.Path:
    """venv의 인터프리터 경로. Windows venv는 Scripts/python.exe, 그 밖은 bin/python."""
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


class BootstrapError(Exception):
    """사용자에게 그대로 보여줄 오류. 종료 코드 1."""


def new_run_id() -> str:
    fixed = os.environ.get("FACTORY_RUN_ID")
    if fixed:
        return fixed
    return f"{dt.datetime.now():%Y%m%d}-{secrets.token_hex(2)}"


def work_dir(run_id: str) -> pathlib.Path:
    base = pathlib.Path(os.environ.get("FACTORY_WORK_ROOT", SEED_ROOT / ".work"))
    d = base / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: pathlib.Path, data: Any) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_yaml(path: pathlib.Path) -> Any:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_yaml(path: pathlib.Path, data: Any) -> pathlib.Path:
    import yaml

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def load_schema(name: str) -> dict:
    return read_json(SCHEMAS / f"{name}.schema.json")


def validate(data: Any, schema_name: str, *, defs: str | None = None) -> None:
    """스키마 검증. 실패 시 첫 오류의 경로와 메시지로 BootstrapError."""
    import jsonschema

    schema = load_schema(schema_name)
    if defs:
        schema = {**schema["$defs"][defs], "$defs": schema.get("$defs", {})}
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        e = errors[0]
        where = "/".join(str(p) for p in e.absolute_path) or "(root)"
        raise BootstrapError(f"{schema_name} 스키마 검증 실패 @ {where}: {e.message}"
                             + (f" (외 {len(errors) - 1}건)" if len(errors) > 1 else ""))


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")
