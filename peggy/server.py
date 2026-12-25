# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Makes sure Ollama's engine is running, and starts it when it isn't.

Peggy starts the engine directly instead of relying on the Ollama app, which can
open without its engine. Problems are written to ollama.log in Peggy's folder.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

from . import config

LOG = config.ROOT / "ollama.log"


def answers(url, timeout=3):
    try:
        return requests.get(url + "/api/version", timeout=timeout).ok
    except requests.RequestException:
        return False


def find_ollama():
    installed = Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return str(installed) if installed.is_file() else shutil.which("ollama")


def ensure(url, patience=90, say=print):
    """Return None when the engine is ready, or a sentence saying what's wrong."""
    if any(answers(url) or time.sleep(1) for _ in range(3)):
        return None
    program = find_ollama()
    if not program:
        return "Ollama isn't installed. Run setup.bat."
    if not any(host in url for host in ("localhost", "127.0.0.1")):
        return f"Nothing is answering at {url}."
    say("Starting the AI engine...")
    if sys.platform == "win32":     # clear out a copy that is open but stuck
        for name in ("ollama app.exe", "ollama.exe"):
            subprocess.run(["taskkill", "/f", "/im", name], capture_output=True)
        time.sleep(1)
    env = dict(os.environ)
    own_models = config.ROOT / "models" / "ollama"
    if own_models.is_dir():
        env.setdefault("OLLAMA_MODELS", str(own_models))
    with open(LOG, "w", encoding="utf-8") as log:
        engine = subprocess.Popen([program, "serve"], env=env, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=log,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    stop = time.monotonic() + patience
    while time.monotonic() < stop:
        if answers(url):
            return None
        if engine.poll() is not None:
            return f"The AI engine closed with code {engine.returncode}. See ollama.log."
        time.sleep(1)
    return "The AI engine started but isn't answering. See ollama.log."


if __name__ == "__main__":
    trouble = ensure(config.load()["local_brain"]["url"].rstrip("/"))
    print(trouble or "The AI engine is ready.")
    if trouble and LOG.exists():
        print("".join(LOG.read_text(encoding="utf-8", errors="replace").splitlines(True)[-8:]))
    sys.exit(bool(trouble))
