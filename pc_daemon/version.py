from __future__ import annotations

import importlib.metadata
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Final

APP_NAME: Final[str] = "Gizmo"
PACKAGE_NAME: Final[str] = "gizmo-iot"
FALLBACK_VERSION: Final[str] = "0.0.0-dev"


@lru_cache(maxsize=1)
def get_app_version() -> str:
    """Return the installed package version, falling back to pyproject.toml in dev."""
    try:
        return importlib.metadata.version(PACKAGE_NAME)
    except importlib.metadata.PackageNotFoundError:
        pass

    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            version = data.get("project", {}).get("version")
            if isinstance(version, str) and version.strip():
                return version.strip()
        except (OSError, tomllib.TOMLDecodeError):
            pass

    return FALLBACK_VERSION
