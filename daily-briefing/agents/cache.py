"""Local file-based cache for tool results.

Prevents redundant API calls when the scheduler restarts or run-now is
called twice on the same day. Each tool result is stored under
.cache/YYYYMMDD_<tool_name>.json with a configurable TTL.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

_CACHE_DIR = Path(__file__).parent.parent / ".cache"


def _path(tool_name: str) -> Path:
    today = datetime.now().strftime("%Y%m%d")
    return _CACHE_DIR / f"{today}_{tool_name}.json"


def get_cached(tool_name: str, ttl_hours: int = 6) -> dict[str, Any] | None:
    p = _path(tool_name)
    if not p.exists():
        return None
    data = json.loads(p.read_text())
    written_at = datetime.fromisoformat(data.get("_cached_at", "2000-01-01"))
    if datetime.now() - written_at > timedelta(hours=ttl_hours):
        return None
    return data.get("payload")


def set_cache(tool_name: str, payload: dict[str, Any]) -> None:
    _CACHE_DIR.mkdir(exist_ok=True)
    p = _path(tool_name)
    p.write_text(
        json.dumps(
            {"_cached_at": datetime.now().isoformat(), "payload": payload},
            default=str,
        )
    )
