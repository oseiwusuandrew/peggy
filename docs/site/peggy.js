/* Peggy. Copyright (c) 2026 Andrew Osei-Wusu (Omega). All rights reserved.
   One plaited cord runs through the page. It starts as her P, weaves itself as you read,
   shakes when she speaks, can be plucked, and ties a knot at everything that went wrong. */
"use strict";
const $ = id => document.getElementById(id), all = q => [...document.querySelectorAll(q)];
const CLOTH = "#20264f", SHADE = "#181d40", COTTON = "#f3ecdc", GOLD = "#f0b429", CLAY = "#e2683c";
const NIGHT = [GOLD, COTTON, CLAY], DAY = [GOLD, SHADE, CLAY], TAU = Math.PI * 2;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t, ease = t => t * t * (3 - 2 * t);

/* ---------- her voice: real recordings, and how loud they are at this moment ---------- */
const speech = { level: 0, who: null, audio: null, ctx: null, meter: null, data: null, muted: false };
function speak(name, who) {
  hush();
  if (speech.muted) return Promise.resolve(false);
  const Ctx = window.AudioContext || window.webkitAudioContext;
  if (!speech.ctx && Ctx) { speech.ctx = new Ctx(); speech.meter = speech.ctx.createAnalyser(); speech.meter.fftSize = 512; speech.meter.connect(speech.ctx.destination); speech.data = new Uint8Array(512); }
  const audio = speech.audio = new Audio(`site/${name}.mp3`); speech.who = who;
  if (speech.ctx) { speech.ctx.resume(); speech.ctx.createMediaElementSource(audio).connect(speech.meter); }
  return new Promise(done => {
    const end = ok => { if (speech.audio === audio) { speech.audio = speech.who = null; } done(ok); };
    audio.onended = () => end(true); audio.onerror = audio.onpause = () => end(false); audio.play().catch(() => end(false));
  });
}
function hush() { const a = speech.audio; speech.audio = speech.who = null; if (a) a.pause(); }
function listen(dt) {
  let to = 0;
  if (speech.audio && speech.meter) { speech.meter.getByteTimeDomainData(speech.data); let sum = 0; for (const v of speech.data) sum += (v - 128) ** 2; to = clamp(Math.sqrt(sum / 512) / 24); }
  speech.level += (to - speech.level) * Math.min(1, dt * (to > speech.level ? 20 : 8));
}

/* ---------- her face ---------- */
let mouse = [-1e4, -1e4], moved = 0;
class Face {
  constructor() { this.look = [0, 0]; this.gaze = [0, 0]; this.next = 0; this.blink = 2000; this.lid = 0; }
  draw(ink, R, cx, cy, time, dt, mood, loud, at) {      // at: where she is in the window, so that she can look at the pointer
    const still = calm.matches;
    if (at && time - moved < 2500) this.look = [clamp((mouse[0] - at[0]) / 300, -1), clamp((mouse[1] - at[1]) / 260, -1)];
    else if (time > this.next) { this.look = Math.random() < .5 ? [0, 0] : [Math.random() * 1.6 - .8, Math.random() - .5]; this.next = time + 1800 + Math.random() * 3500; }
    if (time > this.blink) { this.lid = 1; this.blink = time + 2200 + Math.random() * 4200; }
    this.lid = Math.max(0, this.lid - dt * 6);
    const aim = mood === "thinking" ? [.5, -.95] : mood === "listening" ? [0, 0] : this.look;
    this.gaze = this.gaze.map((g, i) => g + (aim[i] - g) * Math.min(1, dt * 7));
    const shut = still ? 0 : Math.sin(Math.min(1, this.lid) * Math.PI), big = mood === "listening" ? 1.18 : mood === "thinking" ? .9 : 1;
    const w = R * .13 * big, h = Math.max(R * .022, R * .21 * big * (1 - shut));
    const gx = cx + R * .03 + (still ? 0 : this.gaze[0] * R * .1), gy = cy - R * .09 + (still ? 0 : this.gaze[1] * R * .08);
    ink.fillStyle = COTTON;
    for (const side of [-1, 1]) { ink.beginPath(); ink.ellipse(gx + side * R * .21, gy, w / 2, h / 2, 0, 0, 7); ink.fill(); }
    const open = mood === "speaking" ? Math.min(1, loud * 1.5) : 0, mw = R * (mood === "thinking" ? .1 : .2), my = gy + R * .27;
    ink.strokeStyle = ink.fillStyle = GOLD; ink.lineWidth = R * .045; ink.lineCap = "round"; ink.beginPath();
    if (open > .12) { ink.ellipse(gx, my, mw * .62, R * .03 + R * .11 * open, 0, 0, 7); ink.fill(); }
    else { ink.moveTo(gx - mw * .7, my); ink.quadraticCurveTo(gx, my + (mood === "thinking" ? 0 : R * .09), gx + mw * .7, my); ink.stroke(); }
  }
}

