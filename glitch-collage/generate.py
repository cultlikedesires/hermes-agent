#!/usr/bin/env python3
"""
GLITCH-COLLAGE — an ORIGINAL animated loop in the dystopian digital-collage /
datamosh tradition.

Nothing here is traced, sampled, or copied from any specific artwork. Every
element is generated procedurally from code: a cracked stone monolith, a neon
line-face panel, a procedural datamosh slab, paint drips, a perspective
checkerboard, floating HUD typography. The "glitch" look comes from real
techniques applied as post passes:

    pixel-sorting · block displacement · RGB channel split ·
    scanlines + rolling scan · film grain · vignette

The whole thing is a *seamless* loop: every animated quantity is a periodic
function of the phase t in [0,1), so frame 0 == frame N.

Usage:
    python generate.py                 # GIF + WebP + poster -> ./out
    python generate.py --poster 0.0    # one still at phase t -> ./out/poster.png
    python generate.py --size 600 --frames 48 --fps 20
"""

import argparse
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# --------------------------------------------------------------------------- #
# palette + fonts
# --------------------------------------------------------------------------- #
FONT_DIR = "/mnt/skills/examples/canvas-design/canvas-fonts"

INK     = np.array([8, 9, 12],     np.float32)
TEAL    = np.array([10, 30, 36],   np.float32)
BONE    = np.array([233, 226, 210], np.float32)
BONE_SH = np.array([92, 90, 84],   np.float32)
MAG     = (255, 45, 126)
CYAN    = (30, 224, 255)
ACID    = (176, 255, 58)
RED     = (224, 30, 30)
GOLD    = (255, 200, 60)
WHITE   = (245, 245, 240)
RUST    = (190, 86, 40)

_FONTS = {}
def font(name, size):
    key = (name, size)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    return _FONTS[key]

DISPLAY = "EricaOne-Regular.ttf"
COND    = "BigShoulders-Bold.ttf"
MONO    = "JetBrainsMono-Bold.ttf"
MONO_R  = "GeistMono-Regular.ttf"
PIXEL   = "Silkscreen-Regular.ttf"
SERIF   = "Italiana-Regular.ttf"

# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def smooth(x):
    """smoothstep 0..1"""
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)

def over(base_rgb, pil_rgba):
    """alpha-composite a PIL RGBA layer onto a float32 [H,W,3] base."""
    l = np.asarray(pil_rgba).astype(np.float32)
    a = l[..., 3:4] / 255.0
    return base_rgb * (1 - a) + l[..., :3] * a

def new_layer(W, H):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)

def rgba(c, a):
    return (c[0], c[1], c[2], int(a))


