"""LLM 호출 사용량 기록 (#17: 상한 없이 로그만) → .work/<runId>/usage.jsonl"""
from __future__ import annotations

import json
import pathlib

from .common import now_iso


def record(wd: pathlib.Path, *, step: str, unit: str | None, model: str, result: dict | None,
           duration_ms: int, ok: bool, error: str | None = None) -> dict:
    usage = (result or {}).get("usage") or {}
    rec = {
        "ts": now_iso(),
        "step": step,
        "unit": unit,
        "model": model,
        "models_used": sorted(((result or {}).get("modelUsage") or {}).keys()),
        "cost_usd": (result or {}).get("total_cost_usd"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cache_read_tokens": usage.get("cache_read_input_tokens"),
        "duration_ms": duration_ms,
        "ok": ok,
    }
    if error:
        rec["error"] = error[:500]
    with (wd / "usage.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def total_cost(wd: pathlib.Path) -> float:
    p = wd / "usage.jsonl"
    if not p.exists():
        return 0.0
    total = 0.0
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            total += float(json.loads(ln).get("cost_usd") or 0)
        except ValueError:
            continue
    return total
