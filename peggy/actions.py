# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Everything Peggy is allowed to do.

The AI model can only pick from TOOLS at the bottom of this file. It can't run
commands of its own. To teach Peggy something new, write a method and add it
to TOOLS. If the action deletes, sends, installs or pays, call self.confirm()
first.
"""
import difflib
import functools
import json
import os
import re
import threading
import time
import webbrowser
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, quote_plus, urlparse

import requests

from . import system
from .recorder import Recorder
from .phone import NoPhone, Phone, dial
from .hands import KEYS, RISKY, Hands
from .config import ROOT
from .log import log
from .when import Reminders, spoken, understand

ALIASES = {"chrome": "google chrome", "edge": "microsoft edge",
           "vs code": "visual studio code", "vscode": "visual studio code",
           "code": "visual studio code", "powerbi": "power bi desktop",
           "power bi": "power bi desktop", "files": "file explorer",
           "explorer": "file explorer", "calc": "calculator",
           "power point": "powerpoint"}
SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
         "google": "https://www.google.com", "github": "https://github.com",
         "linkedin": "https://www.linkedin.com", "whatsapp": "https://web.whatsapp.com",
         "google drive": "https://drive.google.com", "kaggle": "https://www.kaggle.com",
         "claude": "https://claude.ai"}
FOLDERS = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"]
SKIP = {"node_modules", "__pycache__", "venv", "appdata", "site-packages", "program files",
        "program files (x86)", "windowsapps", "wpsystem", "xboxgames", "windows",
        "system volume information"}
NUMBERS = {w: i for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split(), 1)}
NUMBERS |= {"thirty": 30, "forty": 40}
NUMBERS |= {w: i for i, w in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth".split(), 1)}
# How "D drive" sounds when it is written down.
LETTERS = {"see": "c", "sea": "c", "cee": "c", "de": "d", "dee": "d", "the": "d", "di": "d",
           "ee": "e", "eff": "f", "ef": "f"}
WEATHER = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy",
           48: "foggy", 51: "drizzly", 53: "drizzly", 55: "drizzly", 61: "lightly rainy",
           63: "rainy", 65: "very rainy", 80: "showery", 81: "showery", 82: "very showery",
           95: "stormy", 96: "stormy", 99: "stormy"}
KINDS = {"pdf": {".pdf"}, "word": {".doc", ".docx"}, "excel": {".xls", ".xlsx", ".csv"},
         "powerpoint": {".ppt", ".pptx"}, "photo": {".jpg", ".jpeg", ".png"},
         "picture": {".jpg", ".jpeg", ".png"}, "image": {".jpg", ".jpeg", ".png"},
         "video": {".mp4", ".mkv", ".mov"}, "notebook": {".ipynb"}}
FILLER = {"my", "the", "a", "an", "file", "files", "document", "called", "named",
          "for", "me", "please", "folder", "app"}
# Files that run code when opened. Peggy asks first.
RUNS_CODE = {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".wsf",
             ".scr", ".com", ".reg", ".py", ".pyw", ".jar", ".lnk", ".hta", ".url",
             ".vbe", ".msix", ".appx", ".cpl", ".msc", ".pif", ".appinstaller"}

_CACHE = {}
# How names around here come out when they are misheard.
TOWNS = {"we also": "Sefwi Wiawso", "wiawso": "Sefwi Wiawso", "sefwi": "Sefwi Wiawso", "bekwai": "Sefwi Bekwai"}
MEANT = {"bb racing": "Beach Buggy Racing", "b b racing": "Beach Buggy Racing", "b.b. racing": "Beach Buggy Racing",
         "bebe racing": "Beach Buggy Racing", "big battery racing": "Beach Buggy Racing"}
NOTHING = re.compile(r"(?:a |an |the |my )?(?:reminder|remind(?: me)?|something|anything|nothing given|unspecified|not specified|"
                     r"unknown|none|n/?a|ask)", re.I)
SHELL = {"this pc": "shell:MyComputerFolder", "my pc": "shell:MyComputerFolder", "my computer": "shell:MyComputerFolder",
         "computer": "shell:MyComputerFolder", "recycle bin": "shell:RecycleBinFolder"}
BROWSERS = {"brave": "brave.exe", "edge": "msedge.exe", "chrome": "chrome.exe", "firefox": "firefox.exe"}
STORE = {"Beach Buggy Racing": "9WZDNCRDV0L0"}         # apps whose Store number is known
THAT_ONE = re.compile(r"(?:it|this|that|them|now|please|the (?:app|game)|(?:it|this|that) (?:now|please|for me)|(?:this|that) (?:one|app|game)"
                      r"|(?:the )?first(?: one)?|the button|)", re.I)
GUIDE = ("Shall I stay with you on this? I'd read what is in the window so I can tell you what to do, and "
         "that text goes to Google. I hide codes and email addresses. I'll keep listening, without my name, "
         "until you say you can leave me.")
HERE = re.compile(r"(?:|here|outside|home|(?:in |at )?my (?:current )?(?:location|town|area|place|city|house)"
                  r"|(?:the )?(?:current|user'?s?) (?:location|town|place))", re.I)


def sounds(text):
    """How a name sounds, roughly: "Chati" and "chatty" are the same."""
    text = "".join(words(text)).replace("ph", "f").replace("ck", "k").replace("y", "i").replace("ie", "i")
    return re.sub(r"(.)\1+", r"\1", text)


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def needs_unlock(action):
    """Refuses while Windows is locked, so a passer-by can't use Peggy to get in."""
    @functools.wraps(action)
    def guarded(self, *args, **kwargs):
        if system.is_locked():
            self.refused = True
            return "Your laptop is locked. Unlock it, and I'll do that."
        return action(self, *args, **kwargs)
    return guarded


def stays_here(action):
    """The answer holds private things (file names, notes, messages), so it never goes online."""
    @functools.wraps(action)
    def marked(self, *args, **kwargs):
        self.private = True
        return action(self, *args, **kwargs)
    return marked


FILES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".txt", ".md",
         ".mp3", ".mp4", ".mkv", ".mov", ".wav", ".zip", ".rar", ".py", ".ipynb", ".html", ".json", ".sql", ".pbix"}


