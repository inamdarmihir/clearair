"""src/utils/config.py — Load and validate YAML configuration."""

from pathlib import Path

import yaml


def load_config(path: str = "config/config.yaml") -> dict:
    """Load YAML config from the given path and return as dict."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path) as f:
        config = yaml.safe_load(f)

    return config
