# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Live voice, tested against a stand-in for Google's server."""
import base64
import json
import threading
import time

import numpy as np
import pytest

pytest.importorskip("websockets")
from websockets.sync.server import serve

from peggy import actions as A, config, live, session as S, system


class FakePlayer:
    def __init__(self, echo, on_level):
        self.busy, self.delay, self.got, self.cleared = False, 50, b"", 0

    def add(self, data):
        self.got += data

    def clear(self):
        self.cleared += 1

    def close(self):
        pass


class FakeEcho:
    def heard(self, block, delay):
        return (block * 32767).astype("int16")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PEGGY_API_KEY", "test-key")
    monkeypatch.setattr(S, "SETTINGS", tmp_path / "s.json")
    monkeypatch.setattr(S, "MY_VOICE", tmp_path / "v.json")
    monkeypatch.setattr(live, "QUIET", 1.5)
    s = S.Session(config.load(), home=tmp_path)
    s.state = "idle"
    opened, sent = [], []
    monkeypatch.setattr(A.webbrowser, "open", opened.append)
    monkeypatch.setattr(s.peggy.actions.hands, "press_button_in",
                        lambda w, b: sent.append((w, b)) or True)
    s.peggy.actions.save_contact("mike", "024 123 4567")
    servers = []

    def talk(script, refuse=0):
        seen = {"setups": [], "answers": [], "audio": 0, "header": None}

        def handler(ws):
            seen["header"] = ws.request.headers.get("x-goog-api-key")
            seen["setups"].append(json.loads(ws.recv())["setup"])
            if len(seen["setups"]) <= refuse:
                return ws.close(1007, "not supported")
            ws.send(b'{"setupComplete": {}}')

            def answer():
                while True:
                    m = json.loads(ws.recv(timeout=5))
                    if "toolResponse" in m:
                        r = m["toolResponse"]["functionResponses"][0]["response"]["output"]
                        seen["answers"].append(r)
                        return r
                    if "audio" in m.get("realtimeInput", {}):
                        seen["audio"] += len(base64.b64decode(m["realtimeInput"]["audio"]["data"]))
            try:
                script(lambda **m: ws.send(json.dumps(m)), answer)
                time.sleep(3)
            except Exception as error:
                seen["error"] = repr(error)

        server = serve(handler, "127.0.0.1", 0)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        talkative = live.Live(s, f"ws://127.0.0.1:{server.socket.getsockname()[1]}",
                              FakePlayer, FakeEcho)
        s.live = talkative
        talkative.run(np.zeros(8000, "float32"))
        s.live = None
        assert "error" not in seen, seen["error"]
        return seen
    yield s, talk, opened, sent
    for server in servers:
        server.shutdown()


def call(name, **args):
    return {"toolCall": {"functionCalls": [{"id": "1", "name": name, "args": args}]}}


def heard(text):
    return {"serverContent": {"inputTranscription": {"text": text}}}


def spoke(text):
    return {"serverContent": {"outputTranscription": {"text": text}}}


def test_whatsapp_goes_out_after_a_spoken_yes(world):
    s, talk, opened, sent = world

    def script(say, answer):
        say(**heard("Tell Mike I'll meet him in five"))
        say(**call("send_whatsapp", person="Mike", message="I'll meet you in 5 minutes"))
        answer()
        say(**spoke("Shall I send it?"))
        say(**heard(" Yes, send it."))
        say(**call("confirm"))
        answer()
        say(**call("end_conversation"))
        answer()
    seen = talk(script)
    assert seen["answers"][0].startswith("NEEDS YES")
    assert seen["answers"][1] == "Sent to Mike."
    assert opened == ["https://web.whatsapp.com/send?phone=233241234567&text="
                      "I%27ll%20meet%20you%20in%205%20minutes"]
    assert sent == [("WhatsApp", "Send")]
    assert "233241234567" not in str(seen["answers"]) + str(seen["setups"])
    assert seen["header"] == "test-key" and seen["audio"] == 16000


def test_a_model_cannot_say_yes_for_you(world):
    s, talk, opened, sent = world

    def script(say, answer):
        say(**heard("Yes yes, tell Mike I'll meet him in five"))     # a yes before the question
        say(**call("send_whatsapp", person="Mike", message="Hi"))
        answer()
        say(**spoke("Yes! Sending it now."))                         # her own yes
        say(**call("confirm"))
        answer()
        say(**heard("No, wait"))
        say(**call("confirm"))
        answer()
    seen = talk(script)
    assert seen["answers"][1].startswith("NEEDS YES") and not sent and "Nothing is waiting" in seen["answers"][2]
    assert opened == [] and sent == []


def test_falls_back_to_an_older_model_and_no_search(world):
    s, talk, *_ = world
    seen = talk(lambda say, answer: None, refuse=3)
    assert [(x["model"], len(x["tools"])) for x in seen["setups"]] == [
        ("models/gemini-4-live", 2), ("models/gemini-4-live", 1),
        ("models/gemini-3.8-live", 2), ("models/gemini-3.8-live", 1)]


