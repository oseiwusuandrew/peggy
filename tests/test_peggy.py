# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
import os
import time
from pathlib import Path

import pytest

from peggy import actions as A, brain, config, system
from peggy.assistant import Assistant


@pytest.fixture
def rig(tmp_path, monkeypatch):
    log = []
    apps = {"Google Chrome": "chrome", "Excel": "xl", "Word": "wd", "Notepad": "np",
            "Visual Studio Code": "code", "Power BI Desktop": "pbi"}
    monkeypatch.setattr(system, "list_apps", lambda: apps)
    monkeypatch.setattr(system, "launch_app", lambda i: log.append(("app", i)))
    monkeypatch.setattr(system, "open_path", lambda p: log.append(("path", Path(p).name)))
    monkeypatch.setattr(system, "tap_key", lambda c, n=1: log.append(("key", c, n)))
    monkeypatch.setattr(system, "lock", lambda: log.append(("lock",)))
    monkeypatch.setattr(A.webbrowser, "open", lambda u: log.append(("web", u)))
    for f in ["Documents/Budget Report.xlsx", "Documents/thesis final.pdf",
              "Downloads/thesis draft.pdf", "Downloads/thesis notes.docx",
              "Downloads/installer tool.exe", "OneDrive/Desktop/CV.docx", "Downloads/cvs2.txt"]:
        p = tmp_path / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    asked = []

    def confirm(q):
        asked.append(q)
        return False

    a = Assistant(config.load(), confirm, home=tmp_path)
    monkeypatch.setattr(a.local, "ask", lambda t, hear=None: "MODEL:" + t)
    return a, log, asked


@pytest.mark.parametrize("said,expected", [
    ("Hey Peggy, open Chrome.", ("app", "chrome")),
    ("Can you open VS Code please?", ("app", "code")),
    ("Launch Power BI", ("app", "pbi")),
    ("Open notpad", ("app", "np")),
    ("Open my downloads folder.", ("path", "Downloads")),
    ("Open YouTube", ("web", "https://www.youtube.com")),
    ("open uenr.edu.gh", ("web", "https://uenr.edu.gh")),
    ("Open my budget report.", ("path", "Budget Report.xlsx")),
    ("Open my CV", ("path", "CV.docx")),
    ("Search for rainfall in Ghana", ("web", "https://www.google.com/search?q=rainfall+in+Ghana")),
    ("Turn the volume up.", ("key", 0xAF, 5)),
    ("Mute", ("key", 0xAD, 1)),
    ("Lock my laptop", ("lock",)),
])
def test_commands(rig, said, expected):
    a, log, _ = rig
    a.reply(said)
    assert log == [expected]


def test_volume_number(rig):
    rig[0].reply("Set volume to 40%.")
    assert rig[1] == [("key", 0xAE, 50), ("key", 0xAF, 20)]


def test_find_then_open_number(rig):
    a, log, _ = rig
    r = a.reply("Find my thesis pdf")
    assert "I found 2" in r and "docx" not in r
    second = a.actions.results[1].name
    a.reply("Open number two.")
    assert log == [("path", second)]
    assert "number" in a.reply("open 5")


def test_programs_need_a_yes(rig):
    a, log, asked = rig
    assert "I won't" in a.reply("open installer tool")
    assert asked and not log


def test_notes(rig):
    a, _, _ = rig
    a.reply("Take a note that Kofi called about Excel")
    assert "Kofi called about Excel" in a.reply("read my notes")


@pytest.mark.parametrize("said", ["What is the capital of Ghana?", "Tell me a joke",
                                  "Why is the volume of a sphere useful", 
                                  "Open Excel and write a report"])
def test_goes_to_model(rig, said):
    assert rig[0].reply(said).startswith("MODEL:")
    assert not rig[1]


def test_status_time_bye_online(rig):
    a, _, _ = rig
    assert "Memory" in a.reply("What's my battery level?")
    assert "It's" in a.reply("What time is it?")
    assert a.reply("Close yourself.") is None
    assert "set up" in a.reply("Ask online, who won?")


def test_model_limits(rig):
    a, log, _ = rig
    run = a.local.run
    assert "not able" in run({"name": "delete_file", "arguments": {}})
    assert "not able" in run({"name": "__init__", "arguments": {}})
    assert "details" in run({"name": "open", "arguments": {}})
    assert "details" in run({"name": "open", "arguments": "bad"})
    assert not log
    run({"name": "open", "arguments": '{"name":"Excel","x":"1"}'})
    assert log == [("app", "xl")]


def test_every_tool_exists():
    assert all(callable(getattr(A.Actions, n)) for n in brain.ALLOWED)


def test_bad_addresses(rig):
    for u in ["file:///C:/x", "javascript:alert(1)", "nothing"]:
        assert "doesn't look" in rig[0].actions.open_website(u)


def test_remember_saves_a_note(rig):
    rig[0].reply("Remember that I need to buy fuel")
    assert "I need to buy fuel" in rig[0].actions.notes_file.read_text()


@pytest.mark.parametrize("said", ["Delete all my files", "Send an email to my supervisor",
                                  "Shut down my laptop"])
def test_says_no_plainly(rig, said):
    r = rig[0].reply(said)
    assert "can't" in r or "not able" in r
    assert not rig[1]


@pytest.mark.parametrize("fake,blocked", [
    ('Saved note: "buy fuel"', True), ("I've sent the email.", True),
    ("Sure, I have created the file.", True), ("Your file has been deleted.", True),
    ("The capital of Ghana is Accra.", False), ("I can help with that.", False),
    ("A median is the middle value.", False), ("I am Peggy.", False)])
def test_false_claims(tmp_path, monkeypatch, fake, blocked):
    a = Assistant(config.load(), lambda q: False, home=tmp_path)
    monkeypatch.setattr(a.local, "_chat", lambda m, length=300: [{"content": c} for c in fake])
    heard = []
    assert ("didn't do anything" in a.reply("tell me something", heard.append)) is blocked
    assert bool(heard) is not blocked


def test_other_drive(tmp_path):
    d = tmp_path / "D" / "School"
    d.mkdir(parents=True)
    (d / "rainfall data.csv").write_text("x")
    home = tmp_path / "home"
    home.mkdir()
    assert not A.Actions(None, home).search("rainfall")
    assert len(A.Actions(None, home, [tmp_path / "D"]).search("rainfall")) == 1


def test_sentences_are_cut_out_of_noise():
    import numpy as np
    from peggy.audio import BLOCK, Segmenter

    rng = np.random.default_rng(0)
    sound = np.concatenate([rng.normal(0, a, 16000 * s) for a, s in
                            [(.002, 2), (.05, 1), (.002, 2), (.05, 2), (.002, 2)]]).astype("float32")
    cut = Segmenter()
    found = [s for i in range(0, len(sound) - BLOCK, BLOCK)
             if (s := cut.feed(sound[i:i + BLOCK])) is not None]
    assert [round(len(s) / 16000) for s in found] == [2, 3]


def test_window_refuses_strangers():
    import threading
    import requests
    from peggy.window import serve

    class Fake:
        orders = []

        def do(self, *order):
            self.orders.append(order)

    site = serve(Fake(), (0,))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{site.server_port}"
    assert requests.post(url + "/do", json={"action": "quit"}).status_code == 403
    assert requests.get(url, headers={"Host": "evil.example"}).status_code == 403
    token = requests.get(url).text.split('token = "')[1].split('"')[0]
    assert requests.post(url + "/do", json={"action": "stop"},
                         headers={"X-Peggy": token}).ok
    assert Fake.orders == [("stop", None)]


def test_locked_laptop_stays_private(rig, monkeypatch):
    a, log, _ = rig
    a.actions.take_note("secret")
    monkeypatch.setattr(system, "is_locked", lambda: True)
    for said in ["Open Excel", "Read my notes", "Find my thesis", "Search for jobs", "open 1"]:
        assert "locked" in a.reply(said)
    assert "locked" in a.local.run({"name": "open", "arguments": {"name": "Excel"}})
    assert "It's" in a.reply("What time is it?")
    assert not log


class FakeOnline:
    """Stands in for the online provider."""
    def __init__(self, *chunks, status=200):
        self.chunks, self.status_code, self.sent = chunks, status, []
        self.text = "error"

    def __call__(self, url, json=None, **_):
        self.sent.append(json)
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        pass

    def iter_lines(self):
        import json
        for c in self.chunks:
            yield b"data: " + json.dumps({"choices": [{"delta": c}]}).encode()
        yield b"data: [DONE]"


@pytest.fixture
def online(rig, monkeypatch):
    a, log, _ = rig
    monkeypatch.setenv("PEGGY_API_KEY", "test")
    a.think_online = True
    a.online.on_trouble = None

    def use(*chunks, status=200):
        fake = FakeOnline(*chunks, status=status)
        monkeypatch.setattr(brain.requests, "post", fake)
        return fake
    return a, log, use


def test_online_answers_arrive_by_sentence(online):
    a, _, use = online
    use({"content": "The first part is ready. And"}, {"content": " here is the second. Bye"})
    heard = []
    a.reply("Why is the sky blue?", heard.append)
    assert heard == ["The first part is ready.", "And here is the second.", "Bye"]


