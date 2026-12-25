# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Makes Peggy appear when she is called, like Siri, and leave when she has finished."""
import json
import os
import subprocess
import sys
import threading
import time

from . import system
from .config import ROOT
from .log import log


class Appear:
    """Runs the pop-up (popup.py) as its own process and keeps it told what to show."""

    def __init__(self, session):
        self.session = session
        self.ready = self.wanted = False
        self.process, self.since, self.busy_at, self.sent = None, 0, 0.0, None
        self.starts = 0

    def start(self):
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._tell, daemon=True).start()

    def on(self):
        """False when the pop-up can't be used."""
        if not self.wanted:
            last = self.session.messages
            self.since = last[-1]["id"] if last else 0
        self.busy_at = time.monotonic()
        self.wanted = self.ready
        return self.ready

    def off(self):
        self.wanted = False

    def close(self):
        self.ready = False
        if self.process:
            self.process.kill()

    # ---- the process
    def _read(self):
        while not self.session.closed and self.starts < 5:
            self.starts += 1
            try:
                self.process = subprocess.Popen(
                    [sys.executable, "-X", "utf8", "-m", "peggy.popup"], cwd=ROOT,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", creationflags=system.NO_WINDOW)
                for line in self.process.stdout:
                    pressed = json.loads(line)
                    if pressed == "ready":
                        self.ready = True
                        log.info("pop-up ready")
                    else:
                        self.press(pressed)
                if not self.session.closed:
                    log.error("pop-up stopped: %s", self.process.stderr.read()[-400:])
            except Exception as error:
                log.error("pop-up: %r", error)
            self.ready = self.wanted = False
            self.sent = None
            time.sleep(3)

    def press(self, what):
        if what in ("yes", "no"):
            self.session.do("confirm", what == "yes")
        elif what == "stop recording":
            self.session.do("stop_recording")
        elif what == "talk":
            self.session.do("stop" if self.session.state in ("speaking", "thinking") else "talk")
        elif what == "window" and self.session.open_window:
            self.off()
            self.session.open_window()

    # ---- what it shows
    def picture(self):
        me = self.session
        now = me.snapshot(self.since)
        you, text = now["draftYou"], ""
        for m in now["messages"]:
            if m["who"] == "you":
                you, text = m["text"], ""
            else:
                text = m["text"]
        # While she works, show the step she is on, not her last words.
        busy = bool(me.working) and now["state"] == "thinking"
        return {"show": self.wanted, "working": busy, "state": now["state"], "level": now["level"], "you": you,
                "text": "" if busy else now["draft"] or text or (now["notice"] if now["state"] == "idle" else ""),
                "question": now["question"], "doing": now["doing"], "live": now["inLive"]}

    def _tell(self):
        while not self.session.closed:
            time.sleep(0.04 if self.wanted else 0.1)
            if not self.ready:
                continue
            try:
                self.tick(time.monotonic())
            except Exception as error:
                log.error("pop-up: %r", error)
                time.sleep(1)

    def tick(self, now):
        picture = self.picture() if self.wanted else {"show": False}
        if self.wanted:
            if picture["state"] != "idle" or picture["question"] or self.session.busy \
                    or self.session.peggy.actions.guiding:        # her last hint stays in view
                self.busy_at = now
            else:
                # Time to read, when she isn't speaking.
                stay = 1.5 if self.session.settings["speak"] else 3 + len(picture["text"]) / 14
                if now - self.busy_at > stay:
                    self.off()
                    picture["show"] = False
        recorder = self.session.peggy.actions.recorder
        picture["recording"] = recorder.since if recorder.on else 0
        if picture != self.sent:
            self.sent = picture
            self.process.stdin.write(json.dumps(picture) + "\n")
            self.process.stdin.flush()


def notify(text):
    """Her answer as a Windows notification, which is what the lock screen can show."""
    if os.name != "nt":
        return
    script = r"""
$key = 'HKCU:\Software\Classes\AppUserModelId\Omega.Peggy'
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name DisplayName -Value 'Peggy'
Set-ItemProperty -Path $key -Name IconUri -Value $env:PEGGY_ICON
[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
[void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$safe = [Security.SecurityElement]::Escape($env:PEGGY_TEXT)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>Peggy</text><text>$safe</text></binding></visual><audio silent='true'/></toast>")
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
$toast.Tag = 'peggy'
$toast.ExpirationTime = [DateTimeOffset]::Now.AddMinutes(3)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Omega.Peggy').Show($toast)
"""
    try:       # the text goes in as data, never as part of the command
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "PEGGY_TEXT": text[:300],
                 "PEGGY_ICON": str(ROOT / "peggy" / "peggy.png")},
            capture_output=True, text=True, timeout=20, creationflags=system.NO_WINDOW)
        if done.returncode or done.stderr:
            log.error("notification: %s", done.stderr.strip()[-300:])
    except Exception as error:
        log.error("notification: %r", error)
