from __future__ import annotations

import re


def safe_filename(value: str, fallback: str = "plot") -> str:
    name = re.sub(r"[\\/:*?\"<>|]+", "_", value.strip())
    name = re.sub(r"\s+", "_", name)
    return name or fallback