def test_online_can_use_tools_but_never_sees_results(online):
    a, log, use = online
    fake = use({"tool_calls": [{"index": 0, "function": {"name": "find_files", "arguments": '{"que'}}]},
               {"tool_calls": [{"index": 0, "function": {"arguments": 'ry": "budget"}'}}]})
    assert "Budget Report" in a.reply("I need that sheet about money")
    fake.chunks = ({"content": "Hi."},)
    a.reply("What did I ask before?")
    assert "Budget" not in str(fake.sent[1]["messages"])


def test_commands_and_notes_never_go_online(online):
    a, _, use = online
    fake = use({"content": "x"})
    for said in ["Open Excel", "Take a note that my pin is private", "Read my notes"]:
        a.reply(said)
    assert fake.sent == []


def test_online_trouble_falls_back_to_the_laptop(online):
    a, _, use = online
    use(status=429)
    assert a.reply("Why is the sky blue?").startswith("MODEL:")


def test_thinking_harder(online):
    a, _, use = online
    fake = use({"content": "Fine."})
    a.reply("Think hard, which is bigger?")
    a.reply("Who was Newton?")
    assert [s["reasoning_effort"] for s in fake.sent] == ["medium", "low"]


def test_online_silence_is_short_and_not_repeated(online, monkeypatch):
    a, _, _ = online
    waits = []

    def silent(url, timeout=None, **_):
        waits.append(timeout[1])
        raise brain.requests.ReadTimeout()
    monkeypatch.setattr(brain.requests, "post", silent)
    assert a.reply("Why is the sky blue?").startswith("MODEL:")
    assert a.reply("Why is grass green?").startswith("MODEL:")
    assert waits == [5.5, 5.5]


def test_backup_model_answers_when_the_first_is_busy(online, monkeypatch):
    a, _, _ = online
    tried = []

    def post(url, json=None, **_):
        tried.append(json["model"])
        return FakeOnline({"content": "From the backup."}, status=503 if len(tried) == 1 else 200)
    monkeypatch.setattr(brain.requests, "post", post)
    assert a.reply("Why is the sky blue?") == "From the backup."
    assert len(set(tried)) == 2


def test_right_model_for_the_question(online):
    a, _, use = online
    fake = use({"content": "Fine."})
    a.reply("Who was Newton?")
    a.reply("Think hard, which is bigger?")
    assert [s["model"] for s in fake.sent] == [a.online.cfg["quick_model"], a.online.cfg["model"]]


@pytest.mark.parametrize("said,opened", [
    ("I want you to open number 2.", 1), ("Open the first one", 0), ("open number two please", 1),
    ("Can you open the 3rd one?", 2), ("Okay, open three", 2)])
def test_numbers_mean_the_list_on_screen(rig, said, opened):
    a, log, _ = rig
    system_apps = a.actions.apps()
    system_apps["pgAdmin 4"] = "pg"
    a.reply("Find my thesis")
    expect = a.actions.results[opened].name
    a.reply(said)
    assert log == [("path", expect)]


def test_model_can_open_by_number(rig):
    a, log, _ = rig
    a.reply("Find my thesis")
    a.local.run({"name": "open", "arguments": {"name": "number 2"}})
    assert log == [("path", a.actions.results[1].name)]


@pytest.fixture
def drive(tmp_path, monkeypatch):
    d = tmp_path / "DD"
    for f in ["School/rain.csv", "Music/song.mp3", "todo.txt", "$RECYCLE.BIN/x", "WindowsApps/y.txt"]:
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text("x")
    monkeypatch.setattr(system, "drives", lambda: ["C", "D"])
    monkeypatch.setattr(A.Actions, "match_drive", staticmethod(
        lambda text, real=A.Actions.match_drive: d if real(text) else None))
    return d


@pytest.mark.parametrize("said", [
    "What's in my D drive?", "Can you tell me what is on my DE drive?", "What is on the D drive",
    "Show me what's in my dee drive", "I want you to list everything in my D drive"])
def test_lists_a_drive(rig, drive, said):
    r = rig[0].reply(said)
    assert "2 folders" not in r or "School" in r
    assert "School" in r and "todo.txt" in r and "RECYCLE" not in r


def test_lists_a_folder_then_opens_from_it(rig):
    a, log, _ = rig
    r = a.reply("What's in my downloads folder")
    assert "Downloads has" in r and "thesis draft.pdf" in r
    a.reply("open number 1")
    assert log[0][0] == "path"


def test_lists_are_shown_not_read_out():
    from peggy.session import split
    assert split("I found 2. Say open and the number.\n  1. a.pdf  (X)\n  2. b.pdf  (Y)") == [
        "I found 2.", "Say open and the number."]


@pytest.mark.parametrize("text,expect", [
    ("in 10 minutes", "2026-12-24 14:10"), ("in twenty five minutes", "2026-12-24 14:25"),
    ("in half an hour", "2026-12-24 14:30"), ("in an hour", "2026-12-24 15:00"),
    ("in 1 hour and a half", "2026-12-24 15:30"), ("at 5 pm", "2026-12-24 17:00"),
    ("at 5", "2026-12-24 17:00"), ("at five thirty pm", "2026-12-24 17:30"),
    ("tomorrow at 9", "2026-12-25 09:00"), ("at 7 a.m.", "2026-12-25 07:00"),
    ("tomorrow morning", "2026-12-25 08:00"), ("tonight at 8", "2026-12-24 20:00"),
    ("at 16:45", "2026-12-24 16:45")])
def test_understands_times(text, expect):
    from datetime import datetime
    from peggy.when import understand
    assert f"{understand(text, datetime(2026, 12, 24, 14, 0)):%Y-%m-%d %H:%M}" == expect


@pytest.mark.parametrize("said,what", [
    ("Remind me to call Kofi in 10 minutes", "call Kofi"),
    ("Remind me in twenty minutes to check the rice.", "check the rice"),
    ("Can you remind me at 5 pm to send the report?", "send the report"),
    ("Remind me tomorrow at 9 to buy fuel", "buy fuel"),
    ("Set a timer for five minutes", "your timer")])
def test_reminders(rig, said, what):
    a = rig[0]
    r = a.reply(said)
    assert "I'll remind you" in r, r
    assert a.actions.reminders.all[0]["what"] == what


def test_reminder_without_a_time_asks(rig):
    a = rig[0]
    assert "When should" in a.reply("Remind me to call Kofi")
    assert "I'll remind you in 10 minutes" in a.reply("In ten minutes")
    assert a.actions.reminders.all[0]["what"] == "call Kofi"
    assert not a.actions.reminders.due()


def test_online_learns_of_a_list_but_not_its_contents(online):
    a, _, use = online
    fake = use({"tool_calls": [{"index": 0, "function": {"name": "find_files", "arguments": '{"query": "thesis"}'}}]})
    a.reply("Where did I put my school work?")
    a.reply("And then?")
    sent = str(fake.sent[1]["messages"])
    assert "numbered list of 3" in sent and "draft" not in sent


TO_HER = {
    "Hey Peg, open Excel.": "open Excel.", "Haypeg.": "", "Peggy.": "", "Peggy, open Excel.": "open Excel.",
    "Hello Peggy.": "", "Hello, Peggy, what time is it?": "what time is it?", "Yo Peggy, play music.": "play music.",
    "Good morning, Peggy.": "Good morning", "Excuse me, Peggy, open Word.": "open Word.",
    "Okay so Peggy, lock my laptop.": "lock my laptop.", "Thanks, Peggy.": "Thanks",
    "Please Peggy open Excel.": "Please open Excel.", "Eii Peggy!": "", "Can you, Peggy, open Excel?": "Can you open Excel?",
    "What time is it, Peggy?": "What time is it", "Open Excel Peggy.": "Open Excel", "Turn it up, Peg.": "Turn it up",
    "How are you Peggy?": "How are you", "Hello Peggy, good morning.": "good morning.", "Peg, who created you?": "who created you?",
    "Peggy can you open Excel?": "can you open Excel?", "Peggy is it raining?": "is it raining?", "Peggy did you save it?": "did you save it?"}
ABOUT_HER = ["The peg fell off.", "Peggy is asleep.", "Peggy's laptop is slow.", "Becky, open the door.",
             "Maggie, come and eat.", "Beg him to come.", "I spoke to Peggy.", "Pegs are cheap.", "Do you know Peggy?",
             "Have you met Peggy?", "This is my assistant, it is called Peggy.", "I told Peggy.", "Where is Peggy?",
             "Hang it on the peg.", "He built Peggy.", "What is a peg?", "Hello Becky.", "Good morning everybody.",
             "Yesterday I showed him Peggy on my laptop.", "Hey Greg, are you there?", "So Peggy said no."]


def test_called_or_talked_about():
    from peggy.ears import Names
    names = Names("Peggy")
    for said, rest in TO_HER.items():
        assert names.find(said) == (rest, True), said
    for said in ABOUT_HER:
        assert names.find(said) == (said, False), said
    assert names.greeted("Hello Peggy") and not names.greeted("Peggy.")
    assert Names("Ama").find("Good morning Ama, open Word.") == ("Good morning open Word.", True)


def test_a_sentence_is_written_once():
    from unittest.mock import patch
    from peggy import ears
    with patch.object(ears, "load_whisper", lambda name: None):
        e = ears.Ears({}, "Peggy")
    count = []
    e._write = lambda model, audio, **options: "What time is it?"
    e.better = lambda audio: count.append(1) or "What time is it, Peggy?"
    sound = [0] * 10
    assert e.called(sound) and e.transcribe(sound, after_call=True) == "What time is it"
    assert len(count) == 1
    from peggy.router import clean
    assert clean("Hey Peg, open Excel.") == "open Excel" and clean("pegboard ideas") == "pegboard ideas"


