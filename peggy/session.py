# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Peggy while she is running: listens, thinks, speaks, and tells the window."""
import json
import os
import queue
import re
import threading
import time

import numpy as np

from . import config, server, system, twi, voices
from .appear import Appear, notify
from .assistant import Assistant
from .brain import BACK, NEWS, NOTHING_DONE, WAIT, Trouble
from .audio import Mic, Segmenter, microphones, play, to_24k
from .log import log
from .live import NO, YES, Echo, Player
from .voicebox import SAME_VOICE, VoiceBox

SETTINGS = config.ROOT / "settings.json"
MY_VOICE = config.ROOT / "my_voice.json"
CONVERSATIONS = config.ROOT / "conversations.txt"
REQUESTS = config.ROOT / "add_shortcuts.txt"     # one-time request: Startup, Desktop
PHRASES = ["Hey Peggy, this is my voice.",
           "Open my documents and read my latest notes.",
           "Hey Peggy, what does the weather look like in Kumasi today?"]
NO_SOUND = ("The microphone is open but completely silent. It may be muted, or Windows "
            "may be blocking it.")
PEEK = 44              # blocks of sound (1.3 seconds) before she checks for her name
# A sentence that stops here isn't finished.
HALF = re.compile(r"\b(?:to|at|the|a|an|and|or|but|my|in|on|for|with|of|from|that|than|is|are|will be|be able|exactly|"
                  r"about|because|if|when|called|named|number is|like to|want you)\W*$", re.I)
AGAIN = re.compile(r"\W*(?:let's |lets |can we |ok(?:ay)?,? |please )*(?:continue|carry on|go on|resume|keep going|i'm back|where were we|"
                   r"where did we (?:stop|leave off|end))(?: (?:from )?(?:where|with) .*)?\W*", re.I)
ACK = re.compile(r"\W*(?:(?:yeah|yes|yep|ok|okay|alright|right|i see|hmm|uh|um|huh|sure|cool|nice)\W*)+", re.I)
LEAVE = re.compile(r"\W*(?:(?:ok|okay|thanks|thank you|alright)\W+)*(?:good ?bye|bye|bye bye|see you(?: later)?|good ?night|"
                   r"(?:it's |its )?(?:ok(?:ay)? )?you (?:can|may) (?:leave|go)(?: me)?(?: alone)?|leave me(?: alone)?|go away|that's all|that is all|that will be all|you can go)(?: now)?(?:\W+(?:peggy|peg))?\W*", re.I)
# How sure the ears must be. Below LOST it is only noise to her; between the two she checks with you.
LOST, SURE, LEAST_SURE = 0.55, 0.76, 0.62
MISSED = ("Sorry, I didn't catch that. Say it again?",
          "I still didn't get it. Come a little closer and say it once more.",
          "I can't hear you well right now. Type it for me, or call me when it's quieter.")
NOT_THAT = re.compile(r"^\W*(?:no|nope|nah|wrong|not that)\b\W*(?:(?:no|nope)\b\W*)*(?:(?:that's|that is|it's) (?:not (?:it|that|what i said)|wrong)\W*)?"
                      r"(?:(?:but )?(?:i|what i) (?:said|meant|mean|say|want)(?: is| to| you to)?\b\W*)?", re.I)
THAT = re.compile(r"\W*(?:(?:yes|yeah|yep|yup|yh|sure|ok|okay|correct|right|exactly|that's (?:it|right|correct)|that is (?:it|right|correct)|"
                  r"i did|i said (?:that|so)|go ahead|do it|please|peggy)\b\W*)+", re.I)
LAUGH = re.compile(r"\W*(?:(?:ha|hah|haha+|he|hehe+|hi hi|ho|lol|oh|uh|ah)\b\W*)+", re.I)
HALT = re.compile(r"\W*(?:(?:hey|ok|okay|please|no|peggy|peg|hello)\b\W*)*(?:stop|wait|hold on|cancel|enough|shut up|be quiet|quiet|"
                  r"never ?mind|forget it|leave it)\b(?:\W+(?:it|that|this|now|please|talking|there|stop|wait|peggy|peg|everything|"
                  r"a (?:second|minute|moment)|doing that|working|the job|that's|for now)\b)*\W*", re.I)
# Her name is easily misheard before a quick "stop": "Hetty, stop."
NAMED_STOP = re.compile(r"\W*(?:hey\W+)?(?!don|do|bus|full|non|can|to|the|will|never|we|i\b)\w+\W+(?:stop|be quiet)\W*", re.I)
TWI_YES = re.compile(r"\b(?:aan[eɛ]|yoo)\b", re.I)      # strict, because a yes can send things
TWI_NO = re.compile(r"\b(?:da+b[ie]|gyae|mma|ɛnyɛ|nnyɛ)\b", re.I)
TWI_BELOW = .88         # when the English ears are less sure than this, it may be Twi
TWI_MISSED = "Kafra, mante aseɛ. Mepa wo kyɛw, ka bio."
STOP = re.compile(r"\W*(?:stop|be quiet|never ?mind|cancel|wait)\W*", re.I)
ANSWER = 30            # after a question of hers, she waits this long for you
FOLLOW_UP = 10          # seconds you can carry on without saying the name again


def finished(text):
    """"Record my screen. I'm going to" is "Record my screen.": a loose end after a whole sentence goes."""
    parts = re.findall(r"[^.!?]+[.!?]*", text)
    if len(parts) > 1 and HALF.search(parts[-1]):
        return " ".join(p.strip() for p in parts[:-1])
    return text


FAREWELL = "Closing completely. Open me from the desktop icon when you want me back."