class Actions:
    def __init__(self, confirm, home=None, extra=()):
        self.confirm = confirm          # confirm("question") -> True or False
        self.home = Path(home or Path.home())
        # "auto" looks on every other fixed drive too.
        self.extra = [Path(d + ":/") for d in system.drives() if d != "C"] \
            if extra == "auto" else [Path(p) for p in extra]
        self.reminders = Reminders(self.home / "reminders.json" if home else None)
        self._results, self._shown_at = [], 0.0
        self.index = None               # names of files and folders, so searching is instant
        self.halted = lambda: False     # True when the user says stop
        self.allow_screen = None        # called when the user allows "Use my screen"
        self.doing = ""                 # the step she is on, for the pop-up
        self.digits, self.country = "", "233"
        self.words_file = (self.home if home else ROOT) / "words.json"
        self.store_file = (self.home if home else ROOT) / "store.json"
        self.tell = lambda text: None   # says something later, when a long job is done
        self.guiding = None             # what she is walking you through, and in which window
        self.guide_file = (self.home if home else ROOT) / "guide.json"
        self.paused = self._load(self.guide_file, None)      # where you stopped last time
        if not self.paused or time.time() - self.paused.get("when", 0) > 86400:
            self.paused = None
        self.unsent = None              # (person, message) waiting for a phone number
        self.unsent_by = "send_whatsapp"    # and how it goes out once the number is known
        self.private = False            # the last answer must stay on this laptop
        self.in_live = False            # during a live conversation
        self.stop_live = lambda: "Live voice is already off."
        self.about_now = lambda: ""     # which voice she has now, and so on
        self.phone = Phone()
        self.recorder = Recorder()
        self.message_until = 0.0
        self.message_for = None         # "What should I say to Mike?"
        self._apps = None
        self.waiting = None             # (question, action) that needs a yes first
        self.memory_file = (self.home if home else ROOT) / "memory.json"
        self.creator = "the person who set me up"
        self.wants_number = None        # a contact whose phone number is missing
        self.screen_allowed = False     # the "Use my screen" switch
        self.hands = Hands()
        self.contacts_file = (self.home if home else ROOT) / "contacts.json"
        self.unfinished = None          # a reminder that still needs a time
        self.untitled = None            # a reminder that still needs a subject
        self.installing = {}            # app: how far it is, in words
        self.place = (None, 0.0)        # the folder you opened last, and when
        self.sound = lambda samples, rate: None       # plays something that isn't speech
        self.browser = ("", 0.0)        # the one you asked for, and when
        self.refused = False            # something needed an unlocked laptop
        self.asked_town = False         # "Which town are you in?"
        self.town_file = (self.home if home else ROOT) / "town.json"

    @property
    def results(self):
        """The last list of files, for "open 2". It is forgotten after five minutes."""
        return self._results if time.monotonic() - self._shown_at < 300 else []

    @results.setter
    def results(self, found):
        self._results, self._shown_at = found, time.monotonic()

    # ---- apps, sites and folders
    def apps(self):
        if self._apps is None:
            try:
                self._apps = system.list_apps()
            except Exception:
                return {}
        return self._apps

    def match_app(self, name):
        want = " ".join(words(name))
        want = ALIASES.get(want, want)
        if not want:
            return None
        by_name = {" ".join(words(n)): n for n in self.apps()}
        if want in by_name:
            return by_name[want]
        have = set(want.split())
        partial = [n for n in by_name if have <= set(n.split())]
        if partial:
            return by_name[min(partial, key=len)]
        close = difflib.get_close_matches(want, by_name, n=1, cutoff=0.8)
        return by_name[close[0]] if close else None

    def match_folder(self, name):
        want = " ".join(w for w in words(name) if w not in FILLER)
        for f in FOLDERS:
            if want in (f.lower(), f.lower().rstrip("s")):
                for base in self.bases():
                    if (base / f).is_dir():
                        return base / f
        return None

    @staticmethod
    def _called(place):
        return f"your {place.drive[0]} drive" if place.drive and place == Path(place.anchor) else f"your {place.name} folder"

    def _enter(self, path):
        """Opens a folder and remembers that you are in it. A file is opened as usual."""
        if not path.is_dir():
            return self.open_file(path)
        system.open_path(path)
        self.place = (path, time.monotonic())
        return f"Opening {self._called(path)}."

    @staticmethod
    def _inside(place, name):
        """Something directly inside a folder: by its name, or else by how it sounds."""
        want = [w for w in words(name) if w not in FILLER] or words(name)
        try:
            items = sorted(place.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return None
        return next((p for p in items if want in (words(p.name), words(p.stem))), None) or \
            next((p for p in items if len(sounds(p.stem)) > 2 and sounds(p.stem) == sounds(" ".join(want))), None)

    @needs_unlock
    def open(self, name):
        """Open anything by name: a folder, app, website or file."""
        name = name.strip()
        number = self.number(name)
        if number and self.results:
            return self.open_number(number)
        if re.fullmatch(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+/\S*", name):
            return self.open_website(name)
        m = re.fullmatch(r"(?:the |my )?(.+?)(?: folder| file)? (?:in|on|inside|from) (?:the |my )?(.+)", name, re.I)
        place = m and self.find_folder(m[2])
        if place:                         # "the Games folder in the D drive"
            inside = self._inside(place, m[1])
            return self._enter(inside) if inside else f"There is no {m[1]} in {self._called(place)}."
        drive = self.match_drive(name)
        if drive:
            return self._enter(drive)
        folder = self.match_folder(name)
        if folder:
            return self._enter(folder)
        place, when = self.place          # "Go to Games", with your D drive just opened
        if place and time.monotonic() - when < 300:
            inside = self._inside(place, name)
            if inside:
                return self._enter(inside)
        bare = " ".join(w for w in words(name) if w not in FILLER)
        if name.lower().strip() in SHELL:
            system.open_link(SHELL[name.lower().strip()])
            return f"Opening {name}."
        app = self.match_app(bare)
        if app:
            system.launch_app(self.apps()[app])
            exe = next((e for word, e in BROWSERS.items() if word in app.lower()), None)
            if exe:                       # "open Brave and search for..."
                self.browser = (exe, time.monotonic())
            self.results = []              # "the first one" no longer means that old list
            return f"Opening {app}."
        if bare in SITES:
            return self.open_website(SITES[bare])
        folder = self.named_folder(bare)
        if folder:
            return self._enter(folder)
        # A real file wins over a web address, so "report.md" isn't a website.
        found = self.search(name)
        if found:
            return self.offer(found, name)
        found = self.nearly(name)
        if found:
            return self.offer(found, name)
        if re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?", name) and Path(name).suffix.lower() not in FILES:
            return self.open_website(name)
        return f"I couldn't find an app, website or file called {name}."

    @staticmethod
    def number(text):
        """4 for "4", "number four" or "the fourth one". Otherwise None."""
        rest = [w for w in words(text) if w not in
                ("number", "the", "one", "item", "file", "folder", "option", "no")]
        if not rest and "one" in words(text):
            return 1
        if len(rest) == 2 and rest[0] in ("twenty", "thirty") and NUMBERS.get(rest[1], 10) < 10:
            return (20 if rest[0] == "twenty" else 30) + NUMBERS[rest[1]]
        if len(rest) != 1:
            return None
        word = re.sub(r"(?<=\d)(?:st|nd|rd|th)$", "", rest[0])
        value = int(word) if word.isdigit() else NUMBERS.get(word)
        return value if value and value <= 40 else None

    @staticmethod
    def match_drive(text):
        m = re.search(r"\b(\w+)(?:\s*:)?[\s-]+(?:drive|partition|disk)\b", text.lower())
        letter = m and LETTERS.get(m[1], m[1])
        if letter and letter.upper() in system.drives():
            return Path(letter.upper() + ":/")
        return None

    def find_folder(self, text):
        """A drive, one of your main folders, or any folder with that name."""
        place = self.match_drive(text) or self.match_folder(text)
        if place:
            return place
        want = [w for w in words(text) if w not in FILLER]
        if not want:
            return None
        hits = [p for p in self.places(folders=True)
                if all(w in p.name.lower() for w in want)]
        return min(hits, key=lambda p: (len(p.parts), len(p.name))) if hits else None

    @stays_here
    @needs_unlock
    def list_folder(self, place):
        folder = self.find_folder(place)
        if not folder:
            return f"I couldn't find a folder called {place}."
        try:
            inside = [p for p in folder.iterdir()
                      if p.name[0] not in ".$~" and p.name.lower() not in
                      ("desktop.ini", "system volume information", "thumbs.db")]
        except OSError:
            return "Windows won't let me look in there."
        folders = sorted((p for p in inside if p.is_dir()), key=lambda p: p.name.lower())
        files = sorted((p for p in inside if not p.is_dir()), key=lambda p: p.name.lower())
        name = f"{folder.drive[0]} drive" if folder == Path(folder.anchor) else folder.name
        if not inside:
            return f"{name} is empty."
        self.results = (folders + files)[:40]
        count = " and ".join(f"{len(k)} {w if len(k) != 1 else w[:-1]}" for k, w in
                             ((folders, "folders"), (files, "files")) if k)
        more = "" if len(inside) <= 40 else f" Here are the first 40 of {len(inside)}."
        return (f"{name} has {count}.{more} Say open and a number.\n" + self.numbered(
            [p.name + ("  (folder)" if p.is_dir() else "") for p in self.results]))

    @staticmethod
    def numbered(names):
        return "\n".join(f"  {i}. {n if len(n) < 56 else n[:34] + '...' + n[-18:]}"
                         for i, n in enumerate(names, 1))

    def _browse(self, url):
        """Your usual browser, or the one you asked for in the last ten minutes."""
        exe, when = self.browser
        if exe and time.monotonic() - when < 600:
            try:
                return os.startfile(exe, arguments=url)
            except (OSError, AttributeError) as error:
                log.info("browser: %r", error)
        webbrowser.open(url)

    @needs_unlock
    def open_website(self, address):
        url = address.strip()
        if "://" not in url:
            url = "https://" + url
        parts = urlparse(url)
        if parts.scheme not in ("http", "https") or "." not in (parts.hostname or ""):
            return "That doesn't look like a web address."
        self._browse(url)
        return f"Opening {parts.hostname.removeprefix('www.')}."

    @needs_unlock
    def search_web(self, query):
        self._browse("https://www.google.com/search?q=" + quote_plus(query))
        return f"Searching the web for {query}."

    # ---- files
    def bases(self):
        # Windows often moves Desktop and Documents into OneDrive.
        return [p for p in sorted(self.home.glob("OneDrive*")) if p.is_dir()] + [self.home]

    def walk(self, folders=False, seconds=6):
        """Files (or folders) in your folders and other drives, nearest the top first."""
        stop, seen = time.monotonic() + seconds, set()
        line = deque([b / f for b in self.bases() for f in FOLDERS if (b / f).is_dir()]
                     + [p for p in self.extra if p.is_dir()])
        while line and time.monotonic() < stop:
            here = line.popleft()
            real = os.path.realpath(here)
            if real in seen:
                continue
            seen.add(real)
            try:
                items = list(os.scandir(here))
            except OSError:
                continue
            for item in items:
                try:
                    is_folder = item.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_folder:
                    if item.name.lower() in SKIP or item.name[0] in ".$":
                        continue
                    line.append(Path(item.path))
                if is_folder == folders:
                    yield Path(item.path)

    def keep_index(self, over):
        """Remember names in the background, and look again every 20 minutes."""
        while not over():
            began, names = time.monotonic(), []
            for folders in (True, False):
                for path in self.walk(folders, seconds=90):
                    names.append((folders, str(path)))
                    if len(names) > 200_000 or over():
                        break
            self.index = names
            log.info("knows %s names of files and folders, found in %.0fs", len(names),
                     time.monotonic() - began)
            while not over() and time.monotonic() - began < 1200:
                time.sleep(2)

    def places(self, folders=False, seconds=6):
        if self.index is None:
            yield from self.walk(folders, seconds)
            return
        known = set()
        for path in self.walk(folders, seconds=0.8):       # what is new near the top
            known.add(str(path))
            yield path
        for is_folder, name in self.index:
            if is_folder == folders and name not in known:
                yield Path(name)

    def search(self, query, limit=5, seconds=6):
        want = [w for w in words(query) if w not in FILLER]
        kinds = [k for k in (w.rstrip("s") for w in want) if k in KINDS]
        exts = set().union(*(KINDS[k] for k in kinds)) if kinds else None
        want = [w for w in want if w.rstrip("s") not in KINDS]
        if not want:
            return []
        hits = []
        for path in self.places(seconds=seconds):
            low = path.name.lower()
            if low.startswith(("~$", ".")) or exts and path.suffix.lower() not in exts:
                continue
            have = words(path.name)
            # Short words must match whole, so "cv" doesn't find "cvs2".
            if all(w in have or (len(w) > 3 and w in low) for w in want):
                try:
                    hits.append((path, path.stat().st_mtime))
                except OSError:
                    pass
        joined = " ".join(want)

        def rank(hit):
            stem = " ".join(words(hit[0].stem))
            # Exact name first, then a document before a program, then the newest.
            return (stem != joined, hit[0].suffix.lower() in RUNS_CODE, -hit[1])

        return [p for p, _ in sorted(hits, key=rank)[:limit]]

    def named_folder(self, name):
        """A folder anywhere with exactly this name. The one nearest the top wins."""
        want = words(name)
        if not want:
            return None
        same = [p for p in self.places(folders=True) if words(p.name) == want]
        return min(same, key=lambda p: len(p.parts), default=None)

    def nearly(self, query):
        """Files and folders whose name sounds the same: "Osewusu photo" is "Osei-Wusu_Photo"."""
        ending = Path(query).suffix.lower()
        want = "".join(words(Path(query).stem if ending in FILES else query))
        if len(want) < 3:
            return []
        close, sound = [], sounds(want)
        for path in self.places(seconds=6):
            have = "".join(words(path.stem))
            if sounds(have) == sound and (ending not in FILES or path.suffix.lower() == ending):
                close.append((-1.0, len(path.parts), path))
                continue
            if len(want) < 6:
                continue
            if abs(len(have) - len(want)) > 4 or ending in FILES and path.suffix.lower() != ending:
                continue
            alike = difflib.SequenceMatcher(None, want, have).ratio()
            if alike >= .84:
                close.append((-alike, len(path.parts), path))
        close.sort(key=lambda c: c[:2])
        return [c[2] for c in close[:5]]

    def offer(self, found, query):
        exact = " ".join(w for w in words(query) if w not in FILLER)
        if len(found) == 1 or (exact == " ".join(words(found[0].stem))
                               and exact != " ".join(words(found[1].stem))):
            return self.open_file(found[0])
        return self.show(found)

    def show(self, found, say="Say open and the number."):
        self.results, self.private = found, True
        return (f"I found {len(found)}. {say}\n" + self.numbered(
            [f"{p.name}  ({p.parent.name or p.drive})" for p in found]))

    @stays_here
    @needs_unlock
    def find_files(self, query):
        found = self.search(query) or self.nearly(query)
        return self.show(found) if found else f"I found no files or folders matching {query}."

    @needs_unlock
    def open_number(self, number):
        if not 1 <= number <= len(self.results):
            return "I don't have a file with that number. Ask me to find it first."
        return self.open_file(self.results[number - 1])

    def open_file(self, path, sure=False):
        if path.suffix.lower() in RUNS_CODE and not sure:
            # Asked the same way as everything else, so live voice can answer it too.
            self.waiting = (f"{path.name} is a program or script. Run it?", lambda: self.open_file(path, True))
            return "waiting"
        try:
            system.open_path(path)
        except OSError:
            return f"Windows couldn't open {path.name}."
        return f"Opening {path.name}."

    # ---- laptop
    def volume(self, change):
        change = str(change).lower().strip().rstrip("%")
        if change == "mute":
            system.tap_key(0xAD)
            return "Done."
        if change in ("up", "down"):
            system.tap_key(0xAF if change == "up" else 0xAE, 5)
            return f"Volume {change}."
        if change.isdigit() and int(change) <= 100:
            system.tap_key(0xAE, 50)                 # each tap is 2 percent
            system.tap_key(0xAF, round(int(change) / 2))
            return f"Volume set to about {change} percent."
        return "Tell me up, down, mute, or a number from 0 to 100."

    def lock_laptop(self):
        system.lock()
        return "Locking."

    def laptop_status(self):
        import psutil

        battery = psutil.sensors_battery()
        text = ""
        if battery:
            state = "charging" if battery.power_plugged else "not charging"
            text = f"Battery is at {round(battery.percent)} percent, {state}. "
        free = psutil.disk_usage(str(self.home)).free / 1e9
        return text + (f"Memory is {round(psutil.virtual_memory().percent)} percent used, "
                       f"and you have {free:.0f} gigabytes of storage free.")

    def date_time(self):
        now = datetime.now()
        return f"It's {now:%H:%M} on {now:%A}, {now.day} {now:%B %Y}."

    def media(self, change):
        change = change.lower()
        code = 0xB0 if "next" in change or "skip" in change else \
            0xB1 if "prev" in change or "back" in change else 0xB3
        system.tap_key(code)
        return "Okay."

    @needs_unlock
    def skip_ad(self):
        off = self._screen()
        if off:
            return off
        if self.hands.skip_ad():
            log.info("ad: skipped")
            return "Skipped the ad."

        def wait():
            for _ in range(12):
                time.sleep(2)
                try:
                    if self.hands.skip_ad():
                        return log.info("ad: skipped when its button came")
                except Exception as error:
                    log.info("ad: %r", error)
            log.info("ad: no skip button came")
        threading.Thread(target=wait, daemon=True).start()
        return "There's no Skip button yet. I'll press it if one comes. Some ads can't be skipped."

    def screenshot(self):
        if system.is_locked():
            return "Your laptop is locked. Unlock it first."
        system.tap_together(0x5B, 0x2C)
        return "Saved in Pictures, Screenshots."

    def show_desktop(self):
        system.tap_together(0x5B, 0x44)
        return "Here's your desktop."

    def hear_number(self, digits):
        """A phone number said aloud, perhaps in pieces. It never goes online."""
        self.digits = digits if len(digits) >= 9 or not self.digits else self.digits + digits
        plain = re.sub(r"\D", "", self.digits)
        if len(plain) < 9 or (plain.startswith("0") and len(plain) < 10):
            return "And the rest?"
        number, self.digits, name = plain, "", self.wants_number

        def keep():
            if not self.save_contact(name, number, self.country):
                return "That number doesn't look right. Say it again, or type it."
            waiting, self.unsent = self.unsent, None
            return getattr(self, self.unsent_by)(*waiting) if waiting else f"Saved {name}."

        self.waiting = (f"Is {name}'s number {' '.join(number)}?", keep)
        return "waiting"

    def my_town(self, places):
        """Your answer to "Which town are you in?", which may name a region too."""
        for place in places:
            spot = self._find_town(place.title(), only_home=True)
            if spot:
                self.town_file.write_text(json.dumps({"town": spot["name"]}), encoding="utf-8")
                self.asked_town = False
                return self.weather(spot["name"])
        return f"I couldn't find {places[0].title()} in Ghana. Try the nearest big town."

    def _find_town(self, place, only_home=False):
        import requests

        place = TOWNS.get(place.lower().strip(), place)
        for name in (place, "Sefwi " + place):         # many towns there are listed that way
            found = requests.get("https://geocoding-api.open-meteo.com/v1/search",
                                 params={"name": name, "count": 10}, timeout=6).json().get("results") or []
            # Small Ghanaian towns share names with places elsewhere.
            home = [p for p in found if p.get("country_code") == "GH"]
            same = [p for p in home if p["name"].lower() == name.lower()]
            if same or (only_home and home):
                return (same or home)[0]
            # "Silane" is not Silanes in Spain: elsewhere, the name must match.
            away = [p for p in found if p["name"].lower() == name.lower()]
            if away and not only_home:
                return away[0]
        return None

    def weather(self, place):
        import requests

        place = re.sub(r"\b(?:today|tomorrow|now)\b", "", place).strip(" ?.,")
        if HERE.fullmatch(place):
            place = self._load(self.town_file, {}).get("town", "")
            if not place:
                self.asked_town = True
                return "Which town are you in? I'll remember it."
        self.asked_town = False
        try:
            spot = self._find_town(re.split(r",", place)[0])
            if not spot:
                return f"I couldn't find a place called {place}. Try the nearest big town."
            w = requests.get("https://api.open-meteo.com/v1/forecast", timeout=6, params={
                "latitude": spot["latitude"], "longitude": spot["longitude"],
                "current": "temperature_2m,weather_code", "forecast_days": 2, "timezone": "auto",
                "daily": "temperature_2m_max,precipitation_probability_max"}).json()
            now, day = w["current"], w["daily"]
            return (f"In {spot['name']}, {spot.get('country', '')} it's "
                    f"{round(now['temperature_2m'])} degrees and "
                    f"{WEATHER.get(now['weather_code'], 'changeable')}. Today's high is "
                    f"{round(day['temperature_2m_max'][0])}, with a "
                    f"{day['precipitation_probability_max'][0]} percent chance of rain. Tomorrow: "
                    f"{round(day['temperature_2m_max'][1])} degrees, "
                    f"{day['precipitation_probability_max'][1]} percent.")
        except (requests.RequestException, ValueError, KeyError, IndexError):
            return "I couldn't get the weather. Check the internet."

    # ---- reminders
    def set_reminder(self, what, when):
        time_ = understand(when)
        if not time_:
            self.unfinished = what
            return "When should I remind you? Say something like in 10 minutes, or at 5 pm."
        what = re.sub(r"^(?:['\u2019]?s?['\u2019]? ?time\b)?\W*(?:(?:to|that|about)\s+)?", "", what.strip(" .,")).strip(" .,'\u2019")
        what = re.sub(r"\s*['\u2019]s?\s*time$|\s*['\u2019]$", "", what) or "your timer"
        if NOTHING.fullmatch(what):              # a reminder about "reminder" helps nobody
            self.untitled = None if self.in_live else when
            return "What should I remind you about?"
        self.reminders.add(what, time_)
        return f"Okay. I'll remind you {spoken(time_)}" + (f": {what}." if what != "your timer" else ".")

    @stays_here
    def list_reminders(self):
        if not self.reminders.all:
            return "You have no reminders."
        return "Your reminders:\n" + "\n".join(
            f"  {r['what']}, {spoken(datetime.fromisoformat(r['when']))}."
            for r in self.reminders.all[:8])

    def clear_reminders(self):
        self.reminders.clear()
        return "All reminders are gone."

    # ---- what she knows about you
    @staticmethod
    def _load(file, empty):
        """Reads a small file, and only again when it has changed."""
        try:
            stamp = file.stat().st_mtime_ns
            kept = _CACHE.get(file)
            if not kept or kept[0] != stamp:
                kept = _CACHE[file] = (stamp, json.loads(file.read_text(encoding="utf-8")))
            return kept[1].copy()
        except (OSError, ValueError):
            return empty

    def facts(self):
        return self._load(self.memory_file, [])

    def remove_fact(self, fact):
        self._keep([f for f in self.facts() if f != fact])

    def remove_contact(self, name):
        book = self.contacts()
        book.pop(name, None)
        self.contacts_file.write_text(json.dumps(book, indent=1), encoding="utf-8")

    def _keep(self, facts):
        self.memory_file.write_text(json.dumps(facts, indent=1, ensure_ascii=False),
                                    encoding="utf-8")

    def remember(self, fact):
        fact = " ".join(fact.split()).strip(" .")
        called = r"\b(?:called|call (?:me|them|him|her)|addressed as)\b"
        if re.search(called, fact, re.I):          # one way to be called at a time
            self._keep([f for f in self.facts() if not re.search(called, f, re.I)])
        if re.search(r"\b(?:password|passcode|pin|cvv|card number|otp)\b", fact, re.I):
            return "I don't keep passwords or PINs. Use a password manager for those."
        facts = [f for f in self.facts() if f.lower() != fact.lower()]
        self._keep((facts + [fact])[-100:])
        return "I'll remember that."

    def forget(self, about):
        want = set(words(about)) - FILLER - {"that", "about", "is", "everything"}
        facts = self.facts()
        kept = [f for f in facts if not (want and want <= set(words(f)))]
        if len(kept) == len(facts):
            return "I don't have anything about that."
        self._keep(kept)
        return "Forgotten."

    @needs_unlock
    def what_you_know(self):
        facts = self.facts()
        return "Here's what I know:\n" + "\n".join(f"  {f}." for f in facts) if facts else \
            "Nothing yet. Tell me something about you."

    def memory_text(self):
        if system.is_locked():         # whoever is asking may not be the owner
            return ("\nWindows is locked. Answer general questions, but you can't see anything "
                    "remembered about the user until it is unlocked. Say so if asked.")
        facts = self.facts()
        return (" What the user has told you about themselves (use it only when it helps): "
                + "; ".join(facts) + ".") if facts else ""

    def _maker(self):
        return self.creator + ("," if "," in self.creator else "")

    def who_made_me(self):
        return f"{self._maker()} built me. I'm Peggy, made for this laptop."

    def what_runs_me(self):
        return (f"{self._maker()} built me. My voice and ears are open models on this laptop, and "
                "for thinking I use Google's Gemini online or Qwen when I'm offline.")

    # ---- WhatsApp
    def contacts(self):
        return self._load(self.contacts_file, {})

    def save_contact(self, name, number, country="233"):
        """Numbers stay in contacts.json on this laptop. AI models only get the name."""
        digits = re.sub(r"\D", "", number)
        if digits.startswith("00"):
            digits = digits[2:]
        elif digits.startswith("0"):
            digits = country + digits[1:]
        if not 9 <= len(digits) <= 15:
            return False
        book = self.contacts()
        book[" ".join(name.split()).title()] = digits
        self.contacts_file.write_text(json.dumps(book, indent=1), encoding="utf-8")
        self.wants_number = None
        return True

    def _contact(self, person, then, *rest):
        """(their name in the contacts, None), or (None, what to say). then: what to do once the number is known."""
        want, book = person.lower(), self.contacts()
        hits = [n for n in book if n.lower() == want] or \
            [n for n in book if set(words(want)) <= set(words(n))] or \
            difflib.get_close_matches(person.title(), book, n=1, cutoff=0.7)
        if len(hits) == 1:
            return hits[0], None
        if hits:
            return None, "Which one: " + ", ".join(hits) + "?"
        self.wants_number, self.unsent_by = person.title(), then
        self.unsent = (self.wants_number, *rest)
        if self.in_live:                 # said aloud here, the number would go to Google
            return None, (f"There is no number for {self.wants_number} yet. A box for it is now open in Peggy's window. "
                          "Ask the user to type it there, not to say it, because it stays on the laptop.")
        return None, (f"I don't have a number for {self.wants_number}. Say it, or type it in "
                      "my window, and I'll carry on.")

    # ---- recording the screen
    @needs_unlock
    def record_screen(self, voice="no"):
        if self.recorder.on:
            return "I'm already recording. Say stop recording when you're done."
        with_voice = str(voice).lower().strip() in ("yes", "true", "on")
        try:
            started = self.recorder.start(self.home / "Videos" / "Peggy", with_voice)
        except Exception as error:
            log.error("recording: %r", error)
            started = False
        if not started:
            return "I couldn't record the screen. The reason is in peggy.log."
        return ("Recording your screen" + (" and your voice" if with_voice else "")
                + ". Say stop recording when you're done.")

    def stop_recording(self):
        if not self.recorder.running:
            return "I'm not recording."
        saved = self.recorder.stop()
        if not saved:
            return "The recording didn't save."
        file, seconds = saved
        self.results = [file]
        try:
            system.show_file(file)
        except OSError as error:
            log.error("recording: %r", error)
        long = f"{seconds // 60} minutes {seconds % 60} seconds" if seconds >= 60 else f"{seconds} seconds"
        return f"Saved, {long}. I've opened its folder for you. Say open number 1 to watch it."

    # The session puts its own in place of these.
    def change_voice(self, name=""):
        return "I can't change my voice here."

    def shut_down(self):
        return "Use Close Peggy in my window."

    def speak_twi(self, on):
        return "I can't speak Twi here."

    # ---- the phone
    @needs_unlock
    def call_person(self, person):
        name, problem = self._contact(" ".join(person.split()), "call_person")
        if problem:
            return problem
        number = self.contacts()[name]

        def ring_them():
            dial(number)
            if self.hands.press_button_in("Phone Link", r"(?i)^(?:call|dial|place call)\b.*", 15, pattern=True):
                return f"Calling {name} through your phone."
            return (f"I opened Phone Link with {name}'s number but couldn't press Call. Press it there. "
                    "If Phone Link isn't linked yet, say guide me to link my phone.")

        self.waiting = (f"Call {name}?", ring_them)
        return "waiting"

    @needs_unlock
    def text_person(self, person, message):
        """An ordinary text message, from his phone's own number."""
        message = message.strip()
        if message.lower().strip(" .") in ("", "ask"):
            return f"What should the text to {person} say?"
        name, problem = self._contact(" ".join(person.split()), "text_person", message)
        if problem:
            return problem
        number = "+" + self.contacts()[name]

        def send():
            return self._phone(lambda p, apps: f"Text sent to {name}." if p.text(apps, number, message)
                               else "The phone didn't take the text.")

        self.waiting = (f'Text this to {name} from your phone? "{message}"', send)
        return "waiting"

    def ring_phone(self):
        return self._phone(lambda p, apps: "It's ringing. Follow the sound." if p.ring(apps) else "It didn't ring.")

    @stays_here
    @needs_unlock
    def phone_notifications(self):
        def read(phone, apps):
            found = phone.notifications(apps)
            if not found:
                return "Nothing new on your phone."
            more = f" And {len(found) - 5} more." if len(found) > 5 else ""
            return "On your phone: " + ". ".join(f[:120].rstrip(".") for f in found[:5]) + "." + more
        return self._phone(read)

    @needs_unlock
    def send_to_phone(self, file):
        number = self.number(file)
        if number and self.results and number <= len(self.results):
            path = self.results[number - 1]
        else:
            found = self.search(file)
            if not found:
                return f"I couldn't find a file called {file}."
            if len(found) > 1:
                return self.show(found[:9], "Say send, the number, and to my phone.")
            path = found[0]
        path = Path(path)
        if path.is_dir():
            return "I can only send files, not whole folders."

        def send():
            return self._phone(lambda p, apps: "Sent it to your phone." if p.send_file(apps, path)
                               else "The phone didn't take the file.")

        self.private = True
        self.waiting = (f"Send {path.name} to your phone?", send)
        return "waiting"

    def _phone(self, use):
        try:
            return use(self.phone, self.apps())
        except NoPhone as problem:
            return str(problem)

    @needs_unlock
    def send_whatsapp(self, person, message):
        message, person = message.strip(), " ".join(person.split())
        if message.lower().strip(" .") in ("", "ask"):
            self.message_for = person
            self.message_until = time.monotonic() + 45
            return (f"No chat is open and nothing is sent yet. Ask only: what should I say to {person}?" if self.in_live
                    else f"What should I say to {person}?")
        name, problem = self._contact(person, "send_whatsapp", message)
        if problem:
            return problem
        book = self.contacts()

        def send():
            url = f"https://web.whatsapp.com/send?phone={book[name]}&text={quote(message)}"
            webbrowser.open(url)
            if self.hands.press_button_in("WhatsApp", "Send"):
                return f"Sent to {name}."
            return (f"I wrote it to {name} in WhatsApp Web, but couldn't press Send. If it asks "
                    "you to log in, do that first. Otherwise press Send yourself.")

        self.waiting = (f'Send this to {name} on WhatsApp? "{message}"', send)
        return "waiting"

    # ---- using the screen
    def _screen(self):
        if system.is_locked():
            return "The laptop is locked."
        if not self.screen_allowed:
            return ('Using the screen is switched off. The user can turn on "Use my screen" in '
                    "Peggy's window.")
        return None

    def look_at_window(self):
        return self._screen() or self.hands.look()

    # ---- words you say that she gets wrong
    def say_right(self, text):
        """"BB Racing" is Beach Buggy Racing. You can teach her more of these."""
        for heard, meant in {**MEANT, **self._load(self.words_file, {})}.items():
            text = re.sub(rf"\b{re.escape(heard)}\b", lambda _: meant, text, flags=re.I)
        return text

    def learn_word(self, heard, meant):
        heard, meant = heard.lower().strip(" .,\"'"), meant.strip(" .,\"'")
        self.words_file.write_text(json.dumps({**self._load(self.words_file, {}), heard: meant}, indent=1),
                                   encoding="utf-8")
        return f"Got it. When you say {heard}, I'll take it as {meant}."

    # ---- the Microsoft Store
    def _store(self, **news):
        kept = {**self._load(self.store_file, {}), **news}
        if news:
            self.store_file.write_text(json.dumps(kept), encoding="utf-8")
        return kept

    @needs_unlock
    def install_app(self, name):
        """Finds an app in the Microsoft Store, and installs it after a yes."""
        name = self.say_right(name).strip(" .")
        if THAT_ONE.fullmatch(name):               # "install it"
            name = self._store().get("last", "")
            if not name:
                return "Which app should I install?"
        name = re.sub(r"^(?:the )?(?:app|game) (?:called )?|(?: app| game)$", "", name, flags=re.I)
        name = re.sub(r" (?:from|on|in) (?:the )?(?:microsoft|windows)(?: store)?$", "", name, flags=re.I)
        self._store(last=name)

        def find():
            self._store(agreed=True)
            self.doing = "Searching the Store"
            found = [(n, code) for n, code in STORE.items() if n.lower() == name.lower()] or self._look(name)
            best = difflib.get_close_matches(name.lower(), [n.lower() for n, _ in found], 1, 0.6)
            if not best:
                system.open_link("ms-windows-store://search/?query=" + quote(name))
                return f"I couldn't find an exact match for {name}, so I opened the Store's search. What is its full name?"
            title, code = next(f for f in found if f[0].lower() == best[0])
            self.waiting = (f"Install {title} from the Microsoft Store? Saying yes also accepts its terms.",
                            lambda: self._install(title, code))
            return "waiting"

        if self._store().get("agreed"):
            return find()
        self.waiting = (f"Shall I look for {name} in the Microsoft Store? The first time, that means accepting "
                        "the Store's agreement, which shares your region with Microsoft.", find)
        return "waiting"

    def _look(self, name):
        """The Store's list for a name. The first search on a laptop can come back empty, so try again."""
        for attempt in range(3):
            try:
                worked, out = system.winget("search", name)
            except Exception as error:
                log.error("store: %r", error)
                worked, out = False, ""
            found = [(m[1].strip(" \u2026-"), m[2]) for line in out.splitlines()
                     if (m := re.match(r"(?:.*\r)?\s*(\S.*?)\s+((?:9|XP)[0-9A-Z]{10,13})\b", line))]
            log.info("store: %s results, search %s", len(found), "worked" if worked else "failed")
            if found:
                return found
            time.sleep(2)
        return []

    def _install(self, title, code):
        def news(state, text):
            self.installing[title] = state
            self.tell(text)

        def there():
            self._apps = None
            want = " ".join(words(title))
            return any(want in " ".join(words(n)) for n in self.apps())

        def work():
            out = ""
            try:
                worked, out = system.winget("install", "--id", code, "--accept-package-agreements", seconds=1800)
            except Exception as error:
                worked = False
                log.error("store: %r", error)
            here = "already installed" in out.lower()
            log.info("store: install %s", "worked" if worked else "already there" if here else
                     "failed: " + " ".join(out.split())[-160:])
            if worked or here:
                self._apps = None
                return news("installed", f"{title} is {'already here' if here else 'installed'}. Say open {title} to start it.")
            # The other way: its own page, and press the button you already said yes to.
            self.installing[title] = ("not installing yet. Windows' own tool refused it, so its Store page is open and I'm looking "
                                      "for the Install button. The Store has to stay open for this")
            system.open_link("ms-windows-store://pdp/?productid=" + code)
            try:
                pressed = self.hands.press_button_in("Store", r"(?i)(?:install|get|free)(?! help)\b.*", 40, pattern=True)
            except Exception as error:
                log.error("store: %r", error)
                pressed = False
            log.info("store: button %s", "pressed" if pressed else "not found")
            if not pressed:
                return news("not installed. I couldn't press its button in the Store, so the user has to press Get or Install there",
                            f"{title} isn't installing. I couldn't press its button in the Store. Press Get or Install there.")
            news("downloading. The Install button was pressed. I can't see a percentage",
                 f"I pressed Install on {title}. It's downloading, and I'll tell you when it's ready.")
            for _ in range(90):                     # up to fifteen minutes
                time.sleep(10)
                if there():
                    return news("installed", f"{title} is installed. Say open {title} to start it.")
            news("not installed after fifteen minutes", f"{title} still isn't installed. Have a look at the Store page, it may need you to sign in.")
        self.installing[title] = "being tried. It has not started downloading yet"
        threading.Thread(target=work, daemon=True).start()
        if self.in_live:
            return (f"Trying to install {title}. It is not downloading yet and it may fail, so say only that you are trying. "
                    "The laptop tells the user itself when it works or fails. If they ask how it is going, call install_status.")
        return f"Installing {title} now. Carry on, I'll tell you when it's ready."

    def install_status(self):
        """How far the installs are, from what really happened."""
        if not self.installing:
            return "I'm not installing anything."
        return " ".join(f"{title} is {state}." for title, state in list(self.installing.items())[-3:])

    # ---- staying with you through something
    def guide(self, goal, window):
        off = self._screen()
        if off:
            return off

        def begin():
            self.guiding = {"goal": goal[:200], "window": "" if window.lower() in ("front", "this") else window,
                            "since": time.monotonic(), "seen": "", "maybe": "", "hint": ""}
            self.keep_place()
            return "You are now guiding the user. " + self.guide_view()

        if self.guiding:
            self.guiding.update(goal=goal[:200])
            return self.guide_view()
        self.waiting = (GUIDE, begin)
        return "waiting"

    def keep_place(self, hint=None):
        """Remember on this laptop how far you are, also after a restart."""
        if hint:
            self.guiding["hint"] = hint[:400]
        self.paused = {**{k: self.guiding[k] for k in ("goal", "window", "hint")}, "when": time.time()}
        self.guide_file.write_text(json.dumps(self.paused), encoding="utf-8")

    def pause_guide(self):
        if self.guiding:
            self.keep_place()
            self.guiding = None

    def resume_guide(self):
        """Pick it up again. False if there is nothing to go back to."""
        if self.guiding or not self.paused:
            return bool(self.guiding)
        self.guiding = {"goal": self.paused["goal"], "window": self.paused["window"], "hint": self.paused["hint"],
                        "since": time.monotonic(), "seen": "", "maybe": ""}
        return True

    def finish_guide(self):
        self.guiding = self.paused = None
        self.guide_file.unlink(missing_ok=True)
        return "Finished. Congratulate the user in a few words."

    def _window_words(self):
        """The window you are being guided through, without codes and addresses in it."""
        text = self.hands.look(words=True, name=self.guiding["window"])
        text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", text)
        return re.sub(r"(?<![\w.])[A-Z]{0,2}\d(?:[ -]?\d){3,}(?![\w])", "[code]", text)[:5000]

    def guide_view(self):
        view = self._window_words()
        self.guiding["since"] = time.monotonic()
        self.guiding["seen"] = self.guiding["maybe"] = view
        log.info("guide: sees %s lines", view.count("\n"))         # never what they say
        return "This is what the window shows now:\n" + view

    def guide_changed(self):
        """True once the window has really changed and come to rest. Checked on this laptop."""
        if not self.guiding or system.is_locked():
            return False
        if time.monotonic() - self.guiding["since"] > 7200:      # two hours without you or a change
            self.pause_guide()
            return False
        now, before = self._window_words(), self.guiding["maybe"]
        self.guiding["maybe"] = now
        if now != before:
            return False                    # still moving
        new, old = set(now.split("\n")), set(self.guiding["seen"].split("\n"))
        return len(new ^ old) > 0.25 * max(4, len(new | old))

    @stays_here
    @needs_unlock
    def describe_screen(self):
        """What is on the screen, in a sentence. Reading a whole page aloud is only for when you ask for it."""
        names = []
        for title in self.hands.titles():
            title = re.sub(r"[\u200b-\u200f\ufffc]|\s+(?:and \d+ more pages?|- Profile \d+)", "", title).strip()
            if title and title not in names:
                names.append(title[:70])
        self.private = True
        if not names:
            return "Just your desktop. No windows are open."
        behind = f" Behind it: {', '.join(names[1:4])}." if names[1:] else ""
        return f"In front you have {names[0]}.{behind} Say read it, and I'll read it out."

    def read_window(self, window):
        """Reads a window aloud. The words stay on this laptop."""
        front = window.lower().strip() in ("front", "this", "screen", "my screen", "current", "it", "")
        title, text = self.hands.read("" if front else window)
        if title is None:
            return f"I don't see a window called {window}." if not front else "No windows are open."
        return f"{title} says: {text}." if text else f"I can't find any words to read in {title}."

    def click(self, number):
        name = self._screen()
        if name:
            return name
        number = int(re.sub(r"\D", "", number) or 0)
        name = self.hands.name_of(number)
        if name is None:
            return "There is no such number. Use look_at_window first."

        def go():
            self.hands.click(number)
            return f"Clicked {name}. Look again to see what changed."

        if RISKY.search(name) or name == "unnamed":
            self.waiting = (f'Press "{name}" in {self.hands.window.Name[:50]}?', go)
            return "waiting"
        return go()

    def type_text(self, number, text):
        off = self._screen()
        if off:
            return off
        number = int(re.sub(r"\D", "", number) or 0)
        if self.hands.name_of(number) is None:
            return "There is no such number. Use look_at_window first."
        if "\n" in text or "\r" in text:
            text = " ".join(text.split())          # Enter could send or submit something
        if not self.hands.type(number, text):
            return "That is a password or card field. The user must fill it in."
        return "Typed it, in place of what was in the search box. Press enter to search." if self.hands.searching() else \
            "Typed. Look again to check."

    def press_key(self, key):
        off = self._screen()
        if off:
            return off
        key = key.lower().strip()
        if key not in KEYS:
            return "I can only press: " + ", ".join(KEYS)

        def go():
            self.hands.press(key)
            return f"Pressed {key}. Look again to see what changed."

        if key == "enter" and not self.hands.searching():      # Enter often sends or submits
            self.waiting = ("Press Enter now? It may send or submit what is typed.", go)
            return "waiting"
        return go()

    @needs_unlock
    def switch_window(self, name):
        title = self.hands.switch(name)
        return f"{title} is in front." if title else f"No open window matches {name}."

    @needs_unlock
    def close_window(self, name):
        title = self.hands.close(name)
        return f"Asked {title} to close." if title else f"No open window matches {name}."

    @needs_unlock
    def window_size(self, name, how):
        how = how.lower()
        how = "min" if how.startswith(("min", "hide")) else "max" if how.startswith(("max", "full", "big")) else "back"
        title = self.hands.size(name, how)
        did = {"min": "Minimised", "max": "Maximised", "back": "Restored"}[how]
        return f"{did} {title[:60]}." if title else f"No open window matches {name}."

    @needs_unlock
    def copy_link(self):
        title = self.hands.copy_address()
        return f"Copied the link of {title[:60]}." if title else "No browser page is open."

    def clap(self):
        """A small crowd, made of short bursts of noise."""
        import numpy as np

        rate, seconds, dice = 24000, 3.2, np.random.default_rng()
        crowd = np.zeros(int(rate * seconds) + 2000, "float32")
        for _ in range(230):
            at = int(min(dice.beta(1.6, 2.4), .97) * seconds * rate)
            t = np.arange(1100) / rate
            hand = dice.normal(size=1100) * np.exp(-t * 190) * (1 + np.sin(2 * np.pi * dice.uniform(800, 1700) * t))
            crowd[at:at + 1100] += hand.astype("float32") * dice.uniform(.3, 1)
        self.sound(crowd * (.6 / np.abs(crowd).max()), rate)
        return "The user is hearing applause now. Say nothing." if self.in_live else "Well done!"

    @needs_unlock
    def close_tab(self, name):
        name = "" if name.lower().strip() in ("", "current", "this", "front", "this tab", "current tab") else name
        title = self.hands.tab("close", name)
        return f"Closed the tab {title[:60]}." if title else "I couldn't find that tab in your browser."

    @needs_unlock
    def reopen_tab(self):
        return "Brought your last tab back." if self.hands.tab("reopen") else "Your browser isn't open."

    @needs_unlock
    def play_song(self, song):
        """Plays the first result on YouTube."""
        page = "https://www.youtube.com/results?search_query=" + quote_plus(song)
        try:
            found = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', requests.get(
                page, timeout=6, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"}).text)
        except requests.RequestException:
            found = None
        self._browse(f"https://www.youtube.com/watch?v={found[1]}" if found else page)
        return f"Playing {song} on YouTube." if found else f"I opened YouTube's results for {song}. Pick the one you want."

    # ---- notes
    @property
    def notes_file(self):
        return self.home / "Peggy notes.txt"

    def take_note(self, text):
        with open(self.notes_file, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M}  {' '.join(text.split())}\n")
        return "Noted."

    @stays_here
    @needs_unlock
    def read_notes(self):
        if not self.notes_file.exists():
            return "You have no notes yet."
        lines = self.notes_file.read_text(encoding="utf-8").splitlines()[-5:]
        return "Your latest notes:\n" + "\n".join("  " + line for line in lines)


def _tool(name, description, /, **params):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "required": list(params),
                       "properties": {k: {"type": "string", "description": v}
                                      for k, v in params.items()}}}}


