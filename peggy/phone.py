# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Peggy and his phone. Two ways, both free:

KDE Connect (Android, same Wi-Fi): ring it, texts, notifications, sending files. She talks to it directly.
Phone Link (Microsoft's own, over Bluetooth): calls.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from .system import NO_WINDOW, launch_app

STORE_NAME = "KDE Connect"
SETUP = ("For that I need the free KDE Connect app here and on your Android phone, on the same Wi-Fi. "
         "Say install KDE Connect, get it from the Play Store on the phone too, then pair the two.")
NOT_THERE = ("I can't reach your phone. Check that KDE Connect is open on it, and that both are on the same Wi-Fi.")


class NoPhone(Exception):
    """Said to the user as it is."""


def _powershell(script, seconds=20):
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, timeout=seconds, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    return done.stdout.decode("utf-8", "replace").strip()


class Phone:
    def __init__(self):
        self.tool = None

    def _find(self):
        if self.tool and Path(self.tool).exists():
            return self.tool
        places = [Path(os.path.expandvars(p)) / "KDE Connect" / "bin" / "kdeconnect-cli.exe"
                  for p in ("%ProgramFiles%", r"%LOCALAPPDATA%\Programs")]
        try:
            home = _powershell("(Get-AppxPackage *KDEConnect* | Select-Object -First 1).InstallLocation")
            if home:
                places.insert(0, Path(home) / "bin" / "kdeconnect-cli.exe")
        except (OSError, subprocess.SubprocessError):
            pass
        self.tool = next((str(p) for p in places if p.exists()), None)
        if not self.tool:
            raise NoPhone(SETUP)
        return self.tool

    def _run(self, *args, seconds=15):
        try:
            done = subprocess.run([self._find(), *args], capture_output=True, timeout=seconds,
                                  creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        except PermissionError:
            raise NoPhone("Windows won't let me use KDE Connect directly, so I can't do that.") from None
        except (OSError, subprocess.SubprocessError):
            raise NoPhone(NOT_THERE) from None
        return done.returncode == 0, done.stdout.decode("utf-8", "replace").strip()

    def device(self, apps):
        """The paired phone that can be reached now."""
        for attempt in range(3):
            worked, found = self._run("--list-available", "--id-only")
            ids = re.findall(r"^[\w-]{8,}$", found, re.M)
            if worked and ids:
                return ids[0]
            if attempt == 0:                       # it may not be running yet
                app = next((code for name, code in apps.items() if name.lower().startswith("kde connect")), None)
                if app:
                    launch_app(app)
            self._run("--refresh")
            time.sleep(3)
        raise NoPhone(NOT_THERE)

    def ring(self, apps):
        return self._run("--device", self.device(apps), "--ring")[0]

    def text(self, apps, number, message):
        return self._run("--device", self.device(apps), "--destination", number, "--send-sms", message)[0]

    def send_file(self, apps, path):
        return self._run("--device", self.device(apps), "--share", str(path), seconds=60)[0]

    def notifications(self, apps):
        worked, found = self._run("--device", self.device(apps), "--list-notifications")
        # Lines look like "- WhatsApp: Ama: are you coming"
        lines = [re.sub(r"^\W+", "", line).strip() for line in found.splitlines() if re.match(r"\s*-", line)]
        return list(dict.fromkeys(line for line in lines if line)) if worked else []


def dial(number):
    """Opens Phone Link with the number filled in, whatever Windows uses for tel: links."""
    link = "tel:+" + re.sub(r"\D", "", number)
    script = (
        "$ErrorActionPreference='Stop';"
        "[void][Windows.System.Launcher,Windows.System,ContentType=WindowsRuntime];"
        "$o=New-Object Windows.System.LauncherOptions;"
        "$o.TargetApplicationPackageFamilyName='Microsoft.YourPhone_8wekyb3d8bbwe';"
        f"[void][Windows.System.Launcher]::LaunchUriAsync([Uri]{json.dumps(link)},$o);Start-Sleep 2;'ok'")
    try:
        if _powershell(script).endswith("ok"):
            return
    except (OSError, subprocess.SubprocessError):
        pass
    os.startfile(link)
