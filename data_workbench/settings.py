from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_SETTINGS = {
    "window_width": 1380,
    "window_height": 880,
    "splitter_sizes": [280, 650, 430],
    "center_splitter_sizes": [430, 300],
    "output_dir": "outputs",
    "template_dir": "templates",
    "last_input_dir": ".",
    "use_aliases": True,
    "last_image_preset": "普通预览",
}


def settings_path() -> Path:
    return Path.cwd() / "config" / "settings.json"


def load_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.exists():
        return dict(DEFAULT_SETTINGS)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_SETTINGS)
    settings = dict(DEFAULT_SETTINGS)
    settings.update(loaded)
    return settings


def save_settings(settings: dict[str, Any]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
