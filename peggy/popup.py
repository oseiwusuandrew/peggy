# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Peggy's pop-up. No window: her threads grow out of the bottom of the screen, plait into
her P, and come undone again when she has finished.

Runs as its own small process, kept ready so it appears at once. It reads what to show
from its input, one JSON line at a time, and writes back what is pressed.
"""
import json
import math
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication,
                           QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF)
from PySide6.QtWidgets import QApplication, QWidget

GOLD, COTTON, CLAY = QColor("#f0b429"), QColor("#f3ecdc"), QColor("#e2683c")
CLOTH, SHADE, CHALK = QColor("#20264f"), QColor("#181d40"), QColor("#bcc2e4")
THREADS = (GOLD, COTTON, CLAY)
WIDE, HIGH = 520, 280                     # the see-through area she can draw in
R, PX, TAIL, TURNS, STEPS = 42, 440, 1.75, 5.5, 220
CY = HIGH - R * TAIL                      # her tail ends exactly at the edge of the screen
WORDS = {"waking": "Waking up", "listening": "Listening", "thinking": "Thinking"}
FLOW = {"idle": -.1, "listening": -1, "thinking": -2.6, "speaking": 1}


def ease(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


class Spring:
    """Follows a target like something hung on a spring: it overshoots, then settles."""
    def __init__(self, at=0.0, pull=120.0, drag=8.0):
        self.at, self.target, self.speed, self.pull, self.drag = at, at, 0.0, pull, drag

    def step(self, dt):
        for _ in range(3):                 # small steps, or it would blow up on a slow moment
            self.speed += ((self.target - self.at) * self.pull - self.speed * self.drag) * dt / 3
            self.at += self.speed * dt / 3
        return self.at


def strand(box, big, small):
    """A shape cut like one strand of the plait: two round corners, two sharp ones."""
    path, l, t, r, b = QPainterPath(), box.left(), box.top(), box.right(), box.bottom()
    path.moveTo(l + big, t)
    path.lineTo(r - small, t)
    path.quadTo(r, t, r, t + small)
    path.lineTo(r, b - big)
    path.arcTo(QRectF(r - 2 * big, b - 2 * big, 2 * big, 2 * big), 0, -90)
    path.lineTo(l + small, b)
    path.quadTo(l, b, l, b - small)
    path.lineTo(l, t + big)
    path.arcTo(QRectF(l, t, 2 * big, 2 * big), 180, -90)
    path.closeSubpath()
    return path


class Lines(QObject):
    came = Signal(object)
    ended = Signal()

    def read(self):
        for line in sys.stdin:
            try:
                self.came.emit(json.loads(line))
            except ValueError:
                pass
        self.ended.emit()


class PopUp(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Peggy pop-up")
        self.setFixedSize(WIDE, HIGH)
        self.setMouseTracking(True)
        folder, names = Path(__file__).with_name("type"), []
        for file in ("cord.ttf", "andika.ttf"):
            found = QFontDatabase.applicationFontFamilies(
                QFontDatabase.addApplicationFont(str(folder / file)))
            names.append(found[0] if found else "Segoe UI")
        self.title, self.text = self._font(names[0], 20), self._font(names[1], 15)
        self.small, self.button = self._font(names[1], 12), self._font(names[0], 15)
        self.now = {"state": "idle", "level": 0, "you": "", "text": "", "question": None}
        self.wanted, self.open, self.talk = False, 0.0, 0.0       # open: 0 gone, 1 fully there
        self.flow = self.loud = self.run = self.lid = 0.0
        self.lean = Spring(0, 85, 5.2)               # how far her head is bent to one side
        self.curl = Spring(0, 150, 7)                # her head follows a little late
        self.tall = Spring(0, 190, 8.5)              # stretched (+) or squashed (-)
        self.broad, self.high = Spring(130, 210, 17), Spring(46, 210, 17)
        self.lift = Spring(0, 130, 9)                # the words bob after her head
        self.beat, self.mouse, self.before = 0.0, 0.0, ("", "")
        self.next_blink = self.last = time.monotonic()
        self.spots, self.over = {}, None
        self.timer = QTimer(self, timeout=self.step)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)

    @staticmethod
    def _font(family, pixels):
        font = QFont(family)
        font.setPixelSize(pixels)
        return font

    # ---- coming and going
    def tell(self, news):
        self.now.update(news)
        if "show" in news and news["show"] != self.wanted:
            self.wanted = news["show"]
            if self.wanted:
                self.place()
                self.show()
                self.raise_()
                self.last = time.monotonic()
                if self.open == 0:                   # she whips up and wobbles to rest
                    self.lean.at, self.lean.speed = -26, 190
                    self.tall.at, self.tall.speed = -.3, 2.6
                self.timer.start(16)               # 60 pictures a second

    def place(self):
        screen = QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.x() + area.width() - WIDE, area.y() + area.height() - HIGH)

    def step(self):
        now = time.monotonic()
        dt, self.last = min(.05, now - self.last), now
        self.open = min(1.0, self.open + dt / .8) if self.wanted else max(0.0, self.open - dt / .5)
        if not self.wanted and self.open == 0:
            self.timer.stop()
            self.hide()
            return
        state, level = self.now["state"], float(self.now["level"])
        self.flow += (FLOW.get(state, -.1) - self.flow) * min(1, dt * 5)
        self.loud += (level - self.loud) * min(1, dt * (18 if level > self.loud else 6))
        self.run += dt * self.flow * 3
        self.sway(state, now, dt)
        lively = self.open < 1 or state != "idle" or abs(self.lean.speed) > 4
        if self.timer.interval() != (16 if lively else 30):
            self.timer.setInterval(16 if lively else 30)
        if now > self.next_blink:
            self.lid, self.next_blink = 1.0, now + 2.2 + (now * 997 % 1) * 4
        self.lid = max(0.0, self.lid - dt * 6)
        self.update()

    def sway(self, state, now, dt):
        """What pushes the springs. Everything soft about her comes from here."""
        words = (state, self.now["text"][:12] or self.now["you"])
        if words != self.before:                     # a nudge whenever something changes
            self.lean.speed += {"listening": -130, "thinking": 150, "speaking": -115}.get(state, 80)
            self.tall.speed += 2.4 if state in ("listening", "speaking") else -1.9
            self.lift.speed -= 45
            self.before = words
        breath = math.sin(now * 1.7) * 3.6 + math.sin(now * .9 + 1) * 2.4
        toward = {"listening": -9, "thinking": 8, "speaking": -4}.get(state, 0)
        self.lean.target = toward + breath + self.mouse * 9 + self.loud * math.sin(now * 6.5) * 12
        self.tall.target = math.sin(now * 2.1) * .02 + self.loud * .11
        if not self.wanted:                          # she ducks as she leaves
            self.tall.target, self.lean.target = -.22, 14
        self.curl.target = -self.lean.speed * .075
        self.beat = now * (3 + 2 * (state == "thinking"))
        for spring in (self.lean, self.curl, self.tall, self.broad, self.high):
            spring.step(dt)
        self.lift.target = self.tall.at * -26 + self.curl.at * .25
        self.lift.step(dt)

    def bend(self, x, y):
        """Moves a point of the stiff drawing to where the cord has bent it."""
        top = R * (TAIL + 1.4)
        up = np.clip((HIGH - y) / top, 0, 1.2)       # 0 at the edge of the screen, 1 at her crown
        grow = np.clip(self.tall.at, -.35, .3)
        axis = PX - R * .4
        x = axis + (x - axis) * (1 - grow * .45 * up)
        ripple = self.curl.at * np.sin(up * math.pi * 1.15) * .8
        # A slow wave climbs the cord, stronger while she speaks.
        ripple = ripple + np.sin(up * 5 - self.beat) * up * (1.5 + 3.5 * self.loud)
        return (x + self.lean.at * up ** 1.6 + ripple,
                HIGH - (HIGH - y) * (1 + grow * .8) + abs(self.lean.at) * .05 * up)

    # ---- drawing
    def paintEvent(self, _):
        ink = QPainter(self)
        ink.setRenderHint(QPainter.RenderHint.Antialiasing)
        sewn = ease(self.open / .72)
        said = ease((self.open - .55) / .45)
        self.waves(ink, ease((self.open - .25) / .6))
        self.bubble(ink, said)
        self.plait(ink, sewn)

    def waves(self, ink, spread):
        """Three threads along the edge of the screen that move with the voice."""
        if spread <= 0:
            return
        busy = self.now["state"] in ("listening", "speaking")
        self.talk += ((1.0 if busy else .25) - self.talk) * .08
        reach, middle = WIDE * .5 * spread, WIDE * .5
        x = np.linspace(-1, 1, 80)
        lift = (3 + 24 * self.loud) * self.talk * np.cos(x * math.pi / 2) ** 2
        paths = []
        for i in range(3):
            y = HIGH - 3 - i * 3.4 - lift * (1 + np.sin(x * (6 + i) + self.run * 2.2 + i * 2.1)) / 1.3
            paths.append(QPolygonF([QPointF(middle + a * reach, b) for a, b in zip(x, y)]))
        for wide, back in ((5.6, True), (2.7, False)):
            for color, path in zip(THREADS, paths):
                fade = QLinearGradient(middle - reach, 0, middle + reach, 0)
                there, gone = QColor(CLOTH if back else color), QColor(CLOTH if back else color)
                gone.setAlpha(0)
                for where, shade in ((0, gone), (.45, there), (.9, there), (1, gone)):
                    fade.setColorAt(where, shade)
                ink.setPen(QPen(QBrush(fade), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                                Qt.PenJoinStyle.RoundJoin))
                ink.drawPolyline(path)

    def plait(self, ink, sewn):
        """The same mark as in her window and icon: a thread is cut where it passes under."""
        if sewn <= .01:
            return
        side, thick, shake = R * .295 * (1 + self.loud * .3), R * .223, R * .05 * self.loud
        stem = R * TAIL
        whole = stem + 2 * math.pi * R * .97
        t = np.arange(STEPS + 1) / STEPS
        d = t * whole
        angle, up = math.pi + (d - stem) / R, d < stem
        nx, ny = np.where(up, -1, np.cos(angle)), np.where(up, 0, np.sin(angle))
        x, y = PX + nx * R, np.where(up, CY + stem - d, CY + ny * R)
        lines, over = [], []
        for s in range(3):
            turn = TURNS * 2 * math.pi * t + s * 2 * math.pi / 3 + self.run + .5
            off = side * np.sin(turn) + shake * np.sin(t * 40 - self.run * 4)
            lines.append([QPointF(a, b) for a, b in zip(*self.bend(x + nx * off, y + ny * off))])
            over.append(np.sin(2 * turn) > 0)
        last = int(STEPS * sewn)
        middle = [QPointF(a, b) for a, b in zip(*self.bend(x, y))]

        def pen(color, wide, cap=Qt.PenCapStyle.FlatCap):
            ink.setPen(QPen(color, wide, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin))

        # Dark cloth behind her, so she reads on any wallpaper.
        pen(CLOTH, side * 2 + thick * 2.1, Qt.PenCapStyle.RoundCap)
        ink.drawPolyline(QPolygonF(middle[:last + 1]))
        face = ease((sewn - .8) / .2)
        if face > 0:
            ink.setPen(Qt.PenStyle.NoPen)
            ink.setBrush(CLOTH)
            ink.drawPolygon(QPolygonF(middle[int(STEPS * stem / whole):last + 1]))
            ink.setBrush(Qt.BrushStyle.NoBrush)
        runs = []
        for s in range(3):
            begin = 0
            for i in range(1, last + 1):
                if i == last or over[s][i] != over[s][begin]:
                    runs.append((bool(over[s][begin]), s, max(0, begin - 6), min(last, i + 1), begin))
                    begin = i
        runs.sort(key=lambda r: -r[4])

        def draw(part=1.0):
            for kind in (False, True):
                for top, s, a, b, begin in runs:
                    if top != kind or b - a < 2 or begin >= STEPS * part:
                        continue
                    pen(CLOTH, thick * 1.5)
                    ink.drawPolyline(QPolygonF(lines[s][a:b]))
                    pen(THREADS[s], thick)          # a little longer, or a seam shows
                    ink.drawPolyline(QPolygonF(lines[s][max(0, a - 2):min(last + 1, b + 2)]))

        draw()
        if sewn > .8:                     # the end of the loop passes behind the tail
            ink.save()
            joint = int(STEPS * (stem / whole + .035))
            wide, clip = side + thick * .75, QPainterPath()
            left = [QPointF(p.x() - wide, p.y()) for p in middle[:joint]]
            right = [QPointF(p.x() + wide, p.y()) for p in middle[:joint]]
            for edge in (left, right):          # whole pixels, or a line shows across her neck
                edge[-1].setY(round(edge[-1].y()))
            clip.addPolygon(QPolygonF([QPointF(left[0].x(), HIGH), *left, *right[::-1],
                                       QPointF(right[0].x(), HIGH)]))
            ink.setClipPath(clip)
            pen(CLOTH, side * 2 + thick)
            ink.drawPolyline(QPolygonF(middle[:joint + 2]))
            draw(.45)
            ink.restore()
        if face > .3:
            self.face(ink, face)

    def face(self, ink, there):
        state = self.now["state"]
        shut = max(1 - there, math.sin(min(1, self.lid) * math.pi))
        big = {"listening": 1.18, "thinking": .9}.get(state, 1)
        look = (R * .02, -R * .09) if state == "thinking" else (-R * .07, 0)       # towards her words
        look = (look[0] + self.lean.at * .1, look[1] - self.tall.at * R * .2)
        cx, cy = self.bend(np.float64(PX), np.float64(CY))
        gx, gy = cx + R * .03 + look[0], cy - R * .09 + look[1]
        ink.setPen(Qt.PenStyle.NoPen)
        ink.setBrush(COTTON)
        for s in (-1, 1):
            ink.drawEllipse(QPointF(gx + s * R * .21, gy), R * .065 * big,
                            max(R * .015, R * .105 * big * (1 - shut)))
        wide, my = R * (.1 if state == "thinking" else .2), gy + R * .27
        opened = min(1, self.loud * 1.5) if state == "speaking" else 0
        ink.setBrush(GOLD)
        if opened > .12:
            ink.drawEllipse(QPointF(gx, my), wide * .62, R * .03 + R * .11 * opened)
        else:
            ink.setBrush(Qt.BrushStyle.NoBrush)
            ink.setPen(QPen(GOLD, R * .05, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            mouth = QPainterPath(QPointF(gx - wide * .7, my))
            mouth.quadTo(gx, my + (0 if state == "thinking" else R * .09), gx + wide * .7, my)
            ink.drawPath(mouth)

    def bubble(self, ink, there):
        """What she heard, and what she says."""
        self.spots = {}
        if there <= 0:
            return
        n, wide = self.now, 286
        parts, question = [], n.get("question")       # (text, font, color, height)
        body = question or n["text"]
        if n["you"] and not question:
            parts.append((n["you"], self.small, CHALK, 1))
        if body:
            parts.append((body, self.text, COTTON, 6))
        else:
            parts.append((n.get("doing") or WORDS.get(n["state"], "Yes?"), self.title, COTTON, 1))
        flags, rows, high, broad = int(Qt.TextFlag.TextWordWrap), [], 0.0, 0.0
        for text, font, color, most in parts:
            size = QFontMetricsF(font)
            if most == 1:
                text = size.elidedText(text, Qt.TextElideMode.ElideRight, wide)
            box = size.boundingRect(QRectF(0, 0, wide, 4000), flags, text)
            while box.height() > size.lineSpacing() * most + 1 and len(text) > 20:
                text = text[: int(len(text) * .92)].rstrip(" ,.") + "\u2026"
                box = size.boundingRect(QRectF(0, 0, wide, 4000), flags, text)
            rows.append((text, font, color, high, box.height()))
            high += box.height() + 5
            broad = max(broad, box.width())
        high -= 5
        if question:
            high, broad = high + 48, max(broad, 196)
        working = n.get("working") and not question
        self.broad.target, self.high.target = broad + 36 + (48 if working else 0), high + 22
        if there < .15:
            self.broad.at, self.high.at = 60, 34
        w, h = max(40, self.broad.at), max(30, self.high.at)
        # Soft: it bobs after her head, and widens a little as it flattens.
        soft = max(-9, min(9, self.lift.at))
        right, bottom = PX - R * 1.62 + self.lean.at * .22, HIGH - 30 + soft
        left = right - (w + soft * .5) * there
        box = QRectF(left, bottom - h + soft * .35, right - left, h - soft * .35)
        ink.setPen(QPen(CLOTH, 6.5))
        ink.setBrush(CLOTH)
        ink.drawPath(strand(box, min(19, box.height() / 2 - 1, box.width() / 2 - 1), 5))
        ink.setPen(QPen(CLAY if n.get("live") else GOLD, 2))
        shape = strand(box, min(19, box.height() / 2 - 1, box.width() / 2 - 1), 5)
        ink.drawPath(shape)
        self.spots["window"] = box
        ink.save()
        ink.setClipPath(shape)
        ink.setOpacity(ease((there - .5) * 2))
        for text, font, color, top, tall in rows:
            ink.setFont(font)
            ink.setPen(color)
            ink.drawText(QRectF(right - w + 18, box.top() + 11 + top, wide + 2, tall + 4), flags, text)
        if working:                       # three threads taking turns: busy, not gone
            now = time.monotonic()
            for i, color in enumerate(THREADS):
                hop = max(0, math.sin(now * 6 - i * .9)) * 8
                ink.setPen(Qt.PenStyle.NoPen)
                ink.setBrush(color)
                ink.drawPath(strand(QRectF(right - 56 + i * 14, box.bottom() - 23 - hop, 10, 10 + hop * .3), 4, 1.5))
        ink.restore()
        if question and there > .9:
            x, y = right - w + 21, box.bottom() - 46
            for name, label, wide_ in (("yes", "Yes, go ahead", 122), ("no", "No", 54)):
                spot = QRectF(x, y, wide_, 32)
                self.spots[name] = spot
                hot = self.over == name
                main = name == "yes"
                ink.setPen(QPen(GOLD if main else COTTON, 2.4))
                ink.setBrush(GOLD if main else COTTON if hot else CLOTH)
                ink.drawPath(strand(spot, 12, 3))
                if main:
                    ink.setBrush(Qt.BrushStyle.NoBrush)
                    ink.setPen(QPen(GOLD, 1.6))
                    ink.drawPath(strand(spot.adjusted(-3.6, -3.6, 3.6, 3.6), 15, 5))
                ink.setPen(SHADE if main or hot else COTTON)
                ink.setFont(self.button)
                ink.drawText(spot.adjusted(0, 2, 0, 2), int(Qt.AlignmentFlag.AlignCenter), label)
                x += wide_ + 16

    # ---- pressing
    def spot(self, point):
        for name in ("yes", "no", "window"):
            if name in self.spots and self.spots[name].contains(point):
                return name
        x, y = self.bend(np.float64(PX), np.float64(CY))
        return "talk" if math.hypot(point.x() - x, point.y() - y) < R * 1.4 else None

    def mouseMoveEvent(self, event):
        self.over = self.spot(event.position())
        self.mouse = max(-1, min(1, (event.position().x() - PX) / 90))       # she leans to you
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.over else Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, _):
        self.mouse, self.over = 0.0, None

    def mousePressEvent(self, event):
        pressed = self.spot(event.position())
        self.tall.speed -= 4                         # squashed by the press, then springs back
        if pressed == "window" and self.now.get("question"):
            return                         # a near miss must not count as an answer
        if pressed:
            sys.stdout.write(json.dumps(pressed) + "\n")
            sys.stdout.flush()


class Badge(QWidget):
    """A small sign at the top right while she records the screen. Press it to stop."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Peggy pop-up")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.resize(238, 54)
        self.began, self.hot = 0, False
        self.font_ = QFont("Peggy Cord")
        self.font_.setPixelSize(18)
        self.timer = QTimer(self, interval=250, timeout=self.update)

    def tell(self, now):
        began = now.get("recording") or 0
        if bool(began) != bool(self.began):
            if began:
                area = QGuiApplication.primaryScreen().availableGeometry()
                self.move(area.right() - self.width() - 14, area.top() + 14)
                self.show()
                self.keep_out()
                self.timer.start()
            else:
                self.timer.stop()
                self.hide()
        self.began = began

    def keep_out(self):
        """You see it, the video doesn't."""
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), 0x11)

    def enterEvent(self, _):
        self.hot = True
        self.update()

    def leaveEvent(self, _):
        self.hot = False
        self.update()

    def mousePressEvent(self, _):
        sys.stdout.write('"stop recording"\n')
        sys.stdout.flush()

    def paintEvent(self, _):
        ink = QPainter(self)
        ink.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(4, 4, self.width() - 8, self.height() - 8)
        ink.setPen(QPen(CLOTH, 6))
        ink.setBrush(CLOTH)
        ink.drawPath(strand(box, 19, 5))
        ink.setPen(QPen(CLAY, 2))
        ink.drawPath(strand(box, 19, 5))
        passed = max(0, int(time.time() - self.began))
        ink.setPen(Qt.PenStyle.NoPen)
        ink.setBrush(CLAY)
        ink.setOpacity(1 if passed % 2 == 0 else .45)
        ink.drawPath(strand(QRectF(22, 20, 14, 14), 5, 2))
        ink.setOpacity(1)
        ink.setPen(COTTON)
        ink.setFont(self.font_)
        text = "Stop recording" if self.hot else f"Recording {passed // 60}:{passed % 60:02d}"
        ink.drawText(QRectF(48, 6, self.width() - 60, self.height() - 10), int(Qt.AlignmentFlag.AlignVCenter), text)


def main():
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    pop, lines = PopUp(), Lines()
    lines.came.connect(pop.tell)
    badge = Badge()
    lines.came.connect(badge.tell)
    lines.ended.connect(app.quit)
    threading.Thread(target=lines.read, daemon=True).start()
    sys.stdout.write('"ready"\n')
    sys.stdout.flush()
    app.exec()


if __name__ == "__main__":
    main()
