"""Minimal .env reader. Values are returned, never printed or logged."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from cuffing.paths import project_root


def load_env(path: Path | None = None) -> Mapping[str, str]:
    """Process environment overlaid on top of KEY=VALUE pairs from `.env` (env wins)."""
    path = path or project_root() / ".env"
    values: dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            values[key] = value.strip().strip('"').strip("'")
    values.update(os.environ)
    return values
