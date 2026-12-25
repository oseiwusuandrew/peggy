# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Understands times people say, and remembers reminders."""
import json
import re
from datetime import datetime, timedelta

from .config import ROOT

FILE = ROOT / "reminders.json"
ONES = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                "fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90}
UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400}


def _digits(text):
    """Turns "twenty five" into 25."""
    def value(m):
        return str(sum(ONES.get(w, TENS.get(w, 0)) for w in re.split(r"[\s-]+", m[0])))
    tens, ones = "|".join(TENS), "|".join(sorted(ONES, key=len, reverse=True))
    return re.sub(rf"\b(?:(?:{tens})(?:[\s-](?:{ones}))?|(?:{ones}))\b", value, text)


def understand(text, now=None):
    """A datetime for "in 10 minutes", "at 5 pm" or "tomorrow at 9". None if unclear."""
    now = now or datetime.now()
    t = _digits(text.lower().replace(".", "").strip())
    t = re.sub(r"\bhalf an hour\b", "30 minutes", t)
    t = re.sub(r"\b(\d+) (hours?) and a half\b", lambda m: f"{int(m[1]) * 60 + 30} minutes", t)
    t = re.sub(r"\b(?:an|a) (?=(?:hour|minute|day)\b)", "1 ", t)
    spans = re.findall(r"(\d+)\s*(second|sec|minute|min|hour|hr|day)s?\b", t)
    if spans and not re.search(r"\bat \d", t):
        return now + timedelta(seconds=sum(int(n) * UNITS[u] for n, u in spans))
    day = now + timedelta(days=1 if "tomorrow" in t else 0)
    m = re.search(r"\b(\d{1,2})(?::| )?(\d{2})?\s*(am|pm|o'?clock)?\b", t)
    if m:
        hour, minute, half = int(m[1]), int(m[2] or 0), m[3]
        if hour > 23 or minute > 59:
            return None
        if half == "pm" and hour < 12 or half != "am" and hour < 12 and re.search(
                r"tonight|evening|afternoon", t):
            hour += 12
        elif half == "am" and hour == 12:
            hour = 0
        when = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if when <= now and "tomorrow" not in t:
            # "at 5" said at 2 in the afternoon means 17:00, said at night means tomorrow
            later = when + timedelta(hours=12)
            when = later if half not in ("am", "pm") and hour < 12 and later > now \
                else when + timedelta(days=1)
        return when
    for word, hour in (("noon", 12), ("midnight", 24), ("morning", 8), ("afternoon", 14),
                       ("evening", 18), ("tonight", 20), ("tomorrow", 8)):
        if word in t:
            when = day.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=hour)
            return when if when > now else when + timedelta(days=1)
    return None


def spoken(when, now=None):
    now = now or datetime.now()
    left = (when - now).total_seconds()
    if left < 90:
        return f"in {round(left)} seconds"
    if left < 3570:
        return f"in {round(left / 60)} minutes" if round(left / 60) != 1 else "in 1 minute"
    clock = f"at {when:%H:%M}"
    days = (when.date() - now.date()).days
    return clock if days == 0 else f"tomorrow {clock}" if days == 1 else f"on {when:%A} {clock}"


class Reminders:
    def __init__(self, file=None):
        self.file = file or FILE
        try:
            self.all = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.all = []

    def add(self, what, when):
        self.all = sorted(self.all + [{"when": when.isoformat(), "what": what}],
                          key=lambda r: r["when"])
        self._save()

    def due(self):
        now = datetime.now().isoformat()
        ready = [r for r in self.all if r["when"] <= now]
        if ready:
            self.all = [r for r in self.all if r["when"] > now]
            self._save()
        return ready

    def clear(self):
        self.all = []
        self._save()

    def _save(self):
        self.file.write_text(json.dumps(self.all), encoding="utf-8")
