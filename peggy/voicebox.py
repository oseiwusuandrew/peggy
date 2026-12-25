# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Peggy's natural voice, and telling your voice from other people's.

Runs as a separate process. If it ever breaks, Peggy falls back to the voice
built into Windows and keeps working.
"""
import shutil
import hashlib
import math
import multiprocessing as mp
import os
import re
import subprocess
import sys
import threading

from . import voices
from .config import ROOT
from .log import log

VOICE = ("csukuangfj/vits-piper-en_US-ljspeech-medium",
         "34f390d13b9edbaa30c339127de0f9c4c5948c90")
SPEAKER = ("csukuangfj/speaker-embedding-models",
           "7829dca2f727a909e19d85983779c16db91a8f98")
SPEAKER_FILE = "wespeaker_en_voxceleb_resnet34_LM.onnx"
EARS = ("csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8",
        ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"))
EARS_SIZE = 661_000_000
EARS_PRINT = "928beda4b0aeebed5f577a60d7047a798228073fc3d32782ed3e7526f5760353"
SAME_VOICE = 0.42      # higher is stricter


SMALL = re.compile(r"[\W_]*(?:hey|hay|hi|hello|ok|okay|[hp][aei]gg?(?:y|ie|i)?|haypeg)?[\W_]*", re.I)


def sureness(pieces, logs):
    """How sure the ears are, from 0 to 1. Her name and greetings don't count."""
    words = []
    for piece, log_ in zip(pieces, logs):
        if piece.startswith((" ", "\u2581")) or not words:
            words.append(["", []])
        words[-1][0] += piece
        words[-1][1].append(log_)
    kept = [x for word, xs in words for x in xs if not SMALL.fullmatch(word)]
    return math.exp(sum(kept) / len(kept)) if kept else 1.0


def _worker(pipe, folder, chosen):
    if sys.stderr is None:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    try:
        from pathlib import Path

        import numpy as np
        import sherpa_onnx as so
        from huggingface_hub import hf_hub_download, snapshot_download

        folder = Path(folder)
        voice, speaker = folder / "voice", folder / "speaker"
        if not (voice / "ready").exists():
            snapshot_download(VOICE[0], revision=VOICE[1], local_dir=voice)
            (voice / "ready").touch()
        if not (speaker / SPEAKER_FILE).exists():
            hf_hub_download(SPEAKER[0], SPEAKER_FILE, revision=SPEAKER[1], local_dir=speaker)
        try:
            speak = voices.load(so, chosen if voices.here(chosen) else "Classic", voice)
        except Exception:                       # never silent because of a new voice
            speak = voices.load(so, "Classic", voice)
        who = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(
            model=str(speaker / SPEAKER_FILE), num_threads=2))
        pipe.send(("ready", None))
    except Exception as error:
        pipe.send(("failed", repr(error)))
        return
    ears = twi = None
    while True:
        try:
            job, value = pipe.recv()
        except EOFError:
            return
        try:
            if job == "say":
                pipe.send(("ok", speak(value)))
            elif job == "voice":
                speak = voices.load(so, value, voice)
                pipe.send(("ok", True))
            elif job == "load twi":
                from .twi import Twi

                twi = Twi(Path(value))
                pipe.send(("ok", True))
            elif job == "twi hear":
                pipe.send(("ok", twi.hear(value)))
            elif job == "twi say":
                pipe.send(("ok", twi.say(value)))
            elif job == "load ears":
                part = [str(Path(value) / name) for name in EARS[1]]
                ears = so.OfflineRecognizer.from_transducer(
                    encoder=part[0], decoder=part[1], joiner=part[2], tokens=part[3],
                    num_threads=4, model_type="nemo_transducer")
                pipe.send(("ok", True))
            elif job == "hear":
                stream = ears.create_stream()
                stream.accept_waveform(16000, value)
                ears.decode_stream(stream)
                done = stream.result            # the words, and how sure it is of each piece
                pipe.send(("ok", (done.text, list(done.tokens), list(done.ys_log_probs))))
            else:
                stream = who.create_stream()
                stream.accept_waveform(16000, value)
                stream.input_finished()
                mark = np.array(who.compute(stream))
                pipe.send(("ok", mark / np.linalg.norm(mark)))
        except Exception as error:
            pipe.send(("error", repr(error)))


