from __future__ import annotations

from typing import Any


def parse_ts(value: Any) -> float:
    """Parse 'MM:SS', 'HH:MM:SS' or plain seconds into float seconds (never raises)."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    s = str(value).strip().replace(",", ".")
    if not s:
        return 0.0
    try:
        nums = [float(p) for p in s.split(":")]
    except ValueError:
        return 0.0
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return max(0.0, total)


def fmt_ts(seconds: float) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
