# Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
"""Draws Peggy Cord: each letter is a cord, cut where it passes under another."""
import math
import sys
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
T, GAP = 104, 27
def A(cx, cy, rx, ry, a, b, e=2.18):
    n = max(4, int(abs(b - a) / 4)); out = []
    for i in range(n + 1):
        t = math.radians(a + (b - a) * i / n); c, s = math.cos(t), math.sin(t)
        out.append((cx + rx * math.copysign(abs(c) ** (2 / e), c), cy + ry * math.copysign(abs(s) ** (2 / e), s)))
    return out
def build(strokes, clip=None, dots=()):
    """Later strokes lie over earlier ones."""
    fat = [LineString(s).buffer(T / 2, cap_style="flat", join_style="round", quad_segs=12) for s in strokes]
    for i in range(len(fat)):
        for s in strokes[i + 1:]:
            fat[i] = fat[i].difference(LineString(s).buffer(T / 2 + GAP, cap_style="flat", quad_segs=12))
        parts = getattr(fat[i], "geoms", [fat[i]])
        fat[i] = unary_union([p for p in parts if p.area > 1900])
    g = unary_union(fat + [Point(x, y).buffer(r, quad_segs=14) for x, y, r in dots])
    return g.intersection(box(-900, clip[0], 2000, clip[1])) if clip else g
def ring(cx, cy, rx, ry, at=52, w=None):       # the end tucks under its own beginning
    d = math.degrees(GAP / ((rx + ry) / 2)) / 2
    return [A(cx, cy, rx, ry, at + d, at + 360 - d)]
