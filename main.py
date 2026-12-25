# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Start Peggy. Use "python main.py --text" for a plain typing-only version."""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

from peggy import config, server, system
from peggy.log import start as start_log

LOCK = 47655


def text_only(cfg):
    from peggy.assistant import Assistant

    def confirm(question):
        return input(f"{question} Type yes to continue: ").strip().lower() in ("y", "yes")

    peggy = Assistant(cfg, confirm)
    print(server.ensure(peggy.local.url) or peggy.local.problem() or
          f"{peggy.name} is ready. Type a message, or quit to close.")
    while True:
        try:
            answer = peggy.reply(input("\nYou: "))
        except (KeyboardInterrupt, EOFError):
            answer = None
        print(f"{peggy.name}: {answer or 'Goodbye.'}")
        if answer is None:
            return


CHANGED = 75            # her files were updated: start again with the new ones


def stop(session):
    session.mic.close()
    session.appear.close()
    session.peggy.actions.recorder.stop()       # keep what was recorded
    if session.voice:
        session.voice.process.kill()


def note(text, *more):
    """A line in peggy.log, letting go of the file at once because she writes there too."""
    log = start_log()
    log.info(text, *more)
    for handler in log.handlers[:]:
        log.removeHandler(handler)
        handler.close()


def update_packages():
    """Fetch new parts when requirements.txt has changed. Without internet, carry on."""
    root = config.ROOT
    wanted, done = root / "requirements.txt", root / ".installed.txt"
    uv = root / ".setup" / "Scripts" / "uv.exe"
    if not uv.exists() or (done.exists() and done.read_bytes() == wanted.read_bytes()):
        return
    env = {**os.environ, "UV_CACHE_DIR": str(root / ".cache"), "UV_LINK_MODE": "copy"}
    result = subprocess.run([str(uv), "pip", "install", "--python",
                             str(root / ".venv" / "Scripts" / "python.exe"), "-r", str(wanted)],
                            env=env, capture_output=True, text=True, creationflags=system.NO_WINDOW)
    if result.returncode == 0:
        done.write_bytes(wanted.read_bytes())
        shutil.rmtree(root / ".cache", ignore_errors=True)
    else:
        note("update failed: %s", result.stderr[-400:])


def fingerprint():
    root = config.ROOT
    files = [root / "main.py", root / "config.toml", root / "requirements.txt",
             *(root / "peggy").glob("*.py"), *(root / "peggy").glob("*.html"),
             *(root / "peggy" / "type").glob("*")]
    return {str(f): f.stat().st_mtime_ns for f in files if f.exists()}


def keep_alive():
    """Runs Peggy and brings her back if she stops by accident or her files change."""
    from peggy import window

    quiet = "--no-window" in sys.argv
    lock = socket.socket()
    try:       # only one of these at a time
        if os.name == "nt":
            lock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        lock.bind(("127.0.0.1", LOCK))
    except OSError:
        for _ in range(60):                  # she is on her way up
            port = window.already_running()
            if port or quiet:
                return None if quiet else window.show(port)
            time.sleep(1)
        return
    port = window.already_running()
    if port:                                 # an older version, started without this
        return None if quiet else window.show(port)
    crashes = []
    options = [a for a in sys.argv[1:] if a != "--body"]
    while True:
        update_packages()
        code = subprocess.run([sys.executable, str(config.ROOT / "main.py"), "--body", *options],
                              cwd=config.ROOT).returncode
        if code == 0:
            return                           # "Close Peggy"
        options = ["--no-window"]
        if code == CHANGED:
            note("starting again with her updated files")
            lock.close()
            subprocess.Popen([sys.executable, str(config.ROOT / "main.py"), "--no-window"],
                             cwd=config.ROOT)
            return
        note("she stopped by accident (%s), starting again", code)
        crashes = [t for t in crashes if time.monotonic() - t < 600] + [time.monotonic()]
        if len(crashes) > 5:
            note("too many stops in ten minutes, giving up")
            return
        time.sleep(3)


def main():
    if sys.stdout is None:       # started at login, without a console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if "--text" in sys.argv:
        return text_only(config.load())
    if "--body" not in sys.argv:
        return keep_alive()
    cfg = config.load()
    from peggy import window
    from peggy.session import Session

    log = start_log()
    sys.excepthook = lambda *problem: log.error("stopped", exc_info=problem)
    session = Session(cfg)
    site = window.serve(session)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    session.open_window = lambda: window.show(site.server_port)
    session.owner_port = site.server_port
    session.start()
    if "--no-window" not in sys.argv:
        window.show(site.server_port)
    print("Peggy is running. Closing this window closes her.")
    try:
        awake, checked, sped_up = False, 0.0, 0.0
        files, newer, since = fingerprint(), None, 0.0
        while not session.closed:
            if time.monotonic() - sped_up > 30:       # Ollama starts new processes as it goes
                sped_up = time.monotonic()
                try:
                    count = system.full_speed()
                    if count != getattr(session, "sped_up", None):
                        session.sped_up = count
                        log.info("full speed set for %s processes", count)
                except Exception as error:
                    log.error("full speed failed: %r", error)
            if time.monotonic() - checked > 5:
                checked = time.monotonic()
                latest = fingerprint()
                if latest != files:
                    if latest != newer:
                        newer, since = latest, time.monotonic()
                    elif time.monotonic() - since > 10 and session.state == "idle" \
                            and not session.busy and not session.fetching \
                            and not session.peggy.actions.recorder.on:
                        stop(session)
                        os._exit(CHANGED)
                wanted = session.settings["awake"] and session.settings["wake"] \
                    and (system.plugged_in() or system.battery() > 25)
                if wanted != awake:
                    system.stay_awake(wanted)
                    awake = wanted
            time.sleep(0.2)
        time.sleep(0.6)          # let the window hear that she's gone
    except KeyboardInterrupt:
        pass
    stop(session)
    os._exit(0)


if __name__ == "__main__":
    main()
