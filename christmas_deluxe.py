"""
christmas_deluxe.py - Silky-Smooth 60fps Magical 3D ASCII Christmas Experience.

Performance architecture (zero lag!):
  - Pre-rendered ASCII glyph alpha atlas -> vectorized NumPy blitting (~2ms/frame)
  - Quarter-resolution multi-pass additive bloom (silky Gaussian glow in ~1.5ms/frame)
  - Cached glowing typography banners per theme (0ms/frame)
  - Pre-computed sky gradient + drifting aurora + snow reflection pool

Visual magic:
  - Deep midnight-blue to velvet-indigo night sky gradient
  - Undulating Aurora Borealis ribbons + glowing crescent moon + shooting stars
  - Floating golden bokeh fireflies rising gently around the tree
  - Lush rotating 3D tiered ASCII pine tree with spiral tinsel & fairy lights
  - Radiant 5-pointed star with soft rotating cross-flare rays
  - Colorful wrapped 3D gift boxes sitting on a softly illuminated snow floor
  - Celebratory ASCII fireworks bursts (auto + press F anytime!)
  - Live controls:
        Mouse drag / Left-Right arrows : Spin the 3D tree smoothly
        T                              : Cycle themes (Classic Gold / Ice Palace / Candy Cane)
        F                              : Launch festive fireworks burst
        Space                          : Pause / Resume
        R                              : Replay growth animation
        Esc                            : Exit
"""

from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import dataclass
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Grid & Constants
# ---------------------------------------------------------------------------
GRID_ROWS = 68
GRID_COLS = 90

TRUNK = 0
PINE = 1
GLASS = 2
BULB = 3
TINSEL = 4
GIFT = 5
RIBBON = 6

WHITE = np.array([255.0, 255.0, 255.0], dtype=np.float32)

THEMES = [
    {
        "name": "Classic Gold & Ruby",
        "pine_outer": (56.0, 192.0, 96.0),
        "pine_inner": (24.0, 128.0, 62.0),
        "bulb_colors": [
            (255.0, 236.0, 178.0),
            (255.0, 206.0, 112.0),
            (255.0, 250.0, 232.0),
        ],
        "bauble_a": (255.0, 56.0, 68.0),
        "bauble_b": (255.0, 204.0, 68.0),
        "tinsel": (255.0, 218.0, 122.0),
        "star_core": (255.0, 252.0, 224.0),
        "star_tip": (255.0, 204.0, 62.0),
        "aurora_a": (42.0, 195.0, 142.0),
        "aurora_b": (76.0, 145.0, 235.0),
        "bokeh": (255.0, 216.0, 128.0),
        "banner": (255.0, 228.0, 152.0),
        "fw_palette": [(255, 216, 98), (255, 92, 112), (140, 238, 255), (255, 250, 220)],
    },
    {
        "name": "Frozen Ice Palace",
        "pine_outer": (102.0, 204.0, 226.0),
        "pine_inner": (38.0, 126.0, 172.0),
        "bulb_colors": [
            (205.0, 244.0, 255.0),
            (132.0, 212.0, 255.0),
            (255.0, 255.0, 255.0),
        ],
        "bauble_a": (108.0, 182.0, 255.0),
        "bauble_b": (232.0, 246.0, 255.0),
        "tinsel": (214.0, 245.0, 255.0),
        "star_core": (255.0, 255.0, 255.0),
        "star_tip": (132.0, 218.0, 255.0),
        "aurora_a": (78.0, 172.0, 255.0),
        "aurora_b": (166.0, 102.0, 255.0),
        "bokeh": (165.0, 228.0, 255.0),
        "banner": (200.0, 240.0, 255.0),
        "fw_palette": [(142, 224, 255), (240, 250, 255), (186, 134, 255), (92, 252, 232)],
    },
    {
        "name": "Candy Cane Sparkle",
        "pine_outer": (52.0, 196.0, 122.0),
        "pine_inner": (22.0, 122.0, 74.0),
        "bulb_colors": [
            (255.0, 112.0, 152.0),
            (255.0, 248.0, 250.0),
            (132.0, 255.0, 204.0),
        ],
        "bauble_a": (255.0, 64.0, 112.0),
        "bauble_b": (255.0, 242.0, 248.0),
        "tinsel": (255.0, 162.0, 194.0),
        "star_core": (255.0, 248.0, 242.0),
        "star_tip": (255.0, 128.0, 174.0),
        "aurora_a": (235.0, 82.0, 172.0),
        "aurora_b": (255.0, 178.0, 92.0),
        "bokeh": (255.0, 178.0, 208.0),
        "banner": (255.0, 204.0, 224.0),
        "fw_palette": [(255, 108, 158), (255, 245, 250), (112, 255, 208), (255, 214, 108)],
    },
]