/* ---------- the plait. A path is a list of samples: x, y, normal, size, phase ---------- */
const SIDE = .295, THICK = .223;          // her proportions, as a part of the radius of the loop in her P
function finish(points) {                 // points: [x, y, size]. Works out normals and the turning of the threads
  let phase = 0;
  return points.map((p, i) => {
    const a = points[Math.max(0, i - 1)], b = points[Math.min(points.length - 1, i + 1)], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1;
    if (i) phase += Math.hypot(p[0] - a[0], p[1] - a[1]) / p[2] * 4.32;
    return { x: p[0], y: p[1], nx: -dy / l, ny: dx / l, R: p[2], phase };
  });
}
function taper(line, k) {                 // a thread that gets thinner on its way
  const l = [], r = [], out = new Path2D();
  line.forEach((p, i) => { const a = line[Math.max(0, i - 1)], b = line[Math.min(line.length - 1, i + 1)], dx = b[0] - a[0], dy = b[1] - a[1], w = p[2] * k / (Math.hypot(dx, dy) || 1); l.push([p[0] - dy * w, p[1] + dx * w]); r.push([p[0] + dy * w, p[1] - dx * w]); });
  l.concat(r.reverse()).forEach((p, i) => i ? out.lineTo(...p) : out.moveTo(...p)); out.closePath(); return out;
}
/* o: run, from, to (samples), colors, cloth, off(i, strand) sideways push, wide(i) how open the plait is */
function threads(ink, path, o) {
  const runs = [], from = Math.max(0, Math.floor(o.from)), to = Math.min(path.length - 1, Math.floor(o.to));
  const at = (i, s, a) => { const p = path[i]; let m = p.R * SIDE * (o.wide ? o.wide(i) : 1) * Math.sin(a); if (o.off) m = o.off(i, s, m); return [p.x + p.nx * m, p.y + p.ny * m, p.R]; };
  for (let s = 0; s < 3; s++) { let line = null, was;
    for (let i = from; i <= to; i++) {
      const a = path[i].phase + s * TAU / 3 + o.run, kind = i > o.free ? was ?? 0 : Math.sin(2 * a) > 0 ? 1 : 0, xy = at(i, s, a);
      if (kind !== was) { if (line) line.more = xy; const back = line ? line.slice(-Math.round(path[i].R * .045 + 1.5)) : []; line = back; runs.push({ kind, s, line, i, R: path[i].R }); was = kind; }
      line.push(xy);
    } }
  runs.sort((a, b) => b.i - a.i);         // a thread comes up from beneath the one before it
  ink.lineJoin = "round";
  for (const kind of [0, 1]) for (const r of runs) if (r.kind === kind && r.line.length > 1) {
    if (Math.abs(r.line[0][2] - r.line.at(-1)[2]) > .15) { ink.fillStyle = o.cloth; ink.fill(taper(r.line, THICK * .75)); if (r.line.more) r.line.push(r.line.more); ink.fillStyle = o.colors[r.s]; ink.fill(taper(r.line, THICK / 2)); continue; }
    ink.beginPath(); r.line.forEach((p, i) => i ? ink.lineTo(p[0], p[1]) : ink.moveTo(p[0], p[1]));
    ink.lineCap = "butt"; ink.strokeStyle = o.cloth; ink.lineWidth = r.R * THICK * 1.5; ink.stroke();
    if (r.line.more) ink.lineTo(r.line.more[0], r.line.more[1]);
    ink.lineCap = o.round && !r.line.more ? "round" : "butt"; ink.strokeStyle = o.colors[r.s]; ink.lineWidth = r.R * THICK; ink.stroke();
  }
}
/* Where the cord crosses itself, the later part is cleared and drawn again on top */
function over(ink, path, a, b, o) {
  a = Math.max(a, o.from); b = Math.min(b, o.to); if (b - a < 4) return;
  const band = (i0, i1, k) => { const l = [], r = [];
    for (let i = Math.max(0, i0); i <= Math.min(path.length - 1, i1); i++) { const p = path[i], w = p.R * k; l.push([p.x + p.nx * w, p.y + p.ny * w]); r.push([p.x - p.nx * w, p.y - p.ny * w]); }
    const shape = new Path2D(); l.concat(r.reverse()).forEach((p, i) => i ? shape.lineTo(...p) : shape.moveTo(...p)); shape.closePath(); return shape; };
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; const most = path[a | 0].R * .6 + 4;
  for (let i = Math.floor(a); i <= b; i++) { const p = path[i]; x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); }
  // Drawn aside first and laid down in one go, or a hairline shows at the edges
  const T = ink.getTransform(), k = T.a, X = Math.floor((x0 - most) * k + T.e), Y = Math.floor((y0 - most) * k + T.f), W = Math.ceil((x1 - x0 + 2 * most) * k) + 2, H = Math.ceil((y1 - y0 + 2 * most) * k) + 2;
  if (Y > ink.canvas.height || Y + H < 0) return;
  if (aside.width < W || aside.height < H) { aside.width = Math.max(aside.width, W); aside.height = Math.max(aside.height, H); }
  const pen = aside.getContext("2d"); pen.setTransform(1, 0, 0, 1, 0, 0); pen.clearRect(0, 0, W, H); pen.setTransform(k, 0, 0, k, T.e - X, T.f - Y);
  threads(pen, path, { ...o, from: Math.max(o.from, a - 20), to: Math.min(o.to, b + 20) });
  ink.save(); ink.clip(band(a, b, .56)); ink.setTransform(1, 0, 0, 1, 0, 0); ink.fillStyle = o.cloth;
  pen.globalCompositeOperation = "destination-over"; pen.fillStyle = o.cloth; pen.fill(band(a, b, .42)); pen.globalCompositeOperation = "source-over";
  ink.drawImage(aside, 0, 0, W, H, X, Y, W, H); ink.restore();
}
const aside = document.createElement("canvas");
const turnOf = R => { const n = Math.max(40, Math.round(R * 1.9)); return n; };
/* Her P: round the loop, then down the tail. Ends pointing straight down. */
function letter(cx, cy, R, tail) {
  const pts = [], n = turnOf(R), m = Math.max(20, Math.round(R * tail / 3));
  for (let i = 0; i <= n; i++) { const a = Math.PI + 1.82 * Math.PI * (1 - i / n); pts.push([cx + Math.cos(a) * R, cy + Math.sin(a) * R, R]); }
  for (let i = 1; i <= m; i++) pts.push([cx - R, cy + R * tail * i / m, R]);
  return { pts, cross: [n - Math.round(n * .1), n + Math.round(R * 1.45 / 3)] };
}
function fit(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(2, devicePixelRatio || 1), W = Math.round(w * dpr), H = Math.round(h * dpr);
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; canvas.path = null; }
  const ink = canvas.getContext("2d"); ink.setTransform(dpr, 0, 0, dpr, 0, 0); ink.clearRect(0, 0, w, h); return [ink, w, h];
}
const FLOW = { idle: .1, listening: 1, thinking: 2.6, speaking: -1 };
/* A whole small Peggy: the one in the pop-up and the one who sings */
class Small {
  constructor(canvas) { this.canvas = canvas; this.face = new Face(); this.mood = "idle"; this.sewn = this.goal = 1; this.run = .5; this.flow = 0; this.loud = 0; }
  draw(time, dt, level) {
    const [ink, w, h] = fit(this.canvas), c = this.canvas;
    this.sewn += clamp(this.goal - this.sewn, -dt * 2.4, dt * 1.7); if (calm.matches) this.sewn = this.goal;
    if (this.sewn < .01) return;
    if (!c.path) { const R = Math.min(w * .3, h / 3.65); c.R = R; c.cx = w / 2 + R * .06; c.cy = (h - R * 3.4) / 2 + R * 1.42;
      const l = letter(c.cx, c.cy, R, 1.9); c.cross = l.cross; c.path = finish(l.pts.reverse()); const n = l.pts.length - 1; c.cross = [n - l.cross[1], n - l.cross[0]]; }
    this.flow += (FLOW[this.mood] - this.flow) * Math.min(1, dt * 5); this.loud += (level - this.loud) * Math.min(1, dt * 14); if (!calm.matches) this.run -= dt * this.flow * 3;
    const R = c.R, o = { run: this.run, from: 0, to: (c.path.length - 1) * ease(this.sewn), colors: NIGHT, cloth: CLOTH, wide: () => 1 + this.loud * .3, off: (i, s, m) => m + R * .05 * this.loud * Math.sin(i * .16 - time / 60) };
    threads(ink, c.path, o); over(ink, c.path, c.cross[0], c.cross[1], o);
    ink.clearRect(0, c.cy + R * 1.82, w, h);            // cut the ends level
    if (this.sewn > .9) { const b = c.getBoundingClientRect(); this.face.draw(ink, R, c.cx, c.cy, time, dt, this.mood, this.loud, [b.left + c.cx, b.top + c.cy]); }
  }
}

