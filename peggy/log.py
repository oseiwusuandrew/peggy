# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""peggy.log: what went wrong, for fixing problems. It never holds what you say."""
import logging
from logging.handlers import RotatingFileHandler

from .config import ROOT

log = logging.getLogger("peggy")


def start():
    if not log.handlers:
        handler = RotatingFileHandler(ROOT / "peggy.log", maxBytes=300_000,
                                      backupCount=1, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    return log
