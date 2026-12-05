"""Loading and validating the YAML configuration (configs/thresholds.yaml)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Union

import yaml

PathLike = Union[str, Path]


def load_yaml(path: PathLike) -> dict[str, Any]:
    """Read a YAML file into a dict. An empty file gives ``{}``."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Top level of {path} must be a mapping")
    return data