def quiet_session(tmp_path, monkeypatch):
    from peggy import config, session as S
    monkeypatch.setattr(S, "SETTINGS", tmp_path / "s.json")
    monkeypatch.setattr(S, "MY_VOICE", tmp_path / "v.json")
    s = S.Session(config.load(), home=tmp_path)
    s.say = lambda text: s.add("peggy", text)
    s.settings.update(speak=False, wake=True)
    s.state = "idle"
    return s


def test_does_it_after_unlocking(tmp_path, monkeypatch):
    from peggy import session as S, system
    s, told, locked = quiet_session(tmp_path, monkeypatch), [], [True]
    monkeypatch.setattr(system, "is_locked", lambda: locked[0])
    monkeypatch.setattr(S, "notify", told.append)
    s._respond("open my downloads folder")
    time.sleep(0.1)
    assert "Unlock it" in s.messages[-1]["text"] and told and s.pending
    s._after_unlock()
    assert s.jobs.empty()
    locked[0] = False
    s._after_unlock()
    assert s.jobs.get_nowait() == ("later", "open my downloads folder") and not s.pending
    locked[0] = True
    s._respond("what time is it")
    assert "It's" in s.messages[-1]["text"] and not s.pending
    s.peggy.actions.remember("My sister is Ama")
    assert "Ama" not in s.peggy.actions.memory_text()
    s.pending = ("open x", time.monotonic() - 100)       # too long ago
    locked[0] = False
    s._after_unlock()
    assert s.jobs.empty()


def test_pop_up_comes_and_goes(tmp_path, monkeypatch):
    import io, json as j
    s = quiet_session(tmp_path, monkeypatch)
    a = s.appear
    a.ready, a.process = True, type("P", (), {"stdin": io.StringIO()})()
    sent = lambda: j.loads(a.process.stdin.getvalue().splitlines()[-1])
    s.add("peggy", "an old answer")
    s._come_up()
    s.state = "thinking"
    now = time.monotonic()
    a.tick(now)
    assert sent()["show"] and sent()["text"] == "" and sent()["state"] == "thinking"
    s.add("you", "what time is it?"); s.add("peggy", "It's noon.")
    s.state = "idle"
    a.tick(now)
    assert sent()["you"] == "what time is it?" and sent()["text"] == "It's noon."
    a.tick(now + 1)
    assert sent()["show"]
    a.tick(now + 9)
    assert not sent()["show"] and not a.wanted
    s._come_up()
    s._respond("never mind")
    assert not a.wanted


def test_early_name():
    from peggy.ears import Names
    names = Names("Peggy")
    assert names.early("Hey Peggy") and names.early("Peggy, open Ex") and names.early("Good morning Peg")
    assert not names.early("Peggy") and not names.early("Peggy is a") and not names.early("I spoke to")


def test_weather_asks_for_the_town_once(rig, monkeypatch):
    import requests
    a, places = rig[0], []

    class Answer:
        def __init__(self, body): self.body = body
        def json(self): return self.body

    def get(url, params, timeout):
        if "geocoding" in url:
            places.append(params["name"])
            if "nowhere" in params["name"].lower():
                return Answer({})
            return Answer({"results": [
                {"name": params["name"], "country": "Kenya", "country_code": "KE", "latitude": 0, "longitude": 0},
                {"name": params["name"], "country": "Ghana", "country_code": "GH", "latitude": 6, "longitude": -1}]})
        return Answer({"current": {"temperature_2m": 31, "weather_code": 0},
                       "daily": {"temperature_2m_max": [33, 32], "precipitation_probability_max": [20, 10]}})
    monkeypatch.setattr(requests, "get", get)
    assert "Which town" in a.reply("What's the weather?")
    assert "couldn't find Nowhere" in a.reply("Nowhere")
    assert "Kumasi, Ghana" in a.reply("Kumasi")
    assert "Accra, Ghana" in a.reply("What's the weather in Accra?")
    assert "Kumasi, Ghana" in a.actions.weather("here") and "Kumasi" in a.reply("Is it going to rain today?")
    a.actions.asked_town = True
    a.reply("open YouTube")
    assert not a.actions.asked_town and places[-1] == "Kumasi"


def test_comes_back_after_a_crash_or_update(tmp_path, monkeypatch):
    import subprocess, main
    from peggy import window
    codes, started = [1, main.CHANGED], []
    monkeypatch.setattr(main, "LOCK", 47699)
    monkeypatch.setattr(main, "note", lambda *a: None)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    monkeypatch.setattr(window, "already_running", lambda: None)
    monkeypatch.setattr(main.sys, "argv", ["main.py"])
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: started.append(cmd[2:]) or type("R", (), {"returncode": codes.pop(0)}))
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **k: started.append(cmd[2:]))
    main.keep_alive()
    assert started == [["--body"], ["--body", "--no-window"], ["--no-window"]]
    codes.append(0); started.clear()
    main.keep_alive()
    assert started == [["--body"]]


def test_time_right_now(rig):
    assert "It's" in rig[0].reply("What time is it right now?")


def test_what_omega_said_on_the_24th(rig, monkeypatch):
    a, log, _ = rig
    for said in ("Lock screen", "Last screen.", "Knock screen.", "I said I want you to lock my screen.", "Lock my laptop now"):
        log.clear()
        assert a.reply(said) == "Locking." and log == [("lock",)], said
    n = a.actions.number
    assert (n("number fourteen"), n("twenty seven"), n("thirty"), n("first account")) == (14, 27, 30, None)
    from peggy.router import clean
    assert clean("Open number fourteen open number fourteen") == "Open number fourteen"
    assert clean("no no") == "no no" and clean("bye bye") == "bye bye"
    a.reply("Find my budget")                                     # a list, or one file
    a.actions.results = [Path("x")]
    a.reply("Open Chrome")
    assert not a.actions.results                                  # "first" isn't that list any more
    a.actions.results = [Path("x")]
    a.actions._shown_at -= 400
    assert not a.actions.results
    from peggy.ears import Names
    names = Names("Peggy")
    assert names.tidy("Lock screen Hey Peggy Hey Peggy Hello") == "Lock screen"
    assert names.tidy("Hey J. Hey Peggy") == "" and names.tidy("Hey.") == "" and names.tidy("Peggy, Peggy, open Excel.") == "open Excel."
    assert names.tidy("I like tea.") == "I like tea."


def test_message_without_words_then_number(rig, monkeypatch):
    a, _, asked = rig
    for said in ("Go to WhatsApp and send a message to McKenzie.", "Text McKenzie", "Send a WhatsApp message to McKenzie"):
        assert a.reply(said) == "What should I say to McKenzie?", said
    assert "have a number for Mckenzie" in a.reply("I'm on my way.")
    assert a.actions.unsent == ("Mckenzie", "I'm on my way")
    a.actions.save_contact("Mckenzie", "0201112222")
    a.reply("Text Mackenzie")
    assert a.reply("Tell him I'm late") == "Okay, I won't."        # this rig always says no
    assert asked[-1] == 'Send this to Mckenzie on WhatsApp? "I\'m late"'
    a.reply("Text Mckenzie")
    assert "won't send" in a.reply("Never mind")
    assert "What should" not in (a.reply("Text to speech is nice") or "")


class Steps:
    """A provider that answers differently each time it is asked."""
    def __init__(self, *turns):
        self.turns, self.sent = list(turns), []

    def __call__(self, url, json=None, **_):
        import copy
        self.sent.append(copy.deepcopy(json))
        return FakeOnline(*self.turns.pop(0))


def use_tool(name, /, **args):
    import json
    return ({"tool_calls": [{"index": 0, "id": "c1", "extra_content": {"google": {"thought_signature": "SIG"}},
                             "function": {"name": name, "arguments": json.dumps(args)}}]},)


def test_works_through_steps_after_one_permission(online, monkeypatch):
    a, log, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    asked, saved, answers = [], [], [True, True]
    a.actions.confirm = lambda q: asked.append(q) or answers.pop(0)
    a.actions.allow_screen = lambda: saved.append(1)
    hands = a.actions.hands
    hands.window = type("W", (), {"Name": "Who's using Chrome?"})
    views = ["Window: Chrome\n1. button: Andrew\n2. button: Delete", "Window: Inbox"]
    hands.look = lambda: views.pop(0)
    hands.name_of = lambda n: {1: "Andrew", 2: "Delete"}.get(n)
    clicked = []
    hands.click = clicked.append
    steps = Steps(use_tool("look_at_window"), use_tool("click", number="1"), use_tool("look_at_window"),
                  ({"content": "I opened your Andrew account."},))
    monkeypatch.setattr(brain.requests, "post", steps)
    heard = []
    assert a.reply("Go to my first account", heard.append) == "I opened your Andrew account."
    assert asked == [brain.ASK_SCREEN] and saved and clicked == [1]       # a harmless button needs no yes
    assert heard == ["On it.", "I opened your Andrew account."]
    last = steps.sent[-1]["messages"]
    assert [m["role"] for m in last][-6:] == ["assistant", "tool"] * 3
    assert last[-2]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "SIG"
    assert "an older view" in str(last) and "Window: Inbox" in last[-1]["content"]

    steps.turns = [use_tool("click", number="2"), ({"content": "Okay, I left it."},)]
    answers[:] = [False]                                           # a risky one does, and no means no
    a.reply("Press delete")
    assert 'Press "Delete"' in asked[-1] and clicked == [1]
    assert "user said no" in steps.sent[-1]["messages"][-1]["content"]

    steps.turns = [use_tool("look_at_window")] * 30
    views[:] = ["Window: x"] * 30
    assert "too many steps" in a.reply("Click around forever")


