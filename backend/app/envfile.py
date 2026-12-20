"""Minimal .env loader for local development (no third-party dependency).

Reads KEY=VALUE lines from the repository-root .env (or MW_ENV_FILE). Variables that are
already present in the process environment always win, so hosting platforms, CI and
tests keep control. Values are never logged.
"""
from __future__ import annotations

import os
from pathlib import Path


def load_env_file() -> None:
    path = Path(os.environ.get("MW_ENV_FILE", Path(__file__).resolve().parents[2] / ".env"))
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().removeprefix("export ").strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