/* ---------- the long cord ---------- */
const cord = { canvas: $("cord"), ink: $("cord").getContext("2d"), path: [], crossings: [], head: 0, speed: 0, run: .5, flow: 0, top: 0, tall: 0, u: null, v: null, face: new Face(), awake: 0, mood: "idle", stir: 0 };
const pageY = el => { let y = 0; for (; el; el = el.offsetParent) y += el.offsetTop; return y; };
const pageX = el => { let x = 0; for (; el; el = el.offsetParent) x += el.offsetLeft; return x; };
function lay() {
  const w = document.documentElement.clientWidth, small = w <= 860, box = document.querySelector(".face"), bx = pageX(box), by = pageY(box), bw = box.offsetWidth, bh = box.offsetHeight;
  const R = Math.min(bw * (small ? .25 : .31), bh * (small ? .27 : .25), 190), r = small ? 17 : clamp(w * .021, 24, 34);
  const cx = small ? bx + bw / 2 : bx + bw * .54, cy = by + (small ? R * 1.6 : Math.max(R * 1.4, bh * .4));
  const pts = [], P = letter(cx, cy, R, 1.05); pts.push(...P.pts); cord.crossings = [P.cross]; Object.assign(cord, { cx, cy, R, r });
  const tap = $("tap").style; tap.left = cx - bx - R * 1.3 + "px"; tap.top = cy - by - R * 1.3 + "px"; tap.width = tap.height = R * 2.6 + "px";
  const pegs = all(".peg:not([data-mark])").map(el => ({ x: pageX(el), y: pageY(el), loop: "loop" in el.dataset })).sort((a, b) => a.y - b.y);
  let [x, y] = pts.at(-1); const began = y;
  const size = y => mix(R, r, ease(clamp((y - began) / (R * 1.9))));
  const bend = (x1, y1) => {                             // leaves and arrives straight up and down
    const h = y1 - y, n = Math.max(2, Math.round(Math.hypot(x1 - x, h) * 1.15 / 4)), k = x1 === x ? .33 : .52, x0 = x, y0 = y;
    for (let i = 1; i <= n; i++) { const t = i / n, q = 1 - t, py = q ** 3 * y0 + 3 * q * q * t * (y0 + h * k) + 3 * q * t * t * (y1 - h * k) + t ** 3 * y1;
      pts.push([(q ** 3 + 3 * q * q * t) * x0 + (3 * q * t * t + t ** 3) * x1, py, size(py)]); }
    x = x1; y = y1; };
  let turn = 1;
  for (const p of pegs) {
    if (!p.loop) { bend(p.x, p.y); continue; }
    const k = r * 1.2, fall = k * 1.15, start = p.y - fall / 2; bend(p.x, start);      // the cord goes once round and over itself: a knot
    const first = pts.length, n = Math.round(k * 7 / 3.6), dir = small ? 1 : turn; turn = -turn;
    for (let i = 1; i <= n; i++) { const t = i / n, a = TAU * t; pts.push([p.x + dir * k * (1 - Math.cos(a)), start + k * Math.sin(a) + fall * t, r]); }
    x = p.x; y = pts.at(-1)[1]; cord.crossings.push([first + Math.round(n * .76), first + n + 5]);
  }
  cord.path = finish(pts); cord.u = new Float32Array(cord.path.length); cord.v = new Float32Array(cord.path.length);
  let low = 0; cord.low = cord.path.map(p => low = Math.max(low, p.y));       // how far down the page each sample has reached
  cord.end = cord.path.length - 1; cord.canvas.style.width = w + "px"; cord.wide = w; cord.top = -1e6;
  const day = $("day"), s = getComputedStyle(day), t = parseFloat(s.borderTopLeftRadius), q = parseFloat(s.borderTopRightRadius), dy = pageY(day);
  cord.day = { y: dy, h: day.offsetHeight, shape: new Path2D() }; cord.day.shape.roundRect(0, dy, w, day.offsetHeight, [t, q, t, q]);
}
const find = y => { let a = 0, b = cord.low.length - 1; while (a < b) { const m = (a + b) >> 1; cord.low[m] < y ? a = m + 1 : b = m; } return a; };
let lastScroll = 0;
function weave(time, dt) {
  const vh = innerHeight, sy = scrollY, dpr = Math.min(2, devicePixelRatio || 1), c = cord, full = document.documentElement.scrollHeight;
  // The canvas is longer than the window and stays where it is on the page, so the cord never trails behind a scroll
  if (sy < c.top + 60 && c.top > 0 || sy + vh > c.top + c.tall - 60 || c.top < 0) {
    c.tall = Math.min(full, Math.round(vh * 1.9)); c.top = clamp(Math.round(sy - vh * .45), 0, Math.max(0, full - c.tall));
    const W = Math.round(c.wide * dpr), H = Math.round(c.tall * dpr); if (c.canvas.width !== W || c.canvas.height !== H) { c.canvas.width = W; c.canvas.height = H; c.canvas.style.height = c.tall + "px"; }
    c.canvas.style.top = c.top + "px";
  }
  // The head of the weave keeps up with your reading
  const bottom = sy + vh >= full - 4, goal = bottom ? c.end : Math.max(find(sy + vh * mix(1.06, .8, clamp(sy / vh / .6))), c.crossings[0][1] + 20);
  if (calm.matches) c.head = goal;
  else { const far = goal - c.head; c.speed += (far * 26 - c.speed * 9.5) * dt; c.head = clamp(c.head + c.speed * dt, 0, c.end); if (c.head === c.end || c.head === 0) c.speed = 0; }
  const speaking = speech.who === "hero", pace = clamp((sy - lastScroll) / 90, -1, 1); lastScroll = sy;
  c.mood = speaking ? "speaking" : "idle"; c.loud = speaking ? speech.level : (c.loud || 0) * .9;
  c.flow += (FLOW[c.mood] - c.flow) * Math.min(1, dt * 5); if (!calm.matches) c.run -= dt * c.flow * 3 + pace * .12;
  // Plucks travel along the cord and die away
  const a = Math.max(0, find(c.top - 40) - 10), b = Math.min(c.end, Math.ceil(c.head), find(c.top + c.tall + 40) + 10);
  if (c.stir > .02) { let most = 0; const u = c.u, v = c.v;
    for (let k = 0; k < 3; k++) { for (let i = Math.max(1, a); i < b; i++) v[i] = (v[i] + (u[i - 1] + u[i + 1] - 2 * u[i]) * .42 - u[i] * .004) * .985; for (let i = Math.max(1, a); i < b; i++) { u[i] += v[i]; } }
    for (let i = a; i < b; i++) most = Math.max(most, Math.abs(u[i]), Math.abs(v[i]) * 3); c.stir = most; if (most <= .02) { u.fill(0); v.fill(0); } }
  const loose = 30, tip = c.head, done = tip >= c.end - 2, sway = calm.matches ? 0 : 1;
  const o = { run: c.run, from: a, to: b, round: true, free: done ? 1e9 : tip - loose * .8, wide: i => 1 + (i < 420 ? c.loud * .3 : 0),
    off: (i, s, m) => { const p = c.path[i]; if (!done && i > tip - loose) { const d = (i - tip + loose) / loose, order = s - 1;
        m = mix(m, order * p.R * (.3 + .42 * d) + sway * d * p.R * .16 * Math.sin(time / 520 + s * 2.1), ease(d)); }
      if (c.loud > .01) m += p.R * .07 * c.loud * Math.sin(i * .13 - time / 55); return m + c.u[i]; } };
  const ink = c.ink; ink.setTransform(1, 0, 0, 1, 0, 0); ink.clearRect(0, 0, c.canvas.width, c.canvas.height); ink.setTransform(dpr, 0, 0, dpr, 0, -c.top * dpr);
  const paint = look => { const q = { ...o, ...look }; threads(ink, c.path, q); for (const [s, e] of c.crossings) if (e > a && s < b) over(ink, c.path, s, e, q); };
  const { y: dy, h: dh, shape } = c.day, dayIn = dy < c.top + c.tall && dy + dh > c.top;
  if (dayIn) { ink.save(); const out = new Path2D(); out.rect(0, c.top - 9, c.wide, c.tall + 18); out.addPath(shape); ink.clip(out, "evenodd"); paint({ colors: NIGHT, cloth: CLOTH }); ink.restore(); ink.save(); ink.clip(shape); paint({ colors: DAY, cloth: COTTON }); ink.restore(); }
  else paint({ colors: NIGHT, cloth: CLOTH });
  if (sy < c.cy + c.R * 2 && c.head > c.crossings[0][0]) c.face.draw(ink, c.R, c.cx, c.cy, time, dt, c.mood, c.loud, [c.cx, c.cy - sy]);
}
function pluck(e) {
  const x = e.pageX, y = e.pageY, px = mouse[0], py = mouse[1] + scrollY; mouse = [e.clientX, e.clientY]; moved = performance.now();
  if (calm.matches || !cord.path.length || e.pointerType === "touch" && e.type === "pointermove") return;
  const from = Math.max(0, find(Math.min(y, py) - 60) - 200), to = Math.min(cord.head, find(Math.max(y, py) + 60) + 200);
  let best = 1e9, hit = -1; const mx = (x + px) / 2, my = (y + py) / 2, reach = Math.max(20, Math.hypot(x - px, y - py) / 2 + 8);
  for (let i = Math.floor(from); i < to; i += 2) { const p = cord.path[i], d = Math.hypot(p.x - mx, p.y - my) - p.R * .3; if (d < best) { best = d; hit = i; } }
  if (hit < 0 || best > reach) return;
  const p = cord.path[hit], push = e.type === "pointerdown" ? p.R * .55 : clamp((x - px) * p.nx + (y - py) * p.ny, -p.R, p.R) * .5;
  for (let k = -26; k <= 26; k++) { const i = hit + k; if (i > 0 && i < cord.end) cord.v[i] += push * .16 * (1 + Math.cos(Math.PI * k / 26)) / 2; }
  cord.stir = Math.max(cord.stir, 1);
}
addEventListener("pointermove", pluck, { passive: true }); addEventListener("pointerdown", pluck, { passive: true });

