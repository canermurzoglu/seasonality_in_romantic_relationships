"""Project root and standard directories.

The root is the nearest ancestor of the working directory containing pyproject.toml, or the
CUFFING_ROOT environment variable if set.
"""

from __future__ import annotations

import os
from pathlib import Path


def project_root() -> Path:
    if env := os.environ.get("CUFFING_ROOT"):
        return Path(env).resolve()
    here = Path.cwd().resolve()
    for candidate in (here, *here.parents):
        if (candidate / "pyproject.toml").exists() and (candidate / "config").is_dir():
            return candidate
    return Path(__file__).resolve().parents[2]


def config_dir() -> Path:
    return project_root() / "config"


def resolve(path: str | Path) -> Path:
    """Resolve a path from settings.yaml (relative to the project root)."""
    p = Path(path)
    return p if p.is_absolute() else project_root() / p