def test_interrupting_stops_her_and_words_are_kept(world):
    s, talk, *_ = world
    holder = {}

    def script(say, answer):
        time.sleep(0.3)
        holder["player"] = s.live.player
        say(**spoke("Once upon a time"))
        say(serverContent={"modelTurn": {"parts": [{"inlineData": {
            "data": base64.b64encode(b"\1\0" * 100).decode()}}]}})
        say(serverContent={"interrupted": True})
        say(serverContent={"turnComplete": True})
        say(**heard("Stop, open Excel"))
    talk(script)
    assert holder["player"].cleared == 1 and holder["player"].got
    assert [m["text"] for m in s.messages] == ["Once upon a time", "Stop, open Excel"]


def test_screen_needs_the_switch_and_risky_buttons_need_a_yes(world):
    s, talk, *_ = world
    a, clicked = s.peggy.actions, []
    assert "switched off" in a.look_at_window() and "switched off" in a.click("1")
    a.screen_allowed = True
    a.hands.name_of = lambda n: {1: "Search", 2: "Delete account", 3: "unnamed"}.get(n)
    a.hands.click = clicked.append
    a.hands.window = type("W", (), {"Name": "Settings"})
    assert "Clicked Search" in a.click("1") and a.waiting is None
    for risky in ("2", "3"):
        assert a.click(risky) == "waiting" and a.waiting
        a.waiting = None
    assert clicked == [1]
    assert "no such number" in a.click("9")
    a.press_key("enter")
    assert a.waiting


def test_passwords_are_left_alone(world):
    from peggy.hands import Hands

    def field(name, secret=False):
        return type("C", (), {"ControlTypeName": "EditControl", "Name": name,
                              "IsPassword": secret})
    assert Hands._secret(field("", True)) and Hands._secret(field("Card number"))
    assert Hands._secret(field("Enter your PIN")) and not Hands._secret(field("Search pins"))
    assert not Hands._secret(field("Message"))


@pytest.mark.parametrize("said", [
    "Who created you?", "Who made you", "So who built you?", "Who is your creator?",
    "Tell me who developed you", "Did Anthropic make you?", "Was it Google who built you?",
    "Where did you come from?"])
def test_she_knows_who_made_her(world, said):
    r = world[0].peggy.reply(said)
    assert "Omega, Andrew Osei-Wusu, built me" in r


def test_she_is_honest_about_her_models(world):
    r = world[0].peggy.reply("Are you ChatGPT?")
    assert "Omega" in r and "Gemini" in r


def test_memory(world):
    p = world[0].peggy
    p.reply("Remember that my supervisor is Dr. Mensah")
    p.reply("Remember that I prefer short answers.")
    assert "Mensah" in p.reply("What do you know about me?")
    assert "Mensah" in p.actions.memory_text()
    assert "don't keep passwords" in p.reply("Remember that my password is banana")
    p.reply("Forget about my supervisor")
    assert p.actions.facts() == ["I prefer short answers"]


def test_phone_numbers(world):
    a = world[0].peggy.actions
    for typed, kept in (("0201112222", "233201112222"), ("+44 7700 900123", "447700900123"),
                        ("00233 20 111 2222", "233201112222")):
        assert a.save_contact("x", typed) and a.contacts()["X"] == kept
    assert not a.save_contact("x", "123")
    assert "have a number for Ama" in a.send_whatsapp("ama", "hi") and a.wants_number == "Ama"


def test_echo_canceller_accepts_what_the_app_sends():
    echo = live.Echo()
    echo.played(np.zeros(720, "int16"))
    assert len(echo.heard(np.zeros(480, "float32"), 110)) == 480


def test_private_answers_never_reach_google(world):
    s, talk, opened, sent = world
    read = []
    s.aloud = lambda text, player: read.append(text)
    s.peggy.actions.search = lambda q: [__import__("pathlib").Path("Andrew salary.pdf")]
    s.peggy.actions.save_contact("Ama", "0241234567")

    def script(say, answer):
        say(**call("find_files", query="andrew"))
        answer()
        say(**call("send_to_phone", file="andrew"))
        answer()
        say(**call("send_whatsapp", person="Auntie Esi", message="hi"))
        answer()
        say(**call("switch_off_live"))
        answer()
        say(**call("end_conversation"))
        answer()
    s.settings["live"] = True
    s.open_window = lambda: opened.append("window")
    s.peggy.actions.in_live = True
    seen = talk(script)
    assert "salary" not in str(seen["answers"]) and "salary" in read[0]
    assert "type it there" in seen["answers"][2] and opened == ["window"]
    assert s.settings["live"] is False


def sound(n):
    return {"serverContent": {"modelTurn": {"parts": [{"inlineData": {"data": base64.b64encode(bytes([n]) * 480).decode()}}]}}}


DONE = {"serverContent": {"turnComplete": True}}