/* ---------- say hello ---------- */
const hello = () => { if (speech.muted) mute(false); speech.who === "hero" ? hush() : speak("hello", "hero"); };
$("hear").onclick = $("tap").onclick = hello;

/* ---------- call her ---------- */
const pop = new Small($("pop")); pop.sewn = pop.goal = 0; let turn = 0, waiting = null, locked = true;
const wait = ms => new Promise(r => setTimeout(r, ms));
const screen_ = $("screen"), bubble = $("bubble"), toast = $("toast");
function bub(small, text, ask) { bubble.children[0].textContent = small; bubble.children[1].textContent = text; bubble.children[2].hidden = !ask; bubble.classList.add("on"); }
const why = t => $("why").textContent = t;
function dismiss() { pop.goal = 0; pop.mood = "idle"; bubble.classList.remove("on"); toast.classList.remove("on"); }
function lit(on) { screen_.dataset.lit = on ? "yes" : "no"; }
const JOBS = {
  maker: { words: "Hey Peggy, who made you?", free: true, says: "Andrew Osei-Wusu did. He missed Cortana.", clip: "maker" },
  file: { words: "Peggy, open my thesis", says: "Opening your thesis.", clip: "thesis", why: "She looked through your folders for the name you said." },
  install: { words: "Install WhatsApp, Peggy", says: "Installing WhatsApp now. Carry on, I'll tell you when it's ready.", clip: "install", ask: "Install WhatsApp from the Microsoft Store?", why: "She asks before she installs, sends, calls, pays or deletes. The AI can't say yes for you." },
};
async function voice(clip, text) { pop.mood = "speaking"; if (!await speak(clip, "pop")) await wait(Math.max(1500, text.length * 48)); }
async function call(id) {
  const mine = ++turn, on = () => mine === turn, job = JOBS[id]; hush(); dismiss();
  all(".try").forEach(b => b.setAttribute("aria-pressed", b.dataset.say === id));
  if (id === "about") { why("She heard her name, but you were talking about her, not to her. So she stays quiet."); return; }
  if (locked) {
    why("Listening…"); await wait(650); if (!on()) return; lit(true); await wait(420); if (!on()) return;
    const text = job.free ? job.says : "Your laptop is locked. Unlock it, and I'll do that.";
    toast.children[1].textContent = text; toast.classList.add("on"); if (!job.free) waiting = id;
    why(job.free ? "The screen lit up and she answered. You didn't touch the laptop." : "She won't open or change anything while it's locked. Unlock it and watch.");
    await voice(job.free ? job.clip : "locked", text); if (!on()) return; await wait(job.free ? 1800 : 6000); if (!on()) return; toast.classList.remove("on"); await wait(900); if (on() && locked) { lit(false); } return;
  }
  run(id, mine);
}
async function run(id, mine) {
  const on = () => mine === turn, job = JOBS[id]; pop.goal = 1; pop.mood = "listening"; why("The cords grow out of the corner while you're still talking.");
  await wait(520); if (!on()) return; bub("You said", job.words); await wait(1250); if (!on()) return; pop.mood = "thinking"; await wait(750); if (!on()) return;
  if (job.ask) {
    bub("Peggy", job.ask, true); why(job.why); voice("ask", job.ask).then(() => { if (on() && !$("bubble").children[2].hidden) pop.mood = "listening"; });
    const yes = await new Promise(r => { $("yes").onclick = () => r(true); $("no").onclick = () => r(false); }); if (!on()) return; hush();
    if (!yes) { bub("Peggy", "Okay, I won't."); await voice("okay", "Okay, I won't."); if (!on()) return; await wait(1100); if (on()) { dismiss(); why("Nothing was installed."); } return; }
  }
  bub("Peggy", job.says); why(job.why || "She knows who built her."); await voice(job.clip, job.says); if (!on()) return; pop.mood = "idle"; await wait(1700); if (on()) dismiss();
}
all(".try").forEach(b => b.onclick = () => call(b.dataset.say));
$("lock").onclick = () => {
  locked = !locked; const mine = ++turn; hush(); dismiss(); screen_.dataset.lock = locked ? "yes" : "no"; lit(!locked); $("lock").textContent = locked ? "Unlock the laptop" : "Lock the laptop";
  all(".try").forEach(b => b.setAttribute("aria-pressed", "false"));
  if (!locked && waiting) { const id = waiting; waiting = null; why("Welcome back. She remembered what you asked."); wait(900).then(() => mine === turn && run(id, mine)); }
  else { waiting = null; why(locked ? "The laptop is locked and the screen is off." : "Unlocked. Now her pop-up can appear."); }
};
function mute(on) { speech.muted = on; if (on) hush(); $("mute").textContent = on ? "Turn her sound on" : "Turn her sound off"; }
$("mute").onclick = () => mute(!speech.muted);
function clock() { const d = new Date(); $("clock").textContent = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false }); $("date").textContent = d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }); }
clock(); setInterval(clock, 10000);

