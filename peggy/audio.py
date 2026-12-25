# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""The microphone and the speakers."""
import queue
import threading
import time
from collections import deque

import numpy as np

from .log import log

RATE = 16000
BLOCK = 480            # 30 milliseconds


def microphones():
    """Names of the microphones Windows offers, with the default one first."""
    import sounddevice as sd

    default = sd.default.device[0]
    host = sd.query_hostapis(sd.query_devices(default)["hostapi"] if default >= 0
                             else sd.default.hostapi)
    ids = [i for i in host["devices"] if sd.query_devices(i)["max_input_channels"] > 0]
    ids.sort(key=lambda i: i != default)
    return {sd.query_devices(i)["name"]: i for i in ids}


class Segmenter:
    """Cuts a stream of sound into sentences by watching the loudness."""

    def __init__(self, end_silence=0.75, longest=20):
        self.end = int(end_silence * RATE / BLOCK)
        self.longest = int(longest * RATE / BLOCK)
        self.floor = 0.002
        self.reset()

    def reset(self):
        self.before = deque(maxlen=14)       # keeps the start of the first word
        self.kept, self.loud, self.quiet = [], 0, 0

    @property
    def talking(self):
        return bool(self.kept)

    def feed(self, block):
        """Returns a whole sentence when one has just ended, otherwise None."""
        level = float(np.sqrt(np.mean(block * block)))
        limit = max(0.0025, self.floor * 2.8)
        if not self.kept:
            # Follow the room's background noise: quickly down, slowly up.
            self.floor += (level - self.floor) * (0.2 if level < self.floor else 0.01)
            self.before.append(block)
            self.loud = self.loud + 1 if level > limit else 0
            if self.loud >= 3:
                self.kept, self.quiet = list(self.before), 0
            return None
        self.kept.append(block)
        self.quiet = 0 if level > limit * 0.8 else self.quiet + 1
        if self.quiet >= self.end or len(self.kept) >= self.longest:
            sentence = np.concatenate(self.kept)
            if len(self.kept) >= self.longest:       # steady noise, not a sentence
                self.floor = max(self.floor, level / 2)
            self.reset()
            return sentence
        return None


class Mic:
    """Sends 30 ms blocks of sound to on_block while open."""

    def __init__(self, on_block):
        self.on_block = on_block
        self.blocks = queue.Queue(maxsize=400)
        self.stream = None
        self.name = None
        self.peak = 0.0
        threading.Thread(target=self._pump, daemon=True).start()

    def open(self, name=None):
        import sounddevice as sd

        self.close()
        found = microphones()
        if not found:
            raise RuntimeError("Windows doesn't see any microphone.")
        self.name = name if name in found else next(iter(found))
        device, error = found[self.name], None
        for rate in (RATE, int(sd.query_devices(device)["default_samplerate"])):
            try:
                self.stream = sd.InputStream(
                    device=device, samplerate=rate, channels=1, dtype="float32",
                    blocksize=int(rate * BLOCK / RATE), callback=self._callback)
                self.stream.start()
                self.peak = 0.0
                log.info("microphone open: %s at %s Hz", self.name, rate)
                return
            except sd.PortAudioError as problem:
                error = problem
                self.close()
        log.error("microphone failed: %s: %s", self.name, error)
        raise RuntimeError("Windows wouldn't let me use the microphone.")

    def close(self):
        stream, self.stream = self.stream, None
        if stream:
            try:
                stream.close()
            except Exception:
                pass

    def _callback(self, data, frames, when, status):
        try:
            self.blocks.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def _pump(self):
        while True:
            block = self.blocks.get()
            if len(block) != BLOCK:
                block = np.interp(np.linspace(0, len(block) - 1, BLOCK),
                                  np.arange(len(block)), block).astype("float32")
            self.peak = max(self.peak * 0.9995, float(np.abs(block).max()))
            try:
                self.on_block(block)
            except Exception:
                log.exception("listening failed")


def play(samples, rate, on_level, stopped):
    """Play sound until it ends or stopped() is true."""
    import sounddevice as sd

    size = int(rate * 0.04)
    with sd.OutputStream(samplerate=rate, channels=1, dtype="float32") as out:
        for i in range(0, len(samples), size):
            if stopped():
                out.abort()
                return
            piece = samples[i:i + size]
            on_level(float(np.sqrt(np.mean(piece * piece))))
            out.write(piece.reshape(-1, 1))
        time.sleep(out.latency if isinstance(out.latency, float) else 0.1)


def to_24k(samples, rate):
    """16-bit sound at 24 kHz, which is what the echo remover works with."""
    samples = np.asarray(samples, dtype="float32")
    if rate != 24000 and len(samples):
        if rate > 24000:                            # take out what would fold back as hiss
            t = np.arange(-32, 33)
            keep = np.sinc(t * 23000 / rate) * np.hamming(65)
            samples = np.convolve(samples, keep / keep.sum(), "same")
        samples = np.interp(np.arange(int(len(samples) * 24000 / rate)) * rate / 24000,
                            np.arange(len(samples)), samples)
    return (np.clip(samples, -1, 1) * 32767).astype("int16")
