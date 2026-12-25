# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Loads config.toml."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path=ROOT / "config.toml"):
    # utf-8-sig: Notepad may add a byte-order mark when it saves.
    return tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
