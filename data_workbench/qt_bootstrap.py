from __future__ import annotations

import os
import site
from pathlib import Path


_DLL_HANDLES = []


def ensure_qt_dll_paths() -> None:
    if os.name != "nt":
        return

    candidates: list[Path] = []
    for base in [*site.getsitepackages(), site.getusersitepackages()]:
        root = Path(base)
        candidates.extend(
            [
                root / "PySide6",
                root / "shiboken6",
            ]
        )

    for path in candidates:
        if not path.exists():
            continue
        try:
            _DLL_HANDLES.append(os.add_dll_directory(str(path)))
        except (AttributeError, FileNotFoundError, OSError):
            pass
        os.environ["PATH"] = f"{path}{os.pathsep}{os.environ.get('PATH', '')}"