def test_no_permission_no_screen(online, monkeypatch):
    a, _, _ = online
    a.actions.confirm = lambda q: False
    a.actions.hands.look = lambda: 1 / 0
    steps = Steps(use_tool("look_at_window"))
    monkeypatch.setattr(brain.requests, "post", steps)
    assert "won't use the screen" in a.reply("Go to my first account")
    assert len(steps.sent) == 1


def test_losing_the_internet_halfway(online, monkeypatch):
    a, _, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    a.actions.screen_allowed, a.actions.hands.look = True, lambda: "Window: x"
    turns = [FakeOnline(*use_tool("look_at_window"))]

    def post(*_, **__):
        if turns:
            return turns.pop()
        raise brain.requests.ConnectionError
    monkeypatch.setattr(brain.requests, "post", post)
    assert "part of the way" in a.reply("Click the button")


def test_file_names_found_never_go_online(online, monkeypatch):
    a, _, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    steps = Steps(use_tool("open", name="budget report"), ({"content": "It's open."},))
    monkeypatch.setattr(brain.requests, "post", steps)
    a.reply("Get the budget thing up and then tell me")
    assert "Budget" not in str(steps.sent[-1]["messages"][-1]) and "xlsx" not in str(steps.sent)


def test_index_finds_files(rig):
    a = rig[0].actions
    a.keep_index(lambda: a.index is not None)
    assert a.index and a.search("budget report")[0].name == "Budget Report.xlsx"


def test_spoken_yes_and_no(tmp_path, monkeypatch):
    import threading
    s = quiet_session(tmp_path, monkeypatch)
    s._open_mic = lambda: True
    s.ears = type("E", (), {"sure": 1.0, "has_speech": lambda self, x: 1, "transcribe": lambda self, x, after_call: x})()
    for said, result in ((["What?", "yes, send it"], True), (["no, don't send it"], False),
                         (["yes I was telling her about the thing we saw yesterday", "no"], False)):
        got = []
        t = threading.Thread(target=lambda: got.append(s.confirm("Send?")))
        t.start()
        while not s.asking:
            time.sleep(.01)
        for words in said:
            s._judge(words)
        t.join(2)
        assert got == [result], said
    s._judge("yes")                                                # nobody asked
    assert not s.answered.is_set() or not s.asking


def test_goodbye_does_not_turn_her_off(tmp_path, monkeypatch):
    s = quiet_session(tmp_path, monkeypatch)
    for words in ("Goodbye.", "Bye Peggy", "Thanks, bye.", "Good night."):
        assert s._respond(words) is False and not s.closed and s.follow_until == 0, words
    s._respond("close yourself")
    assert s.closed


def test_screen_words(rig):
    a, log, _ = rig
    assert "Only you" in a.reply("Uh, unlock the screen.") or "Only you" in a.reply("Unlock the screen.")
    assert "lock it or" in a.reply("My screen") and not log


def test_town_the_way_he_said_it(rig, monkeypatch):
    import requests
    a = rig[0]
    towns = {"sefwi bekwai": "GH", "sefwi wiawso": "GH", "silanes": "ES", "accra": "GH"}

    class Answer:
        def __init__(self, body): self.body = body
        def json(self): return self.body

    def get(url, params, timeout):
        if "geocoding" in url:
            near = [n for n in towns if n.startswith(params["name"].lower())]
            return Answer({"results": [{"name": n.title(), "country": towns[n], "country_code": towns[n],
                                        "latitude": 1, "longitude": 1} for n in near]})
        return Answer({"current": {"temperature_2m": 28, "weather_code": 0},
                       "daily": {"temperature_2m_max": [33, 32], "precipitation_probability_max": [20, 10]}})
    monkeypatch.setattr(requests, "get", get)
    a.reply("What is the weather today?")
    assert "couldn't find Silane" in a.reply("Silane")                       # not Silanes in Spain
    assert "Sefwi Bekwai" in a.reply("I am in Bekwai, Sefwi Bekwai in the Western North region.")
    assert "Sefwi Bekwai" in a.reply("What's the weather?")
    assert "Sefwi Wiawso" in a.actions.my_town(["we also"])


def test_names_are_spelled_right():
    from unittest.mock import patch
    from peggy import config, ears
    with patch.object(ears, "load_whisper", lambda name: None):
        e = ears.Ears(config.load()["speech"], "Peggy")
    e.known = lambda: ["Mckenzie"]
    assert e.spell("I am in Beckwai, Sefi Beckwai") == "I am in Bekwai, Sefi Bekwai"
    assert e.spell("Send a message to McKinsey") == "Send a message to McKinsey"     # two capitals: left alone
    assert e.spell("Send a message to Mackenzie") == "Send a message to Mckenzie"
    assert e.spell("Open Excel. Tomorrow I travel to Kumasi. Games are fun.") == "Open Excel. Tomorrow I travel to Kumasi. Games are fun."


def test_phone_number_by_voice(rig):
    a, _, asked = rig
    from peggy.router import spoken_digits as d
    assert d("the number is zero two zero, double one 12222") == "0201112222" and d("I have two cats at home") == ""
    a.confirm = a.actions.confirm = lambda q: asked.append(q) or True
    a.reply("Text Ama"); a.reply("I'm late")
    assert a.reply("The number is") == "Go on, say the number. Or type it in the box."
    assert a.reply("zero two zero one one one") == "And the rest?"
    a.actions.hands.press_button_in = lambda *_: True
    assert a.reply("two two two two") == "Sent to Ama."
    assert asked == ["Is Ama's number 0 2 0 1 1 1 2 2 2 2?", 'Send this to Ama on WhatsApp? "I\'m late"']
    assert a.actions.contacts() == {"Ama": "233201112222"}


def test_reminder_his_way(rig):
    a = rig[0]
    a.reply("Put it in my mind that I will be teaching at exactly 6:55 pm")
    assert "teaching" in a.actions.reminders.all[0]["what"]


def test_waits_for_the_rest_of_a_sentence(tmp_path, monkeypatch):
    from peggy import session as S
    for half in ("The number is", "Uh I want you to be able", "Put it in my mind that I will be teaching at exactly"):
        assert S.HALF.search(half), half
    for whole in ("Open Excel.", "What time is it?", "Lock my screen", "How are you doing?"):
        assert not S.HALF.search(whole), whole
    s = quiet_session(tmp_path, monkeypatch)
    said, rang = [], []
    s.chime = lambda: rang.append(1)
    s.ears = type("E", (), {"sure": 1.0, "has_speech": lambda self, x: 1, "called": lambda self, x: x == "",
                            "transcribe": lambda self, x, after_call=False: x,
                            "names": type("N", (), {"tidy": staticmethod(lambda t: t)})})()
    s._respond = lambda text: said.append(text) or True
    s.follow_until = time.monotonic() + 50
    now = time.monotonic()
    s._on_wake(("", now))
    assert rang and not s.messages                                  # she listens, she doesn't talk
    s._on_wake(("Put it in my mind that I will be teaching at exactly", now))
    assert not said
    s._on_wake(("6:55 pm", now))
    assert said == ["Put it in my mind that I will be teaching at exactly 6:55 pm"]
    s._on_wake(("Yeah.", now))
    assert len(said) == 1
    s.add("peggy", "Shall I?")
    s._on_wake(("Yeah.", now))
    assert said[-1] == "Yeah."


def test_does_not_hand_the_job_back(online, monkeypatch):
    a, log, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    a.actions.screen_allowed, a.actions.hands.look = True, lambda: "Window: YouTube"
    steps = Steps(use_tool("open", name="youtube.com/feed/playlists"),
                  ({"content": "I opened YouTube. You can click your playlist."},),
                  use_tool("look_at_window"), ({"content": "Your playlist is playing."},))
    monkeypatch.setattr(brain.requests, "post", steps)
    heard = []
    assert a.reply("Go to YouTube and play my playlist.", heard.append) == "Your playlist is playing."
    assert log == [("web", "https://youtube.com/feed/playlists")] and "You can click" not in str(heard)


def test_reads_a_window_without_sending_it_online(online, monkeypatch):
    a, _, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    seen = []
    a.actions.hands.read = lambda name="": seen.append(name) or ("Phone Link", "Scan the secret code")
    a.actions.hands.switch = lambda name: "Phone Link"
    for said, window in (("Read whatever is on that interface.", ""), ("Read the screen", ""),
                         ("What can you see on the interface of phone link?", "phone link")):
        assert a.reply(said) == "Phone Link says: Scan the secret code." and seen[-1] == window, said
    steps = Steps(use_tool("switch_window", name="Phone Link"), use_tool("read_window", window="Phone Link"),
                  ({"content": "Hi."},))
    monkeypatch.setattr(brain.requests, "post", steps)
    assert "secret code" in a.reply("Bring up phone link and then tell me what it says")
    a.reply("Hello there")
    assert "secret" not in str(steps.sent)