/* ---------- how sure she is: six real hearings of the same sentence ---------- */
const HEARD = [["Install beach buggy racing from the store.", 98], ["Install beach buggy racing from the store.", 96], ["Install beach buggy racing from the store.", 93],
  ["Install these buggy racing on the door.", 84], ["Install these bugs now for me.", 59], ["I don't know what you're going to have to do.", 48]];
let noise = 0, noisy = 0, step = -1;
function hearing() {
  noise = +$("noise").value; const k = Math.round(noise); if (k === step) return; step = k; const [text, sure] = HEARD[k];
  $("heard").textContent = text; $("score").textContent = sure + "%"; document.querySelector(".rule").style.setProperty("--at", sure / 100);
  const box = $("answer"); box.style.setProperty("--tone", sure < 55 ? CLAY : sure < 76 ? COTTON : GOLD);
  box.textContent = sure < 55 ? "“Sorry, I didn't catch that. Say it again?”" : sure < 76 ? "“Did you say, install these bugs now for me?”" : k === 3 ? "Sure enough to try, and wrong. Installing still needs your yes, so nothing happens." : "She gets on with it.";
}
$("noise").oninput = hearing; hearing();
let frayRun = 0;
function fray(time, dt) {
  const [ink, w, h] = fit($("fray")), c = $("fray"); noisy += (noise / 5 - noisy) * Math.min(1, dt * 6); if (!calm.matches) frayRun -= dt * (1.2 + noisy * 3);
  if (!c.path) { const R = Math.min(h * .27, 46), pts = []; for (let x = -30; x <= w + 30; x += 4) pts.push([x, h / 2 + Math.sin(x / w * TAU) * h * .07, R]); c.path = finish(pts); }
  const R = c.path[0].R, n = noisy ** 1.35, t = calm.matches ? 0 : time / 1000, seeds = [[1.7, 3.1], [2.3, 4.7], [1.1, 5.9]];
  threads(ink, c.path, { run: frayRun, from: 0, to: c.path.length, colors: NIGHT, cloth: CLOTH, wide: () => 1 + n * .5,
    off: (i, s, m) => { const env = ease(clamp(i / c.path.length * 1.5)), [a, b] = seeds[s]; return m + n * env * R * 1.25 * (Math.sin(i * .07 * a + t * 5 * a) * .5 + Math.sin(i * .19 * b * .4 - t * 9 + s) * .35 + Math.sin(i * .41 + t * 17 * a) * .22); } });
}

