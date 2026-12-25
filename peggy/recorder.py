# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Records the whole screen to a video file. Nothing leaves the laptop."""
import re
import subprocess
import threading
import time
from collections import deque
from datetime import datetime

from .log import log
from .system import NO_WINDOW

GENTLY = NO_WINDOW | (0x4000 if NO_WINDOW else 0)      # below normal, so she stays quick while recording

LONGEST = 7200         # two hours, in case you forget


class Recorder:
    def __init__(self):
        self.running = self.file = None
        self.since = 0.0               # when it began, for the badge on the screen
        self.frames = 0                # pictures really taken so far
        self.trouble = deque(maxlen=6)
        self.lost = lambda: None       # called when it ends by itself

    @staticmethod
    def _tool():
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()

    @property
    def on(self):
        return bool(self.running and self.running.poll() is None and self.frames)

    def _microphone(self, tool):
        listed = subprocess.run([tool, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                                capture_output=True, timeout=15, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        names = re.findall(r'"([^"@]+)" \(audio\)', listed.stderr.decode("utf-8", "replace"))
        return next((n for n in names if "mic" in n.lower()), names[0] if names else None)

    @staticmethod
    def ways():
        """Two ways to see the screen. The second goes through the graphics card."""
        return [("gdi", ["-f", "gdigrab", "-framerate", "20", "-i", "desktop"], ""),
                ("card", ["-f", "lavfi", "-i", "ddagrab=framerate=20"], "hwdownload,format=bgra,")]

    def start(self, folder, voice=False):
        """True once pictures are really being taken. With voice, the microphone is in it too."""
        tool = self._tool()
        folder.mkdir(parents=True, exist_ok=True)
        self.file = folder / f"Screen {datetime.now():%Y-%m-%d %H-%M-%S}.mp4"
        name = self._microphone(tool) if voice else None
        sound = ["-f", "dshow", "-thread_queue_size", "512", "-i", f"audio={name}", "-c:a", "aac", "-b:a", "128k"] if name else []
        for way, screen, first in self.ways():
            order = [tool, "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-stats_period", "0.5",
                     "-y", "-thread_queue_size", "64", *screen, *sound,
                     "-vf", first + "crop=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "3",
                     "-crf", "25", "-pix_fmt", "yuv420p", "-t", str(LONGEST), str(self.file)]
            self.frames = 0
            self.trouble.clear()
            self.running = running = subprocess.Popen(order, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                      stderr=subprocess.PIPE, creationflags=GENTLY)
            threading.Thread(target=self._count, args=(running,), daemon=True).start()
            threading.Thread(target=self._listen, args=(running,), daemon=True).start()
            until = time.monotonic() + 8
            while time.monotonic() < until and running.poll() is None and not self.frames:
                time.sleep(0.1)
            if self.on:
                self.since = time.time()
                log.info("recording: started (%s), sound %s", way, bool(sound))
                return True
            self.running = None
            running.kill()
            time.sleep(0.2)
            log.error("recording: %s didn't work: %s", way, " | ".join(self.trouble)[-400:] or "no pictures came")
        self.file.unlink(missing_ok=True)
        return False

    def _count(self, running):
        for line in running.stdout:
            m = re.match(rb"frame=\s*(\d+)", line)
            if m and running is self.running:
                self.frames = int(m[1])
        if running is self.running and self.frames and time.time() - self.since < LONGEST - 5:
            log.error("recording: it ended by itself: %s", " | ".join(self.trouble)[-400:])
            self.lost()

    def _listen(self, running):
        for line in running.stderr:
            self.trouble.append(line.decode("utf-8", "replace").strip())

    def stop(self):
        """(the file, its length in seconds), or None when nothing was saved."""
        running, self.running = self.running, None
        if not running:
            return None
        try:
            if running.poll() is None:
                running.stdin.write(b"q")          # so the video is finished properly
                running.stdin.flush()
            running.wait(20)
        except (OSError, subprocess.TimeoutExpired):
            running.kill()
        size = self.file.stat().st_size if self.file.exists() else 0
        log.info("recording: stopped, %s pictures, %s KB", self.frames, size // 1024)
        return (self.file, int(time.time() - self.since)) if size > 1000 else None
