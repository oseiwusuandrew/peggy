# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""The few places where Peggy touches Windows itself."""
import ctypes
import json
import os
import subprocess
from pathlib import Path

from .config import ROOT

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def list_apps():
    """Everything in the Start menu, as {name: app id}."""
    cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
           "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                         capture_output=True, timeout=40, creationflags=NO_WINDOW).stdout
    data = json.loads(out.decode("utf-8-sig", "replace") or "[]")
    data = [data] if isinstance(data, dict) else data
    return {a["Name"]: a["AppID"] for a in data
            if a.get("Name") and "uninstall" not in a["Name"].lower()}


def launch_app(app_id):
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id])


def open_link(link):
    """Opens a Windows link such as ms-windows-store://..."""
    os.startfile(link)


def winget(*args, seconds=60):
    """Runs Windows' own installer tool. Returns (worked, what it wrote)."""
    import shutil

    tool = shutil.which("winget") or os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps\winget.exe")
    done = subprocess.run([tool, *args, "--source", "msstore", "--disable-interactivity",
                           "--accept-source-agreements"], capture_output=True, timeout=seconds,
                          creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    return done.returncode == 0, done.stdout.decode("utf-8", "replace")


def show_file(path):
    """Opens the folder with this file selected."""
    if os.name == "nt":
        subprocess.Popen(f'explorer /select,"{path}"')


def open_path(path):
    os.startfile(str(path))


def tap_key(code, times=1):
    for _ in range(times):
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)


def lock():
    ctypes.windll.user32.LockWorkStation()


def is_locked():
    """True while Windows shows its lock screen."""
    if os.name != "nt":
        return False
    said = _session_locked()
    if said is not None:
        return said
    # The older way: programs can't reach the desktop that takes the password.
    user32 = ctypes.WinDLL("user32")
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    desktop = user32.OpenInputDesktop(0, False, 0x0100)
    if not desktop:
        return True
    user32.CloseDesktop(ctypes.c_void_p(desktop))
    return False


def _session_locked():
    """What Windows itself says about this login: True, False, or None if it doesn't say."""
    try:
        wts = ctypes.WinDLL("wtsapi32")
        found, size = ctypes.c_void_p(), ctypes.c_ulong()
        wts.WTSQuerySessionInformationW.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_ulong)]
        wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        # This session, WTSSessionInfoEx
        if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, ctypes.byref(found),
                                               ctypes.byref(size)):
            return None
        try:
            if size.value < 20:
                return None
            # Level, padding, session, state, then the flag: 0 locked, 1 unlocked
            flag = ctypes.cast(found, ctypes.POINTER(ctypes.c_int))[4]
        finally:
            wts.WTSFreeMemory(found)
        return {0: True, 1: False}.get(flag)
    except Exception:
        return None


def plugged_in():
    import psutil

    battery = psutil.sensors_battery()
    return battery is None or bool(battery.power_plugged)


def stay_awake(on):
    """Ask Windows not to sleep. The screen can still turn off.

    Windows ties this to the calling thread, so always call it from the same one.
    It ends by itself when Peggy closes.
    """
    if os.name == "nt":
        # ES_CONTINUOUS, plus ES_SYSTEM_REQUIRED while on
        ctypes.windll.kernel32.SetThreadExecutionState(
            ctypes.c_uint(0x80000001 if on else 0x80000000))


def shortcut_path(place):
    """Where Peggy's shortcut lives: place is "Startup" or "Desktop"."""
    if os.name != "nt":
        return None
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
         f"[Environment]::GetFolderPath('{'Startup' if place == 'Startup' else 'Desktop'}')"],
        capture_output=True, timeout=40, creationflags=NO_WINDOW).stdout
    folder = out.decode("utf-8-sig", "replace").strip()
    return Path(folder, "Peggy.lnk") if folder else None


def set_shortcut(place, on):
    """Add or remove Peggy's own shortcut. Returns True if it exists afterwards."""
    path = shortcut_path(place)
    if path is None:
        return False
    if not on:
        path.unlink(missing_ok=True)
        return False
    # Paths go in as data, never as part of the command.
    # At login she runs without any window, so pythonw instead of start.bat.
    quiet = place == "Startup"
    target = ROOT / ".venv" / "Scripts" / "pythonw.exe" if quiet else ROOT / "start.bat"
    env = {**os.environ, "PEGGY_LINK": str(path), "PEGGY_START": str(target),
           "PEGGY_HOME": str(ROOT), "PEGGY_ICON": str(ROOT / "peggy" / "peggy-mark.ico"),
           "PEGGY_ARGS": "main.py --no-window" if quiet else ""}
    subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:PEGGY_LINK);"
         "$l.TargetPath = $env:PEGGY_START; $l.Arguments = \"$env:PEGGY_ARGS\";"
         "$l.WorkingDirectory = $env:PEGGY_HOME; $l.IconLocation = $env:PEGGY_ICON;"
         "$l.WindowStyle = 7; $l.Description = 'Peggy'; $l.Save()"],
        env=env, capture_output=True, timeout=40, creationflags=NO_WINDOW)
    return path.exists()