/* ---------- voices ---------- */
const singer = new Small($("singer")), names = document.querySelector(".names");
for (const [name, like] of [["Clay", "Bright and lively"], ["Gold", "Clear and warm"], ["Cotton", "Soft, expressive"], ["Indigo", "Smooth, friendly"], ["Amber", "Low and calm"], ["Heart", "The most natural"], ["Bella", "Rich. Andrew's pick"], ["Emma", "British"], ["Classic", "Her flat first voice"]]) {
  const b = document.createElement("button"), big = document.createElement("b"), small = document.createElement("small"); b.type = "button"; b.setAttribute("aria-pressed", "false"); big.textContent = name; small.textContent = like; b.append(big, small); names.append(b);
  b.onclick = async () => { const on = b.getAttribute("aria-pressed") === "true"; [...names.children].forEach(x => x.setAttribute("aria-pressed", "false")); if (on) { hush(); return; }
    if (speech.muted) mute(false); b.setAttribute("aria-pressed", "true"); await speak(name.toLowerCase(), "singer"); if (speech.who !== "singer" || !speech.audio) b.setAttribute("aria-pressed", "false"); };
}

/* ---------- what stays, what goes ---------- */
const THINGS = [["Listening for her name", ""], ["Your voice", "live"], ["The words you say to her", "on live"], ["What you asked her to remember", "on live"], ["Buttons in a window she works in", "on live"], ["Names of your files", ""], ["Notes and reminders", ""], ["Phone notifications", ""], ["Phone numbers you type", ""]];
const NOTES = { off: "Slower and less clever, but nothing goes to Google. If you ask for the weather, your town's name goes to Open-Meteo.", on: "Your words go, your voice doesn't. This needs your own free Gemini key.", live: "The most natural way to talk to her and the least private, so it's off until you switch it on. File names and notes are still read out by her own voice, on the laptop." };
const things = THINGS.map(([text, away]) => { const li = document.createElement("li"); li.textContent = text; $("stay").append(li); return { li, away: away.split(" ") }; });
let ties = [];
function sort(mode, quick) {
  all(".modes button").forEach(b => { const on = b.dataset.mode === mode; b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; }); $("modeNote").textContent = NOTES[mode];
  const before = things.map(t => t.li.getBoundingClientRect());
  things.forEach(t => (t.away.includes(mode) ? $("gone") : $("stay")).append(t.li));
  things.forEach((t, i) => { const a = before[i], b = t.li.getBoundingClientRect(), dx = a.left - b.left, dy = a.top - b.top; if (quick || calm.matches || Math.hypot(dx, dy) < 1) return;
    const bend = Math.abs(dx) > 120 ? -46 : 0; t.li.animate([{ transform: `translate(${dx}px,${dy}px)` }, { transform: `translate(${dx / 2}px,${dy / 2 + bend}px) rotate(${bend ? Math.sign(dx) * 5 : 0}deg)`, offset: .5 }, { transform: "none" }], { duration: bend ? 720 : 480, easing: "cubic-bezier(.3,.7,.2,1)", delay: bend ? i * 45 : 0, fill: "backwards" }); });
  if (!$("gone").children.length) { const li = document.createElement("li"); li.className = "none"; li.textContent = "Nothing"; $("gone").append(li); } else $("gone").querySelector(".none")?.remove();
}
function tie() {                       // each thing that leaves is still on a thread
  const svg = $("threads"), box = svg.getBoundingClientRect(), home = document.querySelector(".home").getBoundingClientRect(), away = document.querySelector(".away").getBoundingClientRect(), side = home.right < away.left;
  const out = [...$("gone").querySelectorAll("li:not(.none)")]; while (svg.children.length < out.length) svg.append(document.createElementNS("http://www.w3.org/2000/svg", "path")); while (svg.children.length > out.length) svg.lastChild.remove();
  out.forEach((li, i) => { const b = li.getBoundingClientRect(), sag = 26 + 10 * Math.sin(performance.now() / 900 + i) * !calm.matches; let d;
    if (side) { const x0 = home.right - box.left, y0 = home.top - box.top + home.height * (i + 1) / (out.length + 1), x1 = Math.max(x0 + 1, b.left - box.left), y1 = b.top - box.top + b.height / 2; d = `M${x0} ${y0}C${mix(x0, x1, .4)} ${y0 + sag} ${mix(x0, x1, .6)} ${y1 + sag} ${x1} ${y1}`; }
    else { const x0 = home.left - box.left + home.width * (i + 1) / (out.length + 1), y0 = home.bottom - box.top, x1 = away.left - box.left + away.width * (i + 1.4) / (out.length + 2), y1 = Math.max(y0 + 1, away.top - box.top); d = `M${x0} ${y0}C${x0 + sag / 2} ${mix(y0, y1, .5)} ${x1 - sag / 2} ${mix(y0, y1, .5)} ${x1} ${y1}`; }
    svg.children[i].setAttribute("d", d); });
}
all(".modes button").forEach((b, i, set) => { b.onclick = () => sort(b.dataset.mode); b.onkeydown = e => { const go = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]; if (!go) return; e.preventDefault(); const n = set[(i + go + set.length) % set.length]; n.focus(); sort(n.dataset.mode); }; });
sort("on", true);