class VoiceBox:
    def __init__(self, chosen=voices.DEFAULT):
        self.lock = threading.Lock()
        self.ready = False
        self.windows = None
        ctx = mp.get_context("spawn")
        self.pipe, theirs = ctx.Pipe()
        self.process = ctx.Process(target=_worker, args=(theirs, str(ROOT / "models"), chosen), daemon=True)
        self.process.start()
        theirs.close()

    def wait(self, seconds=900):
        try:
            if self.pipe.poll(seconds):
                state, why = self.pipe.recv()
                self.ready = state == "ready"
                if not self.ready:
                    log.error("natural voice unavailable: %s", why)
            else:
                log.error("natural voice took too long to load")
        except (EOFError, OSError) as error:
            log.error("natural voice stopped while loading: %r", error)
        return self.ready

    def _ask(self, job, value, seconds=40):
        if not self.ready:
            return None
        with self.lock:
            try:
                self.pipe.send((job, value))
                if self.pipe.poll(seconds):
                    state, answer = self.pipe.recv()
                    if state == "ok":
                        return answer
                    log.error("voice box %s failed: %s", job, answer)
                    return None
            except (EOFError, OSError) as error:
                log.error("voice box stopped: %r", error)
            self.ready = False
            self.process.kill()
            return None

    @staticmethod
    def has_ears():
        return all((ROOT / "models" / "ears" / name).exists() for name in EARS[1])

    @staticmethod
    def ears_progress():
        """How much of the download is on the disk, in percent."""
        size = 0
        for file in (ROOT / "models" / "ears").rglob("*"):
            try:
                size += file.stat().st_size
            except OSError:       # it was just renamed
                pass
        return min(99, size * 100 // EARS_SIZE)

    def load_ears(self):
        """Download (once) and start the model that understands accents best."""
        os.environ["HF_HUB_DISABLE_XET"] = "1"      # the plain way carries on where it stopped
        from huggingface_hub import hf_hub_download

        folder = ROOT / "models" / "ears"
        for name in reversed(EARS[1]):              # the big one last: it is the proof all is well
            if not (folder / name).exists():
                file = hf_hub_download(EARS[0], name, local_dir=folder)
                if name == EARS[1][0]:
                    with open(file, "rb") as data:
                        whole = hashlib.file_digest(data, "sha256").hexdigest() == EARS_PRINT
                    if not whole:
                        shutil.rmtree(folder, ignore_errors=True)
                        raise OSError("the download was damaged, so it starts again")
        return bool(self._ask("load ears", str(folder), 180))

    def hear(self, audio):
        """(words, how sure she is from 0 to 1), or None if it couldn't listen."""
        answer = self._ask("hear", audio)
        return answer and (answer[0], sureness(answer[1], answer[2]))

    def use(self, name):
        """Change her voice. It must be downloaded already."""
        return bool(self._ask("voice", name, 60))

    def speech(self, text):
        return self._ask("say", text)

    def load_twi(self, folder):
        return bool(self._ask("load twi", str(folder), 120))

    def hear_twi(self, audio):
        return self._ask("twi hear", audio)

    def say_twi(self, text):
        return self._ask("twi say", text)

    def mark(self, audio):
        """A list of numbers that describes how a voice sounds."""
        return self._ask("mark", audio)

    def say_with_windows(self, text, stopped):
        if sys.platform != "win32":
            return
        script = ("Add-Type -AssemblyName System.Speech;"
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                  "try { $s.SelectVoiceByHints('Female') } catch {};"
                  "$s.Rate = 1; $s.Speak($env:PEGGY_TEXT)")
        process = subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", script],
            env={**os.environ, "PEGGY_TEXT": text[:3000]}, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        while process.poll() is None:
            if stopped():
                process.kill()
                return
            threading.Event().wait(0.1)
