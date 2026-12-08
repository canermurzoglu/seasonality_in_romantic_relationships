"""Load and validate the YAML files in config/."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from cuffing.config.models import CountriesFile, EventsFile, ProjectConfig, Settings, TopicsFile
from cuffing.paths import config_dir as default_config_dir

FILES = {
    "settings": ("settings.yaml", Settings),
    "countries": ("countries.yaml", CountriesFile),
    "topics": ("topics.yaml", TopicsFile),
    "events": ("events.yaml", EventsFile),
}


class ConfigError(Exception):
    """One or more config files failed validation; `errors` holds readable messages."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


def load_config(config_dir: Path | None = None) -> tuple[ProjectConfig, list[str]]:
    """Load all config files, validate them, and return (config, warnings).

    Raises ConfigError listing every schema or cross-file error found.
    """
    config_dir = Path(config_dir) if config_dir else default_config_dir()
    parts: dict[str, object] = {}
    errors: list[str] = []
    for key, (filename, model) in FILES.items():
        path = config_dir / filename
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            parts[key] = model.model_validate(raw)
        except FileNotFoundError:
            errors.append(f"{filename}: file not found in {config_dir}")
        except yaml.YAMLError as exc:
            errors.append(f"{filename}: invalid YAML: {exc}")
        except ValidationError as exc:
            errors.extend(f"{filename}: {_format(err)}" for err in exc.errors())
    if errors:
        raise ConfigError(errors)

    config = ProjectConfig(**parts)
    cross_errors, warnings = config.check()
    if cross_errors:
        raise ConfigError(cross_errors)
    return config, warnings


def _format(err: dict) -> str:
    loc = ".".join(str(p) for p in err["loc"])
    return f"{loc}: {err['msg']}" if loc else err["msg"]