class Session:
    def __init__(self, cfg, home=None):
        self.cfg = cfg
        self.name = cfg.get("name", "Peggy")
        self.settings = {"wake": False, "speak": cfg.get("speak_replies", True), "mic": None, "awake": True, "online": False,
                         "keep": False, "live": False, "screen": False, "voice": voices.DEFAULT, "sure": SURE, "twi": False}
        self.settings.update(self._read(SETTINGS) or {})
        if self.settings["voice"] not in voices.VOICES:
            self.settings["voice"] = voices.DEFAULT
        self.getting_voice = None               # a voice that is being downloaded
        self.my_voice = self._read(MY_VOICE)
        self.peggy = Assistant(cfg, self.confirm, home)
        self.peggy.actions.screen_allowed = self.settings["screen"]
        self.peggy.actions.country = str(cfg.get("country_code", "233"))
        self.peggy.actions.sound = self._play
        self.no_search = 0.0           # until when Live talks without searching the web, because Google refused it
        self.peggy.actions.tell = lambda text: self.jobs.put(("tell", text))
        self.peggy.actions.change_voice = self.change_voice
        self.peggy.actions.recorder.lost = lambda: self.jobs.put(("recorded", True))
        self.peggy.actions.shut_down = self.shut_down
        self.peggy.actions.stop_live = self.stop_live
        self.peggy.actions.speak_twi = self.speak_twi
        self.peggy.actions.about_now = self.about_now
        self.peggy.actions.allow_screen = lambda: self._save(screen=True)
        self.peggy.actions.halted = lambda: self.stop_speaking or self.closed
        self.mouth = threading.Lock()           # one sentence at a time
        self.asking = False                     # listening for a yes or no
        self.state, self.level, self.draft = "waking", 0.0, ""
        self.viewers, self.open_window = 0, None
        self.fetching = False                   # downloading better hearing
        self.live, self.draft_you = None, ""
        self.appear = Appear(self)
        self.early = self.peeked = False        # her name was heard before the sentence ended
        self.was_locked = False
        self.guided_at = self.back_at = 0.0
        self.working = 0.0                      # since when she has been busy with a request
        self.misses = 0                         # how many times in a row she had to ask again
        self.missed_at = 0.0
        self.expects = 0.0                      # until when she is waiting for you to speak
        self.maybe = None                       # (what she thinks you said, when)
        self.held = self.held_base = 0.0        # so she never leaves while you are in the middle of a sentence
        self.asked_at = 0.0                     # when she last finished asking something
        self.open_question = None               # (what she asked, when), so a new call can pick it up
        self.nudge_at = 0.0                     # you called and said nothing: she asks at this time
        self.over = Segmenter(end_silence=0.5)  # what you say while she is talking
        self.out = self.echo = None             # her voice going out, and what takes it out of the microphone
        self.saying = ""                        # what she is saying now
        self.judging = self.cut_in = self.halted = False
        self.to_judge = None
        self.hushed_at = self.heard_at = 0.0    # when she stopped talking, and when the last sentence ended
        self.over_done = None                   # a sentence you finished while she was still stopping
        self.make_out, self.make_echo = Player, Echo
        self.tongue, self.stay_twi, self.twi_ready = "en", False, False
        self.partial = None                     # (half a sentence, when)
        self.pending = None                     # (what was asked, when) while Windows was locked
        self.notice, self.mic_trouble = "Waking up...", False
        self.messages, self.question, self.teach = [], None, None
        self.mics, self.ears, self.voice = [], None, None
        self.mode = "off"                       # off, talk or teach
        self.follow_until = self.talk_since = 0.0
        self.ending = False                     # told to close completely
        self.speaking = self.stop_speaking = self.closed = self.busy = False
        self.marks = []
        self.shortcuts = {"Startup": False, "Desktop": False}
        self.jobs = queue.Queue()
        self.cut = Segmenter()
        self.mic = Mic(self.on_block)
        self.answered = threading.Event()
        self.answer = False

    # ---- starting
    def start(self):
        threading.Thread(target=self._work, daemon=True).start()
        threading.Thread(target=self._find_shortcuts, daemon=True).start()
        threading.Thread(target=self._remind, daemon=True).start()
        threading.Thread(target=self._heartbeat, daemon=True).start()
        self.appear.start()
        threading.Thread(target=self.peggy.actions.keep_index, args=(lambda: self.closed,),
                         daemon=True).start()
        try:
            system.watch_screen(lambda how: log.info("screen %s", how))
        except Exception as error:
            log.error("screen watch: %r", error)

    def _find_shortcuts(self):
        for place in self.shortcuts:
            try:
                path = system.shortcut_path(place)
                self.shortcuts[place] = bool(path and path.exists())
            except Exception as error:
                log.error("shortcut check failed: %r", error)
        if REQUESTS.exists():
            wanted = REQUESTS.read_text(encoding="utf-8").split()
            REQUESTS.unlink()
            for place in wanted:
                if place in self.shortcuts:
                    self._shortcut(place, True)

    def _shortcut(self, place, on):
        try:
            self.shortcuts[place] = system.set_shortcut(place, on)
            log.info("shortcut %s: %s", place, self.shortcuts[place])
        except Exception as error:
            log.error("shortcut %s failed: %r", place, error)
        if on and not self.shortcuts[place]:
            self.notice = "Windows wouldn't let me add that shortcut."

    def _load(self):
        self.voice = VoiceBox(self.settings["voice"])
        try:
            self.mics = list(microphones())
            log.info("microphones: %s", self.mics)
        except Exception as error:
            log.error("could not list microphones: %r", error)
        try:
            self.notice = "Getting my ears ready..."
            try:
                system.full_speed()
            except Exception as error:
                log.error("full speed failed: %r", error)
            from .ears import Ears
            self.ears = Ears(self.cfg["speech"], self.name, spare=not self.voice.has_ears())
            self.ears.known = lambda: list(self.peggy.actions.contacts())
        except Exception as error:
            log.exception("speech model failed")
            self.add("peggy", f"I can't listen yet, so please type. ({error})")
        self.notice = "Getting my voice ready..."
        self.voice.wait()
        wants_better = self.ears and self.voice.ready and \
            self.cfg["speech"].get("model", "auto") == "auto"
        if wants_better and self.voice.has_ears():
            self._better_ears()
        self.notice = "Starting my AI engine..."
        trouble = server.ensure(self.peggy.local.url, say=log.info) or self.peggy.local.problem()
        if trouble:
            log.error("AI engine: %s", trouble)
            self.add("peggy", trouble + " Commands like \"open Excel\" still work.")
        else:
            if not (self.settings["online"] and self.peggy.online.ready):
                self.peggy.local.warm_up()        # otherwise save the memory until it is needed
        self.notice, self.state = "", "idle"
        if self.ears:
            self._check_mics()
        if self.ears and self.settings["wake"]:
            self._open_mic()
        import psutil
        if self.voice.ready and not voices.here(self.settings["voice"]):
            threading.Thread(target=self.use_voice, args=(self.settings["voice"],), daemon=True).start()
        if wants_better and not self.ears.better:
            threading.Thread(target=self._better_ears, daemon=True).start()
        log.info("ready: ears=%s voice=%s wake=%s online key=%s plugged in=%s free memory=%.1f GB",
                 bool(self.ears), self.voice.ready, self.settings["wake"],
                 self.peggy.online.ready, system.plugged_in(),
                 psutil.virtual_memory().available / 1e9)

    def change_voice(self, name=""):
        """By voice: "change your voice" goes to the next, or name one."""
        names = list(voices.VOICES)
        wanted = next((n for n in names if n.lower() == name.lower().strip()), None)
        if name and not wanted and name.lower().strip() not in ("next", "another", "different"):
            return "I have these voices: " + ", ".join(names) + "."
        wanted = wanted or names[(names.index(self.settings["voice"]) + 1) % len(names)]
        ready = voices.here(wanted)
        threading.Thread(target=self.use_voice, args=(wanted,), daemon=True).start()
        return f"Changing to {wanted}." if ready else f"Getting the voice {wanted}. It downloads once, so give me a moment."

    def use_voice(self, name, hello=True):
        """Downloads the voice if needed, then speaks with it."""
        if self.getting_voice:
            return
        self.getting_voice = name
        try:
            voices.fetch(name)
            if self.voice.use(name):
                self._save(voice=name)
                log.info("voice: %s", name)
                if hello:
                    self.jobs.put(("tell", voices.HELLO))
            else:
                self.voice.use(self.settings["voice"] if voices.here(self.settings["voice"]) else "Classic")
                self.notice = "That voice didn't work, so I kept my old one."
        except Exception as error:
            log.error("voice: %r", error)
            self.notice = "I couldn't download that voice. Check the internet and try again."
        finally:
            self.getting_voice = None

    def _better_ears(self):
        self.fetching = not self.voice.has_ears()
        try:
            self._fetch_ears()
        finally:
            self.fetching = False

    def _fetch_ears(self):
        for attempt in range(5):
            try:
                if self.voice.load_ears():
                    self.voice.hear(np.zeros(32000, dtype="float32"))     # the first time is slow
                    self.ears.better = self.voice.hear
                    self.ears.model = None        # frees memory. It comes back if needed
                    log.info("better ears are ready")
                self._fetch_twi()
                return
            except Exception as error:              # lost internet: it carries on later
                log.error("better ears: %r", error)
                time.sleep(60)

    def _fetch_twi(self):
        """Twi is an extra, so nothing else waits for it."""
        if not self.settings["twi"] or self.twi_ready:
            return
        try:
            if twi.prepare() and self.voice.load_twi(twi.HOME):
                self.voice.hear_twi(np.zeros(16000, dtype="float32"))
                self.twi_ready = True
                log.info("twi is ready")
        except Exception as error:
            log.error("twi: %r", error)

    # ---- what she knows about herself now
    def about_now(self):
        about = f" Right now your voice is the one called {self.settings['voice']}" if not self.peggy.actions.in_live else \
            " Right now you are in Live voice, with a voice from Google"
        about += (f". On the laptop you can sound like {', '.join(voices.VOICES)}, changed with change_voice. "
                  "The user can interrupt you at any time by talking. ")
        about += ("You understand Asante Twi but you answer in English, because your spoken Twi is still poor. Only if "
                  "the user asks you to speak Twi, call speak_twi. ") if self.twi_ready else \
            "You don't speak Twi for now, because it isn't good enough yet. "
        owner, creator = self.cfg.get("owner", "the user"), self.peggy.actions.creator
        about += f"About {creator}, who built you: {self.cfg['about_creator']} " if self.cfg.get("about_creator") else ""
        # On a friend's laptop the person talking to her is not the one who made her.
        full = ", ".join(p for p in creator.split(", ") if p.lower() != owner.lower())
        about += (f"You are talking to {owner}. {owner} is a nickname, and the official name is {full}: one and the same person, "
                  "who built you. So when they ask for their name you know both. " if full != creator else
                  "" if owner.lower() in creator.lower() else f"You are talking to {owner}, who did not build you. ")
        return about + ("Say nothing about either of them that you don't know. Your code and story can be seen on GitHub, but you are not "
                        "open source: whoever wants to use you on their own laptop has to ask your maker first. You control the phone only through Phone Link and KDE Connect.")

    def shut_down(self):
        """She stops completely, once she has said goodbye."""
        if self.live and self.live.running:
            self.live.leaving = time.monotonic() + 6       # at the latest
            self.live.then_close = True
            return "Closing completely. Say one short goodbye, and that he can open you again from the desktop icon."
        self.ending = True
        return FAREWELL

    def stop_live(self):
        self._save(live=False)
        return "Live voice is off now. Say a short goodbye. After that you use your own voice on the laptop."

    def speak_twi(self, on):
        if str(on).lower().strip() in ("no", "false", "off", "english"):
            self.stay_twi, self.tongue = False, "en"
            return "Okay, only English from me. You can still speak Twi, and I'll follow."
        if not self.settings["twi"]:
            return "My Twi isn't good enough yet, so it's switched off for now."
        if not self.twi_ready:
            return "My Twi isn't ready yet. Give me a minute after I start."
        if not (self.peggy.online.ready and self.settings["online"]):
            return "I need internet and Think online for Twi."
        self.stay_twi, self.tongue = True, "twi"
        return "Yoo, yɛnka Twi. Dɛn na menyɛ mma wo?"

    def in_tongue(self, text):
        """Her words in Twi when that is what you speak. Private answers and numbers are never sent out for it."""
        if self.tongue != "twi" or not text or twi.is_twi(text) or self.peggy.actions.private \
                or len(re.findall(r"\d", text)) >= 6 or not self.peggy.online.ready:
            return text
        return self.peggy.online.plain(twi.TO_TWI, text, strong=True) or text

    def _hear_twi(self, audio, text, sure):
        """What you said in Twi, as English for her brain. None if it wasn't Twi."""
        if not self.twi_ready or sure >= (.93 if self.stay_twi else TWI_BELOW) or self.peggy.actions.wants_number:
            return None
        heard = self.voice.hear_twi(audio)
        if not heard or heard[1] < .7:
            return None
        words = twi.without_name(heard[0])[0]
        if not twi.is_twi(words) and not (self.stay_twi and len(words.split()) > 1):
            return None
        log.info("twi: heard, sure %.2f", heard[1])
        self.tongue = "twi" if self.stay_twi else "en"     # she answers in Twi only when asked to
        if not (self.peggy.online.ready and self.settings["online"]):
            self.tongue = "en"
            return "", words
        return (self.peggy.online.plain(twi.TO_ENGLISH, words) or "?").strip().strip('"'), words

    def _remind(self):
        while not self.closed:
            time.sleep(1)
            self._after_unlock()
            self._watch_guide()
            if self.back_at and time.monotonic() > self.back_at and not self.busy and not self.cut.talking \
                    and self.state == "idle" and not self.jobs.qsize():
                self._go_back()
            if self.nudge_at and time.monotonic() > self.nudge_at and self.state == "idle" and not self.busy \
                    and not self.cut.talking and not self.jobs.qsize():
                self.nudge_at = 0.0
                self.jobs.put(("nudge", None))
            if self.partial and time.monotonic() - self.partial[1] > 3.5 and not self.busy \
                    and not self.cut.talking:
                text, self.partial = self.partial[0], None
                self.jobs.put(("rest", text))
            if self.state != "idle" or self.busy or self.mode != "off":
                continue
            for reminder in self.peggy.actions.reminders.due():
                self.jobs.put(("remind", reminder["what"]))

    def _on_remind(self, what):
        self._come_up()
        self.say("Your timer is done." if what == "your timer" else f"Reminder: {what}.")

    def _check_mics(self):
        """Listen for a moment to find a microphone that gives sound. Nothing is kept."""
        names = [n for n in [self.settings["mic"], *self.mics] if n in self.mics]
        trouble = "Windows doesn't see any microphone."
        for name in dict.fromkeys(names):
            try:
                self.mic.open(name)
                time.sleep(1.0)
                peak = self.mic.peak
                self.mic.close()
            except Exception as error:
                trouble = str(error)
                continue
            log.info("microphone check: %s peak %.5f", name, peak)
            if peak > 0.00005:
                self.settings["mic"] = name
                return
            trouble = NO_SOUND
        self.level = 0.0
        self.notice, self.mic_trouble = trouble, True

    def _open_mic(self):
        if self.mic.stream:
            return True
        try:
            self.mic.open(self.settings["mic"])
            self.mic_trouble = False
            return True
        except Exception as error:
            log.error("microphone: %r", error)
            self.notice, self.mic_trouble = str(error), True
            return False

    def _rest_mic(self):
        """Close the microphone unless Peggy is waiting for her name."""
        if self.mode == "off" and not self.settings["wake"]:
            self.mic.close()
            self.level = 0.0

    # ---- what the window can ask for
    def do(self, action, value=None):
        if action == "confirm" and self.live and self.live.running:
            self.live.clicked(value is True)
        elif action == "stop" and self.live and self.live.running:
            self.live.player and self.live.player.clear()
        elif action == "text" and self.live and self.live.running and value:
            self.live.say_text(str(value).strip()[:2000])
        elif action in ("live", "screen"):
            self._save(**{action: bool(value)})
            self.peggy.actions.screen_allowed = self.settings["screen"]
            if action == "live" and not value and self.live:
                self.live.running = False
        elif action == "contact" and isinstance(value, dict):
            if not self.peggy.actions.save_contact(
                    str(value.get("name", ""))[:60], str(value.get("number", ""))[:30],
                    str(self.cfg.get("country_code", "233"))):
                self.notice = "That number doesn't look right."
            elif self.live and self.live.running:
                self.live.say_text("I've typed the number in. Try again.")
            elif self.peggy.actions.unsent:
                self.jobs.put(("unsent", None))
        elif action == "contact_remove":
            self.peggy.actions.remove_contact(str(value))
        elif action == "fact_remove":
            self.peggy.actions.remove_fact(str(value))
        elif action == "contact_cancel":
            self.peggy.actions.wants_number = self.peggy.actions.unsent = None
        elif action == "text" and isinstance(value, str) and value.strip():
            self.stop_speaking = True
            self.jobs.put(("text", value.strip()[:2000]))
        elif action == "stop_recording":
            self.jobs.put(("recorded", None))
        elif action == "talk":
            self.talk()
        elif action == "wake":
            self.set_wake(bool(value))
        elif action == "voice" and value in voices.VOICES:
            threading.Thread(target=self.use_voice, args=(value,), daemon=True).start()
        elif action == "speak":
            self._save(speak=bool(value))
            self.stop_speaking = self.stop_speaking or not value
        elif action in ("autostart", "desktop"):
            place = "Startup" if action == "autostart" else "Desktop"
            threading.Thread(target=self._shortcut, args=(place, bool(value)), daemon=True).start()
        elif action == "keep":
            self._save(keep=bool(value))
        elif action == "online":
            self._save(online=bool(value))
        elif action == "twi":
            self._save(twi=bool(value))
            self.twi_ready = self.twi_ready and bool(value)
            if value:
                threading.Thread(target=self._fetch_twi, daemon=True).start()
        elif action == "awake":
            self._save(awake=bool(value))
        elif action == "mic" and value in self.mics:
            self._save(mic=value)
            self.mic.close()
            if self.settings["wake"] or self.mode != "off":
                self._open_mic()
        elif action == "stop":
            self.stop_speaking = True
            self.follow_until = 0
        elif action == "teach" and self.ears and self.voice.ready:
            self.stop_speaking = True
            self.marks = []
            if self._open_mic():
                self.teach, self.mode, self.notice = 0, "teach", ""
                self.talk_since = time.monotonic()
                self.cut.reset()
        elif action == "teach_cancel":
            self.teach, self.mode = None, "off"
            self._rest_mic()
        elif action == "forget_voice":
            self.my_voice = None
            MY_VOICE.unlink(missing_ok=True)
        elif action == "confirm" and self.question:
            self.answer = value is True
            self.answered.set()
        elif action == "mic_settings" and os.name == "nt":
            os.startfile("ms-settings:privacy-microphone")
        elif action == "quit":
            self.closed = True

    @property
    def wants_live(self):
        return self.settings["live"] and self.peggy.online.ready

    def talk(self):
        if self.live and self.live.running:        # tap again: we're done
            self.live.running = False
            return
        if self.wants_live and self.state == "idle" and self.mode == "off":
            if self._open_mic():
                self.jobs.put(("live", None))
            return
        if not self.ears:
            return
        if self.mode == "talk":                    # second press: I'm finished
            sentence = np.concatenate(self.cut.kept) if self.cut.kept else None
            self.cut.reset()
            self.mode = "off"
            if sentence is not None:
                self.jobs.put(("talk", sentence))
            self._rest_mic()
            return
        if self.state == "thinking":               # tap while she works: stop
            self.stop_speaking = True
            return
        if self.state == "waking" or self.mode == "teach":
            return
        self.stop_speaking = True
        if self._open_mic():
            self.cut.reset()
            self.mic.peak = 0.0
            self.mode, self.notice = "talk", ""
            self.talk_since = time.monotonic()

    def set_wake(self, on):
        if on and not (self.ears and self._open_mic()):
            on = False
        self._save(wake=on)
        self._rest_mic()

    def confirm(self, question):
        """Asks aloud and shows Yes and No. Say it or press it. A minute of nothing means no."""
        self.answer = False
        self.answered.clear()
        self.question = question
        self._come_up()
        self.stop_speaking = False
        speaker = Speaker(self)
        asked = self.in_tongue(question)
        if asked != question:
            self.question = asked
        for sentence in split(asked):
            speaker.add(sentence)
        speaker.finish()
        self.state = "thinking"
        opened = False
        if not self.answered.is_set() and self.ears:
            opened = self._open_mic()
            self.cut.reset()
            self.asking = opened
        if not self.answered.wait(20) and not self.closed:      # maybe you missed it, so once more
            self.asking = False
            speaker = Speaker(self)
            speaker.add("Shall I? Yes or no.")
            speaker.finish()
            self.state = "thinking"
            self.cut.reset()
            self.asking = opened
            if not self.answered.wait(40):
                log.info("question: no answer")
        self.asking, self.question = False, None
        self.stop_speaking = False
        self._rest_mic()
        return self.answer

    def _judge(self, sound):
        """Was that a clear yes or no, from you? Anything else keeps the question open."""
        try:
            if self.ears.has_speech(sound) < 0.15 or not self.is_me(sound):
                return
            text = self.ears.transcribe(sound, after_call=True)
            if self.twi_ready and self.ears.sure < .85:
                said = self.voice.hear_twi(sound)
                if said and said[1] > .75 and len(said[0].split()) <= 4 and (TWI_NO.search(said[0]) or TWI_YES.search(said[0])):
                    text = f"{said[0]} ({'no' if TWI_NO.search(said[0]) else 'yes'})"
        except Exception as error:
            log.error("answer: %r", error)
            return
        if not self.asking or len(text.split()) > 6:
            return
        if NO.search(text):
            self.answer = False
        elif YES.search(text):
            self.answer = True
        else:
            log.info("question: that wasn't a yes or no")
            return
        self.add("you", text)
        self.answered.set()

    # ---- listening
    def on_block(self, block):
        if self.live and self.live.running:
            self.live.feed(block)                  # it removes her own voice itself
            if self.state != "speaking":
                self.level = float(np.sqrt(np.mean(block * block)))
            return
        if self.speaking:                          # her own voice is taken out, so you can cut in
            self.cut.reset()
            if self.out:
                self._overhear(block)
            return
        if self.cut_in:                            # you cut in: carry on with the same sentence
            self.cut_in = False
            if self.over_done is not None:
                self.jobs.put(("wake", (self.over_done, time.monotonic())))
            elif self.over.kept:
                self.cut.kept, self.cut.quiet = list(self.over.kept), 0
            self.over_done = None
            self.over.reset()
        self.level = float(np.sqrt(np.mean(block * block)))
        if self.asking:
            sentence = self.cut.feed(block)
            if sentence is not None:
                threading.Thread(target=self._judge, args=(sentence,), daemon=True).start()
            return
        if self.mode == "off" and not self.settings["wake"]:
            return
        sentence = self.cut.feed(block)
        now = time.monotonic()
        self._hold(now)
        if not self.cut.talking:
            self.peeked = False
        elif self.mode == "off" and not self.peeked and len(self.cut.kept) >= PEEK \
                and self.state == "idle" and not self.busy and self.ears:
            self.peeked = True
            self.jobs.put(("peek", np.concatenate(self.cut.kept)))
        if sentence is None:
            if self.mode in ("talk", "teach") and not self.cut.talking \
                    and now - self.talk_since > (8 if self.mode == "talk" else 25):
                silent = self.mic.peak < 0.0005
                self.mode, self.teach = "off", None
                self.mic_trouble = silent
                self.notice = NO_SOUND if silent else "I didn't hear anything. Tap me and try again, closer."
                log.info("heard nothing, peak %.5f", self.mic.peak)
                self.jobs.put(("nothing", silent))
                self._rest_mic()
            return
        if self.mode == "talk":
            self.mode = "off"
            self.jobs.put(("talk", sentence))
            self._rest_mic()
        elif self.mode == "teach":
            self.jobs.put(("teach", sentence))
        elif (self.state == "idle" or self.state == "thinking" and not self.working) and self.jobs.qsize() < 2:
            self.jobs.put(("wake", (sentence, now)))
        elif self.working:                                 # said while she was busy: "stop", or something with her name
            threading.Thread(target=self._while_busy, args=(sentence, now), daemon=True).start()

    def _hold(self, now):
        """You began in time, so she stays until you have finished, however long the sentence is."""
        if self.cut.talking and now < self.follow_until:
            if self.follow_until != self.held:
                self.held_base = self.follow_until
            stay = min(self.held_base + 20, max(self.follow_until, now + 1.5))
            if now < self.expects:
                self.expects = max(self.expects, stay)
            self.follow_until = self.held = stay

    def _let_finish(self):
        """You are still talking, or went on after a short pause: what else you said, before she answers."""
        more, until = [], time.monotonic() + 8
        while time.monotonic() < until and not self.closed:
            with self.jobs.mutex:
                following = self.jobs.queue[0] if self.jobs.queue else None
                if following and following[0] == "wake":
                    self.jobs.queue.popleft()
            if following and following[0] == "wake":
                sound = following[1][0]
                if self.ears.has_speech(sound) >= .25:
                    text = self.ears.names.tidy(self.ears.transcribe(sound))
                    if self.ears.sure >= LOST and re.search(r"\w", text):
                        more.append(text)
            elif self.cut.talking:
                time.sleep(.05)
            else:
                break
        return " ".join(more)

    # ---- cutting in
    def _overhear(self, block):
        """While she talks. Speech makes her quieter at once, and real words make her stop."""
        out, echo = self.out, self.echo
        try:
            clean = echo.heard(block, out.delay + 60).astype("float32") / 32768
        except Exception as error:
            log.error("echo: %r", error)
            self.out = None
            return
        sentence = self.over.feed(clean)
        if self.cut_in:
            if sentence is not None:
                self.over_done = sentence
            return
        long = len(self.over.kept)
        out.loudness = .35 if long >= 14 else 1.0
        if sentence is None and long in (26, 60, 110):      # you're still talking: 0.8, 1.8 and 3.3 seconds
            sentence, ended = np.concatenate(self.over.kept), False
        else:
            ended = True
        if sentence is not None and self.judging:
            if ended:
                self.to_judge = sentence               # a short "stop" right after the first look
        elif sentence is not None:
            self.judging = True
            threading.Thread(target=self._cut_in, args=(sentence, ended), daemon=True).start()

    def _words(self, sound):
        """(what was said, how sure), or None when it isn't speech from you."""
        if self.ears.has_speech(sound) < .15:
            return None
        text, sure = self.ears._better(sound)
        return (text, sure) if text and text.strip() and self.is_me(sound) else None

    def _cut_in(self, sound, ended):
        try:
            heard = self._words(sound)
            if not heard or not self.speaking:
                return
            text, sure = heard
            hers = set(re.findall(r"[a-z']+", self.saying.lower()))
            mine = re.findall(r"[a-z']+", text.lower())
            new = [w for w in mine if w not in hers]
            if self.question and new and len(mine) <= 6 and (NO.search(" ".join(new)) or YES.search(" ".join(new))):
                self.answer = not NO.search(" ".join(new))
                self.add("you", text)
                self.stop_speaking = True
                self.answered.set()
                return
            if (HALT.fullmatch(text) or NAMED_STOP.fullmatch(text)) and new:
                log.info("cut in: stop")
                self.cut_in, self.over_done = False, None
                self.stop_speaking = True
                self.halted = bool(self.working)
                return
            named = self.ears.names.find(text)[1] and "peggy" not in hers
            if not self.question and not ACK.fullmatch(text) and (named or (
                    len(new) >= 2 and len(new) >= .6 * len(mine) and sure >= LOST)):
                log.info("cut in: talking, sure %.2f", sure)
                self.over_done = sound if ended else None
                self.cut_in = self.stop_speaking = True
                self.follow_until = self.expects = time.monotonic() + FOLLOW_UP + 5
        except Exception as error:
            log.error("cut in: %r", error)
        finally:
            later, self.to_judge = self.to_judge, None
            if later is not None and self.speaking:
                self._cut_in(later, True)
            self.judging = False

    def _while_busy(self, sound, now):
        try:
            heard = self._words(sound)
            if not heard:
                return
            if (HALT.fullmatch(heard[0]) or NAMED_STOP.fullmatch(heard[0])) and self.working:
                log.info("stopped by voice")
                self.stop_speaking = self.halted = True
            elif self.jobs.qsize() < 1:
                self.jobs.put(("wake", (sound, now, True)))
        except Exception as error:
            log.error("busy: %r", error)

    # ---- working through what was heard or typed
    def _work(self):
        try:
            self._load()
        except Exception:
            log.exception("start failed")
            self.notice, self.state = "Something went wrong while starting. See peggy.log.", "idle"
        while not self.closed:
            job, value = self.jobs.get()
            self.busy = True
            try:
                getattr(self, "_on_" + job)(value)
            except Exception as error:
                log.exception("%s failed", job)
                self.add("peggy", f"That didn't work: {error}")
            self.state, self.busy = "idle", False

    def _on_text(self, text):
        self._respond(text)

    def _on_talk(self, audio):
        self.state = "thinking"
        began = time.monotonic()
        text = self.ears.transcribe(audio, after_call=False)
        log.info("timing: understood speech in %.1fs", time.monotonic() - began)
        text = self.ears.without_name(text) or text
        if not text:
            self.missed()
            return
        text = self._certain(text, True)
        if text:
            self._respond(text)

    # ---- when she isn't sure
    def missed(self, expected=True):
        """She didn't get it, so she asks. Never more than twice, then she suggests another way."""
        self.missed_at = time.monotonic()
        if not expected:                          # it may not be for her, so she asks only once
            self.misses = 1
            self.say("Was that for me? Say it again if it was.")
            self.follow_until = time.monotonic() + FOLLOW_UP
            return
        ask = MISSED[min(self.misses, 2)]
        self.misses += 1
        log.info("missed: asked %d time(s)", self.misses)
        self._come_up()
        self.say(ask)
        if self.misses > 2:
            self.misses, self.follow_until, self.expects = 0, 0, 0.0
        else:
            self._listen_again()

    def _listen_again(self):
        """She asked you something, so she is listening, with or without her name."""
        self.asked_at = time.monotonic()
        self.follow_until = self.expects = self.asked_at + ANSWER
        if not self.settings["wake"] and self._open_mic():
            self.cut.reset()
            self.mic.peak = 0.0
            self.mode, self.talk_since = "talk", time.monotonic()

    def _certain(self, text, expected):
        """The sentence if she is sure enough of it. Otherwise she asks, and this is None."""
        sure = self.ears.sure
        maybe, self.maybe = self.maybe, None
        if maybe and time.monotonic() - maybe[1] > ANSWER + 25:
            maybe = None
        log.info("sure: %.2f", sure)
        if maybe:                                  # "Did you say ...?"
            rest = NOT_THAT.sub("", text).strip()
            if rest != text.strip():
                if not rest:
                    self.misses = max(self.misses, 1)
                    self.say("Okay, say it again.")
                    self._listen_again()
                    return None
                text = rest[0].upper() + rest[1:]
            elif THAT.fullmatch(text):
                self.misses = 0
                # You were right to say it, so she trusts her ears a little more next time.
                self._save(sure=max(LEAST_SURE, round(self.settings["sure"] - .02, 2)))
                return maybe[0]
        actions = self.peggy.actions
        if LAUGH.fullmatch(text) and not maybe:        # you laughed, so she lets you
            self.follow_until = time.monotonic() + FOLLOW_UP
            return None
        if sure < LOST:
            if not expected and (self.misses or self.heard_at - self.hushed_at < 2):
                return None                        # chatter in the room, or the end of her own voice
            self.missed(expected)
            return None
        # A message is read back before it is sent anyway, and a guide moves with short words.
        enough = self.settings["sure"] - (.07 if len(text.split()) <= 2 else 0)     # short ones always score lower
        if sure < enough and not (actions.message_for or actions.wants_number or actions.guiding) \
                and self.misses < 2 \
                and not any(p.fullmatch(text) for p in (ACK, STOP, LEAVE, AGAIN)):
            self.misses += 1
            self.missed_at = time.monotonic()
            self._come_up()
            self.say(f"Did you say: {text.rstrip(' .?!')}?")
            self.maybe = (text, time.monotonic())
            self._listen_again()
            return None
        self.misses = 0
        return text

    def _on_nudge(self, _):
        """You called and then said nothing she could hear."""
        if time.monotonic() < self.follow_until:
            question, self.open_question = self.open_question, None
            again = question and time.monotonic() - question[1] < 180
            self.say(f"I was asking: {question[0]}" if again else "I'm here. What do you need?")
            self._listen_again()

    def _on_nothing(self, silent):
        """The talk button was pressed and nothing came."""
        self.say("Your microphone is silent. It may be muted." if silent else "I didn't hear anything. Tap me and try again.")

    def _on_wake(self, value):
        audio, when, *busy = value
        if when < self.asked_at and not busy and not self.ears.called(audio):
            log.info("left out: said before she had finished asking")
            return
        self.heard_at = when
        self.nudge_at = 0.0
        early, self.early = self.early, False
        if self.ears.has_speech(audio) < 0.25:
            if early:
                self.appear.off()
            return
        called = self.ears.called(audio)
        if not called and self.twi_ready and self.ears.heard and self.ears.heard[2] < TWI_BELOW and when > self.follow_until:
            heard = self.voice.hear_twi(audio)         # "Pɛgi, bue WhatsApp": the English ears miss her name there
            called = bool(heard and heard[1] > .75 and twi.without_name(heard[0])[1])
        # While she stays with you, her name isn't needed.
        if not called and busy:
            return                                 # said while she worked, and not to her
        if not called and when > self.follow_until and not self.peggy.actions.guiding:
            if early:
                self.appear.off()
            return
        if not self.is_me(audio):
            if called:
                self.notice = "I heard my name, but it didn't sound like you."
            if early:
                self.appear.off()
            return
        self.notice, self.state = "", "thinking"
        if called:
            self._come_up()
        if when > self.expects and (called or time.monotonic() - self.missed_at > 60):
            self.misses = 0                        # a new start
        if called and self.wants_live and self._on_live(audio):
            return
        began = time.monotonic()
        text = self.ears.transcribe(audio, after_call=called) if called else \
            self.ears.names.tidy(self.ears.transcribe(audio))
        log.info("timing: understood speech in %.1fs, %.1fs after you stopped talking",
                 time.monotonic() - began, time.monotonic() - when)
        shown = None
        in_twi = self._hear_twi(audio, text, self.ears.sure) if text.strip() or self.stay_twi else None
        if in_twi:
            text, shown = in_twi
            if not shown.strip():
                text = ""                              # only her name
            elif not text or text == "?":
                self.missed_at, self.misses = time.monotonic(), self.misses + 1
                self.say("I need internet for Twi." if not text else TWI_MISSED if self.stay_twi else MISSED[min(self.misses - 1, 2)])
                if self.misses < 3:
                    self._listen_again()
                return
            self.ears.sure = 1.0
        elif not self.stay_twi:
            self.tongue = "en"
        expected = called or when < self.expects or bool(self.peggy.actions.guiding)
        if len(re.findall(r"\w+", text)) == 0:
            if not called and when < self.expects:         # she was waiting, and heard no words
                self.missed()
                return
            if called or time.monotonic() < self.follow_until:
                # Not "Yes?" aloud: she can't hear you while she speaks. A small sound instead.
                self.chime()
                if self.peggy.actions.paused:         # say something, or she carries on where you were
                    self.back_at = time.monotonic() + 4
                self.follow_until = self.expects = time.monotonic() + FOLLOW_UP + 5
                if called and not self.peggy.actions.paused:
                    self.nudge_at = time.monotonic() + 6
            return
        if called and self.maybe and len(text.split()) > 2 and not THAT.fullmatch(text) \
                and NOT_THAT.sub("", text).strip() == text.strip():
            self.maybe = None                          # a new call with a new request: the old question is over
        confirmed = self.maybe and self.maybe[0]
        more = self._let_finish() if not self.maybe else ""
        text = self._certain(f"{text} {more}".strip(), expected)
        if text is None:
            return
        confirmed = confirmed == text
        if called:
            self._fresh(text)
        if confirmed:
            text = finished(text)
        if self.partial:
            text, self.partial = f"{self.partial[0]} {text}", None
        if HALF.search(text) and len(text.split()) > 1 and not confirmed:
            self.partial = (text, time.monotonic())       # you paused, so wait for the rest
            self.follow_until = time.monotonic() + FOLLOW_UP
            return
        if ACK.fullmatch(text) and not self._asked():
            self.follow_until = time.monotonic() + FOLLOW_UP
            return                                        # "yeah" to nothing in particular
        if (self._respond(text, shown) if shown else self._respond(text)):
            self.guided_at = time.monotonic()
            self.follow_until = time.monotonic() + FOLLOW_UP
            self.expects = 0.0
            if self._asked():                          # she asked something, so you get time to answer
                self._listen_again()
                last = next((m["text"] for m in reversed(self.messages) if m["who"] == "peggy"), "")
                if last.rstrip().endswith("?"):
                    self.open_question = (re.findall(r"[^.!?]+\?", last) or [last])[-1].strip(), time.monotonic()

    def _fresh(self, text):
        """You called her with something new, so half-finished business from before doesn't get in the way."""
        actions = self.peggy.actions
        self.partial = None
        if self.ears.names.asks.match(text) and len(text.split()) > 1:
            actions.message_for = actions.unfinished = actions.untitled = None
            actions.asked_town = False

    def _asked(self):
        last = next((m["text"] for m in reversed(self.messages) if m["who"] == "peggy"), "")
        return last.rstrip().endswith("?") or bool(
            self.peggy.actions.message_for or self.peggy.actions.guiding)

    def _heartbeat(self):
        """So a long job never sounds like she has gone: soft taps, and a word now and then."""
        tapped, spoke, turn = 0.0, 0.0, 0
        while not self.closed:
            time.sleep(0.2)
            now, since = time.monotonic(), self.working
            if not since or now - since < 1.8 or self.question or self.speaking or self.stop_speaking \
                    or not self.settings["speak"]:
                if self.speaking or not since:
                    spoke = now
                continue
            if now - max(spoke, since) > 9:
                doing = self.peggy.actions.doing
                words = doing + "." if doing and doing != "Working" else \
                    ("Still on it.", "Nearly there, I think.", "Still working.")[turn % 3]
                turn += 1
                speaker = Speaker(self)
                speaker.add(words)
                speaker.finish()
                spoke = time.monotonic()
            elif now - tapped > 2.2:
                tapped = now
                self.tap()

    def tap(self):
        """Two quiet wooden taps, like a loom."""
        t = np.arange(int(22050 * .2)) / 22050
        knock = lambda at, tone: np.where(t >= at, np.sin(2 * np.pi * tone * (t - at)) * np.exp(-(t - at).clip(0) * 70), 0)
        self._ring((knock(0, 392) + knock(.09, 330)) * .10)

    def _play(self, samples, rate):
        """A sound that isn't speech, in a live talk or outside one."""
        if self.live and self.live.running and self.live.player:
            self.live.player.add(to_24k(samples, rate).tobytes())
        else:
            self._ring(np.interp(np.arange(0, len(samples), rate / 22050), np.arange(len(samples)), samples))

    def _ring(self, sound):
        def ring():
            try:
                with self.mouth:
                    play(sound.astype("float32"), 22050, lambda level: None, lambda: False)
            except Exception as error:
                log.error("sound: %r", error)
        threading.Thread(target=ring, daemon=True).start()

    def _on_tell(self, text):
        """Something finished in the background."""
        self._come_up()
        self.say(text)
        self.follow_until = time.monotonic() + FOLLOW_UP

    def _go_back(self):
        self.back_at = 0.0
        if self.peggy.online.ready and self.settings["online"] and self.peggy.actions.resume_guide():
            self.jobs.put(("guide", BACK))

    def _watch_guide(self):
        """While she guides you, she notices when the window moves on, and speaks up."""
        guiding = self.peggy.actions.guiding
        if not guiding or self.busy or self.state != "idle" or self.jobs.qsize() or self.cut.talking \
                or time.monotonic() - self.guided_at < 4:
            return
        self.guided_at = time.monotonic() - 2          # a look every two seconds
        try:
            if self.peggy.actions.guide_changed():
                self.jobs.put(("guide", None))
        except Exception as error:
            log.error("guide: %r", error)
            self.guided_at = time.monotonic() + 10

    def _on_guide(self, news):
        if not self.peggy.actions.guiding:
            return
        self.state = "thinking"
        self.stop_speaking = False
        try:
            self.working = time.monotonic() if news else 0.0
            answer = self.peggy.online.ask(news or NEWS, tools=True)
        except Trouble as trouble:
            log.info("guide: %s", trouble)
            if news:
                self.working = 0.0
                self.say("I can't reach my online brain right now. Call me again in a minute.")
            self.guided_at = time.monotonic() + 30
            return
        finally:
            self.working = 0.0
        while self.peggy.actions.waiting:
            (question, act), self.peggy.actions.waiting = self.peggy.actions.waiting, None
            answer = act() if self.confirm(question) else "Okay, I won't."
        if answer != WAIT:
            self._come_up()
            self.say(answer)
        self.guided_at = time.monotonic()

    def _on_rest(self, text):
        """You never finished the sentence, so answer what there is."""
        self._respond(finished(text))
        self.follow_until = time.monotonic() + FOLLOW_UP
        if self._asked():
            self._listen_again()

    def chime(self):
        """Two soft notes: I'm listening. Short, and she can hear you through it."""
        if not self.settings["speak"]:
            return
        t = np.arange(int(22050 * .22)) / 22050
        notes = np.sin(2 * np.pi * 587 * t) * np.exp(-t * 22) + \
            np.where(t > .08, np.sin(2 * np.pi * 880 * (t - .08)) * np.exp(-(t - .08) * 24), 0)

        self._ring(notes * .13)

    def _on_live(self, audio):
        """A live conversation. False if it couldn't start, so the usual way can answer."""
        from .live import Live

        self.live = Live(self)
        self.stop_speaking, self.state = False, "thinking"
        self.peggy.actions.in_live = True
        try:
            self.live.run(audio)
            return True
        except Exception as error:
            log.error("live voice: %s", type(error).__name__)
            self.notice = "Live voice isn't available right now, so I'm using my other one."
            return False
        finally:
            if self.live.then_close:
                log.info("closing completely, because you said so")
                self.closed = True
            self.peggy.actions.in_live = False
            self.live, self.draft, self.draft_you = None, "", ""
            self.speaking, self.level = False, 0.0
            self.cut.reset()
            self._rest_mic()

    def _come_up(self):
        """Appear when called. On the lock screen, light it up instead."""
        if system.is_locked():
            log.info("called on the lock screen, screen on: %s", system.screen_is_on())
            system.light_screen(lambda: self.busy or self.early or self.state != "idle"
                                or time.monotonic() < self.follow_until)
        elif system.window_in_front():
            return                                 # you are looking at her already
        elif not self.appear.on() and not self.viewers and self.open_window:
            self.open_window()

    def _on_peek(self, audio):
        """You are still talking. If it starts with her name, she shows up now."""
        if self.ears.early(audio):
            self.early = True
            self._come_up()

    def _after_unlock(self):
        """Do what you asked while Windows was locked, once you have unlocked it."""
        locked = system.is_locked()
        if locked != self.was_locked:
            self.was_locked = locked
            log.info("windows is %s", "locked" if locked else "unlocked")
        if self.pending and time.monotonic() - self.pending[1] > 90:
            self.pending = None
        if self.pending and not self.busy and not system.is_locked():
            text, self.pending = self.pending[0], None
            self.jobs.put(("later", text))

    def _on_unsent(self, _):
        """The phone number is in now, so carry on with that message."""
        person_message, self.peggy.actions.unsent = self.peggy.actions.unsent, None
        if person_message:
            self._act(lambda: getattr(self.peggy.actions, self.peggy.actions.unsent_by)(*person_message))

    def _act(self, action):
        self._come_up()
        self.state = "thinking"
        answer = action()
        while self.peggy.actions.waiting:
            (question, act), self.peggy.actions.waiting = self.peggy.actions.waiting, None
            answer = act() if self.confirm(question) else "Okay, I won't."
        self.say(answer)

    def _on_recorded(self, lost):
        self._come_up()
        if lost:
            self.peggy.actions.recorder.stop()
        self.say("The recording stopped by itself. What I had is in Videos, in the Peggy folder." if lost
                 else self.peggy.actions.stop_recording())

    def _on_later(self, text):
        self._come_up()
        self._respond(text)

    def _on_teach(self, audio):
        if self.teach is None:
            return
        if self.ears.has_speech(audio) < 1.0:
            self.notice = "That was too short. Read the whole line."
        else:
            mark = self.voice.mark(audio)
            if mark is not None:
                self.marks.append(mark)
                self.notice = ""
                self.teach += 1
        self.talk_since = time.monotonic()
        if self.teach >= len(PHRASES):
            mine = sum(self.marks)
            closest = min(float(m @ mine / np.linalg.norm(mine)) for m in self.marks)
            self.teach, self.mode = None, "off"
            self._rest_mic()
            if closest < 0.6:
                self.say("Those didn't sound like one person. Try again somewhere quieter.")
                return
            self.my_voice = [float(x) for x in mine / np.linalg.norm(mine)]
            self._write(MY_VOICE, self.my_voice)
            self.say("Got it. When you call my name, I'll only answer your voice.")

    def is_me(self, audio):
        if not self.my_voice:
            return True
        mark = self.voice.mark(audio)
        return mark is None or float(mark @ np.array(self.my_voice)) >= SAME_VOICE

    def _respond(self, text, shown=None):
        self.back_at = self.nudge_at = 0.0         # one thing at a time
        self.open_question = None
        self.add("you", shown or text)
        self.notice, self.state = "", "thinking"
        if AGAIN.fullmatch(text) and self.peggy.actions.paused and not self.peggy.actions.guiding:
            self._go_back()
            return True
        if LEAVE.fullmatch(text):                  # she steps back, and keeps listening
            if self.peggy.actions.guiding:
                self.peggy.actions.pause_guide()
                self.say("Okay, I'll leave you. Call me and we'll carry on from here.")
            else:
                self.say("Bye for now.")
            self.follow_until = 0
            self.appear.off()
            return False
        if re.fullmatch(r"\W*(?:stop|be quiet|never ?mind|cancel)\W*", text, flags=re.I):
            self.peggy.actions.pause_guide()
            self.follow_until = 0
            self.appear.off()
            return False
        self.stop_speaking = False
        self.peggy.actions.refused = False
        self.peggy.think_online = self.settings["online"]
        self.halted = False
        self.peggy.actions.private = False
        speaker, began, first = Speaker(self), time.monotonic(), []
        heard = self.messages[-1]["id"]

        def hear(sentence):
            first.append(time.monotonic() - began)
            if self.tongue == "twi":               # put into Twi when it is complete
                first.clear()
                return not self.stop_speaking
            self.draft = (self.draft + " " + sentence).strip()
            speaker.add(sentence)
            return not self.stop_speaking

        self.working = time.monotonic()
        try:
            answer = self.peggy.reply(text, hear)
        finally:
            self.draft, self.working, self.peggy.actions.doing = "", 0.0, ""
        if answer == WAIT:                     # said to someone else in the room
            self.messages = [m for m in self.messages if m["id"] != heard]
            return True
        spoken = answer or FAREWELL
        if self.halted:
            self.halted, self.stop_speaking = False, False
            spoken, first = "Okay, I stopped.", []
        spoken = self.in_tongue(spoken)
        self.add("peggy", spoken)
        if not first or answer == NOTHING_DONE:
            for sentence in split(spoken):
                speaker.add(sentence)
        log.info("timing: first words after %.1fs, whole answer %.1fs",
                 first[0] if first else time.monotonic() - began, time.monotonic() - began)
        if self.peggy.actions.refused:
            self.pending = (text, time.monotonic())
        if self.peggy.actions.wants_number and self.open_window:
            self.open_window()                     # the box for the number is there
        speaker.finish()
        if answer is None or self.ending:
            log.info("closing completely, because you said so")
            self.closed = True
        return True

    # ---- speaking
    def aloud(self, text, player):
        """During a live conversation: her laptop voice says something Google must not get."""
        self.add("peggy", text)
        for sentence in split(text)[:12]:
            sound = self.voice.speech(sentence)
            if sound is not None and player and hasattr(player, "loudness"):
                player.add(to_24k(*sound).tobytes())

    def say(self, text):
        text = self.in_tongue(text)
        self.add("peggy", text)
        self.stop_speaking = False
        speaker = Speaker(self)
        for sentence in split(text):
            speaker.add(sentence)
        speaker.finish()

    def _loudness(self, level):
        self.level = level

    # ---- for the window
    def add(self, who, text):
        number = self.messages[-1]["id"] + 1 if self.messages else 1
        self.messages = (self.messages + [{"id": number, "who": who, "text": text}])[-60:]
        if who == "peggy" and system.is_locked():
            threading.Thread(target=notify, args=(text,), daemon=True).start()
        if self.settings["keep"]:
            with open(CONVERSATIONS, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {who.title()}: {text}\n")

    def snapshot(self, after=0):
        state = {"talk": "listening", "teach": "listening"}.get(self.mode, self.state)
        if self.live and self.live.running and state in ("idle", "thinking") \
                and self.live.player:
            state = "listening"
        if state == "idle" and self.early:
            state = "listening"
        if state == "idle" and time.monotonic() < self.follow_until and self.settings["wake"]:
            state = "listening"
        if state == "idle" and self.peggy.actions.guiding and self.settings["wake"]:
            state = "listening"
        if self.asking and state == "thinking":
            state = "listening"
        return {"name": self.name, "state": state, "doing": self.peggy.actions.doing, "level": round(min(1, self.level * 7), 3),
                "voices": [[n, v[2]] for n, v in voices.VOICES.items()], "voice": self.settings["voice"], "twiReady": self.twi_ready,
                "gettingVoice": [self.getting_voice, voices.progress(self.getting_voice)]
                if self.getting_voice and not voices.here(self.getting_voice) else None,
                "fetching": self.voice.ears_progress() if self.fetching else None,
                "notice": self.notice, "micTrouble": self.mic_trouble,
                "wake": self.settings["wake"], "speak": self.settings["speak"],
                "awake": self.settings["awake"],
                "autostart": self.shortcuts["Startup"], "desktop": self.shortcuts["Desktop"],
                "mics": self.mics, "mic": self.mic.name or self.settings["mic"] or "",
                "canListen": bool(self.ears), "canTeach": bool(self.voice and self.voice.ready),
                "knowsYou": bool(self.my_voice), "question": self.question,
                "teach": None if self.teach is None else
                {"step": self.teach + 1, "of": len(PHRASES),
                 "phrase": PHRASES[min(self.teach, len(PHRASES) - 1)]},
                "closed": self.closed, "draft": self.draft, "draftYou": self.draft_you,
                "live": self.settings["live"], "inLive": bool(self.live and self.live.running),
                "screen": self.settings["screen"],
                "facts": self.peggy.actions.facts(),
                "contacts": sorted(self.peggy.actions.contacts()),
                "wantsNumber": self.peggy.actions.wants_number,
                "online": self.settings["online"], "keep": self.settings["keep"], "canThinkOnline": self.peggy.online.ready,
                "messages": [m for m in self.messages if m["id"] > after]}

    # ---- settings
    def _save(self, **changes):
        self.settings.update(changes)
        self._write(SETTINGS, self.settings)

    @staticmethod
    def _write(path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    @staticmethod
    def _read(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None


def split(text):
    """Cut a reply into sentences for speaking. Numbered lists are only shown."""
    text = re.sub(r"\n\s*\d+\. .*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return [p.strip() for p in re.findall(r"[^.!?]+(?:[.!?]+(?!\s)[^.!?\s]*)*[.!?]*", text)
            if p.strip()][:14]


class Speaker:
    """Speaks sentences one after another while the next ones are still coming."""

    def __init__(self, session):
        self.session = session
        self.line = queue.Queue()
        self.thread = None

    def add(self, sentence):
        if not self.session.settings["speak"]:
            return
        self.line.put(sentence)
        if self.thread is None:
            self.thread = threading.Thread(target=self._speak, daemon=True)
            self.thread.start()

    def finish(self):
        if self.thread:
            self.line.put(None)
            self.thread.join()

    def _speak(self):
        me = self.session
        try:
            while (sentence := self.line.get()) is not None:
                if me.stop_speaking:
                    continue
                me.saying = f"{me.saying[-200:]} {sentence}"
                sound = me.voice.say_twi(sentence) if me.tongue == "twi" and me.twi_ready and twi.is_twi(sentence) else None
                sound = sound or me.voice.speech(sentence)
                me.state, me.speaking = "speaking", True
                with me.mouth:
                    if sound is None:
                        me.voice.say_with_windows(sentence, lambda: me.stop_speaking)
                    elif not self._with_ears_open(sound):
                        play(sound[0], sound[1], me._loudness, lambda: me.stop_speaking)
        except Exception as error:
            log.error("speaking failed: %r", error)
            me.notice = "I can't use the speakers, so I'm only writing."
            while self.line.get() is not None:
                pass
        finally:
            out, me.out = me.out, None
            if out:
                out.close()
            if not me.cut_in:
                time.sleep(0.2)                    # let the room go quiet
                me.over.reset()
            me.saying, me.hushed_at = "", time.monotonic()
            if me.working and me.state == "speaking":
                me.state = "thinking"              # said her piece, but still busy
            me.speaking, me.level = False, 0.0

    def _with_ears_open(self, sound):
        """Plays it while still listening to you. False if this laptop can't, so the plain way is used."""
        me = self.session
        if not me.ears or not me.ears.better or not me.mic.stream:
            return False
        try:
            if me.out is None:
                me.over.reset()
                me.echo = me.make_echo(False)
                me.out = me.make_out(me.echo, me._loudness)
        except Exception as error:
            log.error("listening while talking isn't possible: %r", error)
            me.out = None
            return False
        out = me.out
        out.add(to_24k(*sound).tobytes())
        while out.busy:
            if me.stop_speaking:
                out.clear()
                return True
            time.sleep(0.02)
        return True
