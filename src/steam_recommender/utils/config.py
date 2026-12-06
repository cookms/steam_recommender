"""YAML configuration loading utilities."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from steam_recommender.utils.paths import project_path


def load_yaml_config(path: str | Path) -> dict[str, Any]:
    """Load a YAML mapping from disk.

    Empty YAML files are returned as an empty dictionary. Top-level non-mappings are
    rejected so downstream configuration access remains predictable.
    """
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = project_path(config_path)

    with config_path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)

    if loaded is None:
        return {}
    if not isinstance(loaded, dict):
        raise TypeError(f"Expected a YAML mapping in {config_path}, got {type(loaded).__name__}")
    return loaded