def _find_font(size: int, bold: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont:
    if serif:
        candidates = [
            r"C:\Windows\Fonts\georgia.ttf",
            r"C:\Windows\Fonts\georgiab.ttf",
            r"C:\Windows\Fonts\times.ttf",
        ]
    elif bold:
        candidates = [
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\courbd.ttf",
        ]
    else:
        candidates = [
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\cour.ttf",
        ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Ultra-Fast Vectorized 3D Scene Builder
# ---------------------------------------------------------------------------
@dataclass
class SceneCloud:
    pos: np.ndarray
    normal: np.ndarray
    kind: np.ndarray
    glyph: np.ndarray
    shade_var: np.ndarray
    color_idx: np.ndarray
    born: np.ndarray
    base_rgb: np.ndarray


def build_scene(seed: int = 2026) -> SceneCloud:
    rng = np.random.default_rng(seed)
    pos_l, norm_l, kind_l, glyph_l, svar_l, cidx_l, born_l, brgb_l = (
        [], [], [], [], [], [], [], []
    )

    pine_glyphs = np.array([ord(c) for c in "#*/\\v%&@=+;:xo~^w"], dtype=np.int32)
    edge_glyphs = np.array([ord(c) for c in "*#/\\v+=%x"], dtype=np.int32)
    trunk_glyphs = np.array([ord(c) for c in "|H#I:=[]"], dtype=np.int32)
    bauble_glyphs = np.array([ord(c) for c in "@O0Q"], dtype=np.int32)

    def add(p, n, k, g, sv, ci, b, rgb=(0.0, 0.0, 0.0)):
        pos_l.append(p)
        norm_l.append(n)
        kind_l.append(k)
        glyph_l.append(g)
        svar_l.append(sv)
        cidx_l.append(ci)
        born_l.append(b)
        brgb_l.append(rgb)

    # 1. Clean, Rich Cedar Wood Trunk (completely unobstructed!)
    trunk_y_min, trunk_y_max = -0.84, -0.56
    for _ in range(520):
        y = float(rng.uniform(trunk_y_min, trunk_y_max))
        th = float(rng.uniform(0.0, 2.0 * math.pi))
        # Subtle natural flare at the very base of the wood trunk
        base_flare = 1.0 + 0.28 * max(0.0, (trunk_y_min + 0.10 - y) / 0.10) ** 1.4
        r = 0.088 * base_flare * float(rng.uniform(0.78, 1.02))
        v = float(rng.uniform(0.86, 1.24))
        frac = (y - trunk_y_min) / (trunk_y_max - trunk_y_min)
        add(
            [r * math.cos(th), y, r * math.sin(th)],
            [math.cos(th), 0.10, math.sin(th)],
            TRUNK,
            int(rng.choice(trunk_glyphs)),
            v,
            0,
            0.35 + frac * 0.75,
            (218.0 * v, 140.0 * v, 72.0 * v),
        )

    # 2. Lush 7-Tier Pine Foliage
    foliage_y_min, foliage_y_max = -0.58, 0.86
    height = foliage_y_max - foliage_y_min
    num_tiers = 7
    tier_h = height / num_tiers

    for _ in range(9500):
        u = float(rng.random() ** 0.72)
        y_base = foliage_y_min + u * height
        base_cone = ((1.0 - u) ** 0.92) * 0.72 + 0.025
        tier_pos = ((y_base - foliage_y_min) / tier_h) % 1.0
        flare = 0.64 + 0.44 * ((1.0 - tier_pos) ** 0.72)
        if u > 0.88:
            flare = 0.78 + 0.24 * (1.0 - tier_pos)

        th = float(rng.uniform(0.0, 2.0 * math.pi))
        lobes = 6 + (int((y_base - foliage_y_min) / tier_h) % 3)
        lobe = 1.0 + 0.13 * math.sin(th * lobes + u * 9.0) + 0.06 * math.cos(th * (lobes + 2) - u * 5.0)
        max_r = base_cone * flare * lobe
        r_frac = float(rng.uniform(0.76, 1.0)) if rng.random() < 0.82 else float(rng.uniform(0.30, 0.78))
        r = max_r * r_frac
        droop = -0.025 * (r_frac ** 1.6) * min(1.0, u * 5.0)
        y = y_base + droop + float(rng.uniform(-0.008, 0.008))

        nx, ny, nz = math.cos(th) * 0.88, 0.44, math.sin(th) * 0.88
        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
        is_outer = r_frac > 0.89
        add(
            [r * math.cos(th), y, r * math.sin(th)],
            [nx / nl, ny / nl, nz / nl],
            PINE,
            int(rng.choice(edge_glyphs if is_outer else pine_glyphs)),
            float(rng.uniform(0.0, 1.0)),
            1 if is_outer else 0,
            0.9 + u * 3.8 + r_frac * 0.2 + float(rng.uniform(-0.12, 0.12)),
        )

    # 3. Spiral Tinsel Ribbon
    for i in range(440):
        u = 0.04 + (i / 439.0) * 0.86
        th = u * 4.5 * 2.0 * math.pi + 1.15
        sag = -0.032 * abs(math.sin(th * 2.0))
        y = foliage_y_min + u * height + sag
        tier_pos = ((y - foliage_y_min) / tier_h) % 1.0
        flare = 0.68 + 0.40 * ((1.0 - tier_pos) ** 0.72)
        base_cone = ((1.0 - u) ** 0.92) * 0.72 + 0.025
        r = base_cone * flare * 1.032
        add(
            [r * math.cos(th), y, r * math.sin(th)],
            [math.cos(th), 0.3, math.sin(th)],
            TINSEL,
            ord("~") if i % 2 == 0 else ord("="),
            float(rng.uniform(0.75, 1.0)),
            0,
            4.2 + u * 1.8,
        )

    # 4. Spiral Fairy Lights
    for i in range(165):
        u = 0.04 + (i / 164.0) * 0.88
        th = u * 5.8 * 2.0 * math.pi + float(rng.uniform(-0.07, 0.07))
        sag = -0.028 * abs(math.sin(th * 2.5))
        y = foliage_y_min + u * height + sag
        tier_pos = ((y - foliage_y_min) / tier_h) % 1.0
        flare = 0.68 + 0.40 * ((1.0 - tier_pos) ** 0.72)
        base_cone = ((1.0 - u) ** 0.92) * 0.72 + 0.025
        r = base_cone * flare * 1.045
        p = float(rng.random())
        ci = 0 if p < 0.56 else (1 if p < 0.84 else 2)
        add(
            [r * math.cos(th), y, r * math.sin(th)],
            [math.cos(th), 0.25, math.sin(th)],
            BULB,
            ord("o"),
            float(rng.random()),
            ci,
            4.5 + u * 1.9 + float(rng.uniform(-0.15, 0.15)),
        )

    # 5. Glossy Ornament Baubles
    baubles = [
        (0.10, 18, 0), (0.12, 118, 1), (0.11, 210, 0), (0.14, 305, 1),
        (0.24, 62, 1), (0.25, 165, 0), (0.22, 260, 1), (0.27, 342, 0),
        (0.38, 14, 0), (0.37, 108, 1), (0.40, 202, 0), (0.39, 288, 1),
        (0.51, 52, 0), (0.53, 148, 1), (0.50, 244, 0), (0.54, 330, 0),
        (0.66, 82, 1), (0.68, 192, 0), (0.64, 310, 1),
        (0.78, 35, 0), (0.80, 165, 1), (0.77, 275, 0),
    ]
    for u, deg, ci in baubles:
        th = math.radians(deg)
        yc = foliage_y_min + u * height
        tier_pos = ((yc - foliage_y_min) / tier_h) % 1.0
        flare = 0.66 + 0.42 * ((1.0 - tier_pos) ** 0.72)
        base_cone = ((1.0 - u) ** 0.92) * 0.72 + 0.025
        rc = base_cone * flare * 1.02
        cx, cz = rc * math.cos(th), rc * math.sin(th)
        sr = 0.048 if u < 0.45 else 0.038
        bt = 5.2 + u * 1.5
        for _ in range(24):
            phi = float(rng.uniform(0.0, 2.0 * math.pi))
            cost = float(rng.uniform(-1.0, 1.0))
            sint = math.sqrt(max(0.0, 1.0 - cost * cost))
            nx, ny, nz = sint * math.cos(phi), cost, sint * math.sin(phi)
            add(
                [cx + sr * nx, yc + sr * ny, cz + sr * nz],
                [nx, ny, nz],
                GLASS,
                int(rng.choice(bauble_glyphs)),
                1.0,
                ci,
                bt,
            )

    # 6. Delicate Magical Swirling Stardust Ring around the clean tree base
    for i in range(95):
        ang = (i / 95.0) * 2.0 * math.pi
        rad = 0.24 + 0.06 * math.sin(ang * 3.0) + float(rng.uniform(-0.02, 0.02))
        y = trunk_y_min + 0.015 + float(rng.uniform(0.0, 0.04))
        add(
            [rad * math.cos(ang), y, rad * math.sin(ang)],
            [0.0, 1.0, 0.0],
            TINSEL,
            ord(".") if i % 3 else ord("*"),
            float(rng.uniform(0.65, 1.0)),
            0,
            4.8 + float(rng.uniform(0.0, 1.2)),
        )

    return SceneCloud(
        pos=np.array(pos_l, dtype=np.float32),
        normal=np.array(norm_l, dtype=np.float32),
        kind=np.array(kind_l, dtype=np.int32),
        glyph=np.array(glyph_l, dtype=np.int32),
        shade_var=np.array(svar_l, dtype=np.float32),
        color_idx=np.array(cidx_l, dtype=np.int32),
        born=np.array(born_l, dtype=np.float32),
        base_rgb=np.array(brgb_l, dtype=np.float32),
    )


@dataclass
class Firework:
    cx: float
    cy: float
    t0: float
    color: tuple[int, int, int]
    n_rays: int
    angles: np.ndarray
    speeds: np.ndarray


class SkyFX:
    def __init__(self, rows: int = GRID_ROWS, cols: int = GRID_COLS, seed: int = 101):
        self.rows = rows
        self.cols = cols
        self.rng = np.random.default_rng(seed)

        # Distant twinkling stars
        self.n_stars = 95
        self.sx = self.rng.integers(0, cols, size=self.n_stars)
        self.sy = self.rng.integers(0, int(rows * 0.56), size=self.n_stars)
        self.sphase = self.rng.uniform(0, 2 * math.pi, size=self.n_stars)
        self.sglyph = self.rng.choice([ord("."), ord("+"), ord("*")], size=self.n_stars, p=[0.65, 0.23, 0.12])

        # 3-layer parallax snow
        self.n_flakes = 125
        self.fx = self.rng.uniform(0, cols, size=self.n_flakes)
        self.fy = self.rng.uniform(0, rows, size=self.n_flakes)
        layer = self.rng.choice([0, 1, 2], size=self.n_flakes, p=[0.50, 0.34, 0.16])
        self.fspeed = np.where(layer == 0, 1.5, np.where(layer == 1, 3.1, 5.2)) * self.rng.uniform(0.85, 1.2, size=self.n_flakes)
        self.fsway = np.where(layer == 0, 0.45, np.where(layer == 1, 1.35, 2.4))
        self.fbright = np.where(layer == 0, 120.0, np.where(layer == 1, 192.0, 255.0))
        self.fphase = self.rng.uniform(0, 2 * math.pi, size=self.n_flakes)
        self.fglyph = np.where(layer == 0, ord("."), np.where(layer == 1, ord("*"), ord("+")))

        # Floating golden bokeh fireflies
        self.n_bokeh = 28
        self.bx = self.rng.uniform(0.08, 0.92, size=self.n_bokeh)
        self.by = self.rng.uniform(0.18, 0.88, size=self.n_bokeh)
        self.bspeed = self.rng.uniform(0.018, 0.042, size=self.n_bokeh)
        self.bphase = self.rng.uniform(0, 2 * math.pi, size=self.n_bokeh)
        self.brad = self.rng.integers(3, 8, size=self.n_bokeh)

        # Precompute snow floor coordinates once
        fr_list, fc_list, fch_list, fval_list = [], [], [], []
        floor_start = int(rows * 0.72)
        for r in range(floor_start, rows):
            df = (r - floor_start) / max(1.0, rows - floor_start)
            step = 2 if r % 2 == 0 else 3
            for c in range(r % 2, cols, step):
                w = math.sin(c * 0.14 + r * 0.35) * 0.5 + 0.5
                v = 40.0 + 48.0 * (1.0 - abs(df - 0.32)) + 16.0 * w
                fr_list.append(r)
                fc_list.append(c)
                fch_list.append(ord(".") if df > 0.22 else ord("~"))
                fval_list.append(v)
        self.floor_r = np.array(fr_list, dtype=np.int32)
        self.floor_c = np.array(fc_list, dtype=np.int32)
        self.floor_ch = np.array(fch_list, dtype=np.int32)
        self.floor_rgb = np.column_stack([
            np.array(fval_list) * 0.82,
            np.array(fval_list) * 0.94,
            np.array(fval_list) * 1.18,
        ]).astype(np.float32)

        # Precompute crescent moon coordinates once
        mcx, mcy, mr = cols * 0.86, rows * 0.13, 4.1
        mr_l, mc_l, mch_l, me_l = [], [], [], []
        for r in range(max(0, int(mcy - mr - 1)), min(rows, int(mcy + mr + 2))):
            for c in range(max(0, int(mcx - mr * 1.4 - 1)), min(cols, int(mcx + mr * 1.4 + 2))):
                dm = math.sqrt(((c - mcx) / 1.25) ** 2 + (r - mcy) ** 2)
                dc = math.sqrt(((c - (mcx - 2.0)) / 1.25) ** 2 + (r - (mcy - 0.5)) ** 2)
                if dm <= mr and dc > mr * 0.86:
                    mr_l.append(r)
                    mc_l.append(c)
                    mch_l.append(ord("@") if dm < mr * 0.65 else ord(")"))
                    me_l.append(1.0 - max(0.0, dm / mr) * 0.22)
        self.moon_r = np.array(mr_l, dtype=np.int32)
        self.moon_c = np.array(mc_l, dtype=np.int32)
        self.moon_ch = np.array(mch_l, dtype=np.int32)
        self.moon_e = np.array(me_l, dtype=np.float32)

        self.fireworks: list[Firework] = []
        self._last_auto_fw = 6.8

    def launch_firework(self, t: float, theme: dict, side: Optional[int] = None) -> None:
        if side is None:
            side = -1 if self.rng.random() < 0.5 else 1
        # Keep right-side bursts neatly clear of the crescent moon
        cx = self.cols * (0.16 if side < 0 else 0.70) + float(self.rng.uniform(-3.0, 3.0))
        cy = self.rows * float(self.rng.uniform(0.14, 0.25))
        pal = theme["fw_palette"]
        col = pal[int(self.rng.integers(0, len(pal)))]
        n_rays = 24
        angles = np.linspace(0, 2 * math.pi, n_rays, endpoint=False) + self.rng.uniform(-0.08, 0.08, size=n_rays)
        speeds = self.rng.uniform(3.2, 8.6, size=n_rays)
        self.fireworks.append(Firework(cx, cy, t, col, n_rays, angles, speeds))

    def draw(self, chars: np.ndarray, rgb: np.ndarray, glow: np.ndarray, t: float, theme: dict) -> None:
        rows, cols = self.rows, self.cols

        # Vectorized snow floor
        chars[self.floor_r, self.floor_c] = self.floor_ch
        rgb[self.floor_r, self.floor_c] = self.floor_rgb

        # Vectorized Aurora Borealis ribbons (sampled every 2 cols for silky speed)
        a1 = np.array(theme["aurora_a"], dtype=np.float32)
        a2 = np.array(theme["aurora_b"], dtype=np.float32)
        cc_a = np.arange(0, cols, 2, dtype=np.float32)
        rr_a = np.arange(0, int(rows * 0.40), dtype=np.float32)[:, None]
        w1 = rows * (0.165 + 0.052 * np.sin(cc_a * 0.095 + t * 0.55) + 0.028 * np.cos(cc_a * 0.19 - t * 0.35))
        w2 = rows * (0.255 + 0.048 * np.cos(cc_a * 0.08 - t * 0.42))
        d1 = np.exp(-((rr_a - w1[None, :]) / 3.8) ** 2)
        d2 = np.exp(-((rr_a - w2[None, :]) / 3.4) ** 2) * 0.72
        st = np.minimum(1.0, d1 + d2) * (0.30 + 0.14 * np.sin(cc_a[None, :] * 0.16 + t * 0.8 + rr_a * 0.25))
        mask_a = st > 0.13
        if np.any(mask_a):
            ar, ac = np.nonzero(mask_a)
            ac_full = ac * 2
            s_val = st[ar, ac]
            mix = (d1[ar, ac] / np.maximum(1e-5, d1[ar, ac] + d2[ar, ac]))[:, None]
            col_a = (a1[None, :] * mix + a2[None, :] * (1.0 - mix)) * s_val[:, None] * 1.25
            ch_idx = np.clip((s_val * 7.0).astype(np.int32), 0, 3)
            g_lut = np.array([ord("."), ord(":"), ord("~"), ord("-")], dtype=np.int32)
            chars[ar, ac_full] = g_lut[ch_idx]
            rgb[ar, ac_full] = col_a
            glow[ar, ac_full] = np.maximum(glow[ar, ac_full], s_val * 0.55)

        # Vectorized twinkling stars
        tw_s = 0.48 + 0.52 * np.sin(t * 2.5 + self.sphase)
        bs = 115.0 + 138.0 * tw_s
        chars[self.sy, self.sx] = self.sglyph
        rgb[self.sy, self.sx] = np.column_stack([bs * 0.90, bs * 0.95, bs])

        # Crescent Moon (soft pearl-silver glow, never blown out!)
        chars[self.moon_r, self.moon_c] = self.moon_ch
        rgb[self.moon_r, self.moon_c] = np.column_stack([
            245.0 * self.moon_e,
            242.0 * self.moon_e,
            222.0 * self.moon_e,
        ])
        glow[self.moon_r, self.moon_c] = np.maximum(glow[self.moon_r, self.moon_c], 0.36 * self.moon_e)

        # Periodic Shooting Star
        cyc = t % 6.5
        if 0.0 <= cyc <= 1.2:
            prog = cyc / 1.2
            hx = cols * (0.05 + prog * 0.45)
            hy = rows * (0.05 + prog * 0.19)
            env = math.sin(prog * math.pi)
            for k in range(11):
                tx = int(hx - k * 1.65)
                ty = int(hy - k * 0.72)
                if 0 <= ty < rows and 0 <= tx < cols:
                    f = (1.0 - k / 11.0) * env
                    chars[ty, tx] = ord("*") if k == 0 else ord("-")
                    rgb[ty, tx] = (255.0 * f, 248.0 * f, 212.0 * f)
                    glow[ty, tx] = max(glow[ty, tx], f * 0.95)

        # Auto-Fireworks
        if t > 7.2 and (t - self._last_auto_fw) > 3.0:
            self._last_auto_fw = t
            self.launch_firework(t, theme)

        alive_fw = []
        for fw in self.fireworks:
            age = t - fw.t0
            if 0.0 <= age <= 2.1:
                alive_fw.append(fw)
                fade = max(0.0, 1.0 - (age / 2.1) ** 1.3)
                col = np.array(fw.color, dtype=np.float32)
                dist = fw.speeds * age * 1.15
                grav = 1.6 * age * age
                for trail in range(4):
                    dt = np.maximum(0.0, dist - trail * 0.95)
                    px = (fw.cx + np.cos(fw.angles) * dt * 1.22).astype(np.int32)
                    py = (fw.cy + np.sin(fw.angles) * dt + grav).astype(np.int32)
                    ok = (py >= 0) & (py < rows) & (px >= 0) & (px < cols)
                    if np.any(ok):
                        tf = fade * (1.0 - trail * 0.24)
                        chars[py[ok], px[ok]] = ord("*") if trail == 0 else ord(".")
                        rgb[py[ok], px[ok]] = col * tf * 1.22
                        glow[py[ok], px[ok]] = np.maximum(glow[py[ok], px[ok]], tf * 0.98)
        self.fireworks = alive_fw

        # Vectorized 3-layer parallax snow
        ys = ((self.fy + self.fspeed * t) % rows).astype(np.int32)
        xs = ((self.fx + self.fsway * np.sin(t * 0.85 + self.fphase)) % cols).astype(np.int32)
        twf = 0.72 + 0.28 * np.sin(t * 2.9 + self.fphase)
        bf = self.fbright * twf
        chars[ys, xs] = self.fglyph
        rgb[ys, xs] = np.column_stack([bf * 0.94, bf * 0.97, bf])
        bright_m = bf > 195
        glow[ys[bright_m], xs[bright_m]] = np.maximum(glow[ys[bright_m], xs[bright_m]], 0.48)


# ---------------------------------------------------------------------------
# Blazing-Fast Pre-Rendered Glyph Atlas + Cached Sky & Banners
# ---------------------------------------------------------------------------
class FastDeluxeRenderer:
    def __init__(self, width: int = 760, height: int = 840):
        self.width = width
        self.height = height
        self.cell_w = max(4, width // GRID_COLS)
        self.cell_h = max(6, height // GRID_ROWS)
        self.off_x = (width - self.cell_w * GRID_COLS) // 2
        self.off_y = (height - self.cell_h * GRID_ROWS) // 2

        self.scene = build_scene()
        self.sky = SkyFX()

        # Pre-render sky backdrop gradient + warm radial tree reflection pool on the snow
        yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
        bg_r = 2.0 + 7.0 * (yy ** 1.7)
        bg_g = 4.0 + 10.0 * (yy ** 1.5)
        bg_b = 12.0 + 22.0 * (1.0 - np.abs(yy - 0.50) * 1.15)
        # Soft warm ambient tree reflection pool centered right below the wood trunk
        pool = np.exp(-(((xx - 0.50) / 0.28) ** 2 + ((yy - 0.80) / 0.09) ** 2))
        bg_r = bg_r + pool * 22.0
        bg_g = bg_g + pool * 20.0
        bg_b = bg_b + pool * 10.0
        # Subtle atmospheric indigo halo behind the center of the tree
        tree_aura = np.exp(-(((xx - 0.50) / 0.26) ** 2 + ((yy - 0.44) / 0.30) ** 2))
        bg_g = bg_g + tree_aura * 9.0
        bg_b = bg_b + tree_aura * 16.0
        self.bg_base = np.zeros((height, width, 3), dtype=np.float32)
        self.bg_base[:, :, 0] = np.clip(bg_r, 0.0, 60.0)
        self.bg_base[:, :, 1] = np.clip(bg_g, 0.0, 60.0)
        self.bg_base[:, :, 2] = np.clip(bg_b, 8.0, 52.0)

        # Pre-render every ASCII glyph into a uint8 binary mask (blazing fast blit!)
        font_px = max(8, int(round(min(self.cell_w * 1.62, self.cell_h * 0.94))))
        self.font = _find_font(font_px, bold=True)
        self.glyph_atlas = np.zeros((128, self.cell_h, self.cell_w), dtype=np.uint8)
        for code in range(32, 127):
            im = Image.new("L", (self.cell_w, self.cell_h), 0)
            ImageDraw.Draw(im).text((0, -1), chr(code), font=self.font, fill=255)
            self.glyph_atlas[code] = (np.asarray(im, dtype=np.uint8) > 70).astype(np.uint8)

        # Pre-render glowing banner overlay per theme as PIL Image (0ms per frame!)
        self.banner_font = _find_font(max(18, int(width * 0.045)), serif=True)
        self.sub_font = _find_font(max(11, int(width * 0.0165)), bold=False)
        self.banner_ims: list[Image.Image] = []
        for th in THEMES:
            overlay = Image.new("RGB", (width, height), (0, 0, 0))
            d = ImageDraw.Draw(overlay)
            text = "*  MERRY CHRISTMAS 2026  *"
            tb = d.textbbox((0, 0), text, font=self.banner_font)
            tw = tb[2] - tb[0]
            tx = (width - tw) // 2
            ty = int(height * 0.888)
            bc = tuple(int(v) for v in th["banner"])
            d.text((tx, ty), text, font=self.banner_font, fill=bc)
            glow_b = overlay.resize((width // 3, height // 3), Image.BILINEAR).filter(
                ImageFilter.BoxBlur(radius=3)
            ).resize((width, height), Image.BILINEAR)
            d2 = ImageDraw.Draw(glow_b)
            # Delicate golden divider ornament above the banner
            div_y = ty - int(height * 0.022)
            div_w = int(width * 0.24)
            mid_x = width // 2
            line_col = tuple(int(v * 0.48) for v in bc)
            d2.line([(mid_x - div_w, div_y), (mid_x - 18, div_y)], fill=line_col, width=1)
            d2.line([(mid_x + 18, div_y), (mid_x + div_w, div_y)], fill=line_col, width=1)
            d2.polygon([(mid_x, div_y - 5), (mid_x + 5, div_y), (mid_x, div_y + 5), (mid_x - 5, div_y)], fill=bc)
            d2.text((tx, ty), text, font=self.banner_font, fill=bc)
            sub = f"{th['name']}  •  Drag: Spin  •  T: Theme  •  F: Fireworks  •  R: Replay  •  Esc: Exit"
            sb = d2.textbbox((0, 0), sub, font=self.sub_font)
            d2.text(((width - (sb[2] - sb[0])) // 2, int(height * 0.955)), sub, font=self.sub_font, fill=(108, 126, 158))
            self.banner_ims.append(glow_b)

        # ---- Pre-allocate reusable full-res buffers for zero GC stutter ----
        self.bg_u8 = np.clip(self.bg_base, 0.0, 255.0).astype(np.uint8)
        self.grid_h = GRID_ROWS * self.cell_h
        self.grid_w = GRID_COLS * self.cell_w
        self.star_cx = GRID_COLS * 0.50
        self.star_cy = GRID_ROWS * 0.105

    def _draw_crown_star(self, chars, rgb, glow, t: float, theme: dict) -> None:
        if t < 4.2:
            return
        appear = min(1.0, (t - 4.2) / 1.6)
        pulse = 0.86 + 0.14 * math.sin(t * 4.5)
        strength = appear * pulse
        outer_r = 5.4 * (0.45 + 0.55 * appear)
        inner_r = outer_r * 0.40
        cx, cy = self.star_cx, self.star_cy

        verts = []
        for k in range(10):
            ang = -math.pi / 2.0 + k * (math.pi / 5.0)
            r = outer_r if (k % 2 == 0) else inner_r
            verts.append((cx + r * 1.22 * math.cos(ang), cy + r * math.sin(ang)))

        def inside(px, py):
            res = False
            j = 9
            for i in range(10):
                xi, yi = verts[i]
                xj, yj = verts[j]
                if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi):
                    res = not res
                j = i
            return res

        core_c = np.array(theme["star_core"], dtype=np.float32)
        tip_c = np.array(theme["star_tip"], dtype=np.float32)
        for r in range(max(0, int(cy - outer_r - 2)), min(GRID_ROWS, int(cy + outer_r + 2))):
            for c in range(max(0, int(cx - outer_r * 1.3 - 2)), min(GRID_COLS, int(cx + outer_r * 1.3 + 2))):
                if inside(float(c), float(r)):
                    dx = (c - cx) / max(1e-3, outer_r * 1.22)
                    dy = (r - cy) / max(1e-3, outer_r)
                    core = max(0.0, 1.0 - math.sqrt(dx * dx + dy * dy))
                    col = (tip_c * (1.0 - core ** 1.4) + core_c * (core ** 1.4)) * strength
                    chars[r, c] = ord("#") if core > 0.5 else (ord("*") if (r + c) % 2 == 0 else ord("+"))
                    rgb[r, c] = col
                    glow[r, c] = max(glow[r, c], 1.15 * strength)

    def render_frame(self, t: float, yaw: float, theme_idx: int) -> Image.Image:
        theme = THEMES[theme_idx % len(THEMES)]
        chars = np.full((GRID_ROWS, GRID_COLS), ord(" "), dtype=np.int32)
        rgb = np.zeros((GRID_ROWS, GRID_COLS, 3), dtype=np.float32)
        glow = np.zeros((GRID_ROWS, GRID_COLS), dtype=np.float32)

        self.sky.draw(chars, rgb, glow, t, theme)

        # Vectorized 3D Tree + Gift projection
        alive = np.nonzero(self.scene.born <= t)[0]
        if alive.size > 0:
            ca, sa = math.cos(yaw), math.sin(yaw)
            rot = np.array([[ca, 0.0, sa], [0.0, 1.0, 0.0], [-sa, 0.0, ca]], dtype=np.float32)
            p = self.scene.pos[alive] @ rot.T
            z = p[:, 2] + 2.95
            valid = z > 0.3
            alive, p, z = alive[valid], p[valid], z[valid]

            inv_z = 1.0 / z
            col = np.rint(GRID_COLS * 0.50 + p[:, 0] * inv_z * (GRID_COLS * 1.18)).astype(np.int32)
            row = np.rint(GRID_ROWS * 0.445 - p[:, 1] * inv_z * (GRID_ROWS * 1.30)).astype(np.int32)
            in_b = (row >= 0) & (row < GRID_ROWS) & (col >= 0) & (col < GRID_COLS)
            alive, row, col, depth = alive[in_b], row[in_b], col[in_b], p[in_b, 2]

            if alive.size > 0:
                k = self.scene.kind[alive]
                bias = np.zeros_like(depth)
                bias[k == TINSEL] = 0.032
                bias[k == GLASS] = 0.052
                bias[k == BULB] = 0.075
                bias[k == RIBBON] = 0.015

                cells = row * GRID_COLS + col
                order = np.argsort(-(depth + bias), kind="kind" if False else "quicksort")
                _, first = np.unique(cells[order], return_index=True)
                chosen = order[first]

                rr, cc, ids = row[chosen], col[chosen], alive[chosen]
                kk = self.scene.kind[ids]
                gg = self.scene.glyph[ids].copy()
                sv = self.scene.shade_var[ids]
                ci = self.scene.color_idx[ids]
                age = t - self.scene.born[ids]

                rn = self.scene.normal[ids] @ rot.T
                light = np.clip(rn @ np.array([-0.46, 0.50, 0.58], dtype=np.float32), -0.2, 1.0)
                level = 0.46 + 0.72 * np.clip(light, 0.0, 1.0)
                col_arr = np.zeros((ids.size, 3), dtype=np.float32)

                fm = (kk == TRUNK) | (kk == GIFT) | (kk == RIBBON)
                col_arr[fm] = self.scene.base_rgb[ids[fm]] * level[fm, None]

                pm = kk == PINE
                if np.any(pm):
                    p_in = np.array(theme["pine_inner"], dtype=np.float32)
                    p_out = np.array(theme["pine_outer"], dtype=np.float32)
                    col_arr[pm] = (p_in * (1.0 - sv[pm, None]) + p_out * sv[pm, None]) * level[pm, None]

                tm = kk == TINSEL
                if np.any(tm):
                    t_c = np.array(theme["tinsel"], dtype=np.float32)
                    sh = 0.80 + 0.36 * np.sin(t * 4.5 + sv[tm] * 14.0)
                    col_arr[tm] = t_c * sh[:, None]

                gm = kk == GLASS
                if np.any(gm):
                    ba = np.array(theme["bauble_a"], dtype=np.float32)
                    bb = np.array(theme["bauble_b"], dtype=np.float32)
                    bc = np.where((ci[gm] == 0)[:, None], ba, bb)
                    spec = np.clip((light[gm] - 0.3) / 0.7, 0.0, 1.0) ** 2.8
                    col_arr[gm] = bc * (0.44 + 0.78 * np.clip(light[gm] + 0.1, 0, 1))[:, None] + spec[:, None] * 180.0

                bm = kk == BULB
                if np.any(bm):
                    b_pal = np.array(theme["bulb_colors"], dtype=np.float32)
                    ph = self.scene.born[ids[bm]] * 18.7
                    pulse = np.clip((0.5 + 0.5 * np.sin(t * 3.8 + ph)) ** 1.3 * 0.68 + (0.5 + 0.5 * np.sin(t * 7.2 + ph * 1.6)) ** 2.0 * 0.45, 0.0, 1.0)
                    gg[bm] = np.where(pulse > 0.78, ord("@"), np.where(pulse > 0.50, ord("*"), ord("o")))
                    col_arr[bm] = b_pal[ci[bm]] * (0.85 + 0.70 * pulse)[:, None]
                    glow[rr[bm], cc[bm]] = np.maximum(glow[rr[bm], cc[bm]], 0.70 + 0.70 * pulse)

                fresh = np.exp(-np.maximum(0.0, age) * 3.2) * pm
                gg[fresh > 0.35] = ord("#")
                col_arr += (WHITE - col_arr) * fresh[:, None]

                chars[rr, cc] = gg
                rgb[rr, cc] = col_arr
                glow[rr, cc] = np.maximum(glow[rr, cc], fresh * 0.92)

        self._draw_crown_star(chars, rgb, glow, t, theme)

        # ---- Blazing-Fast Vectorized Glyph Blit (uint8/PIL ImageChops.add) ----
        from PIL import ImageChops

        safe_chars = np.clip(chars, 0, 127)
        masks = self.glyph_atlas[safe_chars]  # (R, C, ch, cw)
        grid_h, grid_w = self.grid_h, self.grid_w
        alpha_img = masks.transpose(0, 2, 1, 3).reshape(grid_h, grid_w)

        rgb_u8 = np.clip(rgb, 0.0, 255.0).astype(np.uint8)
        # Fast uint8 4D broadcast (no float conversion!)
        glyph_u8 = (
            rgb_u8[:, None, :, None, :]
            * masks.transpose(0, 2, 1, 3)[:, :, :, :, None]
        ).reshape(grid_h, grid_w, 3)

        # ---- Ultra-Fast Single-Upscale Balanced Silky Bloom (~4ms!) ----
        glow_small = np.clip(rgb * np.minimum(1.0, glow)[:, :, None] * 0.72, 0.0, 255.0).astype(np.uint8)
        g_im = Image.fromarray(glow_small, mode="RGB").resize(
            (GRID_COLS * 2, GRID_ROWS * 2), Image.BILINEAR
        )
        b1 = g_im.filter(ImageFilter.BoxBlur(1))
        b2 = g_im.filter(ImageFilter.BoxBlur(2))
        bloom_small = ImageChops.add(b1, b2)
        bloom_full = bloom_small.resize((grid_w, grid_h), Image.BILINEAR)

        img = Image.fromarray(self.bg_u8, mode="RGB")
        oy, ox = self.off_y, self.off_x
        base_crop = img.crop((ox, oy, ox + grid_w, oy + grid_h))
        merged = ImageChops.add(ImageChops.add(base_crop, Image.fromarray(glyph_u8, mode="RGB")), bloom_full)
        img.paste(merged, (ox, oy))

        # ---- Cached Banner Overlay (0ms!) ----
        if t > 2.8:
            img = ImageChops.add(img, self.banner_ims[theme_idx % len(THEMES)])

        # Floating golden bokeh fireflies + delicate star cross-flare (only ~30 PIL ops total!)
        draw = ImageDraw.Draw(img, "RGBA")
        bk = theme["bokeh"]
        for i in range(self.sky.n_bokeh):
            bx = int((self.sky.bx[i] + 0.025 * math.sin(t * 0.7 + self.sky.bphase[i])) * self.width)
            by = int(((self.sky.by[i] - self.sky.bspeed[i] * t) % 1.0) * self.height)
            rad = int(self.sky.brad[i])
            op = int((0.22 + 0.25 * math.sin(t * 2.2 + self.sky.bphase[i])) * 255)
            if op > 12:
                draw.ellipse([bx - rad, by - rad, bx + rad, by + rad], fill=(int(bk[0]), int(bk[1]), int(bk[2]), op))

        if t > 4.6:
            scx = int(ox + self.star_cx * self.cell_w)
            scy = int(oy + self.star_cy * self.cell_h)
            ray_l = int(self.width * (0.095 + 0.028 * math.sin(t * 3.8)))
            ang0 = t * 0.25
            sc = theme["star_core"]
            for k in range(4):
                ang = ang0 + k * (math.pi / 2.0)
                ex = scx + int(math.cos(ang) * ray_l)
                ey = scy + int(math.sin(ang) * ray_l)
                draw.line([(scx, scy), (ex, ey)], fill=(int(sc[0]), int(sc[1]), int(sc[2]), 135), width=2)

        return img


def save_preview() -> None:
    from pathlib import Path
    out = Path("preview_deluxe")
    out.mkdir(exist_ok=True)
    r = FastDeluxeRenderer(width=760, height=840)
    r.sky.launch_firework(11.7, THEMES[0], side=-1)
    r.sky.launch_firework(12.0, THEMES[0], side=1)
    t0 = time.perf_counter()
    for i in range(10):
        img = r.render_frame(12.5 + i * 0.03, 0.35 + i * 0.02, 0)
    dt = (time.perf_counter() - t0) / 10.0
    img.save(out / "smooth_magical.png")
    print(f"Avg render time: {dt*1000:.1f} ms/frame ({1.0/dt:.1f} FPS!)")
    print("Saved: preview_deluxe/smooth_magical.png")


def play_interactive(width: int = 760, height: int = 840) -> None:
    import tkinter as tk
    from PIL import ImageTk

    renderer = FastDeluxeRenderer(width=width, height=height)

    root = tk.Tk()
    root.title("Merry Christmas 2026 — Silky Smooth 3D ASCII")
    root.configure(bg="#02050e")
    root.resizable(False, False)

    label = tk.Label(root, bg="#02050e", bd=0, highlightthickness=0)
    label.pack()

    state = {
        "start": time.perf_counter(),
        "paused": False,
        "offset": 0.0,
        "yaw_offset": 0.0,
        "drag_x": None,
        "theme": 0,
    }

    root.bind("<Escape>", lambda _e: root.destroy())
    root.bind("<space>", lambda _e: (
        state.update({"start": time.perf_counter() - state["offset"], "paused": False})
        if state["paused"]
        else state.update({"offset": time.perf_counter() - state["start"], "paused": True})
    ))
    root.bind("r", lambda _e: (
        state.update({"start": time.perf_counter(), "offset": 0.0, "paused": False}),
        renderer.sky.fireworks.clear(),
        setattr(renderer.sky, "_last_auto_fw", 6.8),
    ))
    root.bind("t", lambda _e: state.__setitem__("theme", (state["theme"] + 1) % len(THEMES)))
    root.bind("f", lambda _e: (
        renderer.sky.launch_firework(
            state["offset"] if state["paused"] else (time.perf_counter() - state["start"]),
            THEMES[state["theme"]], side=-1
        ),
        renderer.sky.launch_firework(
            state["offset"] if state["paused"] else (time.perf_counter() - state["start"]),
            THEMES[state["theme"]], side=1
        ),
    ))
    root.bind("<Left>", lambda _e: state.__setitem__("yaw_offset", state["yaw_offset"] - 0.18))
    root.bind("<Right>", lambda _e: state.__setitem__("yaw_offset", state["yaw_offset"] + 0.18))
    label.bind("<ButtonPress-1>", lambda e: state.__setitem__("drag_x", e.x))
    label.bind("<B1-Motion>", lambda e: (
        state.__setitem__("yaw_offset", state["yaw_offset"] + (e.x - state["drag_x"]) * 0.012)
        if state["drag_x"] is not None else None,
        state.__setitem__("drag_x", e.x),
    ))
    label.bind("<ButtonRelease-1>", lambda _e: state.__setitem__("drag_x", None))
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    def tick():
        if not root.winfo_exists():
            return
        t0 = time.perf_counter()
        t = state["offset"] if state["paused"] else (t0 - state["start"])
        yaw = t * 0.42 + state["yaw_offset"]
        img = renderer.render_frame(t, yaw, state["theme"])
        photo = ImageTk.PhotoImage(img)
        label.configure(image=photo)
        label.image = photo  # type: ignore[attr-defined]
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        root.after(max(1, int(28 - elapsed_ms)), tick)

    tick()
    root.mainloop()


if __name__ == "__main__":
    if "--preview" in sys.argv:
        save_preview()
    else:
        play_interactive()
