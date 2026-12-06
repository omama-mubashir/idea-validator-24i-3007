"""Configuration & rubric YAML loaders shared across modules."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml


def repo_root() -> Path:
    """Resolve repository root cleanly whether running locally or inside a container."""
    env_root = os.getenv("APP_CONFIG_ROOT")
    if env_root:
        return Path(env_root)
    return Path(__file__).resolve().parent.parent


def load_yaml_file(relative_path: str) -> dict[str, Any]:
    """Load a YAML file relative to repo root (or /app in containers)."""
    candidates = [
        repo_root() / relative_path,
        Path("/app") / relative_path,
        Path.cwd() / relative_path,
    ]
    for path in candidates:
        if path.is_file():
            with path.open("r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
                return dict(data) if isinstance(data, dict) else {}
    raise FileNotFoundError(f"Could not locate YAML config: {relative_path}")


def load_verdict_rules() -> dict[str, Any]:
    """Load verdict engine weights, thresholds, floors, and gate defaults."""
    return load_yaml_file("config/verdict_rules.yaml")


def load_rubric(dimension: str) -> dict[str, Any]:
    """Load the versioned rubric YAML for a given dimension."""
    return load_yaml_file(f"rubrics/{dimension}.yaml")
