# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Lets Peggy see and use what is on the screen, through Windows' accessibility system.

She works with named buttons and fields, not pictures. Password fields are never
touched, and risky buttons need a yes (see RISKY).
"""
import re
import time

from .log import log

RISKY = re.compile(
    r"\b(?:send|delete|remove|erase|discard|empty|pay|buy|purchase|order|checkout|place|submit|"
    r"post|publish|share|install|uninstall|format|reset|transfer|withdraw|subscribe|sign|"
    r"accept|agree|allow|authori[sz]e|approve|confirm|run|don'?t save|shut ?down|restart|"
    r"log ?out|block|unfriend|leave)\b", re.I)
SECRET = re.compile(r"password|passcode|\bpin\b|cvv|security code|card number|one.?time code|\botp\b",
                    re.I)
KINDS = {"ButtonControl": "button", "EditControl": "field", "HyperlinkControl": "link",
         "CheckBoxControl": "checkbox", "ComboBoxControl": "list box", "ListItemControl": "item",
         "MenuItemControl": "menu", "TabItemControl": "tab", "RadioButtonControl": "option",
         "TreeItemControl": "item", "DocumentControl": "text area", "SplitButtonControl": "button"}
REPLACE = re.compile(r"\bsearch|\bfind\b|address and|address bar|\burl\b|start a new chat", re.I)   # type over what is there
SKIP = r"(?i)^\s*skip(?: ?ads?)?\s*$"         # not "Skip navigation"
BROWSER = re.compile(r"(?:Google Chrome|Microsoft\W*Edge|Mozilla Firefox|Brave|Opera)(?: \(.*\))?$|(?:Google Chrome|Microsoft\W*Edge)\b.*$")
KEYS = {"enter": "{Enter}", "escape": "{Esc}", "esc": "{Esc}", "tab": "{Tab}", "up": "{Up}",
        "down": "{Down}", "left": "{Left}", "right": "{Right}", "page down": "{PageDown}",
        "page up": "{PageUp}", "home": "{Home}", "end": "{End}", "backspace": "{Back}",
        "space": "{Space}", "copy": "{Ctrl}c", "paste": "{Ctrl}v", "undo": "{Ctrl}z",
        "save": "{Ctrl}s", "select all": "{Ctrl}a", "find": "{Ctrl}f", "new tab": "{Ctrl}t",
        "back": "{Alt}{Left}", "refresh": "{F5}", "full screen": "{F11}"}


def program(w):
    """The program a window belongs to, such as "telegram". Some windows only show the name of a chat."""
    import ctypes

    try:
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, w.ProcessId))
        if not handle:
            return ""
        path, size = ctypes.create_unicode_buffer(600), ctypes.c_uint32(600)
        kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        kernel.CloseHandle(handle)
        return path.value.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    except (AttributeError, OSError):
        return ""


def named(w, want):
    return want in w.Name.lower() or len(want) > 3 and want in program(w)


class Hands:
    def __init__(self):
        self.seen = []
        self.window = None

    @staticmethod
    def _auto():
        import uiautomation as auto

        auto.SetGlobalSearchTimeout(2)
        return auto

    def windows(self, auto):
        """Open windows, front one first, without Peggy's own."""
        found = []
        for w in auto.GetRootControl().GetChildren():
            if w.Name and w.Name not in ("Peggy", "Peggy pop-up") and w.ControlTypeName in (
                    "WindowControl", "PaneControl") and w.ClassName not in (
                    "Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"):
                box = w.BoundingRectangle
                if box.width() > 50 and box.height() > 50:
                    found.append(w)
        return found

    def titles(self):
        """The names of the open windows, front one first."""
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            return [w.Name for w in self.windows(auto)]

    def look(self, limit=70, seconds=5, words=False, name=""):
        """Names what can be clicked or typed in, in the window you are using.

        With words, also what is written there, for guiding you through it."""
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            open_now = self.windows(auto)
            if not open_now:
                return "No windows are open."
            want = name.lower().strip()
            self.window = next((w for w in open_now if want and named(w, want)), open_now[0])
            self.seen = []
            lines, stop = [], time.monotonic() + seconds
            for control, _ in auto.WalkControl(self.window, maxDepth=22):
                if time.monotonic() > stop or len(self.seen) >= limit:
                    break
                kind = KINDS.get(control.ControlTypeName)
                name = " ".join((control.Name or "").split())[:70]
                if words and control.ControlTypeName == "TextControl" and not control.IsOffscreen:
                    text = " ".join((control.Name or "").split())[:300]
                    if len(text) > 1 and not any(text in line for line in lines[-6:]):
                        lines.append("text: " + text)
                    continue
                if not kind or not (name or kind == "field") or control.IsOffscreen:
                    continue
                self.seen.append(control)
                note = " (secret, not for you)" if self._secret(control) else ""
                lines.append(f"{len(self.seen)}. {kind}: {name or 'unnamed'}{note}")
            others = ", ".join(w.Name[:40] for w in open_now[1:7])
            return (f"Window: {self.window.Name[:80]}\n" + "\n".join(lines or ["Nothing named."])
                    + (f"\nOther open windows: {others}" if others else ""))

    def read(self, name="", seconds=5, most=500):
        """The words in a window: (its title, its text). Fields marked secret are skipped."""
        auto = self._auto()
        want = name.lower().strip()
        with auto.UIAutomationInitializerInThread():
            open_now = self.windows(auto)
            window = next((w for w in open_now if want and named(w, want)),
                          None if want else (open_now or [None])[0])
            if window is None:
                return None, ""
            words, stop = [], time.monotonic() + seconds
            for control, _ in auto.WalkControl(window, maxDepth=22):
                if time.monotonic() > stop or sum(map(len, words)) > most:
                    break
                if control.ControlTypeName in ("EditControl", "DocumentControl") and not self._secret(control) \
                        and not control.IsOffscreen:          # what is written inside, such as a sticky note
                    text = " ".join(self._written(control).split())[:600]
                    if text:
                        words.append(text)
                    continue
                if control.ControlTypeName not in ("TextControl", "HyperlinkControl", "ButtonControl",
                                                   "ListItemControl") or control.IsOffscreen:
                    continue
                text = " ".join((control.Name or "").split())
                if len(text) > 1 and not any(text in w or w in text for w in words[-6:]) and \
                        text.lower() not in ("close", "minimize", "maximize", "restore", "menu", "close note", "new note", "saved"):
                    words.append(text)
            return window.Name, re.sub(r"\s*\ufffc\s*", " ", ". ".join(w.rstrip(".") for w in words))[:most].strip()

    @staticmethod
    def _written(control):
        for look in (lambda: control.GetTextPattern().DocumentRange.GetText(700), lambda: control.GetValuePattern().Value):
            try:
                found = look()
                if found and found.strip():
                    return found
            except Exception:
                pass
        return ""

    @staticmethod
    def _front(window):
        try:
            window.SetActive()
        except Exception:
            window.SetFocus()

    @staticmethod
    def _secret(control):
        try:
            if control.ControlTypeName == "EditControl" and control.IsPassword:
                return True
        except Exception:
            pass
        return bool(SECRET.search(control.Name or "")) and control.ControlTypeName == "EditControl"

    def name_of(self, number):
        """The control's name, or None when there is no such number."""
        if not 1 <= number <= len(self.seen):
            return None
        return self.seen[number - 1].Name or "unnamed"

    def click(self, number):
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            control = self.seen[number - 1]
            self._front(self.window)
            for pattern, act in (("GetInvokePattern", "Invoke"), ("GetTogglePattern", "Toggle"),
                                 ("GetSelectionItemPattern", "Select")):
                try:
                    found = getattr(control, pattern, lambda: None)()
                    if found and getattr(found, act)(waitTime=0.3):
                        return
                except Exception:
                    pass
            control.Click(simulateMove=False, waitTime=0.3)

    def type(self, number, text):
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            control = self.seen[number - 1]
            if self._secret(control):
                return False
            self._front(self.window)
            try:
                control.SetFocus()
            except Exception:
                control.Click(simulateMove=False, waitTime=0.2)
            self.typed = (control.Name or "", time.monotonic())
            if REPLACE.search(control.Name or ""):
                auto.SendKeys("{Ctrl}a{Delete}", waitTime=0.1)
            # Braces are commands to SendKeys, so they are escaped.
            auto.SendKeys(re.sub(r"([{}])", r"{\1}", text), interval=0.005, waitTime=0.2)
            return True

    def searching(self):
        """The last thing typed went into a search box, so Enter only searches."""
        name, when = getattr(self, "typed", ("", 0.0))
        return bool(REPLACE.search(name)) and time.monotonic() - when < 20

    def size(self, name, how):
        """Minimise, maximise or restore one window. Returns its title or None."""
        import ctypes

        auto = self._auto()
        want = name.lower().strip()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if want in ("", "front", "this", "it", "current", "this window") or named(w, want):
                    ctypes.windll.user32.ShowWindow(w.NativeWindowHandle, {"min": 6, "max": 3}.get(how, 9))
                    return w.Name
        return None

    def copy_address(self):
        """Copy the web address of the browser page in front. Returns the page's title or None."""
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if w.ClassName in ("Chrome_WidgetWin_1", "MozillaWindowClass") and BROWSER.search(w.Name):
                    self._front(w)
                    time.sleep(0.3)
                    auto.SendKeys("{Ctrl}l", waitTime=0.2)
                    auto.SendKeys("{Ctrl}c", waitTime=0.2)
                    auto.SendKeys("{Esc}{Esc}", waitTime=0.1)
                    return BROWSER.sub("", w.Name).strip(" -\u2013\u2014") or "the page"
        return None

    def press(self, key):
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            front = self.windows(auto)
            if front:
                self._front(front[0])
            auto.SendKeys(KEYS[key], waitTime=0.3)

    def switch(self, name):
        """Bring a window forward. Returns its title or None."""
        auto = self._auto()
        want = name.lower()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if named(w, want):
                    self._front(w)
                    return w.Name
        return None

    def close(self, name):
        """Ask a window to close. Unsaved work still brings up its own question."""
        auto = self._auto()
        want = name.lower()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if named(w, want):
                    pattern = w.GetWindowPattern() if hasattr(w, "GetWindowPattern") else None
                    if pattern:
                        title = w.Name
                        pattern.Close()
                        return title
        return None

    def tab(self, do, name=""):
        """Close or reopen one browser tab, never the window. Returns the tab's title, or None."""
        auto = self._auto()
        want = name.lower().strip()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if w.ClassName not in ("Chrome_WidgetWin_1", "MozillaWindowClass") or not BROWSER.search(w.Name):
                    continue
                title = BROWSER.sub("", w.Name).strip(" -\u2013\u2014")
                self._front(w)
                time.sleep(0.3)
                if want and want not in title.lower():
                    tab = w.TabItemControl(searchDepth=30, RegexName="(?i).*" + re.escape(want) + ".*")
                    if not tab.Exists(maxSearchSeconds=2):
                        continue
                    title = tab.Name
                    chosen = tab.GetSelectionItemPattern()
                    if chosen:
                        chosen.Select()
                    else:
                        tab.Click(simulateMove=False)
                    time.sleep(0.4)
                auto.SendKeys("{Ctrl}w" if do == "close" else "{Ctrl}{Shift}t", waitTime=0.3)
                return title or "the tab"
        return None

    def press_button_in(self, window_word, button, seconds=45, pattern=False):
        """Wait for a window with this word in its title, then press a button in it."""
        auto = self._auto()
        stop = time.monotonic() + seconds
        with auto.UIAutomationInitializerInThread():
            while time.monotonic() < stop:
                try:
                    if self._press_in(auto, window_word, button, pattern):
                        return True
                except Exception as error:       # a page that is still loading, or a window that just closed
                    log.info("button: %r", error)
                time.sleep(1)
            try:
                for w in self.windows(auto)[:6]:
                    if window_word.lower() in w.Name.lower():
                        log.info("button: none fits. There are: %s", [c.Name[:30] for c, _ in auto.WalkControl(w, maxDepth=30)
                                 if c.ControlTypeName == "ButtonControl" and c.Name][:25])
            except Exception:
                pass
        return False

    def _press_in(self, auto, window_word, button, pattern):
        for w in self.windows(auto)[:6]:
            if window_word.lower() not in w.Name.lower():
                continue
            found = w.ButtonControl(searchDepth=40, **{"RegexName" if pattern else "Name": button})
            if found.Exists(maxSearchSeconds=3) and found.IsEnabled:
                time.sleep(0.6)
                press = found.GetInvokePattern()
                if press:
                    press.Invoke()
                else:
                    found.Click(simulateMove=False)
                return True
        return False

    def skip_ad(self):
        """Press YouTube's own Skip button if it is showing. True if it was there."""
        auto = self._auto()
        with auto.UIAutomationInitializerInThread():
            for w in self.windows(auto):
                if w.ClassName not in ("Chrome_WidgetWin_1", "MozillaWindowClass") or "youtube" not in w.Name.lower():
                    continue
                button = w.ButtonControl(searchDepth=45, RegexName=SKIP)
                if button.Exists(maxSearchSeconds=1):
                    press = button.GetInvokePattern()
                    if press:
                        press.Invoke()
                        time.sleep(0.8)
                    if not press or button.Exists(maxSearchSeconds=0.5):
                        self._front(w)
                        button.Click(simulateMove=False)
                    return True
        return False
