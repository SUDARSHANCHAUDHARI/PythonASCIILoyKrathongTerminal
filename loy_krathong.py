#!/usr/bin/env python3
"""ASCII Loy Krathong for the terminal (truecolor, no dependencies).

Run:       python3 loy_krathong.py [--flower lotus|jasmine|marigold|orchid]
Snapshot:  python3 loy_krathong.py --at 12 [--flower NAME]   (one plain-text frame)

Keys:  1-4 flowers · T float my own · L lantern · F fireworks · Space pause · R restart · Q/Esc quit
       Float my own: C coin · O lock of hair · Enter next step · hold Space (or the mouse) to wish ·
       an arrow key or a click to let it go
Mouse: click the river to float a krathong there.
Tip:   shrink the terminal font (Cmd -) for more detail; the river scales to fit.

The simulation is a line-for-line port of the SIM-START ... SIM-END block in the three.js page
(ThreeJSASCIILoyKrathong/index.html). Keep the two in step. The view is WORLD_H units tall with y up from the
bottom edge; x runs across and the layout scales with the view's width.
"""
import argparse
import math
import os
import re
import select
import shutil
import sys
import time

try:
    import termios
    import tty
except ImportError:  # non-POSIX: run without keyboard or mouse controls
    termios = tty = None

# ---------- simulation (port of the page's SIM block) ----------
TAU = math.tau
WORLD_H = 60
WATER_TOP, BANK_Y = 34, 35.4     # the far bank's waterline, and the ground the chedis stand on
FLOWERS = ["lotus", "jasmine", "marigold", "orchid"]
PETALS = [((1.0, 0.46, 0.64), (1.0, 0.84, 0.9)), ((0.97, 0.97, 0.9), (0.5, 0.72, 0.4)),
          ((1.0, 0.46, 0.05), (1.0, 0.74, 0.16)), ((0.66, 0.3, 0.92), (0.96, 0.7, 1.0))]
KR_SIZE, KR_SPEED, KR_TARGET, KR_MAX, KR_GAP, KR_GONE = 8, 1, 22, 50, (0.8, 2.6), 33.2
MAX_LANTERNS, LANTERN_GAP, N_LANTERNS = 80, (0.4, 1.2), 26
FW_GAP, FW_FIRST, SPARKS_PER_SHELL, RING_SPARKS, MAX_SPARKS, FLASH_LIFE = (5, 10), (2, 4), 90, 64, 3000, 0.9
LET_GO_SHOW = 7                  # shells that go up when you let your own krathong go
FW_KINDS = ["peony", "ring", "willow"]
FW_COLS = [(1.0, 0.78, 0.3), (1.0, 0.32, 0.25), (0.45, 1.0, 0.55), (0.62, 0.76, 1.0), (1.0, 0.45, 0.82), (0.8, 0.55, 1.0)]
WISH_TIME, WISH_GRACE = 3, 0.7   # seconds of holding to make a wish; how long one key press counts as holding
RIPPLE_LIFE, MAX_RIPPLES = 2.6, 24
N_STARS, N_VILLAGE, N_SPARKLES, N_PADS, N_REEDS = 240, 60, 420, 16, 70
LEAF_SIDE, LEAF_TOP, LEAF_PLEAT, LEAF_EDGE = (0.07, 0.24, 0.07), (0.14, 0.4, 0.12), (0.2, 0.52, 0.16), (0.1, 0.3, 0.08)
CANDLE, STICK, EMBER = (0.92, 0.86, 0.68), (0.34, 0.19, 0.08), (1.0, 0.28, 0.06)
M32 = 0xFFFFFFFF


def imul(a, b):
    return (a * b) & M32


class Rng:
    """mulberry32, bit for bit the same as the page's rng()."""

    def __init__(self, seed):
        self.a = seed & M32

    def __call__(self):
        self.a = (self.a + 0x6D2B79F5) & M32
        t = self.a
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self()


def hash2(x, y):
    h = (imul(x & M32, 374761393) + imul(y & M32, 668265263)) & M32
    h = imul(h ^ (h >> 13), 1274126177)
    return ((h ^ (h >> 16)) & M32) / 4294967296


