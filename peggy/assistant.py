# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Decides who answers: a built-in command, the online brain or the one on this laptop."""
import re
import time

from .actions import Actions
from .brain import LocalBrain, OnlineBrain, Trouble
from .log import log
from .router import clean, route

# "Goodbye" only ends the conversation. These turn her off until she is opened again.
OFF = re.compile(r"(?:(?:okay|ok|alright|all right|now|so|please|peggy|i said|i want you to|can you|you can|you should|just|go and|go ahead and|"
                 r"and|then)\W+)*(?:completely |fully |totally )?(?:exit|quit|(?:close|exit|quit|end|kill|stop|turn off|switch off|shut|shut down) "
                 r"(?:yourself|peggy|the (?:whole )?(?:assistant|program))(?: (?:off|down))?|(?:turn|switch|shut) (?:yourself|peggy) (?:off|down))"
                 r"(?:,? (?:completely|fully|totally|entirely|now|please|for real|for today|for good|peggy))*", re.I)
HARD = re.compile(r"\b(?:think (?:hard|carefully|deeply|it through)|step by step|reason)\b", re.I)


class Assistant:
    def __init__(self, cfg, confirm, home=None):
        self.name = cfg.get("name", "Peggy")
        self.confirm = confirm
        self.actions = Actions(confirm, home, cfg.get("search_folders", []))
        self.actions.creator = cfg.get("creator") or self.actions.creator
        self.local = LocalBrain(cfg["local_brain"], self.name, self.actions)
        self.online = OnlineBrain(cfg.get("online_brain", {}), self.name, self.actions)
        self.online.on_trouble = self.local.warm_up
        self.think_online = False       # the "Think online" switch

    def reply(self, text, hear=None):
        """Return Peggy's reply. Anything risky is asked about here, never by a model."""
        answer = self._reply(text, hear)
        while self.actions.waiting:             # one yes can lead to another question
            (question, action), self.actions.waiting = self.actions.waiting, None
            answer = action() if self.confirm(question) else "Okay, I won't."
        return answer

    def _reply(self, text, hear=None):
        """Return Peggy's reply, or None when it's time to close.

        hear(sentence) gets each sentence early when an AI model is writing.
        """
        text = clean(text, self.name)
        if not re.match(r"(?:when|if|whenever) (?:i say|you hear)\b", text, re.I):
            text = self.actions.say_right(text)
        if not text:
            return "I didn't hear anything. Try again?"
        if OFF.fullmatch(text):
            return None
        asked = re.match(r"ask online[,:]?\s+(.+)", text, flags=re.I)
        effort = "medium" if HARD.search(text) else "low"
        try:
            if asked:
                try:
                    return self.online.ask(asked[1], hear, effort=effort)
                except Trouble as trouble:
                    return str(trouble)
            done = route(text, self.actions)
            if done:
                return done
            if self.think_online and self.online.ready \
                    and time.monotonic() > self.online.rest_until:
                try:
                    return self.online.ask(text, hear, tools=True, effort=effort)
                except Trouble as trouble:
                    log.info("online brain: %s Using the laptop's instead.", trouble)
            return self.local.ask(text, hear)
        except Exception as error:   # one failed command shouldn't close Peggy
            log.exception("reply failed")
            return f"That didn't work: {error}"