# --------------------------------------------------------------------------- #
# static / precomputed assets (seeded once -> identical every run, loop-safe)
# --------------------------------------------------------------------------- #
class Assets:
    def __init__(self, W, H, seed=7):
        self.W, self.H = W, H
        self.rng = np.random.default_rng(seed)
        self._background(W, H)
        self._vignette(W, H)
        self._grain(W, H)
        self._slab(W, H)
        self._drips(W, H)
        self._numbers(W, H)
        self._hud()
        self._graffiti(W, H)
        self._sort_segments(W, H)
        self._blocks(W, H)
        self._roses(W, H)
        self._monolith_detail(W, H)

    # --- background gradient + glows (static) ---
    def _background(self, W, H):
        t = np.linspace(0, 1, H, np.float32)[:, None]
        bg = TEAL[None, None, :] * (1 - t)[..., None] + INK[None, None, :] * t[..., None]
        bg = np.broadcast_to(bg, (H, W, 3)).copy()
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

        def glow(cx, cy, r, col, s):
            d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
            a = np.clip(1 - d, 0, 1) ** 2 * s
            return a[..., None] * np.array(col, np.float32)

        bg += glow(W * 0.52, H * 0.34, H * 0.55, MAG, 0.16)
        bg += glow(W * 0.30, H * 0.40, H * 0.40, CYAN, 0.10)
        bg += glow(W * 0.80, H * 0.45, H * 0.42, (90, 30, 60), 0.30)
        self.bg = np.clip(bg, 0, 255)

    # --- vignette multiplier (static) ---
    def _vignette(self, W, H):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        v = 1.0 - np.clip(d - 0.55, 0, 1) * 0.85
        self.vig = v[..., None]

    # --- a few grain fields, cycled per frame (loop-safe) ---
    def _grain(self, W, H):
        self.grains = [
            (self.rng.standard_normal((H, W, 1)).astype(np.float32) * 9.0)
            for _ in range(4)
        ]

    # --- procedural datamosh slab texture (vertically tileable) ---
    def _slab(self, W, H):
        sw = int(W * 0.34)
        sh = int(H * 0.62)
        self.slab_box = (int(W * 0.635), int(H * 0.150), sw, sh)
        # low-res coloured blocks -> upscale nearest = chunky datamosh
        cols = np.array(
            [INK, INK, [16, 22, 30], CYAN, MAG, ACID, BONE, [40, 8, 20], GOLD, RED],
            np.float32,
        )
        lw, lh = max(8, sw // 14), max(8, sh // 9)
        idx = self.rng.integers(0, len(cols), size=(lh, lw))
        # bias toward dark so the slab reads as mostly broken signal
        dark = self.rng.random((lh, lw)) < 0.55
        idx[dark] = 0
        low = cols[idx]
        tex = np.asarray(
            Image.fromarray(low.astype(np.uint8)).resize((sw, sh), Image.NEAREST),
            np.float32,
        )
        # horizontal signal streaks
        for _ in range(sh // 9):
            y = self.rng.integers(0, sh)
            x0 = self.rng.integers(0, sw - 6)
            run = self.rng.integers(8, sw // 2)
            c = cols[self.rng.integers(3, len(cols))]
            tex[y, x0:x0 + run] = c * 0.9
        self.slab_tex = tex
        # precompute per-frame datamosh smear spec
        self.smears = []
        for _ in range(14):
            self.smears.append((
                int(self.rng.integers(0, sh)),          # row
                int(self.rng.integers(10, sh // 3)),    # run
                int(self.rng.integers(-18, 18)),        # dx per step
                float(self.rng.random()),               # phase
            ))

    # --- paint drips down from the top edge ---
    def _drips(self, W, H):
        cols = [RED, MAG, CYAN, WHITE, ACID, RED, MAG]
        self.drips = []
        xs = np.linspace(0.06, 0.95, len(cols))
        for c, xf in zip(cols, xs):
            x = int(xf * W + self.rng.integers(-14, 14))
            w = int(self.rng.integers(5, 12))
            length = int(self.rng.integers(int(H * 0.10), int(H * 0.34)))
            loops = int(self.rng.integers(1, 3))
            self.drips.append((x, w, length, c, loops, float(self.rng.random())))

    # --- big floating glyphs on closed Lissajous paths ---
    def _numbers(self, W, H):
        specs = [
            ("0", 250, MAG,  0.18, 0.30),
            ("6", 200, CYAN, 0.78, 0.24),
            ("X", 150, ACID, 0.50, 0.66),
            ("3", 120, GOLD, 0.86, 0.70),
        ]
        self.numbers = []
        for ch, sz, col, xf, yf in specs:
            self.numbers.append((
                ch, sz, col,
                xf * W, yf * H,
                self.rng.uniform(10, 26), self.rng.uniform(10, 24),  # amplitudes
                self.rng.uniform(0, 6.28), self.rng.uniform(0, 6.28),  # phases
            ))

    # --- scrolling monospace HUD text on the right edge ---
    def _hud(self):
        self.hud = [
            "SYS::ENTROPY +0.41",
            "node 6/13 lost",
            "0x4F2A  drift",
            "render: messy",
            "stake -> 0.000",
            "ping 999ms",
            "frame torn",
            "// the game",
            "buffer: NULL",
            "decay  ++",
            "seed 0x07",
            "loss 1.000",
        ]

    # --- red spray-paint tally (rough strokes + spray dots), drawn once ---
    def _graffiti(self, W, H):
        layer, d = new_layer(W, H)
        ox, oy = int(W * 0.05), int(H * 0.30)
        strokes = [
            [(0, 0), (4, 60), (-2, 120)],
            [(26, -4), (30, 58), (24, 120)],
            [(52, 0), (58, 62), (50, 122)],
            [(-8, 132), (70, 120)],   # slash through (tally of 4)
        ]
        for path in strokes:
            pts = [(ox + p[0], oy + p[1]) for p in path]
            for a, b in zip(pts, pts[1:]):
                steps = 26
                for i in range(steps):
                    x = a[0] + (b[0] - a[0]) * i / steps + self.rng.integers(-3, 3)
                    y = a[1] + (b[1] - a[1]) * i / steps + self.rng.integers(-3, 3)
                    r = self.rng.integers(4, 8)
                    d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(RED, 235))
            # spray overspray
            for _ in range(140):
                x = pts[0][0] + self.rng.integers(-12, 70)
                y = pts[0][1] + self.rng.integers(-12, 130)
                if self.rng.random() < 0.5:
                    d.point((x, y), fill=rgba(RED, self.rng.integers(40, 150)))
        self.graffiti = layer.filter(ImageFilter.GaussianBlur(0.5))

    # --- pixel-sort segments (row & column streaks), gated by phase ---
    def _sort_segments(self, W, H):
        self.sorts = []
        for _ in range(120):
            row = int(self.rng.integers(int(H * 0.12), int(H * 0.92)))
            x0 = int(self.rng.integers(0, W - 40))
            x1 = min(W, x0 + int(self.rng.integers(40, 220)))
            self.sorts.append((row, x0, x1, float(self.rng.random())))
        self.vsorts = []
        for _ in range(40):
            col = int(self.rng.integers(int(W * 0.60), int(W * 0.99)))
            y0 = int(self.rng.integers(int(H * 0.14), int(H * 0.6)))
            y1 = min(H, y0 + int(self.rng.integers(40, 180)))
            self.vsorts.append((col, y0, y1, float(self.rng.random())))

    # --- horizontal block-displacement tears ---
    def _blocks(self, W, H):
        self.blocks = []
        for _ in range(10):
            y0 = int(self.rng.integers(int(H * 0.10), int(H * 0.90)))
            y1 = min(H, y0 + int(self.rng.integers(4, 26)))
            amp = int(self.rng.integers(8, 40))
            phase = float(self.rng.random())
            chan = self.rng.choice([None, 0, 2])
            self.blocks.append((y0, y1, amp, phase, chan))

    # --- decay roses at the base ---
    def _roses(self, W, H):
        self.rose_pos = [
            (int(W * 0.90), int(H * 0.80), 30),
            (int(W * 0.86), int(H * 0.86), 20),
            (int(W * 0.12), int(H * 0.88), 22),
        ]

    # --- monolith cracks & chips (static geometry) ---
    def _monolith_detail(self, W, H):
        self.cracks = []
        for _ in range(5):
            x = self.rng.uniform(0.40, 0.58) * W
            pts = [(x, self.rng.uniform(0.30, 0.45) * H)]
            for _ in range(5):
                x += self.rng.uniform(-16, 16)
                pts.append((x, pts[-1][1] + self.rng.uniform(20, 46)))
            self.cracks.append(pts)


# --------------------------------------------------------------------------- #
# layer builders
# --------------------------------------------------------------------------- #
def floor_layer(A, t):
    W, H = A.W, A.H
    horizon = 0.60 * H
    cx = W * 0.5
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    hy = yy - horizon
    mask = hy > 1
    C = H * 0.55
    rv = np.where(mask, C / (hy + 1e-3), 0.0)
    ru = (xx - cx) * rv / (W * 0.55)
    cell = 0.62
    scroll = t * 2 * cell                      # 2 cells / loop -> seamless
    checker = ((np.floor(ru / cell) + np.floor((rv + scroll) / cell)) % 2).astype(np.float32)
    fog = np.clip(hy / (H - horizon), 0, 1)
    white = np.array([205, 210, 214], np.float32)
    dark = np.array([12, 14, 20], np.float32)
    base = dark[None, None, :] * (1 - checker[..., None]) + white[None, None, :] * checker[..., None]
    base *= (0.10 + 0.90 * fog)[..., None]
    edge = 1 - np.clip((np.abs(xx - cx) / (W * 0.5)) - 0.35, 0, 1) * 0.9
    alpha = mask.astype(np.float32) * (0.12 + 0.85 * fog) * edge
    out = np.zeros((H, W, 4), np.float32)
    out[..., :3] = base
    out[..., 3] = np.clip(alpha, 0, 1) * 255
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def monolith_layer(A, t):
    W, H = A.W, A.H
    cx = W * 0.50
    base_y, top_y = 0.84 * H, 0.18 * H
    half_b, half_t = 0.135 * W, 0.052 * W
    # front face (slightly irregular taper)
    front = [
        (cx - half_t, top_y), (cx + half_t * 0.9, top_y + 4),
        (cx + half_b * 0.86, base_y), (cx - half_b, base_y),
    ]
    side = [
        (cx + half_t * 0.9, top_y + 4), (cx + half_t * 1.5, top_y + 18),
        (cx + half_b * 1.18, base_y), (cx + half_b * 0.86, base_y),
    ]
    cap = [
        (cx - half_t, top_y), (cx + half_t * 0.9, top_y + 4),
        (cx + half_t * 1.5, top_y + 18), (cx - half_t * 0.5, top_y + 12),
    ]

    layer, d = new_layer(W, H)

    # contact shadow on the floor
    sh, sd = new_layer(W, H)
    sd.ellipse([cx - half_b * 1.5, base_y - 16, cx + half_b * 1.7, base_y + 40],
               fill=(0, 0, 0, 150))
    layer = Image.alpha_composite(layer, sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(layer)

    # diagonal stone gradient through a polygon mask
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(front, fill=255)
    ImageDraw.Draw(mask).polygon(side, fill=255)
    ImageDraw.Draw(mask).polygon(cap, fill=255)
    gy, gx = np.mgrid[0:H, 0:W].astype(np.float32)
    grad = np.clip((gx - (cx - half_b)) / (2.4 * half_b) * 0.6
                   + (gy - top_y) / (base_y - top_y) * 0.5, 0, 1)
    stone = BONE[None, None, :] * (1 - grad[..., None]) + BONE_SH[None, None, :] * grad[..., None]
    stone_img = Image.fromarray(stone.astype(np.uint8), "RGB").convert("RGBA")
    layer.paste(stone_img, (0, 0), mask)
    d = ImageDraw.Draw(layer)

    # plane separation: darken the side face, lighten the cap
    d.polygon(side, fill=(0, 0, 0, 90))
    d.polygon(cap, fill=(255, 250, 240, 70))

    # rust / moss streaks
    for i in range(7):
        x = cx - half_b + i * (2 * half_b / 7) + (i % 2) * 6
        col = RUST if i % 2 else (70, 96, 60)
        d.line([(x, top_y + 40), (x + 4, base_y - 8)], fill=rgba(col, 60), width=3)

    # cracks + chips
    for pts in A.cracks:
        d.line(pts, fill=(20, 18, 16, 200), width=2)
        d.line([(p[0] + 1, p[1] + 1) for p in pts], fill=(255, 250, 240, 60), width=1)
    d.polygon([(cx + half_b * 0.4, base_y * 0.62),
               (cx + half_b * 0.62, base_y * 0.6),
               (cx + half_b * 0.52, base_y * 0.7)], fill=(10, 10, 12, 220))
    d.polygon([(cx - half_t * 0.8, top_y + 30),
               (cx - half_t * 0.2, top_y + 26),
               (cx - half_t * 0.5, top_y + 60)], fill=(10, 10, 12, 200))

    # upper-left rim light
    d.line([front[0], front[3]], fill=(255, 252, 245, 120), width=3)

    # faint cyan halo behind the head (subtle pulse)
    halo, hd = new_layer(W, H)
    pulse = int(60 + 30 * math.sin(2 * math.pi * t))
    hd.ellipse([cx - 70, top_y - 46, cx + 70, top_y + 60], outline=rgba(CYAN, pulse), width=6)
    halo = halo.filter(ImageFilter.GaussianBlur(7))
    return Image.alpha_composite(halo, layer)


def panel_layer(A, t):
    W, H = A.W, A.H
    x0, y0, x1, y1 = int(W * 0.035), int(H * 0.30), int(W * 0.32), int(H * 0.66)
    layer, d = new_layer(W, H)
    # board
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, fill=(12, 14, 17, 235),
                        outline=(60, 66, 72, 255), width=3)
    # neon face on its own layer (for glow)
    face, fd = new_layer(W, H)
    cxp, cyp = (x0 + x1) // 2, (y0 + y1) // 2 - 8
    rx, ry = (x1 - x0) * 0.30, (y1 - y0) * 0.34
    fd.ellipse([cxp - rx, cyp - ry, cxp + rx, cyp + ry], outline=rgba(CYAN, 255), width=4)
    # eyes
    for sx in (-0.42, 0.42):
        ex = cxp + sx * rx
        fd.ellipse([ex - 13, cyp - 8, ex + 13, cyp + 8], outline=rgba(MAG, 255), width=3)
        fd.ellipse([ex - 3, cyp - 3, ex + 3, cyp + 3], fill=rgba(MAG, 255))
        fd.line([(ex - 16, cyp - 18), (ex + 12, cyp - 14)], fill=rgba(CYAN, 255), width=3)
    # nose + mouth + third eye
    fd.line([(cxp, cyp - 2), (cxp - 9, cyp + 20), (cxp + 8, cyp + 22)], fill=rgba(ACID, 255), width=3)
    fd.arc([cxp - 26, cyp + 18, cxp + 26, cyp + 52], 20, 160, fill=rgba(ACID, 255), width=4)
    fd.ellipse([cxp - 6, cyp - ry * 0.7, cxp + 6, cyp - ry * 0.7 + 12], outline=rgba(GOLD, 255), width=3)
    # node grid bottom-left of board
    gx0, gy0 = x0 + 16, y1 - 46
    for r in range(3):
        for c in range(4):
            px, py = gx0 + c * 22, gy0 + r * 16
            fd.ellipse([px - 2, py - 2, px + 2, py + 2], fill=rgba(ACID, 230))
            if c < 3:
                fd.line([(px, py), (px + 22, py)], fill=rgba(ACID, 90), width=1)

    bloom = face.filter(ImageFilter.GaussianBlur(11))   # wide halo
    glow = face.filter(ImageFilter.GaussianBlur(4))      # tight glow
    face_full = Image.alpha_composite(bloom, glow)
    face_full = Image.alpha_composite(face_full, face)   # crisp core on top
    layer = Image.alpha_composite(layer, face_full)

    # flicker: occasional brownout (keep the face mostly lit)
    f = 0.86 + 0.14 * math.sin(2 * math.pi * 3 * t)
    if math.sin(2 * math.pi * (t + 0.13)) > 0.93:
        f *= 0.45
    arr = np.asarray(layer).astype(np.float32)
    arr[..., 3] *= f
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def slab_into(base, A, t):
    """procedural datamosh slab, composited directly into the base float array."""
    bx, by, sw, sh = A.slab_box
    tex = A.slab_tex.copy()
    tex = np.roll(tex, int(t * sh), axis=0)               # seamless vertical scroll
    # per-frame I-frame style smears
    for row, run, dx, ph in A.smears:
        amt = smooth(math.sin(2 * math.pi * (t + ph)) * 0.5 + 0.5)
        if amt < 0.35:
            continue
        r = int(run * amt)
        src = tex[row].copy()
        for k in range(r):
            yy = (row + k) % sh
            tex[yy] = np.roll(src, int(dx * k / max(1, r)), axis=0)
    # scanline darkening inside slab
    tex[::3] *= 0.7
    region = base[by:by + sh, bx:bx + sw]
    a = 0.92
    base[by:by + sh, bx:bx + sw] = region * (1 - a) + tex * a
    # bright edge seam on the left of the slab
    base[by:by + sh, bx:bx + 2] = np.array(CYAN, np.float32)
    return base


def drips_layer(A, t):
    W, H = A.W, A.H
    layer, d = new_layer(W, H)
    for x, w, length, c, loops, ph in A.drips:
        # the trail
        d.line([(x, 0), (x, length)], fill=rgba(c, 200), width=w)
        d.ellipse([x - w // 2, 0, x + w // 2, w], fill=rgba(c, 200))
        # travelling bead (loops)
        bp = ((t * loops + ph) % 1.0)
        by = int(bp * (length + 18))
        br = w * 0.9 + 2
        d.ellipse([x - br, by - br, x + br, by + br], fill=rgba(c, 235))
        d.ellipse([x - br * 0.4, by - br * 0.5, x, by], fill=(255, 255, 255, 150))
    return layer.filter(ImageFilter.GaussianBlur(0.4))


def numbers_layer(A, t):
    W, H = A.W, A.H
    layer, d = new_layer(W, H)
    for ch, sz, col, x0, y0, ax, ay, p1, p2 in A.numbers:
        x = x0 + ax * math.sin(2 * math.pi * t + p1)
        y = y0 + ay * math.sin(4 * math.pi * t + p2)
        ft = font(DISPLAY, sz)
        # chromatic ghosts then the glyph
        d.text((x - 4, y), ch, font=ft, fill=(*MAG[:3], 90), anchor="mm")
        d.text((x + 4, y), ch, font=ft, fill=(*CYAN[:3], 90), anchor="mm")
        d.text((x, y), ch, font=ft, fill=(*col, 70), anchor="mm")
        d.text((x, y), ch, font=ft, fill=(255, 255, 255, 28), anchor="mm",
               stroke_width=2, stroke_fill=(*col, 120))
    return layer


def hud_layer(A, t):
    W, H = A.W, A.H
    layer, d = new_layer(W, H)
    ft = font(MONO_R, 13)
    line_h = 20
    x = int(W * 0.80)
    n = len(A.hud)
    span = n * line_h
    base_y = int(H * 0.16)
    off = (t * span) % span
    for i in range(n + 2):
        s = A.hud[(i) % n]
        y = base_y + i * line_h - off
        if -line_h < y < H * 0.74:
            d.text((x, y), s, font=ft, fill=(*ACID, 150))
    # title block, lower-left
    d.text((int(W * 0.05), int(H * 0.90)), "THE GAME / SYSTEM DECAY",
           font=font(COND, 26), fill=(*BONE.astype(int), 230))
    d.text((int(W * 0.05), int(H * 0.945)), "loop 001 — procedural collage",
           font=font(MONO_R, 12), fill=(*CYAN, 170))
    return layer


def roses_layer(A):
    W, H = A.W, A.H
    layer, d = new_layer(W, H)
    for (cx, cy, R) in A.rose_pos:
        # stem
        d.line([(cx, cy), (cx - 4, cy + R * 1.8)], fill=rgba((40, 80, 44), 220), width=4)
        # leaves
        d.polygon([(cx - 4, cy + R), (cx - 24, cy + R - 6), (cx - 6, cy + R + 8)],
                  fill=rgba((48, 96, 52), 220))
        # petals: outer dark -> inner bright
        for ring, (rad, col, a) in enumerate([
            (R, (120, 8, 24), 235), (R * 0.7, (180, 18, 34), 235),
            (R * 0.42, (224, 40, 56), 235)
        ]):
            for k in range(8):
                ang = k / 8 * 2 * math.pi + ring * 0.4
                px = cx + math.cos(ang) * rad * 0.45
                py = cy + math.sin(ang) * rad * 0.45
                d.ellipse([px - rad * 0.5, py - rad * 0.6, px + rad * 0.5, py + rad * 0.6],
                          fill=rgba(col, a))
        d.ellipse([cx - R * 0.16, cy - R * 0.16, cx + R * 0.16, cy + R * 0.16],
                  fill=rgba((60, 4, 12), 255))
    return layer


# --------------------------------------------------------------------------- #
# glitch post passes (numpy, in-place on float [H,W,3])
# --------------------------------------------------------------------------- #
def pixel_sort(arr, A, t):
    lum = arr @ np.array([0.299, 0.587, 0.114], np.float32)
    for row, x0, x1, ph in A.sorts:
        a = math.sin(2 * math.pi * (t + ph))
        if a < 0.45:
            continue
        w = smooth((a - 0.45) / 0.55)
        seg = arr[row, x0:x1]
        order = np.argsort(lum[row, x0:x1])
        arr[row, x0:x1] = seg * (1 - w) + seg[order] * w
    for col, y0, y1, ph in A.vsorts:
        a = math.sin(2 * math.pi * (t + ph) + 1.0)
        if a < 0.55:
            continue
        w = smooth((a - 0.55) / 0.45)
        seg = arr[y0:y1, col]
        order = np.argsort(lum[y0:y1, col])
        arr[y0:y1, col] = seg * (1 - w) + seg[order] * w
    return arr


def block_displace(arr, A, t):
    for y0, y1, amp, ph, chan in A.blocks:
        sh = int(amp * math.sin(2 * math.pi * (t + ph)))
        if sh == 0:
            continue
        if chan is None:
            arr[y0:y1] = np.roll(arr[y0:y1], sh, axis=1)
        else:
            arr[y0:y1, :, chan] = np.roll(arr[y0:y1, :, chan], sh, axis=1)
    return arr


def rgb_split(arr, t):
    dx = int(round(2 + 3 * (0.5 + 0.5 * math.sin(2 * math.pi * t))))
    arr[..., 0] = np.roll(arr[..., 0], dx, axis=1)
    arr[..., 2] = np.roll(arr[..., 2], -dx, axis=1)
    return arr


def scanlines(arr, t):
    H = arr.shape[0]
    arr[::2] *= 0.84
    y = np.arange(H)[:, None, None].astype(np.float32)
    band = (t * H) % H
    dist = np.abs(y - band)
    dist = np.minimum(dist, H - dist)
    glow = np.clip(1 - dist / 26, 0, 1) ** 2 * 38
    arr += glow
    return arr


def render(A, t, frame):
    W, H = A.W, A.H
    base = A.bg.copy()
    base = over(base, floor_layer(A, t))
    base = slab_into(base, A, t)
    base = over(base, monolith_layer(A, t))
    base = over(base, panel_layer(A, t))
    base = over(base, roses_layer(A))
    base = over(base, drips_layer(A, t))
    base = over(base, numbers_layer(A, t))
    base = over(base, hud_layer(A, t))
    base = over(base, A.graffiti)

    # glitch passes
    base = block_displace(base, A, t)
    base = pixel_sort(base, A, t)
    base = rgb_split(base, t)
    base = scanlines(base, t)
    base += A.grains[frame % len(A.grains)]
    base *= A.vig

    # final grade: gentle contrast + saturation lift (genre punch)
    base = (base - 118) * 1.12 + 122
    luma = (base @ np.array([0.299, 0.587, 0.114], np.float32))[..., None]
    base = luma + (base - luma) * 1.22
    return np.clip(base, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------- #
# output
# --------------------------------------------------------------------------- #
def build_palette(frames):
    # global adaptive palette from a montage -> stable colours, no flicker
    n = len(frames)
    pick = [frames[i] for i in range(0, n, max(1, n // 6))]
    cols = int(math.ceil(math.sqrt(len(pick))))
    cw, ch = frames[0].size
    mont = Image.new("RGB", (cw * cols, ch * cols))
    for i, fr in enumerate(pick):
        mont.paste(fr, ((i % cols) * cw, (i // cols) * ch))
    return mont.quantize(colors=256, method=Image.MEDIANCUT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=600)
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--gif-size", type=int, default=480)
    ap.add_argument("--out", default="out")
    ap.add_argument("--poster", type=float, default=None)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    A = Assets(args.size, args.size)

    if args.poster is not None:
        img = Image.fromarray(render(A, args.poster % 1.0, 0))
        p = os.path.join(args.out, "poster.png")
        img.save(p)
        print("wrote", p)
        return

    print(f"rendering {args.frames} frames @ {args.size}px ...")
    frames = []
    for i in range(args.frames):
        t = i / args.frames
        frames.append(Image.fromarray(render(A, t, i)))
        if (i + 1) % 8 == 0:
            print(f"  {i+1}/{args.frames}")

    frames[0].save(os.path.join(args.out, "poster.png"))

    pal = build_palette(frames)
    gif_frames = [
        f.resize((args.gif_size, args.gif_size), Image.LANCZOS)
         .quantize(palette=pal, dither=Image.NONE)
        for f in frames
    ]
    dur = int(1000 / args.fps)
    gpath = os.path.join(args.out, "glitch_collage.gif")
    gif_frames[0].save(gpath, save_all=True, append_images=gif_frames[1:],
                       duration=dur, loop=0, disposal=2, optimize=True)
    wpath = os.path.join(args.out, "glitch_collage.webp")
    frames[0].save(wpath, save_all=True, append_images=frames[1:],
                   duration=dur, loop=0, quality=82, method=4)
    for p in (gpath, wpath):
        print("wrote", p, f"({os.path.getsize(p)/1e6:.2f} MB)")


if __name__ == "__main__":
    main()