def full_speed():
    """Stop Windows from running Peggy and her AI engine on the slow, power-saving cores.

    Windows does that to programs without a window in front. Only Peggy's own
    processes and Ollama's are touched.
    """
    if os.name != "nt":
        return 0
    import psutil

    class Throttling(ctypes.Structure):
        _fields_ = [("version", ctypes.c_ulong), ("control", ctypes.c_ulong),
                    ("state", ctypes.c_ulong)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    me = psutil.Process()
    ids = {me.pid, *(p.pid for p in me.children(recursive=True) if not p.name().lower().startswith("ffmpeg"))}
    ids |= {p.pid for p in psutil.process_iter(["name"])
            if (p.info["name"] or "").lower().startswith("ollama")}
    done = 0
    for pid in ids:
        handle = kernel.OpenProcess(0x0200, False, pid)       # may set information
        if not handle:
            continue
        handle = ctypes.c_void_p(handle)
        off = Throttling(1, 1, 0)                              # execution speed: never throttle
        done += bool(kernel.SetProcessInformation(handle, 4, ctypes.byref(off),
                                                  ctypes.sizeof(off)))
        kernel.SetPriorityClass(handle, 0x8000)                # above normal
        kernel.CloseHandle(handle)
    return done


def tap_together(*codes):
    """Press several keys at once, such as the Windows key and D."""
    for code in codes:
        ctypes.windll.user32.keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        ctypes.windll.user32.keybd_event(code, 0, 2, 0)


def drives():
    """Letters of the fixed drives on this laptop, such as ["C", "D"]."""
    if os.name != "nt":
        return []
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return [chr(65 + i) for i in range(26)
            if mask >> i & 1 and ctypes.windll.kernel32.GetDriveTypeW(chr(65 + i) + ":\\") == 3]


def battery():
    """Percent left, or 100 without a battery."""
    import psutil

    b = psutil.sensors_battery()
    return 100 if b is None else b.percent


def _peggy_window():
    """The handle of her window, also when it is hidden."""
    from ctypes import wintypes

    user, found = ctypes.WinDLL("user32"), []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def look(handle, _):
        title, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user.GetWindowTextW(wintypes.HWND(handle), title, 64)
        user.GetClassNameW(wintypes.HWND(handle), kind, 64)
        if title.value == "Peggy" and kind.value.startswith("Chrome_WidgetWin"):
            found.append(handle)
        return True

    user.EnumWindows(look, 0)
    return wintypes.HWND(found[0]) if found else None


def window_state():
    """"none", "hidden" or "open"."""
    if os.name != "nt":
        return "none"
    user, handle = ctypes.WinDLL("user32"), _peggy_window()
    if not handle:
        return "none"
    return "open" if user.IsWindowVisible(handle) and not user.IsIconic(handle) else "hidden"


def window_in_front():
    """True when her own window is the one being used."""
    if os.name != "nt":
        return False
    from ctypes import wintypes

    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND
    mine = _peggy_window()
    return bool(mine) and user.GetForegroundWindow() == mine.value


def show_window():
    """Bring her window forward at full size. False if there isn't one."""
    from ctypes import wintypes

    if os.name != "nt":
        return False
    user, handle = ctypes.WinDLL("user32"), _peggy_window()
    if not handle:
        return False
    area = wintypes.RECT()
    user.SystemParametersInfoW(48, 0, ctypes.byref(area), 0)      # screen without the taskbar
    wide, high = 1180, 780
    user.ShowWindow(handle, 9)
    user.SetWindowPos(handle, wintypes.HWND(-2), (area.right - wide) // 2,
                      max(0, (area.bottom - high) // 2), wide, high, 0x0040)
    user.SetForegroundWindow(handle)
    return True


_screen = {"on": None, "keep": []}


def watch_screen(changed):
    """Calls changed("on", "off" or "dim") when Windows switches the screen."""
    if os.name != "nt":
        return
    from ctypes import wintypes

    class Guid(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                    ("d", ctypes.c_ubyte * 8)]

    class Setting(ctypes.Structure):
        _fields_ = [("which", Guid), ("length", wintypes.DWORD), ("value", wintypes.DWORD)]

    Heard = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p)

    class Listener(ctypes.Structure):
        _fields_ = [("call", Heard), ("context", ctypes.c_void_p)]

    @Heard
    def heard(_, kind, setting):
        try:
            if kind == 0x8013 and setting:               # a power setting changed
                value = ctypes.cast(setting, ctypes.POINTER(Setting)).contents.value
                _screen["on"] = value == 1
                changed({0: "off", 1: "on"}.get(value, "dim"))
        except Exception:
            pass
        return 0

    # GUID_CONSOLE_DISPLAY_STATE
    which = Guid(0x6FE69556, 0x704A, 0x47A0,
                 (ctypes.c_ubyte * 8)(0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47))
    listener, handle = Listener(heard, None), ctypes.c_void_p()
    ctypes.WinDLL("powrprof").PowerSettingRegisterNotification(
        ctypes.byref(which), 2, ctypes.byref(listener), ctypes.byref(handle))
    _screen["keep"] = [heard, listener, handle]          # Windows still uses them


def light_screen(busy):
    """Turn the screen on and keep it on while busy() is true, and a little longer."""
    if os.name != "nt" or _screen.get("lighting"):
        return
    import threading
    import time

    def light():
        _screen["lighting"] = True
        try:
            kernel, user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
            kernel.SetThreadExecutionState(ctypes.c_uint(0x80000003))     # this thread only
            user.mouse_event(1, 1, 0, 0, 0)               # the smallest movement there is
            user.mouse_event(1, ctypes.c_ulong(-1), 0, 0, 0)
            began = last = time.monotonic()
            while time.monotonic() - last < 6 and time.monotonic() - began < 120:
                if busy():
                    last = time.monotonic()
                time.sleep(0.2)
        finally:
            ctypes.WinDLL("kernel32").SetThreadExecutionState(ctypes.c_uint(0x80000000))
            _screen["lighting"] = False

    threading.Thread(target=light, daemon=True).start()


def screen_is_on():
    """True, False, or None when unknown."""
    return _screen["on"]