# The complete list of actions the AI model may choose from.
TOOLS = [
    _tool("open", "Open an app, folder, website or file on the laptop by name",
          name="What to open, for example Excel, D drive, YouTube, budget report, "
               "or number 4 from the list on screen"),
    _tool("install_app", "Find an app or game in the Microsoft Store and install it. It does everything, "
          "and asks the user first", name="Name of the app or game"),
    _tool("install_status", "How an install is really going. Always use it when the user asks whether an app is downloaded, "
          "installed or how far it is"),
    _tool("search_web", "Search the web in the browser. For something on YouTube use play_song", query="Search words"),
    _tool("find_files", "Find files on the laptop by name", query="Words in the file name"),
    _tool("remember", "Keep a lasting fact about the user, their people or their preferences",
          fact="One short sentence, such as: My supervisor is Dr. Mensah"),
    _tool("forget", "Delete something remembered about the user", about="Key words"),
    _tool("send_whatsapp", "Send a WhatsApp message to one of the user's contacts. It opens "
          "WhatsApp itself and asks the user before sending",
          person="Name of the contact", message="The message, written as the user would say it. "
          "If they gave none, write: ask"),
    _tool("look_at_window", "See the buttons and fields of the window the user is using, numbered"),
    _tool("describe_screen", "Tell the user what is on their screen: which windows are open. Use it for: what's on my screen"),
    _tool("read_window", "Read aloud what is written in a window, only when they ask you to read it. The "
          "user hears it, but you don't get the words",
          window="Part of its title, or: front"),
    _tool("guide", "Stay with the user and walk them through something on the laptop step by step. You "
          "then see the words in the window, now and each time it changes. Use it when they ask for help "
          "with a setup, ask what to do next, or must do part of it themselves, such as scanning a code",
          goal="What they want to achieve", window="Part of the window's title, or: front"),
    _tool("finish_guide", "Stop guiding, when the goal is reached or the user wants to stop"),
    _tool("click", "Click something seen with look_at_window", number="Its number"),
    _tool("type_text", "Type into a field seen with look_at_window",
          number="Its number", text="The text"),
    _tool("press_key", "Press one key or shortcut", key=", ".join(KEYS)),
    _tool("switch_window", "Bring an open window to the front", name="Part of its title"),
    _tool("close_window", "Close a whole window with everything in it. For one browser tab use close_tab",
          name="Part of its title"),
    _tool("window_size", "Minimise, maximise or restore one window. For all windows use show_desktop",
          name="Part of its title, or: front", how="minimise, maximise or restore"),
    _tool("copy_link", "Copy the link of the page in the browser, ready to paste"),
    _tool("clap", "Play the sound of applause, when the user wants to be clapped for or hear claps"),
    _tool("close_tab", "Close one browser tab and leave the browser open",
          name="Part of the tab's title, or: current"),
    _tool("reopen_tab", "Bring back the browser tab that was closed last"),
    _tool("play_song", "Play a song or video on YouTube", song="Its name, and the artist if the user said one"),
    _tool("call_person", "Phone one of the user's contacts through their own phone. It asks first",
          person="Name of the contact"),
    _tool("text_person", "Send an ordinary SMS from the user's phone. It asks first. For WhatsApp use send_whatsapp",
          person="Name of the contact", message="The message. If they gave none, write: ask"),
    _tool("ring_phone", "Make the user's phone ring so they can find it"),
    _tool("phone_notifications", "Read the notifications on the user's phone to them. You don't get the words"),
    _tool("send_to_phone", "Send a file from the laptop to the user's phone", file="Words in the file name"),
    _tool("change_voice", "Change how you sound", name="The voice's name, or: next"),
    _tool("shut_down", "Close yourself, Peggy, completely. Only when the user tells you to close, exit, quit, turn off or shut "
          "down yourself. Not for goodbye, and not for closing another app"),
    _tool("speak_twi", "Switch between speaking Twi and English with the user", on="yes for Twi, no for English"),
    _tool("list_folder", "Say what is inside a folder or drive",
          place="For example D drive, Downloads, or a folder's name"),
    _tool("set_reminder", "Remind the user of something, or set a timer or alarm",
          what="What to remind them of, in their words. If they didn't say, write: ask", when="For example in 10 minutes, or tomorrow at 9 am"),
    _tool("list_reminders", "Say which reminders are set"),
    _tool("weather", "Get the current weather and forecast for a town",
          place="The town the user named. If they named none, write: here. Never guess one"),
    _tool("media", "Control music or video that is playing",
          change="play, pause, next or previous"),
    _tool("skip_ad", "Press the Skip button of an ad on YouTube. Use this, not media, when the user wants an ad skipped"),
    _tool("record_screen", "Start a video recording of the whole screen", voice="yes to record the user's voice "
          "too, otherwise no"),
    _tool("stop_recording", "Stop the screen recording and save it"),
    _tool("screenshot", "Save a picture of the screen"),
    _tool("lock_laptop", "Lock the laptop screen"),
    _tool("show_desktop", "Hide all windows and show the desktop"),
    _tool("volume", "Change the sound volume", change="up, down, mute or 0 to 100"),
    _tool("take_note", "Save a short note for the user", text="The note"),
    _tool("read_notes", "Read the notes that you saved with take_note. For Sticky Notes or any other app use read_window"),
    _tool("date_time", "Get the current time and date"),
    _tool("laptop_status", "Get battery, memory and storage"),
]
