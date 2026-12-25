# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""The voices Peggy can speak with. All of them run on this laptop."""
import os
import shutil

from .config import ROOT

# name: (engine, number in that engine, what it is like)
VOICES = {
    "Clay": ("supertonic", 1, "Bright and lively. Quick."),
    "Gold": ("supertonic", 0, "Clear and warm. Quick."),
    "Cotton": ("supertonic", 2, "Softer and expressive. Quick."),
    "Indigo": ("supertonic", 3, "Smooth and friendly. Quick."),
    "Amber": ("supertonic", 4, "Low and calm. Quick."),
    "Heart": ("kokoro", 3, "The most natural. Takes a moment longer."),
    "Bella": ("kokoro", 2, "Full and expressive. Takes a moment longer."),
    "Emma": ("kokoro", 21, "British. Takes a moment longer."),
    "Classic": ("piper", 0, "Her first voice."),
}
DEFAULT = "Clay"
THREADS = min(4, os.cpu_count() or 2)
# Where they come from, pinned, with the size in bytes.
SOURCES = {
    "supertonic": ("csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11",
                   "cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4", 145_000_000, ["*.onnx", "*.json", "*.bin", "LICENSE"]),
    "kokoro": ("csukuangfj/kokoro-multi-lang-v1_0", "f7b96bb6bef5c5da4d3aa4f4e0498fbbf62dc78b", 372_000_000,
               ["model.onnx", "voices.bin", "tokens.txt", "lexicon-*-en.txt", "espeak-ng-data/**", "LICENSE"]),
}
HELLO = "Hi, this is how I sound now. Do you like it?"


def folder(engine):
    return ROOT / "models" / "voices" / engine


def here(name):
    engine = VOICES[name][0]
    return engine == "piper" or (folder(engine) / "ready").exists()


def progress(name):
    engine, size = VOICES[name][0], 0
    for file in folder(engine).rglob("*"):
        try:
            size += file.stat().st_size
        except OSError:
            pass
    return min(99, size * 100 // SOURCES[engine][2])


def fetch(name):
    """Download a voice, once. It carries on where it stopped."""
    if here(name):
        return
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from huggingface_hub import snapshot_download

    engine = VOICES[name][0]
    source, version, _, files = SOURCES[engine]
    snapshot_download(source, revision=version, local_dir=folder(engine), allow_patterns=files)
    shutil.rmtree(folder(engine) / ".cache", ignore_errors=True)
    (folder(engine) / "ready").touch()


def load(so, name, piper):
    """Starts the engine for a voice: a function from text to (sound, rate)."""
    import numpy as np

    engine, number, _ = VOICES[name]
    at, model = folder(engine), so.OfflineTtsModelConfig
    if engine == "supertonic":
        parts = ("duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx",
                 "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin", "voice.bin")
        config = model(supertonic=so.OfflineTtsSupertonicModelConfig(*[str(at / p) for p in parts]), num_threads=THREADS)
    elif engine == "kokoro":
        accent = "gb" if name == "Emma" else "us"
        config = model(kokoro=so.OfflineTtsKokoroModelConfig(
            model=str(at / "model.onnx"), voices=str(at / "voices.bin"), tokens=str(at / "tokens.txt"),
            lexicon=str(at / f"lexicon-{accent}-en.txt"), data_dir=str(at / "espeak-ng-data")), num_threads=THREADS)
    else:
        config = model(vits=so.OfflineTtsVitsModelConfig(
            model=str(piper / "en_US-ljspeech-medium.onnx"), tokens=str(piper / "tokens.txt"),
            data_dir=str(piper / "espeak-ng-data")), num_threads=2)
    tts = so.OfflineTts(so.OfflineTtsConfig(model=config))

    def say(text):
        if engine == "supertonic":
            how = so.GenerationConfig()
            how.sid, how.speed, how.num_steps, how.extra = number, 1.05, 6, {"lang": "en"}
            made = tts.generate(text, how)
        else:
            made = tts.generate(text, sid=number, speed=1.05 if engine == "piper" else 1.0)
        sound = np.array(made.samples, dtype="float32")
        if engine != "piper" and len(sound):           # the same loudness for every voice
            loud = float(np.sqrt(np.mean(sound * sound))) or 1
            sound = sound * min(.085 / loud, .92 / (float(np.abs(sound).max()) or 1))
        return sound, made.sample_rate
    say("Hello.")                                      # the first time is slow
    return say