X, C, D = 500, 700, 720
R, S, F = 42, 66, 16                 # side space beside a round, a stem, a slant
bowl = A(290, 250, 195, 208, 0, 368)
line = lambda *p: list(p)
G = {}
def g(ch, l, r, strokes, clip=None, dots=()): G[ch] = (build(strokes, clip, dots), l, r)
g("a", R, S, [bowl, line((485, 0), (485, X))])
g("b", S, R, [bowl, line((95, 0), (95, D))])
g("c", R, 24, [A(290, 250, 195, 208, 48, 312)])
g("d", R, S, [bowl, line((485, 0), (485, D))])
g("e", R, 30, [line((95 + T / 2 + GAP, 250), (485, 250)) + A(290, 250, 195, 208, 2, 314)])
g("f", 20, 10, [A(265, 540, 125, 128, 62, 180) + [(140, 0)], line((30, 448), (320, 448))])
g("g", R, S, [bowl, line((485, X), (485, -40)) + A(290, -40, 195, 168, 0, -142)])
g("h", S, S, [A(275, 288, 180, 170, 180, 0) + [(455, 0)], line((95, 0), (95, D))])
g("i", S, S, [line((95, 0), (95, X))], dots=[(95, 655, 66)])
g("j", 0, S, [line((95, X), (95, -70)) + A(-15, -70, 110, 138, 0, -88)], dots=[(95, 655, 66)])
g("k", S, F, [line((205, 270), (450, -50)), line((95, 175), (480, 560)), line((95, 0), (95, D))], (0, D))
g("l", S, 24, [line((95, D), (95, 160)) + A(210, 160, 115, 112, 180, 275)])
g("m", S, S, [A(545, 300, 150, 158, 180, 0) + [(695, 0)], A(245, 300, 150, 158, 180, 0) + [(395, 0)], line((95, 0), (95, X))])
g("n", S, S, [A(275, 288, 180, 170, 180, 0) + [(455, 0)], line((95, 0), (95, X))])
g("o", R, R, ring(290, 250, 195, 208))
g("p", S, R, [bowl, line((95, -220), (95, X))])
g("q", R, S, [bowl, line((485, -220), (485, X))])
g("r", S, 6, [A(265, 288, 170, 170, 180, 52), line((95, 0), (95, X))])
g("s", 34, 34, [A(235, 354, 140, 104, 28, 270) + A(235, 146, 150, 104, 90, -152)[1:]])
g("t", 20, 20, [line((150, 650), (150, 160)) + A(265, 160, 115, 112, 180, 285), line((30, 448), (330, 448))])
g("u", S, S, [line((95, X), (95, 212)) + A(275, 212, 180, 170, 180, 360), line((455, 0), (455, X))])
g("v", F, F, [line((35, 560), (270, -60)), line((470, 560), (235, -60))], (0, X))
g("w", F, F, [line((40, 560), (225, -60)), line((375, 560), (565, -60)), line((375, 560), (190, -60)), line((715, 560), (530, -60))], (0, X))
g("x", F, F, [line((40, 560), (450, -60)), line((450, 560), (40, -60))], (0, X))
g("y", F, F, [line((35, 560), (285, -60)), line((480, 560), (165, -280))], (-220, X))
g("z", 34, 34, [line((60, 0), (410, 500)), line((50, 448), (440, 448)), line((40, 52), (440, 52))], (0, X))
O = lambda a, b: A(375, 350, 278, 308, a, b)
g("A", F, F, [line((130, 205), (560, 205)), line((40, -50), (375, 760)), line((620, -50), (285, 760))], (0, C))
g("B", S, R, [line((95, 648), (290, 648)) + A(290, 506, 160, 142, 90, -90) + [(95, 364)], line((95, 364), (310, 364)) + A(310, 208, 185, 156, 90, -90) + [(95, 52)], line((95, 0), (95, C))])
G["B"] = (unary_union([build([line((95, 648), (290, 648)) + A(290, 506, 155, 142, 88, -90) + [(95, 364)], line((95, 0), (95, C))]), build([line((95, 364), (310, 364)) + A(310, 208, 185, 156, 88, -88) + [(95, 52)], line((95, 0), (95, C))])]), S, R)
g("C", R, 24, [O(46, 314)])
g("D", S, R, [line((95, 648), (260, 648)) + A(260, 350, 285, 298, 88, -88) + [(95, 52)], line((95, 0), (95, C))])
g("E", S, 30, [line((95, 648), (470, 648)), line((95, 350), (430, 350)), line((95, 52), (480, 52)), line((95, 0), (95, C))])
g("F", S, 14, [line((95, 648), (465, 648)), line((95, 335), (425, 335)), line((95, 0), (95, C))])
g("G", R, 44, [O(46, 358) + [(400, 340)]])
g("H", S, S, [line((95, 350), (555, 350)), line((95, 0), (95, C)), line((555, 0), (555, C))])
g("I", S, S, [line((95, 0), (95, C))])
g("J", 26, S, [line((400, C), (400, 215)) + A(230, 215, 170, 173, 0, -160)])
g("K", S, F, [line((210, 370), (540, -50)), line((95, 235), (580, 760)), line((95, 0), (95, C))], (0, C))
g("L", S, 20, [line((95, C), (95, 160)) + A(205, 160, 110, 108, 180, 270) + [(450, 52)]])
g("M", S, S, [line((95, 690), (395, 210)), line((695, 690), (395, 210), (380, 186)), line((95, 0), (95, C)), line((695, 0), (695, C))])
g("N", S, S, [line((95, 690), (565, 10)), line((95, 0), (95, C)), line((565, 0), (565, C))])
g("O", R, R, ring(375, 350, 278, 308))
g("P", S, R, [line((95, 648), (285, 648)) + A(285, 464, 190, 184, 88, -88) + [(95, 280)], line((95, 0), (95, C))])
g("Q", R, 20, [O(0, 368), line((400, 235), (690, -60))], (-12, C + 12))
g("R", S, F, [line((265, 280), (500, -60)), line((95, 648), (285, 648)) + A(285, 464, 190, 184, 88, -88) + [(95, 280)], line((95, 0), (95, C))], (0, C))
g("S", 36, 36, [A(285, 501, 190, 157, 26, 270) + A(285, 197, 205, 157, 90, -154, )[1:]])
g("T", 18, 18, [line((285, 0), (285, 648)), line((30, 648), (540, 648))])
g("U", S, S, [line((95, C), (95, 270)) + A(315, 270, 220, 228, 180, 360) + [(535, C)]])
g("V", F, F, [line((30, 760), (340, -60)), line((610, 760), (300, -60))], (0, C))
g("W", F, F, [line((40, 760), (275, -60)), line((475, 760), (710, -60)), line((475, 760), (240, -60)), line((910, 760), (675, -60))], (0, C))
g("X", F, F, [line((40, 760), (560, -60)), line((560, 760), (40, -60))], (0, C))
g("Y", F, F, [line((30, 760), (315, 300)), line((600, 760), (295, 268), (295, 0))], (0, C))
g("Z", 34, 34, [line((60, 0), (510, 700)), line((50, 648), (550, 648)), line((40, 52), (550, 52))], (0, C))
N = lambda a, b: A(290, 350, 205, 308, a, b)
g("0", R, R, ring(290, 350, 205, 308))
g("1", 40, S, [line((250, 0), (250, C)), ] and [line((90, 540), (250, 660)), line((250, 0), (250, C))])
g("2", 38, 34, [A(265, 490, 180, 168, 165, 0) + [(425, 400), (110, 20)], line((60, 52), (480, 52))], (0, 712))
g("3", 34, R, [A(255, 502, 165, 156, 150, -90) + [(200, 346)], A(260, 200, 195, 158, 78, -152)])
g("4", 26, 26, [line((370, 720), (70, 200)), line((55, 190), (530, 190)), line((390, 0), (390, 440))], (0, C))
g("5", 38, R, [line((430, 648), (120, 648), (105, 390)), A(265, 225, 205, 183, 125, -152)])
g("6", R, R, [A(290, 215, 200, 173, 0, 368), line((430, 720), (110, 290))], (-12, C))
g("7", 26, 20, [line((190, -40), (440, 660)), line((40, 648), (490, 648))], (0, C))
g("8", R, R, [A(280, 505, 160, 150, 0, 368), A(280, 205, 200, 163, 0, 368)])
g("9", R, R, [A(280, 485, 200, 173, 0, 368), line((140, -20), (460, 410))], (0, 712))
g(".", 50, 50, [], dots=[(60, 62, 66)])
g(",", 40, 44, [line((110, 120), (40, -110))])
g(":", 50, 50, [], dots=[(60, 62, 66), (60, 430, 66)])
g("!", 60, 60, [line((60, 220), (60, C))], dots=[(60, 62, 66)])
g("?", 26, 30, [A(235, 505, 175, 153, 160, -70) + [(225, 220)]], dots=[(225, 62, 66)])
g("'", 40, 40, [line((60, 720), (60, 500))])
g("\u2019", 40, 40, [line((110, 720), (45, 500))])
g("\u2018", 40, 40, [line((45, 720), (110, 500))])
g("\u201d", 40, 40, [line((110, 720), (45, 500)), line((275, 720), (210, 500))])
g("\u201c", 40, 40, [line((45, 720), (110, 500)), line((210, 720), (275, 500))])
g("-", 44, 44, [line((0, 250), (240, 250))])
def write(path):
    names, cmap, glyphs, adv = [".notdef", "space"], {32: "space", 160: "space"}, {}, {}
    pen = TTGlyphPen(None); glyphs[".notdef"] = pen.glyph(); glyphs["space"] = TTGlyphPen(None).glyph(); adv[".notdef"] = (500, 0); adv["space"] = (235, 0)
    for ch, (geo, l, r) in G.items():
        n = f"uni{ord(ch):04X}"; names.append(n); cmap[ord(ch)] = n
        x0, _, x1, _ = geo.bounds; pen = TTGlyphPen(None)
        for poly in getattr(geo.simplify(.8), "geoms", [geo.simplify(.8)]):
            for ring_, cw in [(poly.exterior, True)] + [(h, False) for h in poly.interiors]:
                pts = [(round(x - x0 + l), round(y)) for x, y in ring_.coords[:-1]]
                if ring_.is_ccw == cw: pts.reverse()
                pen.moveTo(pts[0]); [pen.lineTo(p) for p in pts[1:]]; pen.closePath()
        glyphs[n] = pen.glyph(); adv[n] = (round(x1 - x0 + l + r), l)
    fb = FontBuilder(1000, isTTF=True); fb.setupGlyphOrder(names); fb.setupCharacterMap(cmap); fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics(adv); fb.setupHorizontalHeader(ascent=800, descent=-270)
    fb.setupNameTable(dict(familyName="Peggy Cord", styleName="Regular", copyright="Drawn for Peggy, built by Omega (Andrew Osei-Wusu)"))
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-270, usWinAscent=800, usWinDescent=290, sxHeight=X, sCapHeight=C); fb.setupPost()
    u = lambda s: "[" + " ".join(f"uni{ord(c):04X}" for c in s) + "]"
    rules = [("TY", "aceodgqsu", -70), ("VW", "aceodgq", -34), ("TVWY", ".,", -80), ("L", "TVWYy\u2019", -60), ("A", "TVWYvy", -46), ("TVWY", "A", -46), ("rvwy", ".,", -60), ("r", "aceodgq", -14), ("P", "a.,", -30), ("K", "aceo", -20), ("k", "eo", -14)]
    addOpenTypeFeaturesFromString(fb.font, "feature kern {" + "".join(f"pos {u(a)} {u(b)} {v};\n" for a, b, v in rules) + "} kern;")
    fb.font.flavor = "woff2"; fb.save(path)
write(sys.argv[1])