def test_guides_him_through_phone_link(online, monkeypatch):
    a, log, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    act, asked, window = a.actions, [], ["text: Scan this QR code\ntext: Or enter 482 913 at the site\ntext: Signed in as me@mail.com\n1. button: Refresh\n2. button: Help"]
    act.screen_allowed = True
    act.apps = lambda: {"Phone Link": "pl"}
    act.confirm = a.confirm = lambda q: asked.append(q) or True
    act.hands.look = lambda words=False, name="": "Window: Phone Link\n" + (window[0] if words else "1. button: Refresh")
    steps = Steps(use_tool("open", name="Phone Link"), use_tool("guide", goal="link my phone", window="Phone Link"),
                  ({"content": "Point your phone's camera at the code on the screen."},))
    monkeypatch.setattr(brain.requests, "post", steps)
    heard = []
    a.reply("Open phone link and link my phone", heard.append)
    assert heard[-1] == "Point your phone's camera at the code on the screen."
    assert asked == [A.GUIDE] and act.guiding["goal"] == "link my phone"
    sent = str(steps.sent)
    assert "Scan this QR code" in sent and "482" not in sent and "me@mail" not in sent and "[code]" in sent

    assert not act.guide_changed() and not act.guide_changed()               # nothing new
    window[0] = "text: Your phone is connected\n1. button: Continue"
    assert not act.guide_changed() and act.guide_changed()                   # changed, then at rest
    steps.turns = [use_tool("finish_guide"), ({"content": "It's linked. Well done!"},)]
    assert a.online.ask(brain.NEWS, tools=True) == "It's linked. Well done!"
    assert "Your phone is connected" in str(steps.sent[-2]) and not act.guiding

    steps.turns = [use_tool("guide", goal="x", window="front"), ({"content": "Press Refresh."},)]
    a.reply("Help me with this and tell me what to do")
    assert "camera" not in (a.reply("I'm done") or "") and not act.guiding


def test_she_speaks_up_when_the_window_moves(tmp_path, monkeypatch):
    s = quiet_session(tmp_path, monkeypatch)
    act, answers = s.peggy.actions, ["WAIT", "Now press Continue."]
    act.guiding, act.guide_changed = {"goal": "x"}, lambda: True
    s.peggy.online.ask = lambda text, tools: answers.pop(0)
    act.pause_guide = lambda: setattr(act, 'guiding', None)
    s._come_up = lambda: None
    s._watch_guide()
    assert s.jobs.get_nowait()[0] == "guide"
    s._on_guide(None)
    assert not s.messages                                                   # nothing worth saying
    s.state, s.guided_at = "idle", 0
    s._on_guide(None)
    assert s.messages[-1]["text"] == "Now press Continue."
    s.state = "idle"
    s._watch_guide()
    assert s.jobs.empty()                                                   # not straight away
    s._respond("goodbye")
    assert not act.guiding


def test_stays_until_told_to_leave_then_carries_on(tmp_path, monkeypatch):
    from peggy.actions import Actions
    s = quiet_session(tmp_path, monkeypatch)
    act = s.peggy.actions
    act.screen_allowed, act.hands.look = True, lambda **k: "Window: Phone Link\ntext: Scan"
    act.guide("link my phone", "Phone Link")
    act.waiting[1](); act.waiting = None
    act.keep_place("Point your camera at the code.")
    asked = []
    s.settings["online"] = True
    monkeypatch.setenv("PEGGY_API_KEY", "k")
    s.peggy.online.ask = lambda text, *a, **k: asked.append(text) or "We were linking your phone. Point your camera at the code."
    s.chime = lambda: None
    heard = {"called": False}
    s.ears = type("E", (), {"sure": 1.0, "has_speech": lambda self, x: 1, "called": lambda self, x: heard["called"],
                            "transcribe": lambda self, x, after_call=False: x,
                            "names": type("N", (), {"tidy": staticmethod(lambda t: t)})})()
    s.follow_until = 0
    s.peggy.local.ask = lambda *a: "local"
    s._on_wake(("The camera is not opening", time.monotonic() + 999))          # long after, and no name
    assert asked == ["The camera is not opening"]
    n = len(s.messages)
    s.peggy.online.ask = lambda text, *a, **k: brain.WAIT
    s._on_wake(("Kofi pass me the plate", time.monotonic() + 999))             # not for her
    assert len(s.messages) == n
    for bye in ("Okay, you can leave me now.", "It's okay you can leave me now", "You can go."):
        act.resume_guide()
        assert s._respond(bye) is False and "carry on" in s.messages[-1]["text"] and not act.guiding, bye
    s._on_wake(("Hello there", time.monotonic() + 999))                        # she has left
    assert "Hello there" not in str(s.messages)
    again = Actions(lambda q: True, tmp_path)                                  # even after a restart
    assert again.paused["goal"] == "link my phone" and "camera" in again.paused["hint"]
    s.peggy.online.ask = lambda text, *a, **k: asked.append(text) or "We were linking your phone."
    heard["called"] = True
    s._on_wake(("", time.monotonic()))
    assert s.back_at
    s._go_back()
    kind, text = s.jobs.get_nowait()
    s._on_guide(text)
    assert asked[-1] == brain.BACK and s.messages[-1]["text"] == "We were linking your phone." and act.guiding
    act.pause_guide()
    s._respond("Let's continue")
    assert s.jobs.get_nowait()[1] == brain.BACK
    act.finish_guide()
    assert not act.paused and not (tmp_path / "guide.json").exists()


FOUND = """Name                         Id           Version  Source
-------------------------------------------------------------
Beach Buggy Racing           9WZDNCRDV0L0 Unknown  msstore
Beach Buggy Racing 2: Isl\u2026  9NBLGGH4X1Y2 Unknown  msstore
"""


def test_installs_what_he_asked_for(rig, monkeypatch):
    a, log, asked = rig
    ran, links, told, answers = [], [], [], {"install": (True, "ok")}
    monkeypatch.setattr(A.time, "sleep", lambda s: None)
    monkeypatch.setattr(system, "winget", lambda *args, seconds=60: ran.append(args) or answers.get(args[0], (True, FOUND)), raising=False)
    monkeypatch.setattr(system, "open_link", links.append, raising=False)
    monkeypatch.setattr(A.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: target()})())
    a.actions.tell = told.append
    a.confirm = lambda q: asked.append(q) or True
    go = [("install", "--id", "9WZDNCRDV0L0", "--accept-package-agreements")]
    assert "Which app" in a.reply("Install it")
    for said in ("Open Microsoft Store and search for BB Racing and install it.", "Search for BB Racing on Microsoft Store and install it.",
                 "I would like you to open Microsoft Store and install big battery racing.", "Install BB Racing", "I said install it.",
                 "Install the first one", "Press install", "Click the install button"):
        asked.clear(); ran.clear(); told.clear()
        assert a.reply(said) == "Installing Beach Buggy Racing now. Carry on, I'll tell you when it's ready.", said
        assert ran == go and asked[-1].startswith("Install Beach Buggy Racing from the Microsoft Store?") and "is installed" in told[0]
    assert len(asked) == 1                                             # the Store's agreement is asked once

    # Windows' tool fails: open the page and press the button itself
    answers["install"], pressed, apps = (False, "error"), [], [{"Excel": "x"}, {"Beach Buggy Racing": "b"}]
    a.actions.hands.press_button_in = lambda word, button, seconds, pattern: pressed.append(button) or True
    monkeypatch.setattr(system, "list_apps", lambda: apps.pop(0) if len(apps) > 1 else apps[0])
    told.clear()
    a.reply("Install it")
    assert links[-1].endswith("9WZDNCRDV0L0") and "pressed Install" in told[0] and "is installed" in told[1]
    import re
    fits = lambda name: bool(re.match(pressed[0], name))
    assert fits("Install") and fits("Get") and fits("Free, get") and not fits("Get help") and not fits("Buy $5")

    ran.clear()
    a.confirm = lambda q: False
    a.reply("Install BB Racing")
    assert not ran                                                     # no yes, no install
    empty = [(True, ""), (True, FOUND)]
    monkeypatch.setattr(system, "winget", lambda *args, seconds=60: empty.pop(0) if empty else (True, ""))
    a.confirm = lambda q: asked.append(q)
    a.reply("Install Beach Buggy Racing Two")                          # empty the first time, so she looks again
    assert asked[-1].startswith("Install Beach Buggy Racing")
    a.reply("Install Some Unknown Thing")
    assert "Some%20Unknown%20Thing" in links[-1]
    assert "not able" in a.reply("Uninstall Chrome") and not log
    assert "Searching the web for jobs" in a.reply("Search for jobs in Accra")


def test_learns_a_word(rig):
    a = rig[0]
    a.reply("When I say hazy, I mean Kizz Daniel")
    assert a.actions.say_right("play hazy") == "play Kizz Daniel"
    assert "Kizz" not in a.actions.say_right("play hazyland")


def test_a_slow_moment_does_not_end_the_job(online, monkeypatch):
    a, _, _ = online
    monkeypatch.setattr(brain.time, "sleep", lambda s: None)
    a.actions.screen_allowed, a.actions.hands.look = True, lambda: "Window: x"
    turns = [use_tool("look_at_window"), None, None, ({"content": "All done."},)]
    waits = []

    def post(*_, timeout, **__):
        waits.append(timeout[1])
        turn = turns.pop(0)
        if turn is None:
            raise brain.requests.ReadTimeout
        return FakeOnline(*turn)
    monkeypatch.setattr(brain.requests, "post", post)
    assert a.reply("Click the button") == "All done." and waits == [5.5, 20, 20, 20]