/* ---------- one clock for everything. Only what is on the screen is drawn ---------- */
const seen = new Set(), eye = new IntersectionObserver(es => es.forEach(e => e.isIntersecting ? seen.add(e.target.id) : seen.delete(e.target.id)), { rootMargin: "80px" });
["pop", "fray", "singer", "threads"].forEach(id => eye.observe($(id)));
let last = 0;
function frame(time) {
  requestAnimationFrame(frame); const dt = Math.min(.04, (time - last) / 1000 || 0); last = time; listen(dt); weave(time, dt);
  if (seen.has("pop")) pop.draw(time, dt, pop.mood !== "speaking" ? 0 : speech.who === "pop" ? speech.level : .3 + .3 * Math.sin(time / 70) * Math.sin(time / 190));
  if (seen.has("fray")) fray(time, dt);
  if (seen.has("singer")) { singer.mood = speech.who === "singer" ? "speaking" : "idle"; singer.draw(time, dt, speech.who === "singer" ? speech.level : 0); }
  if (seen.has("threads")) tie();
}
let laid = 0; const again = () => { clearTimeout(laid); laid = setTimeout(lay, 60); };
document.fonts.ready.then(() => { lay(); requestAnimationFrame(frame); new ResizeObserver(again).observe(document.body); addEventListener("resize", again); });
