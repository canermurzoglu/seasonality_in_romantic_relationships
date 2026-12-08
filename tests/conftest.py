from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

REPO_CONFIG = Path(__file__).resolve().parents[1] / "config"


@pytest.fixture
def config_copy(tmp_path: Path) -> Path:
    """A writable copy of the real config directory."""
    dst = tmp_path / "config"
    shutil.copytree(REPO_CONFIG, dst)
    return dst


@pytest.fixture
def edit_yaml(config_copy: Path) -> Callable[[str, Callable[[dict], None]], Path]:
    """Load a YAML file from the config copy, mutate it in place, write it back."""

    def _edit(filename: str, mutate: Callable[[dict], None]) -> Path:
        path = config_copy / filename
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        mutate(data)
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return config_copy

    return _edit