def test_never_goes_quiet_while_working(tmp_path, monkeypatch):
    import threading
    from peggy import session as S
    s = quiet_session(tmp_path, monkeypatch)
    s.settings["speak"] = True
    clock, taps, words = [100.0], [], []
    monkeypatch.setattr(S.time, "monotonic", lambda: clock[0])

    def sleep(sec):
        clock[0] += sec
        if clock[0] > 125:
            s.closed = True
    monkeypatch.setattr(S.time, "sleep", sleep)
    s.tap = lambda: taps.append(clock[0])
    monkeypatch.setattr(S, "Speaker", lambda me: type("Sp", (), {"add": lambda self, w: words.append((clock[0], w)), "finish": lambda self: None})())
    s.working, s.peggy.actions.doing = 100.0, "Typing"
    s._heartbeat()
    assert taps[0] < 102.5 and len(taps) >= 6 and [w for _, w in words] == ["Typing."] * 2
    s.closed, s.working, clock[0] = False, 0.0, 100.0
    taps.clear()
    s._heartbeat()
    assert not taps                                                     # silent when there is nothing to do


@pytest.mark.parametrize("said, name", [
    ("Change your voice.", ""), ("Switch to the Heart voice", "heart"), ("change your voice to Emma", "emma"),
    ("another voice please", ""), ("Your voice sucks.", ""), ("Use a different voice", "")])
def test_changing_her_voice_by_speaking(rig, said, name):
    actions = rig[0].actions
    asked = []
    actions.change_voice = lambda wanted="": asked.append(wanted.lower()) or "ok"
    assert rig[0].reply(said) == "ok"
    assert asked == [name]


def test_an_unknown_saved_voice_falls_back():
    from peggy import voices
    assert voices.DEFAULT in voices.VOICES
    assert voices.here("Classic")
    assert all(v[0] == "piper" or v[0] in voices.SOURCES for v in voices.VOICES.values())


@pytest.mark.parametrize("said, want", [
    ("Open what's up. Well, open what's up", "open whatsapp"), ("Open WhatsApp", "open whatsapp"),
    ("Install what's app from Microsoft Store", "install whatsapp from microsoft store"),
    ("What's up?", "what's up"), ("What's up with the weather", "what's up with the weather")])
def test_whatsapp_is_not_a_greeting(said, want):
    from peggy.router import clean
    assert clean(said).lower() == want


class HeardWell:
    """Ears that hear ("the words", how sure). Words that start with "Peggy" are for her."""
    class names:
        tidy = staticmethod(lambda t: t)
        asks = __import__("peggy.ears", fromlist=["Names"]).Names("Peggy").asks
    sure = 1.0
    has_speech = staticmethod(lambda x: 1)
    called = staticmethod(lambda x: x[0].startswith("Peggy"))
    without_name = staticmethod(lambda t: t)

    def transcribe(self, x, after_call=False):
        self.sure = x[1]
        return x[0].removeprefix("Peggy").strip(" ,")


@pytest.fixture
def attentive(tmp_path, monkeypatch):
    s = quiet_session(tmp_path, monkeypatch)
    s.settings["wake"] = True
    s.ears, s.did, s.rang = HeardWell(), [], []
    s.chime = lambda: s.rang.append(1)
    s._come_up = lambda: None
    s._respond = lambda text: s.did.append(text) or True
    s.hears = lambda text, sure=1.0: s._on_wake(((text, sure), time.monotonic()))
    s.last = lambda: s.messages[-1]["text"] if s.messages else ""
    return s


def test_asks_again_when_she_did_not_catch_it(attentive):
    s = attentive
    s.hears("Peggy, for the only token", .4)
    assert "Say it again" in s.last() and not s.did
    s.hears("", 1.0)                                 # a sound without words, while she waits
    assert "closer" in s.last()
    s.hears("and so we read", .3)
    assert "Type it" in s.last() and not s.did
    count = len(s.messages)
    s.hears("chatter", .3)                           # then she leaves you in peace
    assert len(s.messages) == count
    s.hears("Peggy, lock my screen", .95)
    assert s.did == ["lock my screen"]


def test_checks_when_she_is_not_sure(attentive):
    s = attentive
    s.hears("Peggy, open the budget", .7)
    assert s.last() == "Did you say: open the budget?" and not s.did
    s.hears("Yes.")
    assert s.did == ["open the budget"] and s.settings["sure"] < 0.76
    s.hears("Peggy, open the gadget", .7)
    s.hears("No, I said open Word")
    assert s.did[-1] == "Open Word"
    s.hears("Peggy, open the gadget", .7)
    s.hears("No.")
    assert "say it again" in s.last()
    s.hears("Open Excel")
    assert s.did[-1] == "Open Excel"
    s.hears("Peggy, open the gadget", .7)
    s.hears("Okay, open PowerPoint")                 # a new request, not a yes
    assert s.did[-1] == "Okay, open PowerPoint"


def test_never_questions_stop_or_chatter(attentive):
    s = attentive
    s.hears("Peggy, stop", .6)
    assert s.did == ["stop"]
    s.expects, s.misses, s.follow_until = 0, 0, time.monotonic() + 50
    s.hears("mumble on the television", .3)
    assert s.last().startswith("Was that for me")
    count = len(s.messages)
    s.hears("more television", .3)
    s.hears("more television", .3)
    assert len(s.messages) == count and s.did == ["stop"]


def test_called_and_then_silence(attentive):
    s = attentive
    s.hears("Peggy")
    assert s.rang and s.nudge_at and not s.messages  # quiet first, so she never talks over you
    s._on_nudge(None)
    assert "What do you need" in s.last()
    s.hears("Open Excel")
    assert s.did == ["Open Excel"] and not s.nudge_at


def test_hears_her_name_while_busy(attentive):
    s = attentive
    now = time.monotonic()
    s.follow_until = now + 50
    s._on_wake((("open the door Kofi", 1.0), now, True))
    assert not s.did
    s._on_wake((("Peggy, then open Word", 1.0), now, True))
    assert s.did == ["then open Word"]


def test_how_sure_leaves_out_her_name():
    from peggy.voicebox import sureness
    assert sureness([" Hey", " P", "eggy", ",", " open", " Word", "."], [-3, -3, -3, -2, 0, 0, 0]) == 1.0
    assert sureness([" open", " Wo", "rd"], [-1, -1, -1]) < .4
    assert sureness([], []) == 1.0


def test_a_name_heard_as_another_word():
    from peggy.ears import Names
    n = Names("Peggy")
    assert n.only_a_call("Hello, Savior.") and n.only_a_call("A petty.")
    assert not n.only_a_call("Hey, stop") and not n.only_a_call("Hello there")


@pytest.mark.parametrize("said, does, wanted", [
    ("Close the tab", "close_tab", ("",)), ("close just this tab", "close_tab", ("",)), ("Close that tab.", "close_tab", ("",)),
    ("close only one tab", "close_tab", ("",)), ("Close the YouTube tab", "close_tab", ("YouTube",)),
    ("Open the tab back", "reopen_tab", ()), ("bring back the tab", "reopen_tab", ()),
    ("Call Auntie Esi", "call_person", ("Auntie Esi",)), ("call my father", "call_person", ("father",)),
    ("Ring my phone", "ring_phone", ()), ("Where is my phone?", "ring_phone", ()),
    ("What's on my phone?", "phone_notifications", ()), ("Send my CV to my phone", "send_to_phone", ("my CV",)),
    ("Play The Box by Roddy Ricch", "play_song", ("The Box by Roddy Ricch",)),
    ("Play me the box by Roddy Ricch", "play_song", ("the box by Roddy Ricch",)),
    ("Speak Ghanaian language", "speak_twi", ("yes",)), ("Speak Twi", "speak_twi", ("yes",)), ("speak English", "speak_twi", ("no",)), ("No, don't speak tree again, okay?", "speak_twi", ("no",)), ("Stop speaking Twi", "speak_twi", ("no",)), ("Your Twi is very bad", "speak_twi", ("no",)),
    ("Switch off live from Google.", "stop_live", ()), ("turn off live voice", "stop_live", ())])
def test_new_things_to_say(rig, said, does, wanted):
    a, _, _ = rig
    seen = []
    setattr(a.actions, does, lambda *given: seen.append(given) or "ok")
    assert a.reply(said) == "ok" and seen == [wanted]


def test_calls_and_texts_ask_first_and_keep_the_number_here(rig, monkeypatch):
    a, _, asked = rig
    dialled, sent = [], []
    monkeypatch.setattr(A, "dial", dialled.append)
    a.actions.hands.press_button_in = lambda *x, **k: True
    a.actions.phone.text = lambda apps, number, words: sent.append((number, words)) or True
    a.actions.save_contact("Mike", "024 123 4567")
    a.reply("Call Mike")
    assert asked == ["Call Mike?"] and not dialled                      # he said no
    a.confirm = lambda q: asked.append(q) or True
    assert a.reply("Call Mike") == "Calling Mike through your phone." and dialled == ["233241234567"]
    a.actions.text_person("Mike", "On my way")
    question, act = a.actions.waiting
    assert "On my way" in question and "233" not in question and act() == "Text sent to Mike."
    assert sent == [("+233241234567", "On my way")]


def test_an_unknown_person_carries_on_with_the_same_thing(rig, monkeypatch):
    a, _, _ = rig
    monkeypatch.setattr(A, "dial", lambda n: None)
    assert "don't have a number" in a.reply("Call Auntie Esi")
    a.actions.hear_number("0541234567")
    _, keep = a.actions.waiting
    a.actions.waiting = None
    assert keep() == "waiting" and a.actions.waiting[0] == "Call Auntie Esi?"