def test_does_not_say_it_twice_around_an_action(world):
    s, talk, opened, sent = world
    s.peggy.actions.laptop_status = lambda: "Battery 100 percent."
    s.peggy.actions.stop_recording = lambda: "Saved."
    out = []

    def script(say, answer):
        out.append(s.live)
        say(**heard("Stop the recording and exit yourself"))
        say(**spoke("Saved your recording and heading out. Have a great rest of your day!")); say(**sound(1))
        say(**call("stop_recording")); answer(); say(**DONE)
        say(**spoke("All set. Saved your recording and ")); say(**sound(2))
        say(**spoke("heading out. Have a great rest of your day!")); say(**sound(2)); say(**DONE)
        say(**heard("What is my battery?"))
        say(**spoke("Let me check your battery.")); say(**sound(3))
        say(**call("laptop_status")); answer()
        say(**spoke("You are fully charged at one hundred percent right now.")); say(**sound(4)); say(**DONE)
        time.sleep(.3)
        out.append(s.live.player.got if s.live.player else b"")
        say(**call("end_conversation")); answer()
    seen = talk(script)
    said = [m["text"] for m in s.messages if m["who"] == "peggy"]
    assert said == ["Saved your recording and heading out. Have a great rest of your day!", "Let me check your battery.",
                    "You are fully charged at one hundred percent right now."]
    assert set(out[1]) == {1, 3, 4}                    # the repeat was never heard


def test_she_leaves_after_goodbye(world, monkeypatch):
    s, talk, opened, sent = world
    monkeypatch.setattr(live, "QUIET", 30)
    began = time.monotonic()

    def script(say, answer):
        say(**heard("Exit yourself"))
        say(**call("end_conversation")); answer()
        say(**spoke("Bye for now!")); say(**sound(1)); say(**DONE)
    talk(script)
    assert time.monotonic() - began < 8


def test_what_counts_as_a_repeat():
    again = live.says_again
    assert again("All set. I've stopped guiding and closed the store for", ["Done and done. I've stopped guiding and closed the store for you."])
    assert not again("The weather in Sefwi Bekwai is clear and", ["I'll check the weather in Sefwi Bekwai."])
    assert not again("Excel is open now, anything else?", ["I'll open Excel now."], whole=True)


def test_closes_completely_when_told(world):
    s, talk, opened, sent = world

    def script(say, answer):
        say(**heard("Close yourself completely"))
        say(**call("shut_down")); answer()
        say(**spoke("Bye. Open me from the desktop.")); say(**DONE)
    talk(script)
    # the conversation is started by the session on the laptop, which then ends her
    from peggy.live import Live
    l = Live(s)
    l.running, s.live = True, l
    assert "goodbye" in s.shut_down() and l.then_close and l.leaving


def test_a_program_is_asked_about_without_freezing(world, tmp_path):
    s, talk, opened, sent = world
    s.peggy.actions.open = lambda name: s.peggy.actions.open_file(tmp_path / "Blur.exe")
    began = time.monotonic()

    def script(say, answer):
        say(**heard("Open Blur"))
        say(toolCall={"functionCalls": [{"id": "1", "name": "open", "args": {"name": "Blur"}}]}); answer()
        say(**call("end_conversation")); answer()
    seen = talk(script)
    assert seen["answers"][0].startswith("NEEDS YES") and time.monotonic() - began < 10


def test_news_and_reminders_reach_you_during_the_talk(world):
    from datetime import datetime, timedelta
    s, talk, opened, sent = world
    said = []
    s.aloud = lambda text, player: said.append(text)
    s.jobs.put(("tell", "Spotify is installed."))
    s.peggy.actions.reminders.add("call Kofi", datetime.now() - timedelta(seconds=1))
    talk(lambda send, answer: time.sleep(1.2))
    assert said == ["Spotify is installed.", "Reminder: call Kofi."] and not s.jobs.qsize()


def test_she_waits_longer_after_her_own_question(world, monkeypatch):
    s, talk, opened, sent = world
    monkeypatch.setattr(live, "QUIET", .8)

    def how_long(words):
        start = time.monotonic()
        talk(lambda send, answer: (send(**spoke(words)), send(serverContent={"turnComplete": True})))
        return time.monotonic() - start
    assert how_long("How can I help you?") > how_long("All done.") + .3


def test_search_refused_once_is_not_tried_again(world):
    s, talk, opened, sent = world
    assert len(talk(lambda send, answer: None, refuse=1)["setups"]) == 2
    assert len(talk(lambda send, answer: None)["setups"]) == 1


def test_an_install_is_never_called_downloading_before_it_is(world, monkeypatch):
    s, talk, opened, sent = world
    a = s.peggy.actions
    monkeypatch.setattr(A.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: None})())
    a.in_live = True
    assert "not downloading yet" in a._install("Spotify", "X") and "not started downloading" in a.install_status()


def test_nothing_found_is_not_called_found(world):
    s, talk, opened, sent = world
    s.aloud = lambda text, player: None
    seen = talk(lambda send, answer: (send(**call("find_files", query="Zxqwv")), answer()))
    assert "Nothing was found" in seen["answers"][0]


def test_asking_again_sounds_like_a_question(world):
    s, talk, opened, sent = world
    seen = talk(lambda send, answer: (send(**call("send_whatsapp", person="Mike", message="hi")), answer(), send(**call("confirm")), answer()))
    assert seen["answers"][1].startswith("NEEDS YES") and "has not said" not in seen["answers"][1]
