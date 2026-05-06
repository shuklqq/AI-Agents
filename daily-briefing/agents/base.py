"""Shared utilities for all collector agents."""
from __future__ import annotations


def trim_str(s: str | None, max_len: int) -> str:
    if not s:
        return ""
    s = s.strip()
    return s[:max_len] + ("…" if len(s) > max_len else "")