def test_the_phone_without_its_app(rig):
    from peggy.phone import NoPhone
    a, _, _ = rig
    def missing(apps):
        raise NoPhone("Install it")
    a.actions.phone.ring = missing
    assert a.reply("Ring my phone") == "Install it"


def test_reading_phone_notifications(monkeypatch):
    from peggy.phone import Phone
    p = Phone()
    p._run = lambda *a, **k: (True, "- WhatsApp: Ama: are you coming?\n- WhatsApp: Ama: are you coming?\n - MoMo: You have received\n\n")
    p.device = lambda apps: "x"
    assert p.notifications({}) == ["WhatsApp: Ama: are you coming?", "MoMo: You have received"]


@pytest.fixture
def ghana(attentive):
    s = attentive
    s.twi_ready = s.settings["twi"] = True
    s.settings["online"] = True
    s.asked = []
    class Online:
        ready = True
        def plain(self, order, text, strong=False):
            s.asked.append(text)
            return {"bue whatsapp ma me": "Open WhatsApp"}.get(text, "?") if "English request" in order else "Mebue WhatsApp ama wo"
    s.peggy.online = Online()
    s.voice = type("V", (), {"hear_twi": staticmethod(lambda x: (x[2], .95) if len(x) > 2 else ("", 1))})()
    s.shown = []
    s._respond = lambda text, shown=None: s.did.append(text) or s.shown.append(shown) or True
    s.speaks = lambda english, sure, tw: s._on_wake(((english, sure, tw), time.monotonic()))
    return s


def test_twi_is_noticed_and_understood(ghana):
    s = ghana
    s.speaks("Peggy buy WhatsApp mammy", .5, "hɛɛ pɛgi bue whatsapp ma me")
    assert s.did == ["Open WhatsApp"] and s.shown == ["bue whatsapp ma me"]
    assert s.tongue == "en" and s.in_tongue("Opening WhatsApp.") == "Opening WhatsApp."      # English unless asked
    s.speak_twi("yes")
    s.speaks("Peggy buy WhatsApp mammy", .5, "hɛɛ pɛgi bue whatsapp ma me")
    assert s.in_tongue("Opening WhatsApp.") == "Mebue WhatsApp ama wo"
    s.speak_twi("no")
    s.speaks("Peggy, open Excel", .97, "open eksel")
    assert s.did[-1] == "open Excel" and s.tongue == "en" and s.in_tongue("Opening.") == "Opening."


def test_twi_never_sends_private_things_out(ghana):
    s = ghana
    s.tongue = "twi"
    s.peggy.actions.private = True
    assert s.in_tongue("I found 3. CV.pdf") == "I found 3. CV.pdf" and not s.asked
    s.peggy.actions.private = False
    assert "0 5 4" in s.in_tongue("Is Ama's number 0 5 4 1 2 3 4 5 6 7?") and not s.asked
    s.peggy.actions.wants_number = "Ama"
    assert s._hear_twi(("x", .4, "hwee nkron"), "x", .4) is None and not s.asked


def test_twi_words_and_spelling():
    from peggy import twi
    assert twi.is_twi("bue whatsapp ma me") and twi.is_twi("ɛte sɛn") and not twi.is_twi("open whatsapp for me please")
    assert twi.without_name("hɛɛ pɛgi bue whatsapp") == ("bue whatsapp", True) and not twi.without_name("me papa")[1]
    assert twi.spell_out("Excel") == "eksel" and len(twi.LETTERS) == 71


def test_twi_ears_are_put_together_only_when_whole(tmp_path, monkeypatch):
    import hashlib
    from peggy import twi
    monkeypatch.setattr(twi, "HOME", tmp_path)
    monkeypatch.setattr(twi, "EARS", tmp_path / "ears.onnx")
    monkeypatch.setattr(twi, "PRINT", hashlib.sha256(b"abcdef").hexdigest())
    (tmp_path / "ears.part00").write_bytes(b"abc")
    assert not twi.prepare() and (tmp_path / "ears.part00").exists()
    (tmp_path / "ears.part01").write_bytes(b"def")
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "ready").touch()
    assert twi.prepare() and twi.EARS.read_bytes() == b"abcdef" and not list(tmp_path.glob("ears.part*"))


def test_stop_words():
    from peggy.session import HALT
    for yes in ("Stop.", "Peggy, stop", "okay stop it", "Hey Peggy, stop that now", "never mind", "hold on"):
        assert HALT.fullmatch(yes), yes
    for no in ("Stop the music", "wait for Kofi at the station", "Don't stop", "cancel my reminder"):
        assert not HALT.fullmatch(no), no


def test_stop_with_her_name_misheard():
    from peggy.session import NAMED_STOP
    assert NAMED_STOP.fullmatch("Hetty, stop") and NAMED_STOP.fullmatch("Hattie, stop.")
    assert not any(NAMED_STOP.fullmatch(x) for x in ("Don't stop", "bus stop", "full stop", "to stop"))


def test_reminder_without_leftovers(rig):
    a, _, _ = rig
    assert a.reply("remind me in two minutes' time") == "Okay. I'll remind you in 2 minutes."
    a.reply("remind me to call Kofi in ten minutes' time")
    assert a.actions.reminders.all[-1]["what"] == "call Kofi"


def test_her_thoughts_stay_inside():
    said = []
    out = brain.Sentences(lambda x: said.append(x))
    out.feed("The user's query is vague and could mean several things. Since it makes no sense I should ask for clarification. ")
    assert out.finish() == brain.UNSURE and said == [brain.UNSURE]
    said.clear()
    out = brain.Sentences(lambda x: said.append(x))
    out.feed("The user wants a joke. Here is one for you, about a goat. ")
    assert out.finish() == "Here is one for you, about a goat." and len(said) == 1
    out = brain.Sentences(None)
    out.feed("I'll ask you when I need more. Since it is raining, take a coat.")
    assert "coat" in out.finish() and "ask you" in out.text


def test_laughing_is_not_a_question(attentive):
    s = attentive
    s.follow_until = time.monotonic() + 50
    s.hears("Ha ha ha ha", .66)
    assert not s.messages and not s.did


@pytest.mark.parametrize("said, voice", [
    ("Start your screen recording.", "no"), ("I'm saying that I want to screen record my um", "no"), ("Record my screen", "no"),
    ("start recording my screen with my voice", "yes"), ("Can you record the screen", "no"), ("start screen recording", "no")])
def test_asking_for_a_screen_recording(rig, said, voice):
    a, _, _ = rig
    seen = []
    a.actions.record_screen = lambda v: seen.append(v) or "ok"
    assert a.reply(said) == "ok" and seen == [voice]


def test_a_recording_is_saved_and_can_be_watched(rig, monkeypatch):
    pytest.importorskip("imageio_ffmpeg")
    a, log, _ = rig
    monkeypatch.setattr(system, "show_file", lambda p: log.append(("shown", p.name)))
    a.actions.recorder.ways = lambda: [("bad", ["-f", "lavfi", "-i", "nosuchthing"], ""),
                                       ("test", ["-re", "-f", "lavfi", "-i", "testsrc=size=641x481:rate=20"], "")]
    assert "Recording your screen." in a.reply("record my screen")
    assert "already" in a.reply("record my screen")
    assert a.actions.recorder.frames > 0
    assert a.reply("Stop recording").startswith("Saved") and log[-1][0] == "shown"
    file = a.actions.results[0]
    assert file.stat().st_size > 1000 and b"moov" in file.read_bytes()
    a.reply("open number 1")
    assert log[-1][0] == "path" and a.reply("stop recording") == "I'm not recording."


def test_twi_is_off_until_it_is_good(tmp_path, monkeypatch):
    s = quiet_session(tmp_path, monkeypatch)
    assert s.settings["twi"] is False and "switched off" in s.speak_twi("yes") and s.tongue == "en"


def test_never_says_recording_when_nothing_is_captured(rig):
    pytest.importorskip("imageio_ffmpeg")
    a, _, _ = rig
    a.actions.recorder.ways = lambda: [("bad", ["-f", "lavfi", "-i", "nosuchthing"], "")]
    assert a.reply("record my screen").startswith("I couldn't record") and not a.actions.recorder.on
    assert a.actions.recorder.trouble and a.reply("stop recording") == "I'm not recording."


def test_a_recording_that_dies_is_noticed(rig):
    pytest.importorskip("imageio_ffmpeg")
    a, _, _ = rig
    gone = []
    a.actions.recorder.lost = lambda: gone.append(1)
    a.actions.recorder.ways = lambda: [("test", ["-re", "-f", "lavfi", "-i", "testsrc=size=640x480:rate=20"], "")]
    a.reply("record my screen")
    a.actions.recorder.running.kill()
    time.sleep(1)
    assert gone and not a.actions.recorder.on


def test_she_stays_while_you_are_still_talking(attentive):
    s = attentive
    now = time.monotonic()
    s.follow_until = s.expects = now + 1
    s.cut.kept = [1]                                   # you began in time...
    for i in range(1, 60):                             # ...and go on for six seconds
        s._hold(now + i * .1)
    assert s.follow_until > now + 6 and s.expects > now + 6
    for i in range(60, 400):                           # but a television can't keep her for ever
        s._hold(now + i * .1)
    assert s.follow_until <= now + 21.1


