# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Loads config.toml."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path=ROOT / "config.toml"):
    # utf-8-sig: Notepad may add a byte-order mark when it saves.
    return tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))


def set_owner(name, path=ROOT / "config.toml"):
    """Puts the name typed during setup into config.toml. An empty answer changes nothing."""
    name = " ".join(re.sub(r"[^\w .'-]", "", name).split())[:40]
    if name:
        text = Path(path).read_text(encoding="utf-8-sig")
        Path(path).write_text(re.sub(r'(?m)^owner = "[^"]*"', lambda _: f'owner = "{name}"', text, count=1), encoding="utf-8")
    return name
