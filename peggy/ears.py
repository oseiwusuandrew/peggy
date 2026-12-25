# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Turns speech into text, and notices when she is called. Everything stays offline."""
import difflib
import os
import re

from .config import ROOT

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
RATE = 16000
COMMON = {"games", "email", "piggy", "github", "power", "links"}


def load_whisper(name):
    from faster_whisper import WhisperModel

    folder = str(ROOT / "models" / "speech")
    options = dict(device="cpu", compute_type="int8", download_root=folder)
    try:   # use the downloaded copy, so Peggy starts without internet
        return WhisperModel(name, local_files_only=True, **options)
    except Exception:
        return WhisperModel(name, **options)


class Names:
    """Tells talking to her ("Good morning Peggy", "What time is it, Peggy?") from
    talking about her ("I spoke to Peggy", "Peggy is asleep")."""

    # What people say before a name to get attention. The first kind is dropped, the
    # second is part of what they mean.
    CALLS = ("hey|hay|hi|hiya|hello|hallo|helo|yo|oi|ey|eh|ei|eii|oh|ah|um|uh|okay|ok|alright|right|so|well|"
             "now|and|excuse me|listen|look|dear|my dear|chale|charley|charlie|yes|yeah|are you there")
    MEANT = ("good morning|good afternoon|good evening|good night|good day|morning|afternoon|evening|"
             "thanks|thank you|sorry|please|welcome back|wake up|come on|how are you|what's up|"
             "can you|could you|would you|will you|no|stop|wait|goodbye|bye")
    ABOUT = ("is|was|has|had|will|would|said|says|told|and|or|did|does|went|came|isn't|wasn't|"
             "doesn't|didn't|can|can't|won't|looks|sounds|thinks|knows|works|likes|wants|made")
    # A name after one of these is not being called: "do you know Peggy?"
    TO = ("to|with|for|about|from|of|by|at|like|than|as|is|was|are|be|know|call|called|named|tell|told|ask|"
          "asked|love|miss|meet|met|see|saw|show|use|using|open|close|start|restart|a|an|the|my|your|our|"
          "his|her|this|that|and|or|on|in|name|installed|built|created|made|say|said|teach|update|stop")
    ASKS = ("what|what's|when|when's|where|where's|who|who's|how|how's|why|which|can|could|would|will|"
            "please|do|does|did|is|are|am|open|close|play|pause|stop|search|find|look|show|tell|set|turn|"
            "mute|unmute|lock|remind|remember|forget|send|message|text|take|make|write|read|type|click|"
            "press|scroll|switch|start|launch|run|go|give|help|explain|list|check|note|call|let's|i want|"
            "i need|thanks|thank|good|never")

    def __init__(self, name):
        mine = name.lower() == "peggy"        # "Peg" is her short name
        any_ = "peggy|peggie|pegi|peggi|heggy|haggy|haggie|paggy|pegg?" if mine else re.escape(name)
        long = "peggy|peggie|pegi|peggi" if mine else re.escape(name)
        loose = any_ + "|piggy" if mine else any_       # only safe after a greeting
        words = rf"(?:(?:{self.CALLS}|{self.MEANT})\b\W*)"
        about = rf"(?!['\u2019]s|\s+(?:{self.ABOUT})\b(?!\s+(?:you|it|there)\b))"
        flags = re.I
        # "Haypeg" is how the better model writes a quick "Hey Peg".
        self.start = re.compile(rf"^\W*(?P<before>{words}{{1,3}}|hay|hey)?(?:{any_})\b{about}\W*", flags)
        self.hello = re.compile(rf"^\W*(?P<before>{words}{{1,3}}|hay|hey)(?:{loose})\b{about}\W*", flags)
        self.end = re.compile(rf"^(?P<rest>.+?)(?P<gap>\W+)(?:{any_})\W*$", flags | re.S)
        self.long_end = re.compile(rf"(?:{long})\W*$", flags)
        self.to = re.compile(rf"\b(?:{self.TO})$", flags)
        self.asks = re.compile(rf"^\W*(?:{words}{{0,2}})(?:{self.ASKS})\b", flags)
        self.meant = re.compile(rf"\b(?:{self.MEANT})\b", flags)
        self.calls = re.compile(rf"^\W*(?:(?:{self.CALLS})\b\W*)+", flags)

        # "Lock screen hey Peggy hey Peggy hello": her name again, further on.
        self.again = re.compile(rf"\b(?:hey|hay|hi|hello|hallo|yo)\W*(?:{loose})\b\W*", flags)
        self.nothing = re.compile(r"\W*(?:(?:hey|hay|hi|hello|yo|oh|ah|um|uh|\w)\b\W*)*", flags)

    def tidy(self, text):
        """Without her name anywhere it was only a call. Empty if nothing else was said."""
        text = self.again.sub("", text).strip()
        text = re.sub(r"(?<=\w)\W+(?:hey|hello|hi)\W*$", "", text, flags=re.I)
        while (shorter := self.find(text))[1] and shorter[0] != text:
            text = shorter[0].strip()
        return "" if self.nothing.fullmatch(text) else text

    def only_a_call(self, text):
        """A greeting and one odd word, when she knows she was called."""
        m = re.fullmatch(r"\W*(?:hey|hay|hi|hello|yo|a|oh)\W+(\w+)\W*", text, re.I)
        return bool(m and not self.asks.match(m[1]) and m[1].lower() not in ("there", "yes", "no", "bye", "goodbye"))

    def greeted(self, text):
        """A greeting and then her name. Enough for the quick model."""
        return bool(self.hello.match(text))

    def early(self, text):
        """The first second of a sentence. Her name alone could still become "Peggy is..."."""
        m = self.hello.match(text) or self.start.match(text)
        return bool(m and (m["before"] or text[m.end():].strip()))

    def find(self, text):
        """The sentence without her name, and whether she was called."""
        m = self.hello.match(text) or self.start.match(text)
        if m:
            before, rest = (m["before"] or "").strip(" ,.!?"), text[m.end():]
            if self.meant.search(before):          # "Thanks, Peggy" still means thanks
                rest = f"{self.calls.sub('', before)} {rest}".strip()
            return rest, True
        m = self.end.match(text.strip())
        if m:
            rest, pause = m["rest"], re.search(r"[,.!?;]", m["gap"])
            called = not self.to.search(rest) and (
                pause or (self.long_end.search(text) and self.asks.match(rest)))
            if called:
                return rest, True
        if self.again.search(text):            # "lock the screen, hey Peggy, hello"
            return self.again.sub("", text).strip(), True
        return text, False