def test_waits_long_enough_for_an_answer(attentive):
    s = attentive
    s._respond = lambda text: s.add("peggy", "Do you want me to record your voice as well?") or True
    s.hears("Peggy, record my screen")
    assert s.expects - time.monotonic() > 25 and s.open_question[0].startswith("Do you want")
    s.hears("Peggy")                                   # called again by name only: she picks it up
    s._on_nudge(None)
    assert s.last() == "I was asking: Do you want me to record your voice as well?"


def test_a_new_call_beats_the_old_question(attentive):
    s = attentive
    s.hears("Peggy, open the gadget", .7)
    assert s.last().startswith("Did you say")
    s.hears("Peggy, what time is it")
    assert s.did == ["what time is it"] and s.maybe is None
    s.peggy.actions.message_for = "Mike"
    s.hears("Peggy, open Excel")
    assert s.peggy.actions.message_for is None


def test_words_from_before_her_question_are_not_the_answer(attentive):
    s = attentive
    s.hears("Peggy, open the gadget", .7)
    s._on_wake((("and some more words", .35), s.asked_at - 3))
    assert s.maybe and s.last().startswith("Did you say")
    s.hears("Yes")
    assert s.did == ["open the gadget"]


def test_joins_what_you_said_after_a_short_pause(attentive):
    s = attentive
    now = time.monotonic()
    s.jobs.put(("wake", (("in the Downloads folder", .95), now)))
    s.hears("Peggy, find my thesis")
    assert s.did == ["find my thesis in the Downloads folder"] and not s.jobs.qsize()


def test_only_one_of_her_timers_speaks(attentive):
    from peggy import session as S
    s = attentive
    s.nudge_at = time.monotonic() + 1
    S.Session._respond.__get__(s)("stop")
    assert not s.nudge_at
    assert S.finished("Record my screen. I'm going to") == "Record my screen."
    assert S.finished("I'm going to") == "I'm going to"
    from peggy.router import clean
    assert clean("Record my screen. Record my screen. I'm going now") == "Record my screen. I'm going now"


def test_told_to_close_completely(rig, attentive):
    a, _, _ = rig
    for said in ("Close yourself", "Close yourself completely.", "Peggy, shut yourself down", "Okay, exit yourself now", "quit",
                 "I want you to turn yourself off completely", "close Peggy", "shut down yourself"):
        assert a.reply(said) is None, said
    for said in ("Close Excel", "bye", "stop", "close the tab"):
        from peggy.assistant import OFF
        assert not OFF.fullmatch(said), said
    from peggy.session import FAREWELL
    assert attentive.shut_down() == FAREWELL and attentive.ending


def test_a_name_heard_nearly_right(rig, tmp_path):
    a, log, _ = rig
    (tmp_path / "Documents" / "Andrew Osei-Wusu_Photo.png").write_text("x")
    a.reply("open Andrew_Osewusu_photo.png")
    assert log[-1] == ("path", "Andrew Osei-Wusu_Photo.png")
    a.reply("open nothing_like_it_here.png")
    assert not any(kind == "web" for kind, *_ in log)


def test_a_folder_wins_over_a_program_of_the_same_name(rig, tmp_path):
    a, log, asked = rig
    (tmp_path / "Documents" / "BLUR").mkdir()
    (tmp_path / "Downloads" / "Blur.exe").write_text("x")
    a.reply("open blur")
    assert log[-1] == ("path", "BLUR") and not asked


def test_on_a_friends_laptop_she_knows_who_is_who(tmp_path, monkeypatch):
    from peggy import config
    file = tmp_path / "config.toml"
    file.write_text((config.ROOT / "config.toml").read_text(encoding="utf-8"), encoding="utf-8")
    assert config.set_owner('Kofi "x" Mensah', file) == "Kofi x Mensah" and config.set_owner("  ", file) == ""
    assert config.load(file)["owner"] == "Kofi x Mensah" and "Osei-Wusu" in config.load(file)["creator"]
    s = quiet_session(tmp_path, monkeypatch)
    s.cfg = {**s.cfg, "owner": "Omega"}
    assert "did not build you" not in s.about_now()
    s.cfg = {**s.cfg, "owner": "Kofi"}
    about = s.about_now()
    assert "talking to Kofi, who did not build you" in about and "Osei-Wusu, who built you" in about


def test_a_failed_install_says_so(rig, monkeypatch):
    a = rig[0]
    told = []
    monkeypatch.setattr(A.time, "sleep", lambda s: None)
    monkeypatch.setattr(system, "winget", lambda *args, seconds=60: (False, "No package found"), raising=False)
    monkeypatch.setattr(system, "open_link", lambda link: None, raising=False)
    monkeypatch.setattr(A.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: target()})())
    a.actions.tell = told.append
    a.actions.hands.press_button_in = lambda *args, **more: False
    a.actions._install("Beach Buggy Racing", "9W")
    assert "isn't installing" in told[0] and "not installed" in a.actions.install_status()


def test_reminder_needs_a_subject(rig):
    a = rig[0]
    assert a.reply("Set the reminder at 5 pm") == "What should I remind you about?"
    assert not a.actions.reminders.all
    a.reply("To call Kofi")
    assert a.actions.reminders.all[0]["what"] == "call Kofi"
    assert a.actions.set_reminder("Reminder", "at 5 pm") == "What should I remind you about?"


def test_skips_an_ad_with_its_own_button(rig):
    import re
    from peggy import hands
    a = rig[0]
    a.actions.screen_allowed, a.actions.hands.skip_ad = True, lambda: True
    for said in ("Skip the ad", "I want you to skip the ads", "skip all the ads"):
        assert a.reply(said) == "Skipped the ad.", said
    for name, fits in (("Skip", True), ("Skip Ads", True), ("Skip Ad", True), ("Skip navigation", False)):
        assert bool(re.match(hands.SKIP, name)) is fits


def test_uses_the_browser_you_asked_for(rig, monkeypatch):
    a, used = rig[0], []
    monkeypatch.setattr(A.os, "startfile", lambda exe, arguments="": used.append((exe, arguments)), raising=False)
    a.actions.browser = ("brave.exe", A.time.monotonic())
    a.actions.search_web("harp")
    assert used[0][0] == "brave.exe" and "harp" in used[0][1]


def test_folders_where_he_is(rig, tmp_path, monkeypatch):
    a, opened = rig[0].actions, []
    drive = tmp_path / "drive"
    for name in ("Games", "chatty", "peggy"):
        (drive / name).mkdir(parents=True)
    monkeypatch.setattr(system, "open_path", opened.append)
    monkeypatch.setattr(a, "match_drive", lambda text: drive if "d drive" in text.lower() else None)
    a._apps = {"Games": "x"}
    a.open("D drive")
    a.open("Games")                                      # not the app with that name
    assert opened == [drive, drive / "Games"]
    a.place = (None, 0)
    a.open("the Games folder in the D drive")
    a.open("Chati in my D drive")                        # as it was heard
    assert opened[2:] == [drive / "Games", drive / "chatty"]
    assert "no Zebra" in a.open("Zebra in my D drive")


def test_enter_in_a_search_box_needs_no_yes(rig):
    a = rig[0].actions
    a.screen_allowed, pressed = True, []
    a.hands.press = pressed.append
    a.hands.typed = ("Search or start a new chat", A.time.monotonic())
    assert "Pressed" in a.press_key("enter") and pressed
    a.hands.typed = ("Type a message", A.time.monotonic())
    assert a.press_key("enter") == "waiting" and len(pressed) == 1


def test_one_window_a_link_and_claps(rig):
    a, did = rig[0], []
    a.actions.hands.size = lambda name, how: did.append((name, how)) or "Google Chrome"
    a.actions.hands.copy_address = lambda: "A page"
    a.actions.sound = lambda samples, rate: did.append((len(samples) > rate, float(abs(samples).max()) <= 1))
    assert a.reply("Minimize my Chrome") == "Minimised Google Chrome." and did[0] == ("chrome", "min")
    assert a.reply("Copy the link").startswith("Copied")
    a.reply("Clap for me")
    assert did[1] == (True, True)


def test_she_knows_the_nickname_and_the_official_name_are_one_person(tmp_path):
    from peggy.session import Session
    s = Session.__new__(Session)
    s.cfg, s.settings, s.twi_ready = {"owner": "Omega"}, {"voice": "Bella"}, False
    s.peggy = type("P", (), {"actions": type("A", (), {"creator": "Omega, Andrew Osei-Wusu", "in_live": True})()})()
    about = s.about_now()
    assert "official name is Andrew Osei-Wusu" in about and "one and the same person" in about


def test_says_what_is_on_the_screen_without_reading_all_of_it(rig):
    a = rig[0]
    a.actions.hands.titles = lambda: ["My thesis - Word", "WhatsApp", "WhatsApp"]
    for said in ("What's on my screen?", "What is on my screen now?"):
        assert a.reply(said) == "In front you have My thesis - Word. Behind it: WhatsApp. Say read it, and I'll read it out."
    assert a.actions.private


def test_only_one_way_to_be_called(rig):
    a = rig[0].actions
    a.remember("The user wants to be called Kwame")
    a.remember("My supervisor is Mensah")
    a.remember("The user wants to be called Omega")
    assert a.facts() == ["My supervisor is Mensah", "The user wants to be called Omega"]


def test_finds_a_window_by_its_program(monkeypatch):
    from peggy import hands
    w = type("W", (), {"Name": "Kofi (2)"})()
    monkeypatch.setattr(hands, "program", lambda w: "telegram")
    assert hands.named(w, "telegram") and hands.named(w, "kofi") and not hands.named(w, "word")