def vnoise(x, y):
    xi, yi = math.floor(x), math.floor(y)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = hash2(xi, yi), hash2(xi + 1, yi), hash2(xi, yi + 1), hash2(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def ss(a, b, x):
    t = clamp((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def round_js(x):
    """JavaScript's Math.round: halves round up."""
    return math.floor(x + 0.5)


def dk(y):
    """Perspective scale on the water: 1 at the bottom edge, small at the far bank."""
    return clamp(1 - y / 38, 0.1, 1)


# ---- the far bank: the same maths as the page's river shader
def bank_top(x):
    return 35 + 0.45 * vnoise(x * 0.3, 2)


def tree_top(x):
    return 36 + 4.6 * vnoise(x * 0.13, 5) + 1.4 * vnoise(x * 0.5, 9)


def chedi_w(rel, H):
    """Half-width of a chedi at height rel (0 at its foot, 1 at the tip of the spire), H units tall; -1 outside it."""
    if rel < 0 or rel > 1:
        return -1
    if rel < 0.04:                                                     # three square terraces
        return 0.44 * H
    if rel < 0.08:
        return 0.38 * H
    if rel < 0.12:
        return 0.32 * H
    if rel < 0.21:                                                     # three stacked rings
        return H * (0.29 - 0.025 * math.floor((rel - 0.12) / 0.03))
    if rel < 0.5:                                                      # the bell
        q = (rel - 0.21) / 0.29
        return H * (0.27 - 0.08 * q * q) * math.sqrt(1 - 0.8 * q * q)
    if rel < 0.55:                                                     # the box on top of the bell
        return 0.07 * H
    q = (rel - 0.55) / 0.45
    return H * (0.04 * (1 - q) + 0.003) * (1.5 if (q * 14) % 1 < 0.3 else 1)   # the thin ringed spire


def chedi_at(L, x, y):
    """The floodlit shade of a chedi at (x, y): 0 outside both, else gold, bright on the side facing the moon and dark
    on the other, with a sheen on the bell and a dark line under each terrace and ring."""
    for cx, H in L.chedis:
        rel = (y - BANK_Y) / H
        w = chedi_w(rel, H)
        if w > 0 and abs(x - cx) < w:
            u = (x - cx) / w
            g = 0.22 + 0.78 * math.pow(0.5 + 0.5 * u, 1.4)
            if 0.21 <= rel < 0.5:
                g += 0.35 * math.exp(-(u - 0.4) * (u - 0.4) / 0.05)
            e = (rel / 0.04) % 1 if rel < 0.12 else ((rel - 0.12) / 0.03) % 1 if rel < 0.21 else -1
            if 0 <= e < 0.2:
                g *= 0.5
            if rel >= 0.55 and ((rel - 0.55) / 0.45 * 14) % 1 < 0.3:
                g *= 1.25
            return g
    return 0


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def layout(W):
    return Obj(
        W=W,
        moon=(0.76 * W, 49, 3.6),                  # x, y, radius
        chedis=[(0.2 * W, 17), (0.3 * W, 11.5)],    # centre x, height; both stand on the bank at BANK_Y
        village=(0.36 * W, 0.98 * W),               # the stretch of bank with village lights
    )


def make_kr(sim, x, y, flower, vx):
    sp = sim.r.uniform(0.75, 1.25)
    ph = sim.r() * TAU
    k = Obj(id=sim.next_id, x=x, y=y, flower=flower, vx=vx, sp=sp, ph=ph, lit=True, coin=False, hair=False,
            own=False, held=False, big=1)
    sim.next_id += 1
    return k


def make_sim(aspect, seed=1, flower="lotus"):
    Wu = WORLD_H * aspect
    sim = Obj(seed=seed, Wu=Wu, Hu=WORLD_H, t=0, r=Rng(seed * 977 + 13), L=layout(Wu),
              flower=FLOWERS.index(flower) if flower in FLOWERS else 0,
              krathongs=[], lanterns=[], shells=[], sparks=[], queue=[], ripples=[],
              flashes=[], stars=[], village=[], sparkles=[], pads=[], reeds=[], next_id=0, krT=0, lanT=0, fwT=0,
              ritual=Obj(stage="off", hold=0, held=False, grace=0), mine=None, note="")
    r = sim.r
    mx, my, mr = sim.L.moon
    while len(sim.stars) < N_STARS:
        x = r() * Wu
        y = r.uniform(37, WORLD_H)
        z = r()
        ph = r() * TAU
        if math.hypot(x - mx, y - my) < mr + 1.5 or y < tree_top(x) + 0.6 or chedi_at(sim.L, x, y) > 0:
            continue
        sim.stars.append(Obj(x=x, y=y, z=z, ph=ph))
    for _ in range(N_VILLAGE):
        x = r.uniform(sim.L.village[0], sim.L.village[1])
        y = r.uniform(35.2, 36.5)
        ph = r() * TAU
        warm = r()
        sim.village.append(Obj(x=x, y=y, ph=ph, warm=warm))
    for i in range(N_SPARKLES):
        y = r.uniform(2, WATER_TOP - 0.5)
        u = r()
        ph = r() * TAU
        sp = r.uniform(0.6, 2.2)
        x = u * Wu if i % 2 else mx + (u - 0.5) * (5 + 0.9 * (WATER_TOP - y))   # half of them gather under the moon
        sim.sparkles.append(Obj(x=x, y=y, ph=ph, sp=sp))
    for _ in range(N_PADS):
        left = r() < 0.5
        y = r.uniform(2.5, 31)
        e = r.uniform(0, 0.13) * Wu
        size = r.uniform(0.7, 1.25)
        rot = r() * TAU
        bloom = r() < 0.35
        sim.pads.append(Obj(x=e if left else Wu - e, y=y, rad=2.2 * dk(y) * size, rot=rot, bloom=bloom))
    for i in range(N_REEDS):
        left = i < N_REEDS / 2
        e = r.uniform(-1, 0.11 * Wu)
        h = r.uniform(3, 9) * (1 - 0.5 * max(0, e) / (0.11 * Wu))
        bend = r.uniform(-0.25, 0.25) + (0.12 if left else -0.12)
        cat = r() < 0.2
        sim.reeds.append(Obj(x=e if left else Wu - e, h=h, bend=bend, cat=cat))
    for _ in range(KR_TARGET):
        x = r.uniform(0.1, 0.9) * Wu
        y = r.uniform(3, 29)
        fl = math.floor(r() * 4)
        vx = r.uniform(-0.35, 0.35)
        sim.krathongs.append(make_kr(sim, x, y, fl, vx))
    for _ in range(N_LANTERNS):
        x = r() * Wu
        y = r.uniform(38, 58)
        s0 = r.uniform(0.4, 0.75)
        age = r.uniform(0, 20)
        ph = r() * TAU
        sim.lanterns.append(Obj(x=x, y=y, s0=s0, decay=0.02, age=age, ph=ph))
    sim.krT = r.uniform(KR_GAP[0], KR_GAP[1])
    sim.lanT = r.uniform(0.5, 2)
    sim.fwT = r.uniform(FW_FIRST[0], FW_FIRST[1])
    return sim


def spawn_edge(sim):
    """A new krathong is placed at the river's left or right edge, from near the viewer to mid-river, and pushed
    gently toward the middle."""
    r = sim.r
    left = r() < 0.5
    y = r.uniform(1.5, 16)
    x = r.uniform(0.02, 0.2) * sim.Wu if left else r.uniform(0.8, 0.98) * sim.Wu
    fl = math.floor(r() * 4)
    vx = (1 if left else -1) * r.uniform(0.15, 0.6)
    sim.krathongs.append(make_kr(sim, x, y, fl, vx))


def add_ripple(sim, x, y):
    sim.ripples.append(Obj(x=x, y=y, age=0))
    if len(sim.ripples) > MAX_RIPPLES:
        sim.ripples.pop(0)


def step_krathongs(sim, dt):
    """Every krathong only drifts away from the viewer, slower with distance, dimming and sinking near the far bank."""
    for k in sim.krathongs:
        if k.held:
            continue
        d = dk(k.y)
        k.y += KR_SPEED * k.sp * d * dt
        k.x += (k.vx + 0.2 * math.sin(sim.t * 0.3 + k.ph)) * d * dt
        k.big += (1 - k.big) * min(1, dt * 0.35)
    sim.krathongs = [k for k in sim.krathongs if k.y < KR_GONE and -8 < k.x < sim.Wu + 8]
    if sim.mine is not None and sim.ritual.stage == "away" and not any(k is sim.mine for k in sim.krathongs):
        sim.mine = None
        sim.ritual.stage = "off"
        sim.note = "your krathong floated out of sight"
    sim.krT -= dt
    if sim.krT <= 0:
        sim.krT = sim.r.uniform(KR_GAP[0], KR_GAP[1])
        if len([k for k in sim.krathongs if not k.own]) < KR_TARGET:
            spawn_edge(sim)


def lantern_s(l):
    """A lantern's size: it shrinks with age and with height as it rises away."""
    return l.s0 * math.exp(-l.decay * l.age) * clamp(1.3 - 0.024 * (l.y - WATER_TOP), 0.5, 1.3)


def step_lanterns(sim, dt):
    for l in sim.lanterns:
        l.age += dt
        s = lantern_s(l)
        l.y += (0.35 + 1.1 * s) * dt
        l.x += (0.12 + 0.3 * math.cos(l.ph) + 0.35 * math.sin(l.age * 0.5 + l.ph)) * dt   # each drifts its own way
    sim.lanterns = [l for l in sim.lanterns if lantern_s(l) > 0.05 and l.y < WORLD_H + 3 and -3 < l.x < sim.Wu + 3]
    sim.lanT -= dt
    if sim.lanT <= 0:                                  # now and then a lantern goes up from the far bank
        r = sim.r
        sim.lanT = r.uniform(LANTERN_GAP[0], LANTERN_GAP[1])
        if len(sim.lanterns) < MAX_LANTERNS - 10:
            x = r.uniform(0.03, 0.95) * sim.Wu
            s0 = r.uniform(0.45, 0.8)
            ph = r() * TAU
            sim.lanterns.append(Obj(x=x, y=BANK_Y + 0.5, s0=s0, decay=0.02, age=0, ph=ph))


def launch_lantern(sim):
    if len(sim.lanterns) >= MAX_LANTERNS:
        return "the sky is full of lanterns"
    x = 0.5 * sim.Wu + sim.r.uniform(-5, 5)
    ph = sim.r() * TAU
    sim.lanterns.append(Obj(x=x, y=4, s0=1.6, decay=0.09, age=0, ph=ph))
    return "a lantern rises"


def fireworks(sim, n):
    for i in range(n):
        sim.queue.append(i * 0.45)
    return "a firework goes up" if n == 1 else "%d fireworks go up" % n


def launch_shell(sim):
    r = sim.r
    x = r.uniform(0.1, 0.9) * sim.Wu
    apex = r.uniform(45, 55)
    col = math.floor(r() * len(FW_COLS))
    vx = r.uniform(-1, 1)
    kind = math.floor(r() * len(FW_KINDS))
    sim.shells.append(Obj(x=x, y=BANK_Y + 0.5, vy=(apex - BANK_Y) / 1.3, apex=apex, col=col, vx=vx, kind=kind))


def burst(sim, s):
    """Three kinds of burst: a peony (a filled ball in two colours), a ring, and a gold willow whose long trails droop."""
    r = sim.r
    alt = math.floor(r() * len(FW_COLS)) if r() < 0.5 else s.col
    n = RING_SPARKS if s.kind == 1 else SPARKS_PER_SHELL
    for i in range(n):
        a = TAU * i / n + r() * 0.12
        if s.kind == 0:
            sp = r.uniform(4, 12)
            life = r.uniform(1.8, 2.8)
            col = alt if i % 2 else s.col
        elif s.kind == 1:
            sp = r.uniform(10.5, 11.5)
            life = r.uniform(1.6, 2.2)
            col = s.col
        else:
            sp = r.uniform(5, 9)
            life = r.uniform(3.2, 4.4)
            col = 0
        sim.sparks.append(Obj(x=s.x, y=s.y, vx=math.cos(a) * sp, vy=math.sin(a) * sp, age=0, life=life, col=col,
                              kind=s.kind))
    sim.flashes.append(Obj(x=s.x, y=s.y, col=s.col, age=0))
    while len(sim.sparks) > MAX_SPARKS:
        sim.sparks.pop(0)


def step_fireworks(sim, dt):
    sim.queue = [q - dt for q in sim.queue]
    due = len([q for q in sim.queue if q <= 0])
    sim.queue = [q for q in sim.queue if q > 0]
    for _ in range(due):
        launch_shell(sim)
    keep = []
    for s in sim.shells:
        s.y += s.vy * dt
        s.x += s.vx * dt
        if s.y >= s.apex:
            burst(sim, s)
        else:
            keep.append(s)
    sim.shells = keep
    drag, drag_w = math.exp(-1.3 * dt), math.exp(-1.0 * dt)
    for p in sim.sparks:
        dr = drag_w if p.kind == 2 else drag
        p.vx *= dr
        p.vy = p.vy * dr - (2.4 if p.kind == 2 else 3.2) * dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        p.age += dt
    sim.sparks = [p for p in sim.sparks if p.age < p.life and p.y > WATER_TOP]   # a spark that reaches the river goes out
    for f in sim.flashes:
        f.age += dt
    sim.flashes = [f for f in sim.flashes if f.age < FLASH_LIFE]
    sim.fwT -= dt
    if sim.fwT <= 0:
        sim.fwT = sim.r.uniform(FW_GAP[0], FW_GAP[1])
        fireworks(sim, 1 + math.floor(sim.r() * 3))


def step_ripples(sim, dt):
    for p in sim.ripples:
        p.age += dt
    sim.ripples = [p for p in sim.ripples if p.age < RIPPLE_LIFE]


# ---- float my own: prepare -> light -> wish -> let go -> away (then off once it is out of sight)
def toggle_ritual(sim):
    R = sim.ritual
    if R.stage in ("prepare", "light", "wish", "letgo"):
        sim.krathongs = [k for k in sim.krathongs if k is not sim.mine]
        sim.mine = None
        R.stage, R.hold, R.held, R.grace = "off", 0, False, 0
        return "you put your krathong down"
    m = make_kr(sim, 0.5 * sim.Wu, 6.5, sim.flower, 0)
    m.lit, m.own, m.held, m.big = False, True, True, 1.8
    sim.krathongs.append(m)
    sim.mine = m
    R.stage, R.hold, R.held, R.grace = "prepare", 0, False, 0
    return "prepare your krathong"


def set_flower(sim, i):
    if i < 0 or i >= len(FLOWERS):
        return "no such flower"
    sim.flower = i
    if sim.mine is not None and sim.ritual.stage == "prepare":
        sim.mine.flower = i
    return "%s flowers" % FLOWERS[i]


def toggle_offering(sim, which):
    if sim.ritual.stage != "prepare":
        return "offerings go in while you prepare"
    m = sim.mine
    setattr(m, which, not getattr(m, which))
    return "%s %s" % ("a coin" if which == "coin" else "a lock of hair", "added" if getattr(m, which) else "taken out")


def advance(sim):
    R = sim.ritual
    if R.stage == "prepare":
        R.stage = "light"
        return "now light the candle"
    if R.stage == "light":
        sim.mine.lit = True
        R.stage = "wish"
        return "the candle and incense are lit"
    if R.stage == "wish":
        return "hold to make your wish"
    if R.stage == "letgo":
        return let_go(sim, 0, 1)
    return toggle_ritual(sim)


def hold_wish(sim, on):
    """Holding: the page passes press and release; the terminal sees only key repeats (see pulse_wish)."""
    R = sim.ritual
    if R.stage != "wish":
        return
    R.held = on
    if not on and R.hold < 1:                          # let go early and nothing happens
        R.hold = 0


def pulse_wish(sim):
    if sim.ritual.stage == "wish":
        sim.ritual.grace = WISH_GRACE


def step_ritual(sim, dt):
    R = sim.ritual
    if R.stage != "wish":
        return
    if R.held or R.grace > 0:
        R.hold = min(1, R.hold + dt / WISH_TIME)
    else:
        R.hold = max(0, R.hold - dt * 1.5)
    R.grace = max(0, R.grace - dt)
    if R.hold >= 1:
        R.stage, R.held, R.grace = "letgo", False, 0


def let_go(sim, dx, dy):
    """A swipe in any direction, even toward you, gives the krathong to the river; it only ever floats away."""
    if sim.ritual.stage != "letgo":
        return "nothing to let go yet"
    m = sim.mine
    d = math.hypot(dx, dy)
    m.vx = clamp(dx / d, -0.7, 0.7) if d > 1e-9 else 0
    m.sp = 1.6
    m.held = False
    sim.ritual.stage = "away"
    add_ripple(sim, m.x, m.y)
    fireworks(sim, LET_GO_SHOW)
    return "your krathong floats away"


def step_sim(sim, dt):
    sim.t += dt
    step_ritual(sim, dt)
    step_krathongs(sim, dt)
    step_lanterns(sim, dt)
    step_fireworks(sim, dt)
    step_ripples(sim, dt)


def poke(sim, x, y):
    """A click at (x, y): during the ritual it lets your krathong go toward the click; otherwise it floats a new one."""
    st = sim.ritual.stage
    if st == "letgo":
        return let_go(sim, x - sim.mine.x, y - sim.mine.y)
    if st in ("prepare", "light", "wish"):
        return "finish your krathong first"
    if y >= WATER_TOP - 2 or y < 0.8:
        return "click the river to float a krathong"
    if len(sim.krathongs) >= KR_MAX:
        return "the river is full"
    sim.krathongs.append(make_kr(sim, x, y, sim.flower, 0))
    add_ripple(sim, x, y)
    return "a %s krathong floats from here" % FLOWERS[sim.flower]


def ritual_text(sim):
    R, m = sim.ritual, sim.mine
    if R.stage == "prepare":
        off = " + ".join(s for s in ("coin" if m.coin else "", "hair" if m.hair else "") if s)
        return "your krathong: prepare (%s)" % (off or "no offerings")
    if R.stage == "light":
        return "your krathong: light the candle"
    if R.stage == "wish":
        return "your krathong: wish %d%%" % math.floor(R.hold * 100)
    if R.stage == "letgo":
        return "your krathong: let it go"
    if R.stage == "away":
        return "your krathong floats away"
    return "next fireworks in %d s" % math.ceil(max(0, sim.fwT))


def status_text(sim):
    return "loy krathong · %s · krathongs %d · lanterns %d · %s" % (
        FLOWERS[sim.flower], len(sim.krathongs), len(sim.lanterns), ritual_text(sim))


# ---- drawing as points: push(x, y, r, g, b, size, layer). Layers, back to front: 0 lights on the sky and water
# (brightest wins), 1 lotus pads (static), 2 krathongs and smoke, 3 reeds (static), 4 lanterns and fireworks
# (brightest wins), 5 soft additive glow.
def emit_pads(sim, push):
    for p in sim.pads:
        d = dk(p.y)
        rx = p.rad
        ry = p.rad * (0.22 + 0.22 * d)
        st = max(0.12, 0.13 * rx)
        nx, ny = math.ceil(rx / st), math.ceil(ry / st)
        for j in range(-ny, ny + 1):
            for i in range(-nx, nx + 1):
                u, v = i * st / rx, j * st / ry
                rr = u * u + v * v
                if rr >= 1:
                    continue
                a = math.atan2(v, u)
                if math.cos(a - p.rot) > 0.96 and rr > 0.04:          # the notch
                    continue
                if rr > 0.7:
                    c = (0.1, 0.27, 0.09)
                elif math.cos((a - p.rot) * 9) > 0.9:
                    c = (0.09, 0.23, 0.08)
                else:
                    c = (0.05, 0.16, 0.06)
                f = 1.3 if u > 0.2 and v > 0 else 1                     # a moonlit sheen on the far right side
                push(p.x + i * st, p.y + j * st, c[0] * f, c[1] * f, c[2] * f, st * 1.3, 1)
        if p.bloom:                                                     # a lotus bud standing on the pad
            nb = math.ceil(0.6 * rx / st)
            for j in range(nb + 1):
                t = j / (nb + 1)
                w = 0.26 * rx * (1 - t * t)
                nw = math.floor(w / st)
                for i in range(-nw, nw + 1):
                    push(p.x + 0.15 * rx + i * st, p.y + 0.1 * ry + j * st, 0.85 + 0.15 * t, 0.36 + 0.4 * t,
                         0.52 + 0.3 * t, st * 1.3, 1)


def emit_reeds(sim, push):
    for b in sim.reeds:
        n = math.ceil(b.h / 0.25)
        for j in range(n + 1):
            t = j / n
            rim = 1.6 if j % 3 == 0 else 1
            push(b.x + b.bend * b.h * t * t, -0.5 + b.h * t, 0.04 * rim, 0.1 * rim, 0.055 * rim, 0.5 * (1 - 0.65 * t), 3)
        if b.cat:                                                       # a cattail's brown head
            for j in range(6):
                t = 0.7 + j * 0.035
                push(b.x + b.bend * b.h * t * t, -0.5 + b.h * t, 0.2, 0.11, 0.05, 0.6, 3)


def emit_static(sim, push):
    """The parts that never move, uploaded once per layout."""
    emit_pads(sim, push)
    emit_reeds(sim, push)


def emit_sky(sim, push):
    for s in sim.stars:
        tw = 0.6 + 0.4 * math.sin(sim.t * (0.7 + 1.8 * s.z) + s.ph)
        k = (0.12 + 0.6 * s.z * s.z) * tw
        push(s.x, s.y, 0.78 * k, 0.82 * k, 1.0 * k, 0.22 + 0.2 * s.z, 0)
    for cx, H in sim.L.chedis:                                         # small lights along the terraces, and the tip
        for rel in (0.04, 0.08, 0.12):
            w = chedi_w(rel - 0.001, H)
            y = BANK_Y + rel * H
            n = max(2, round_js(2 * w / 0.9))
            for i in range(n + 1):
                k = 0.65 + 0.35 * math.sin(sim.t * 3 + i * 1.3 + rel * 40)
                push(cx - w + 2 * w * i / n, y, 1.0 * k, 0.82 * k, 0.45 * k, 0.3, 0)
        k = 0.7 + 0.3 * math.sin(sim.t * 2 + cx)
        push(cx, BANK_Y + H + 0.3, k, 0.9 * k, 0.6 * k, 0.4, 0)
        push(cx, BANK_Y + H + 0.3, 0.2 * k, 0.15 * k, 0.05 * k, 2, 5)
    for i, v in enumerate(sim.village):                                 # village lights that twinkle
        k = (0.5 + 0.5 * vnoise(sim.t * 1.5, i * 2.3)) * (0.75 + 0.25 * math.sin(sim.t * (3 + 4 * v.warm) + v.ph))
        c = (1.0, 0.66, 0.3) if v.warm < 0.75 else (0.85, 0.9, 1.0)
        push(v.x, v.y, c[0] * k * 0.9, c[1] * k * 0.9, c[2] * k * 0.9, 0.38, 0)
        ry = 2 * WATER_TOP - v.y                                        # its wavering reflection
        for j in range(3):
            f = k * (0.4 - 0.1 * j)
            push(v.x + 0.18 * math.sin(sim.t * 2 + v.ph + j * 1.7), ry - 0.3 - j * 0.32, c[0] * f, c[1] * f, c[2] * f, 0.3, 0)
        push(v.x, v.y, 0.22 * k, 0.13 * k, 0.05 * k, 2.4, 5)


def emit_water(sim, push):
    mx = sim.L.moon[0]
    for p in sim.sparkles:
        b = max(0, math.sin(sim.t * p.sp + p.ph))
        w = (p.x - mx) / (5 + 0.5 * (WATER_TOP - p.y))
        k = b * b * b * b * (0.25 + 0.75 * math.exp(-w * w))
        if k < 0.04:
            continue
        d = dk(p.y)
        for i in (-1, 0, 1):
            push(p.x + i * 0.45 * d, p.y, 0.6 * k, 0.66 * k, 0.85 * k, 0.25 + 0.2 * d, 0)
    row = 0
    y = WATER_TOP - 0.4
    while y > 1:                                                        # the moon's broken, shimmering path
        d = dk(y)
        spread = 1.8 + 0.5 * (WATER_TOP - y)
        for seg in range(2):
            n = vnoise(sim.t * 0.8, row * 0.71 + seg * 17)
            m = vnoise(sim.t * 1.6 + 4, row * 1.3 + seg * 23)
            cx = mx + (n - 0.5) * spread * 1.5
            ln = (0.4 + 2.4 * m) * (0.5 + 0.5 * d) * (1 + 0.03 * (WATER_TOP - y))
            k = (0.3 + 0.7 * m * m) * (0.55 + 0.45 * y / WATER_TOP) * (0.7 if seg else 1)
            nl = math.floor(2 * ln / 0.35)
            for j in range(nl + 1):
                push(cx - ln + j * 0.35, y, 0.82 * k, 0.86 * k, 0.95 * k, 0.32 + 0.15 * d, 0)
        y -= 0.25 + 0.6 * d
        row += 1
    for p in sim.ripples:
        a = p.age / RIPPLE_LIFE
        rad = (0.6 + 4 * a) * dk(p.y)
        k = (1 - a) * 0.55
        for j in range(36):
            ang = TAU * j / 36
            push(p.x + math.cos(ang) * rad, p.y + math.sin(ang) * rad * 0.32, 0.55 * k, 0.62 * k, 0.8 * k, 0.3, 0)


def emit_krathong(sim, k, push):
    s = KR_SIZE * dk(k.y) * k.big
    fade = 1 - ss(26, 32.5, k.y)
    x = k.x
    y = k.y + 0.04 * s * math.sin(sim.t * 1.3 + k.ph)
    st = max(0.12, 0.05 * s)
    q = st / s
    ps = st * 1.3
    fl = 0.75 + 0.25 * vnoise(sim.t * 7, k.id * 3.1)
    thin = min(ps, 0.12 + 0.03 * s)

    def dot(u, v, c, f, size=ps):
        push(x + u * s, y + v * s, c[0] * f * fade, c[1] * f * fade, c[2] * f * fade, size, 2)

    def pleats(back):                                                   # banana leaf folded into pointed pleats
        for p in range(13):
            a = math.pi * (p + 0.5) / 13
            pu = -0.46 * math.cos(a)
            pv = 0.03 + (0.09 if back else -0.09) * math.sin(a)
            h = 0.24 if back else 0.17
            nh, nw = math.ceil(h / q), math.ceil(0.05 / q)
            for j in range(nh + 1):
                hw = 0.05 * (1 - j / (nh + 1))
                for i in range(-nw, nw + 1):
                    u = i * q
                    if abs(u) > hw:
                        continue
                    dot(pu + u, pv + j * q, LEAF_EDGE if abs(u) > hw * 0.6 else LEAF_PLEAT, 0.7 if back else 1)

    pleats(True)
    nb, mb = math.ceil(0.5 / q), math.ceil(0.12 / q)                    # the base, a slice of banana trunk
    for j in range(-mb, mb + 1):
        for i in range(-nb, nb + 1):
            u, w = i * q, j * q
            e = (u / 0.5) * (u / 0.5) + (w / 0.12) * (w / 0.12)
            if e >= 1:
                continue
            if w > 0:
                dot(u, w + 0.03, LEAF_TOP, 1)
            else:
                dot(u, w + 0.03, LEAF_SIDE, 0.65 + 0.35 * (w + 0.12) / 0.12)
    P = PETALS[k.flower]                                                # the dome of flowers
    nf, mf = math.ceil(0.38 / q), math.ceil(0.34 / q)
    for j in range(mf + 1):
        for i in range(-nf, nf + 1):
            u, w = i * q, j * q
            e = (u / 0.38) * (u / 0.38) + (w / 0.34) * (w / 0.34)
            if e >= 1:
                continue
            h = hash2(math.floor(u * 16 + 64), math.floor(w * 16) + 97 * k.flower + 13 * k.id)
            if k.flower == 0:                                           # lotus: pointed petals
                c = P[0] if math.floor(math.atan2(w, u) / math.pi * 7) % 2 else P[1]
            elif k.flower == 1:                                         # jasmine: small white flowers and buds
                c = P[0] if h < 0.62 else P[1]
            elif k.flower == 2:                                         # marigold pom-poms
                c = P[0] if hash2(math.floor(u * 8 + 32), math.floor(w * 8) + k.id) < 0.5 else P[1]
            else:                                                       # orchid sprays
                c = P[0] if h < 0.5 else P[1] if h < 0.85 else (0.2, 0.42, 0.16)
            if e > 0.82 and k.flower != 1:
                c = (c[0] * 0.75, c[1] * 0.75, c[2] * 0.75)
            dot(u, w + 0.06, c, 0.6 + 0.4 * w / 0.34 + 0.15 * u)
    pleats(False)
    if k.coin:                                                          # a coin for the river spirits
        n = math.ceil(0.05 / q)
        for j in range(-n, n + 1):
            for i in range(-n, n + 1):
                if i * i + j * j <= n * n:
                    dot(0.24 + i * q, 0.08 + j * q * 0.6, (1.0, 0.8, 0.3), 1, thin)
    if k.hair:                                                          # a lock of hair tied with red thread
        for j in range(12):
            a = j / 11 * math.pi * 1.6
            dot(-0.25 + 0.05 * math.cos(a), 0.08 + 0.035 * math.sin(a) + j * 0.004, (0.05, 0.04, 0.04), 1, thin)
        dot(-0.25, 0.09, (0.95, 0.1, 0.08), 1, thin)
    nc, cw = math.ceil(0.26 / q), math.floor(0.025 / q)                 # the candle
    for j in range(nc + 1):
        for i in range(-cw, cw + 1):
            dot(i * q, 0.38 + j * q, CANDLE, 0.85 + 0.15 * j / nc)
    sticks = ((-0.14, -0.22), (-0.09, -0.08), (0.11, 0.2))             # three incense sticks: base u, lean
    ns = math.ceil(0.38 / q)
    for u0, lean in sticks:
        for j in range(ns + 1):
            dot(u0 + j * q * lean, 0.32 + j * q, STICK, 1, thin)
        if k.lit:
            dot(u0 + ns * q * lean, 0.32 + (ns + 1) * q, EMBER, fl * 1.2, thin * 1.3)
    if k.lit:
        nfl = math.ceil(0.17 * fl / q)                                  # the flame
        for j in range(nfl + 1):
            t = j / (nfl + 1)
            dot(0, 0.66 + j * q, (1.0, 0.95 - 0.35 * t, 0.7 - 0.55 * t), 1.25, max(thin, ps * (1 - t)))
        push(x, y + 0.7 * s, 0.5 * fl * fade, 0.3 * fl * fade, 0.1 * fl * fade, 0.8 + 0.45 * s, 5)
        push(x, y + 0.72 * s, 0.5 * fl * fade, 0.4 * fl * fade, 0.18 * fl * fade, 0.35 + 0.15 * s, 5)
        for j in range(4):                                              # its reflection, wavering below
            f = fl * fade * (0.55 - 0.12 * j)
            push(x + 0.06 * s * math.sin(sim.t * 3 + k.ph + j * 1.7), y - (0.18 + 0.12 * j) * s,
                 0.85 * f, 0.5 * f, 0.18 * f, ps * 1.2, 0)
        if k.own and k.big > 1.2:                                       # incense smoke curling up
            for i in range(3):
                u0, lean = sticks[i]
                for p in range(6):
                    a = (sim.t * 0.35 + p / 6 + i * 0.31) % 1
                    g = 0.32 * (1 - a)
                    dot(u0 + ns * q * lean + 0.07 * a * math.sin(a * 7 + i * 2 + sim.t), 0.72 + 0.6 * a, (g, g, g * 1.15), 1, thin)
    if k is sim.mine and sim.ritual.stage == "wish":                    # a glow that grows while you wish
        h = sim.ritual.hold
        push(x, y + 0.3 * s, 0.3 * h, 0.25 * h, 0.14 * h, (1 + 1.5 * h) * s * 0.7, 5)


def emit_krathongs(sim, push):
    for k in sorted(sim.krathongs, key=lambda k: -k.y):                 # far ones first, near ones on top
        emit_krathong(sim, k, push)


def emit_lanterns(sim, push):
    """A khom loy: a warm orange paper body, brightest just above the flame at its open bottom, and a soft glow."""
    for l in sim.lanterns:
        s = lantern_s(l)
        w, h, st = s, 1.4 * s, max(0.1, 0.16 * s)
        fl = 0.8 + 0.2 * vnoise(sim.t * 5, l.ph * 10)
        nw, nh = math.ceil(w / st), math.ceil(h / st)
        for j in range(nh + 1):
            v = j / nh
            hw = w * (0.62 + 0.38 * math.sqrt(v)) * (1 - (v - 0.85) * 2.5 if v > 0.85 else 1)
            for i in range(-nw, nw + 1):
                u = i * st
                if abs(u) > hw:
                    continue
                k = fl * (0.5 + 0.65 * (1 - v) * (1 - v)) * (0.7 if abs(u) > hw - st else 1)
                push(l.x + u, l.y + v * h, 1.0 * k, 0.55 * k, 0.16 * k, st * 1.35, 4)
        push(l.x, l.y + 0.1 * h, 1.0 * fl, 0.92 * fl, 0.6 * fl, max(0.3, st * 1.8), 4)   # the flame
        push(l.x, l.y + 0.4 * h, 0.8 * fl, 0.4 * fl, 0.1 * fl, 1.2 + 5 * s, 5)
        push(l.x, l.y + 0.1 * h, 0.5 * fl, 0.35 * fl, 0.12 * fl, 0.6 + 1.5 * s, 5)
        ry = 2 * WATER_TOP - l.y
        if l.y > WATER_TOP and ry > 1:                                  # its wavering reflection on the river
            for j in range(4):
                f = fl * (0.6 - 0.13 * j)
                push(l.x + 0.3 * math.sin(sim.t * 2.2 + l.ph + j * 1.9), ry - j * 0.45 * max(0.3, dk(ry)),
                     f, 0.55 * f, 0.16 * f, 0.5 + 0.6 * s, 0)


def emit_fireworks(sim, push):
    for s in sim.shells:
        for j in range(6):
            k = 1 - j / 6
            push(s.x - s.vx * 0.03 * j, s.y - j * 0.35, k, 0.85 * k, 0.6 * k, 0.3, 4)
    for fl in sim.flashes:                                              # a burst lights the sky and the river
        a = 1 - fl.age / FLASH_LIFE
        k = a * a
        c = FW_COLS[fl.col]
        push(fl.x, fl.y, c[0] * 0.45 * k, c[1] * 0.45 * k, c[2] * 0.45 * k, 20, 5)
        push(fl.x, max(3, 2 * WATER_TOP - fl.y), c[0] * 0.2 * k, c[1] * 0.2 * k, c[2] * 0.2 * k, 20, 5)
        push(fl.x, WATER_TOP - 2, c[0] * 0.16 * k, c[1] * 0.16 * k, c[2] * 0.16 * k, 12, 5)
    for i, p in enumerate(sim.sparks):
        a = p.age / p.life
        f = math.pow(1 - a, 0.8) * 1.6
        m = ss(0, 0.3, a)
        c = FW_COLS[p.col]
        r = (1 + (c[0] - 1) * m) * f
        g = (1 + (c[1] - 1) * m) * f
        b = (0.9 + (c[2] - 0.9) * m) * f
        push(p.x, p.y, r, g, b, 0.6, 4)
        tn, tl = (5, 0.1) if p.kind == 2 else (2, 0.05)                 # a trail behind it; long for the willow
        for j in range(1, tn + 1):
            q = 0.6 * (1 - j / (tn + 1))
            push(p.x - p.vx * tl * j, p.y - p.vy * tl * j, r * q, g * q, b * q, 0.42, 4)
        if i % 4 == 0:
            push(p.x, p.y, r * 0.35, g * 0.35, b * 0.35, 2.8, 5)
        if i % 2 == 0 and p.y > WATER_TOP:
            push(p.x + 0.25 * math.sin(sim.t * 3 + i), 2 * WATER_TOP - p.y, r * 0.32, g * 0.32, b * 0.32, 0.4, 0)


def emit_dynamic(sim, push):
    """The parts that move or change, every frame."""
    emit_sky(sim, push)
    emit_water(sim, push)
    emit_krathongs(sim, push)
    emit_lanterns(sim, push)
    emit_fireworks(sim, push)


# ---------- terminal rendering (ports the page's river shader; static cells are cached) ----------
RAMP = " .,:-~=+*vxo%#&W@"
BG = (3, 5, 12)
SEED = 1
FPS = 24
MIN_W, MIN_H = 40, 16
MOUSE_ON, MOUSE_OFF = "\x1b[?1000h\x1b[?1006h", "\x1b[?1000l\x1b[?1006l"   # SGR click reports
MOUSE_RE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
ESC_PREFIX_RE = re.compile(r"\x1b[\[O](<[\d;]*)?")
ARROWS = {"A": "up", "B": "down", "C": "right", "D": "left"}
ARROW_DIR = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def mix3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def above(sim, x, y):
    """The page's shader above the waterline: sky, moon, trees, bank and chedis."""
    mx, my, mr = sim.L.moon
    t = clamp((y - WATER_TOP) / (WORLD_H - WATER_TOP), 0, 1)
    c = mix3((0.13, 0.14, 0.25), (0.008, 0.012, 0.04), t ** 0.45)
    dm = math.hypot(x - mx, y - my)
    hr = dm / (mr * 3.5)
    e = math.exp(-hr * hr)
    c = (c[0] + 0.1 * e, c[1] + 0.11 * e, c[2] + 0.15 * e)
    if dm < mr:
        f = 0.8 + 0.2 * vnoise(x * 0.9 + 3, y * 0.9)
        c = (0.93 * f, 0.9 * f, 0.78 * f)
    tt = tree_top(x)
    if y < tt:
        c = (0.12, 0.15, 0.17) if y > tt - 0.35 else (0.008, 0.014, 0.02)
    if y < bank_top(x):
        c = (0.025, 0.03, 0.035)
    if y < WATER_TOP + 0.25:
        c = (0.07, 0.08, 0.1)
    g = chedi_at(sim.L, x, y)
    if g > 0:
        c = (0.6 * g, 0.42 * g, 0.12 * g)
    return c


def river(sim, x, y):
    """The page's river shader at one point."""
    if y >= WATER_TOP:
        return above(sim, x, y)
    d, f = dk(y), y / WATER_TOP
    c = mix3((0.012, 0.024, 0.06), (0.05, 0.07, 0.13), f ** 1.4)
    n = vnoise(x / (2.2 * d), y / (0.32 * d))
    n2 = vnoise(x / (1.1 * d) + 7, y / (0.22 * d) + 3)
    xr = x + (n2 - 0.5) * 2 * (1.2 - d)
    ry = 2 * WATER_TOP - y + (n - 0.5) * 0.8
    a = above(sim, xr, ry)
    k, kr = 0.75 + 0.5 * n, 0.4 + 0.3 * n2
    w = (x - sim.L.moon[0]) / (2.6 + 0.55 * (WATER_TOP - y))
    m = math.exp(-w * w) * (0.35 + 0.65 * f) * (0.4 + 0.6 * n2)
    return (c[0] * k + a[0] * kr + 0.16 * m, c[1] * k + a[1] * kr + 0.17 * m, c[2] * k + a[2] * kr + 0.21 * m)


class Canvas:
    """Everything that never moves, worked out once per terminal size: the river shader's colour for every cell, and
    the lotus pads and reeds stamped into cells."""

    def __init__(self, W, rows, sim):
        self.W, self.rows = W, rows
        self.cu, self.ru = sim.Wu / W, WORLD_H / rows
        self.base = []
        for r in range(rows):
            y = (rows - 1 - r + 0.5) * self.ru
            self.base.append([river(sim, (c + 0.5) * self.cu, y) for c in range(W)])
        self.stamps = ({}, {})                                         # layer 1, layer 3: cell -> colour
        pick = {1: self.stamps[0], 3: self.stamps[1]}

        def push(x, y, r, g, b, size, layer):
            c, rr = self.cell(x, y)
            if 0 <= c < W and 0 <= rr < rows:
                pick[layer][(rr, c)] = (r, g, b)

        emit_static(sim, push)

    def cell(self, x, y):
        return math.floor(x / self.cu), self.rows - 1 - math.floor(y / self.ru)


def render(sim, cv):
    W, rows, cu, ru = cv.W, cv.rows, cv.cu, cv.ru
    col = [[list(c) for c in row] for row in cv.base]
    layers = ([], [], [], [], [], [])
    emit_dynamic(sim, lambda x, y, r, g, b, size, layer: layers[layer].append((x, y, r, g, b, size)))

    def brightest(pts):                                                # lights: the brightest channel wins
        for x, y, r, g, b, _ in pts:
            c, rr = cv.cell(x, y)
            if 0 <= c < W and 0 <= rr < rows:
                cell = col[rr][c]
                cell[0], cell[1], cell[2] = max(cell[0], r), max(cell[1], g), max(cell[2], b)

    def put(pts):
        for x, y, r, g, b, _ in pts:
            c, rr = cv.cell(x, y)
            if 0 <= c < W and 0 <= rr < rows:
                col[rr][c] = [r, g, b]

    def stamp(st):
        for (rr, c), rgb in st.items():
            col[rr][c] = list(rgb)

    brightest(layers[0])
    stamp(cv.stamps[0])
    put(layers[2])
    stamp(cv.stamps[1])
    brightest(layers[4])
    for x, y, r, g, b, size in layers[5]:                              # soft additive glow
        rad = size / 2
        ca0, rb = cv.cell(x - rad, y - rad)
        ca1, ra = cv.cell(x + rad, y + rad)
        for rr in range(max(0, ra), min(rows, rb + 1)):
            cy = (rows - 1 - rr + 0.5) * ru
            for c in range(max(0, ca0), min(W, ca1 + 1)):
                d = math.hypot((c + 0.5) * cu - x, cy - y) / rad
                if d < 1:
                    f = (1 - d) ** 2
                    cell = col[rr][c]
                    cell[0] += r * f
                    cell[1] += g * f
                    cell[2] += b * f

    chars, colours = [], []
    n = len(RAMP)
    for row in col:
        crow, ccol = [], []
        for rr, gg, bb in row:
            lum = max(rr, gg, bb)
            idx = int(min(0.999, max(0.0, lum ** 0.75 * 1.1 if lum > 0 else 0.0)) * n)
            crow.append(RAMP[idx])
            k = (0.45 + 0.75 * lum) / max(lum, 1e-3)
            ccol.append((min(255, max(0, int(rr * k * 255))), min(255, max(0, int(gg * k * 255))),
                         min(255, max(0, int(bb * k * 255)))))
        chars.append(crow)
        colours.append(ccol)
    return chars, colours


HINTS = {
    "prepare": "1-4 flowers · C coin · O hair · Enter next",
    "light": "Enter lights the candle",
    "wish": "hold Space or the mouse to wish",
    "letgo": "an arrow key or a click lets it go",
}


def status(sim, paused, W, last_click):
    line = " " + status_text(sim) + (" · paused" if paused else "") + (" · " + last_click if last_click else "")
    line += " · " + HINTS.get(sim.ritual.stage, "click the river · 1-4 · T own · L · F · Space R Q")
    return line[:W].ljust(W)


def to_ansi(ch, co, line):
    out = ["\x1b[H", "\x1b[48;2;%d;%d;%dm" % BG]
    last = None
    for crow, ccol in zip(ch, co):
        for s, rgb in zip(crow, ccol):
            if rgb != last:
                out.append("\x1b[38;2;%d;%d;%dm" % rgb)
                last = rgb
            out.append(s)
        out.append("\r\n")
    out.append("\x1b[38;2;125;130;153m" + line)
    return "".join(out)


_pending = ""   # unfinished escape sequence carried over to the next read


def read_keys(fd):
    """Return keys pressed since the last frame: names, plus ("mouse", b, x, y, down) for SGR mouse events."""
    global _pending
    fresh = ""
    while select.select([fd], [], [], 0)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        fresh += chunk.decode(errors="ignore")
    data, _pending = _pending + fresh, ""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b":
            if data[i + 1:i + 2] in ("[", "O") and data[i + 2:i + 3] in ARROWS:
                keys.append(ARROWS[data[i + 2]])
                i += 3
                continue
            m = MOUSE_RE.match(data, i)
            if m:
                keys.append(("mouse", int(m[1]), int(m[2]), int(m[3]), m[4] == "M"))
                i = m.end()
                continue
            if fresh and ESC_PREFIX_RE.fullmatch(data, i):   # split mid-sequence: finish it next frame
                _pending = data[i:]
                break
            if data.startswith("\x1b[<", i):   # malformed mouse report: skip it, never treat it as Esc
                i += 3
                continue
            keys.append("esc")
        elif data[i] in "\r\n":
            keys.append("enter")
        else:
            keys.append(data[i].lower())
        i += 1
    return keys


def parse_args(argv):
    ap = argparse.ArgumentParser(description="ASCII Loy Krathong for the terminal.")
    ap.add_argument("--at", type=float, metavar="T", help="print one plain-text frame at T seconds and exit")
    ap.add_argument("--flower", choices=FLOWERS, default="lotus", help="flowers on new krathongs (default lotus)")
    return ap.parse_args(argv)


def view_size():
    W, H = shutil.get_terminal_size((100, 40))
    return W, H - 1                      # the last row is the status line


def main():
    args = parse_args(sys.argv[1:])
    flower = args.flower

    def new_sim(W, rows):
        return make_sim(W / (rows * 2), SEED, flower)   # a terminal cell is about twice as tall as it is wide

    if args.at is not None:
        W, rows = view_size()
        if W < MIN_W or rows < MIN_H - 1:
            print("Make the terminal at least %dx%d." % (MIN_W, MIN_H))
            return
        sim = new_sim(W, rows)
        while sim.t + 1e-9 < args.at:
            step_sim(sim, min(1 / 30, args.at - sim.t))
        ch, _ = render(sim, Canvas(W, rows, sim))
        print("\n".join("".join(r).rstrip() for r in ch))
        print(status(sim, False, W, "").rstrip())
        return

    out = sys.stdout
    fd = sys.stdin.fileno()
    old = None
    if termios and sys.stdin.isatty():
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
    out.write("\x1b[?1049h\x1b[?25l\x1b[48;2;%d;%d;%dm\x1b[2J" % BG + (MOUSE_ON if old else ""))
    sim, cv, size, paused, last_click = None, None, None, False, ""
    last = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            dt, last = min(0.1, now - last), now
            W, rows = view_size()
            if (W, rows) != size:
                size = (W, rows)
                out.write("\x1b[2J")
                if W >= MIN_W and rows >= MIN_H - 1:
                    sim = new_sim(W, rows)
                    cv = Canvas(W, rows, sim)
                    last = time.monotonic()        # building the view is not night time
                else:
                    sim = cv = None
            for k in read_keys(fd) if old else []:
                if isinstance(k, tuple):
                    _, b, x, y, down = k
                    if b & 64 or b & 3 or not sim:  # left button only; wheel ignored
                        continue
                    if sim.ritual.stage == "wish":
                        hold_wish(sim, down)
                    elif down:
                        last_click = poke(sim, (x - 0.5) * cv.cu, (rows - (y - 0.5)) * cv.ru)
                    continue
                if k in ("q", "esc"):
                    return
                if not sim:
                    continue
                st = sim.ritual.stage
                if k == " " and st == "wish":
                    pulse_wish(sim)
                elif k == " ":
                    paused = not paused
                elif k == "enter":
                    last_click = advance(sim)
                elif k in ARROW_DIR:
                    if st == "letgo":
                        last_click = let_go(sim, *ARROW_DIR[k])
                elif k in "1234" and len(k) == 1:
                    last_click = set_flower(sim, int(k) - 1)
                    flower = FLOWERS[sim.flower]
                elif k == "t":
                    last_click = toggle_ritual(sim)
                elif k == "c":
                    last_click = toggle_offering(sim, "coin")
                elif k == "o":
                    last_click = toggle_offering(sim, "hair")
                elif k == "l":
                    last_click = launch_lantern(sim)
                elif k == "f":
                    last_click = fireworks(sim, 3)
                elif k == "r":
                    sim, last_click = new_sim(W, rows), ""
            if not sim:
                out.write("\x1b[H\x1b[38;2;255;255;255mMake the terminal at least %dx%d." % (MIN_W, MIN_H))
                out.flush()
                time.sleep(0.3)
                continue
            if not paused:
                step_sim(sim, dt)
            if sim.note:
                last_click, sim.note = sim.note, ""
            ch, co = render(sim, cv)
            out.write(to_ansi(ch, co, status(sim, paused, W, last_click)))
            out.flush()
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        if old:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        out.write((MOUSE_OFF if old else "") + "\x1b[0m\x1b[2J\x1b[?25h\x1b[?1049l")
        out.flush()


if __name__ == "__main__":
    main()