class Ears:
    def __init__(self, cfg, name="Peggy", spare=True):
        """spare=False skips the simpler model when the better one is about to start."""
        self.name = name
        self.hints = cfg.get("hints", "")
        wanted = cfg.get("model", "auto")
        self.model = load_whisper("base.en" if wanted == "auto" else wanted) \
            if spare or wanted != "auto" else None
        self.better = None            # a function, once the better model is ready
        self.sure = 1.0               # how sure she is of the last sentence, 0 to 1
        self.quick = load_whisper("tiny.en")     # small and fast, only for the name
        self.known = lambda: []       # more names to spell right, such as contacts
        self.heard = None             # the last sentence and its words, so it is written once
        self.names = Names(name)

    def has_speech(self, audio):
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        spans = get_speech_timestamps(audio, VadOptions(min_speech_duration_ms=200))
        return sum(s["end"] - s["start"] for s in spans) / RATE

    def _better(self, audio):
        """(words, sureness) from the better model. None for words means use the simpler one."""
        heard = self.better(audio) if self.better else None
        return heard if isinstance(heard, tuple) else (heard, 1.0)

    def called(self, audio):
        """True when the sentence is said to her, with any greeting or none."""
        start = audio[: RATE * 4]
        self.heard = None
        if self.names.greeted(self._write(self.quick, start, hotwords=f"Hey {self.name}")):
            return True
        # The quick model often loses a name without "Hey", so a better one checks.
        if self.better:
            text, sure = self._better(audio)
        elif self.model:
            text, sure = self._write(self.model, audio, hotwords=self.name), 1.0
        else:
            text, sure = None, 1.0
        self.heard = (audio, text, sure)
        return bool(text and self.names.find(text)[1])

    def early(self, audio):
        """While you are still talking: is this for her? Unsure means no."""
        text = self._better(audio)[0] if self.better else \
            self._write(self.quick, audio, hotwords=f"Hey {self.name}")
        return bool(text and self.names.early(text))

    def without_name(self, text):
        return self.names.find(text)[0]

    def transcribe(self, audio, after_call=False):
        known = self.heard and self.heard[0] is audio and self.better
        text, self.sure = self.heard[1:] if known else self._better(audio)
        self.heard = None
        if text is None:
            if self.model is None:
                self.model = load_whisper("base.en")
            text = self._write(self.model, audio, initial_prompt=self.hints or None,
                               hotwords=f"Hey {self.name}" if after_call else None)
        text = re.sub(r"\b([A-Z]) (?=[A-Z]\b)", r"\1", text)      # "Power B I" is Power BI
        if after_call:
            text, found = self.names.find(text)
            if not found:   # the name was misheard, so drop "Hey, <something>"
                text = re.sub(r"^\W*(?:hey|hi|okay|ok|hello|yo)\W+[pb]\w+\W*", "", text, flags=re.I)
                if self.names.only_a_call(text):       # "Hello, Savior." was only her name
                    text = ""
        return self.spell(self.names.tidy(text))

    def spell(self, text):
        """Fix names she knows that came out almost right: "Beckwai" is Bekwai."""
        known = [w for w in [*re.findall(r"[A-Za-z]{5,}", self.hints), *self.known()] if len(w) > 4]

        def fix(m):
            word = m[0]
            if word.lower() in COMMON:
                return word
            close = difflib.get_close_matches(word.lower(), [k.lower() for k in known], 1, 0.77)
            return next((k for k in known if close and k.lower() == close[0]), word)
        return re.sub(r"\b[A-Z][a-z]{4,}\b", fix, text)      # only words written like names

    @staticmethod
    def _write(model, audio, **options):
        parts, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=True,
                                    condition_on_previous_text=False, **options)
        return " ".join(p.text.strip() for p in parts).strip()
