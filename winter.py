"""
winter.py - High-fidelity 3D ASCII Christmas Tree rendering engine.

Designed to match the visual aesthetic of the vertical split-screen
ASCII Christmas tree reel:
  - Top: pure black night sky, drifting ASCII snow, faint lower dot-grid,
         3D rotating tiered pine tree with directional shading, brown trunk,
         warm pulsing fairy-light bulbs with radial bloom, glossy red & gold
         glass baubles, white frosted `#` highlights, and glowing golden star.
  - Bottom: macOS-style dark code editor window typing `christmas.py`
            character-by-character with syntax highlighting and auto-scroll.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Constants exported to christmas.py
# ---------------------------------------------------------------------------
TRUNK = 0
PINE = 1
GLASS = 2
BULB = 3
STAR = 4

WHITE = np.array([255.0, 255.0, 255.0], dtype=np.float32)

# Grid dimensions (high detail density matching the reel)
GRID_ROWS = 78
GRID_COLS = 84

# Default reel video resolution (9:16 vertical)
VIDEO_W = 1080
VIDEO_H = 1920


# ---------------------------------------------------------------------------
# Font discovery
# ---------------------------------------------------------------------------
def _find_monospace_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Locate Consolas (or fallback monospace font) on Windows/Linux/macOS."""
    candidates = (
        [
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\courbd.ttf",
            r"C:\Windows\Fonts\lucon.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\cour.ttf",
            r"C:\Windows\Fonts\lucon.ttf",
        ]
    )
    candidates += [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Core Data Structures
# ---------------------------------------------------------------------------
class Grid:
    """2D ASCII frame buffer with RGB ink, lamp bloom, and glow channels."""

    def __init__(self, rows: int = GRID_ROWS, cols: int = GRID_COLS):
        self.rows = rows
        self.cols = cols
        self.chars = np.full((rows, cols), ord(" "), dtype=np.int32)
        self.rgb = np.zeros((rows, cols, 3), dtype=np.float32)
        self.lamps = np.zeros((rows, cols), dtype=np.float32)
        self.glow = np.zeros((rows, cols), dtype=np.float32)


@dataclass
class TreeCloud:
    """3D point cloud representing the entire Christmas tree."""

    pos: np.ndarray       # (N, 3) float32: x, y (up), z
    normal: np.ndarray    # (N, 3) float32: outward surface normals
    kind: np.ndarray      # (N,) int32: TRUNK, PINE, GLASS, BULB
    glyph: np.ndarray     # (N,) int32: ASCII code point
    ink: np.ndarray       # (N, 3) float32: base RGB color
    born: np.ndarray      # (N,) float32: birth timestamp in seconds
    tip: np.ndarray       # (N,) float32: [0..1] outer branch tip factor
    bauble_id: np.ndarray # (N,) int32: ornament id or -1


# ---------------------------------------------------------------------------
# Procedural 3D Tree Builder
# ---------------------------------------------------------------------------
def build(seed: int = 2026) -> TreeCloud:
    """Build a lush, tiered 3D ASCII Christmas tree point cloud."""
    rng = np.random.default_rng(seed)

    pos_list = []
    norm_list = []
    kind_list = []
    glyph_list = []
    ink_list = []
    born_list = []
    tip_list = []
    bauble_list = []

    pine_glyphs = np.array(
        [ord(c) for c in "#*/\\v%&@=+;:xo~^w"], dtype=np.int32
    )
    pine_edge_glyphs = np.array(
        [ord(c) for c in "*#/\\v+=%x"], dtype=np.int32
    )
    trunk_glyphs = np.array([ord(c) for c in "|H#I:=[]"], dtype=np.int32)

    def _add(p, n, k, g, c, b, tip=0.0, bid=-1):
        pos_list.append(p)
        norm_list.append(n)
        kind_list.append(k)
        glyph_list.append(g)
        ink_list.append(c)
        born_list.append(b)
        tip_list.append(tip)
        bauble_list.append(bid)

    # ---- 1. Trunk (bottom center) ----
    # Tree coordinate space: y in [-0.95 (bottom trunk), +0.92 (top tip)]
    trunk_y_min = -0.94
    trunk_y_max = -0.68
    trunk_r = 0.072
    n_trunk = 420
    ty = rng.uniform(trunk_y_min, trunk_y_max, size=n_trunk)
    t_theta = rng.uniform(0.0, 2.0 * math.pi, size=n_trunk)
    tr = trunk_r * rng.uniform(0.75, 1.05, size=n_trunk)
    for i in range(n_trunk):
        x = tr[i] * math.cos(t_theta[i])
        z = tr[i] * math.sin(t_theta[i])
        y = ty[i]
        nx, nz = math.cos(t_theta[i]), math.sin(t_theta[i])
        # Rich warm amber/cedar brown
        bark_var = rng.uniform(0.85, 1.22)
        col = np.array(
            [208.0 * bark_var, 132.0 * bark_var, 68.0 * bark_var],
            dtype=np.float32,
        )
        # Birth time: trunk grows first (1.2s -> 2.4s)
        frac = (y - trunk_y_min) / (trunk_y_max - trunk_y_min)
        born = 1.2 + frac * 1.1 + rng.uniform(-0.08, 0.08)
        _add(
            [x, y, z],
            [nx, 0.08, nz],
            TRUNK,
            int(rng.choice(trunk_glyphs)),
            col,
            born,
            0.0,
        )

    # ---- 2. Tiered Pine Foliage ----
    foliage_y_min = -0.71
    foliage_y_max = 0.80
    height = foliage_y_max - foliage_y_min
    num_tiers = 7
    tier_h = height / num_tiers

    n_foliage = 11500
    for i in range(n_foliage):
        # Slightly bias toward lower wider tiers for uniform screen density
        u = rng.random() ** 0.72
        y_base = foliage_y_min + u * height

        # Linear conical envelope with slight natural fullness curve
        base_cone = (1.0 - u) ** 0.92 * 0.66 + 0.025

        # Tier scalloping: each tier flares outward near its bottom edge
        tier_pos = ((y_base - foliage_y_min) / tier_h) % 1.0
        # 0 = bottom of tier (widest), 1 = top of tier (tucked in)
        flare = 0.64 + 0.44 * ((1.0 - tier_pos) ** 0.72)
        if u > 0.88:
            flare = 0.78 + 0.25 * (1.0 - tier_pos)

        theta = rng.uniform(0.0, 2.0 * math.pi)
        # Irregular scalloped bough lobes around the circumference
        lobe_count = 6 + (int((y_base - foliage_y_min) / tier_h) % 3)
        lobe = (
            1.0
            + 0.13 * math.sin(theta * lobe_count + u * 9.5)
            + 0.07 * math.cos(theta * (lobe_count + 3) - u * 5.2)
        )

        max_r = base_cone * flare * lobe
        # Concentrate points near the outer shell for crisp 3D silhouette
        shell = rng.random()
        if shell < 0.78:
            r_frac = rng.uniform(0.76, 1.0)
        else:
            r_frac = rng.uniform(0.25, 0.78)
        r = max_r * r_frac

        # Slight downward droop on outer branch tips (tapered near base so trunk stands clean)
        droop = -0.028 * (r_frac ** 1.6) * min(1.0, u * 5.0)
        y = y_base + droop + rng.uniform(-0.008, 0.008)
        x = r * math.cos(theta)
        z = r * math.sin(theta)

        nx = math.cos(theta) * 0.88
        ny = 0.42 + 0.18 * (1.0 - r_frac)
        nz = math.sin(theta) * 0.88
        n_len = math.sqrt(nx * nx + ny * ny + nz * nz)
        nx, ny, nz = nx / n_len, ny / n_len, nz / n_len

        # Lush emerald / forest green palette with subtle depth variation
        shade_mix = rng.uniform(0.0, 1.0)
        if r_frac > 0.90:
            col = np.array(
                [
                    46.0 + 36.0 * shade_mix,
                    156.0 + 62.0 * shade_mix,
                    78.0 + 44.0 * shade_mix,
                ],
                dtype=np.float32,
            )
            glyph = int(rng.choice(pine_edge_glyphs))
        else:
            col = np.array(
                [
                    24.0 + 28.0 * shade_mix,
                    118.0 + 58.0 * shade_mix,
                    54.0 + 36.0 * shade_mix,
                ],
                dtype=np.float32,
            )
            glyph = int(rng.choice(pine_glyphs))

        # Subtle snow-dusted outer branch tips
        tip_score = max(0.0, (r_frac - 0.84) / 0.16) * (
            0.55 + 0.45 * (1.0 - tier_pos)
        )
        # Birth time: grows smoothly upward from bottom (2.0s) to tip (7.6s)
        born = 2.0 + u * 5.6 + r_frac * 0.28 + rng.uniform(-0.18, 0.18)
        _add([x, y, z], [nx, ny, nz], PINE, glyph, col, born, tip_score)

    # ---- 3. Spiral String Lights (BULB) ----
    n_turns = 5.6
    n_bulbs = 152
    for i in range(n_bulbs):
        u = 0.05 + (i / max(1, n_bulbs - 1)) * 0.86
        theta = u * n_turns * 2.0 * math.pi + rng.uniform(-0.08, 0.08)
        # Gentle garland sag between invisible branch pegs
        sag = -0.028 * abs(math.sin(theta * 2.5))
        y = foliage_y_min + u * height + sag
        tier_pos = ((y - foliage_y_min) / tier_h) % 1.0
        flare = 0.68 + 0.40 * ((1.0 - tier_pos) ** 0.72)
        base_cone = (1.0 - u) ** 0.92 * 0.66 + 0.025
        r = base_cone * flare * 1.025

        x = r * math.cos(theta)
        z = r * math.sin(theta)
        nx, ny, nz = math.cos(theta), 0.25, math.sin(theta)
        n_len = math.sqrt(nx * nx + ny * ny + nz * nz)
        nx, ny, nz = nx / n_len, ny / n_len, nz / n_len

        # Warm fairy-light white/amber palette with occasional soft gold
        palette_pick = rng.random()
        if palette_pick < 0.62:
            col = np.array([255.0, 232.0, 178.0], dtype=np.float32)
        elif palette_pick < 0.88:
            col = np.array([255.0, 206.0, 128.0], dtype=np.float32)
        else:
            col = np.array([255.0, 246.0, 224.0], dtype=np.float32)

        born = 7.2 + u * 2.8 + rng.uniform(-0.2, 0.2)
        _add([x, y, z], [nx, ny, nz], BULB, ord("o"), col, born, 0.0)

    # ---- 4. Glossy Glass Ornament Baubles (GLASS) ----
    bauble_specs = [
        # (u_height, theta_deg, is_red)
        (0.11, 20, True),
        (0.13, 125, False),
        (0.10, 215, True),
        (0.15, 305, False),
        (0.24, 65, False),
        (0.26, 172, True),
        (0.22, 265, False),
        (0.28, 345, True),
        (0.38, 12, True),
        (0.36, 108, False),
        (0.40, 205, True),
        (0.39, 290, False),
        (0.51, 52, True),
        (0.53, 150, False),
        (0.50, 245, True),
        (0.54, 330, True),
        (0.66, 85, False),
        (0.68, 195, True),
        (0.64, 310, False),
        (0.78, 35, True),
        (0.80, 165, False),
        (0.77, 275, True),
    ]
    bauble_glyphs = [ord("@"), ord("O"), ord("0"), ord("Q")]
    for bid, (u, deg, is_red) in enumerate(bauble_specs):
        theta = math.radians(deg)
        y_c = foliage_y_min + u * height
        tier_pos = ((y_c - foliage_y_min) / tier_h) % 1.0
        flare = 0.66 + 0.42 * ((1.0 - tier_pos) ** 0.72)
        base_cone = (1.0 - u) ** 0.92 * 0.66 + 0.025
        r_c = base_cone * flare * 1.01
        cx = r_c * math.cos(theta)
        cz = r_c * math.sin(theta)

        if is_red:
            base_col = np.array([250.0, 52.0, 64.0], dtype=np.float32)
        else:
            base_col = np.array([255.0, 198.0, 66.0], dtype=np.float32)

        born = 8.4 + u * 2.4 + rng.uniform(-0.15, 0.15)
        # Small spherical cluster so each ornament reads clearly like a round bauble
        sphere_r = 0.044 if u < 0.45 else 0.036
        for _ in range(28):
            phi = rng.uniform(0.0, 2.0 * math.pi)
            cost = rng.uniform(-1.0, 1.0)
            sint = math.sqrt(max(0.0, 1.0 - cost * cost))
            nx = sint * math.cos(phi)
            ny = cost
            nz = sint * math.sin(phi)
            px = cx + sphere_r * nx
            py = y_c + sphere_r * ny
            pz = cz + sphere_r * nz
            _add(
                [px, py, pz],
                [nx, ny, nz],
                GLASS,
                int(rng.choice(bauble_glyphs)),
                base_col.copy(),
                born,
                0.0,
                bid,
            )

    pos = np.array(pos_list, dtype=np.float32)
    normal = np.array(norm_list, dtype=np.float32)
    kind = np.array(kind_list, dtype=np.int32)
    glyph = np.array(glyph_list, dtype=np.int32)
    ink = np.array(ink_list, dtype=np.float32)
    born = np.array(born_list, dtype=np.float32)
    tip = np.array(tip_list, dtype=np.float32)
    bauble_id = np.array(bauble_list, dtype=np.int32)

    return TreeCloud(
        pos=pos,
        normal=normal,
        kind=kind,
        glyph=glyph,
        ink=ink,
        born=born,
        tip=tip,
        bauble_id=bauble_id,
    )


# ---------------------------------------------------------------------------
# Background Night Sky & Drifting Snow + Perspective Dot Grid
# ---------------------------------------------------------------------------
class Winter:
    """Renders drifting ASCII snowflakes and subtle horizon dot-grid."""

    def __init__(self, rows: int = GRID_ROWS, cols: int = GRID_COLS, seed: int = 77):
        self.rows = rows
        self.cols = cols
        rng = np.random.default_rng(seed)

        self.n_flakes = 115
        self.fx = rng.uniform(0.0, float(cols), size=self.n_flakes)
        self.fy = rng.uniform(0.0, float(rows), size=self.n_flakes)
        self.speed = rng.uniform(1.8, 5.2, size=self.n_flakes)
        self.sway_amp = rng.uniform(0.6, 2.4, size=self.n_flakes)
        self.sway_freq = rng.uniform(0.45, 1.3, size=self.n_flakes)
        self.phase = rng.uniform(0.0, 2.0 * math.pi, size=self.n_flakes)
        self.brightness = rng.uniform(105.0, 250.0, size=self.n_flakes)
        self.flake_glyphs = rng.choice(
            np.array([ord("*"), ord("+"), ord("."), ord("·"), ord("°"), ord("x")]),
            size=self.n_flakes,
            p=[0.24, 0.22, 0.28, 0.12, 0.08, 0.06],
        )

    def fill(self, frame: Grid, t: float) -> None:
        rows, cols = frame.rows, frame.cols

        # Subtle lower-half dot-grid (matching the reel's atmospheric backdrop)
        grid_start = int(rows * 0.48)
        dot_rows = np.arange(grid_start, rows, 2)
        dot_cols = np.arange(0, cols, 2)
        for r in dot_rows:
            fade = (r - grid_start) / max(1.0, (rows - grid_start))
            # Soft cool slate-white dot grid that fades smoothly toward the horizon
            intensity = 42.0 + 48.0 * math.sin(min(1.0, fade * 1.15) * math.pi * 0.72)
            frame.chars[r, dot_cols] = ord(".")
            frame.rgb[r, dot_cols] = (
                intensity * 0.88,
                intensity * 0.94,
                intensity * 1.05,
            )

        # Falling & twinkling ASCII snowflakes
        tw = 0.68 + 0.32 * np.sin(t * 2.8 + self.phase)
        ys = (self.fy + self.speed * t) % rows
        xs = (
            self.fx + self.sway_amp * np.sin(t * self.sway_freq + self.phase)
        ) % cols

        for i in range(self.n_flakes):
            r = int(ys[i])
            c = int(xs[i])
            if 0 <= r < rows and 0 <= c < cols:
                b = float(self.brightness[i] * tw[i])
                frame.chars[r, c] = int(self.flake_glyphs[i])
                frame.rgb[r, c] = (b * 0.93, b * 0.96, b)
                if self.flake_glyphs[i] in (ord("*"), ord("+")) and b > 175:
                    frame.glow[r, c] = max(frame.glow[r, c], 0.38 * tw[i])


# ---------------------------------------------------------------------------
# Camera Projection & Z-Buffer Visibility (called by christmas.py)
# ---------------------------------------------------------------------------
def _rotation_matrix(t: float) -> np.ndarray:
    """Gentle continuous Y-axis rotation."""
    angle = t * 0.42 - 0.35
    ca, sa = math.cos(angle), math.sin(angle)
    return np.array(
        [[ca, 0.0, sa], [0.0, 1.0, 0.0], [-sa, 0.0, ca]],
        dtype=np.float32,
    )


def visible(tree: TreeCloud, t: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Project born 3D points into the 2D ASCII grid with Z-buffering.
    Returns (flat_cell_indices, point_ids).
    """
    alive = np.nonzero(tree.born <= t)[0]
    if alive.size == 0:
        return np.empty(0, dtype=np.int32), np.empty(0, dtype=np.int32)

    rot = _rotation_matrix(t)
    p = tree.pos[alive] @ rot.T

    # Mild perspective camera
    cam_dist = 2.85
    z = p[:, 2] + cam_dist
    valid = z > 0.3
    alive = alive[valid]
    p = p[valid]
    z = z[valid]

    inv_z = 1.0 / z
    # Scale to fill the grid gracefully with crisp margins around the tree & trunk
    scale_x = GRID_COLS * 1.38
    scale_y = GRID_ROWS * 1.18
    cx = GRID_COLS * 0.50
    cy = GRID_ROWS * 0.495

    col = np.rint(cx + p[:, 0] * inv_z * scale_x).astype(np.int32)
    row = np.rint(cy - p[:, 1] * inv_z * scale_y).astype(np.int32)

    in_bounds = (
        (row >= 0) & (row < GRID_ROWS) & (col >= 0) & (col < GRID_COLS)
    )
    alive = alive[in_bounds]
    row = row[in_bounds]
    col = col[in_bounds]
    depth = p[in_bounds, 2]

    if alive.size == 0:
        return np.empty(0, dtype=np.int32), np.empty(0, dtype=np.int32)

    # Give bulbs and glass baubles a slight depth priority so they aren't hidden inside foliage
    kind_bias = np.zeros_like(depth)
    k = tree.kind[alive]
    kind_bias[k == GLASS] = 0.045
    kind_bias[k == BULB] = 0.065
    score = depth + kind_bias

    cells = row * GRID_COLS + col
    # Sort descending so the first occurrence of each cell is the closest to the camera
    order = np.argsort(-score, kind="mergesort")
    sorted_cells = cells[order]
    _, first_idx = np.unique(sorted_cells, return_index=True)
    chosen = order[first_idx]

    return cells[chosen], alive[chosen]


# ---------------------------------------------------------------------------
# Lighting, Shading, Twinkle, Shimmer, Frost, Glow & Star Crown
# ---------------------------------------------------------------------------
def sunlight(normals: np.ndarray, t: float) -> np.ndarray:
    """Compute directional Lambert shading rotated with the tree."""
    if normals.shape[0] == 0:
        return np.empty(0, dtype=np.float32)
    rot = _rotation_matrix(t)
    rn = normals @ rot.T
    # Warm key light from upper-left front
    light_dir = np.array([-0.55, 0.58, 0.60], dtype=np.float32)
    light_dir /= np.linalg.norm(light_dir)
    dot = rn @ light_dir
    return np.clip(dot, -0.2, 1.0).astype(np.float32)


def shade(kind: np.ndarray, light: np.ndarray) -> np.ndarray:
    """Map surface kind + directional light to brightness multiplier."""
    level = np.empty_like(light)
    level[:] = 0.42 + 0.72 * np.clip(light, 0.0, 1.0)
    # Give trunk a richer warm contrast
    trunk_mask = kind == TRUNK
    level[trunk_mask] = 0.48 + 0.68 * np.clip(light[trunk_mask] + 0.15, 0.0, 1.0)
    # Glossy glass baubles have deeper shadow core + crisp specular peak
    glass_mask = kind == GLASS
    level[glass_mask] = 0.36 + 0.78 * np.clip(light[glass_mask] + 0.1, 0.0, 1.0)
    return level


def twinkle(t: float, born: np.ndarray) -> np.ndarray:
    """Smooth sparkling pulse in [0..1] for each fairy-light bulb."""
    if born.size == 0:
        return np.empty(0, dtype=np.float32)
    phase = born * 17.31
    s1 = 0.5 + 0.5 * np.sin(t * 3.6 + phase)
    s2 = 0.5 + 0.5 * np.sin(t * 7.1 + phase * 1.7)
    return np.clip((s1 ** 1.4) * 0.68 + (s2 ** 2.2) * 0.42, 0.0, 1.0).astype(
        np.float32
    )


def bulbs(pulse: np.ndarray) -> np.ndarray:
    """Choose bulb glyph based on brightness pulse."""
    glyphs = np.full(pulse.shape, ord("."), dtype=np.int32)
    glyphs[pulse > 0.25] = ord("o")
    glyphs[pulse > 0.55] = ord("*")
    glyphs[pulse > 0.80] = ord("@")
    return glyphs


def shimmer(light: np.ndarray) -> np.ndarray:
    """Specular highlight boost for glass ornaments."""
    if light.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    spec = np.clip((light - 0.35) / 0.65, 0.0, 1.0) ** 3.2
    return (spec[:, None] * np.array([175.0, 165.0, 155.0], dtype=np.float32))


def frost(kind: np.ndarray, age: np.ndarray, t: float) -> np.ndarray:
    """
    White frost riding along the fresh growing edge of the tree,
    plus gentle sparkling frost settling after the build completes.
    """
    if age.size == 0:
        return np.empty(0, dtype=np.float32)
    # Bright crisp frost wave as each branch is first born
    fresh = np.exp(-np.maximum(0.0, age) * 3.1) * (kind == PINE)
    # Delicate lingering frost on select pine cells once built
    if t > 8.0:
        settle = np.clip((t - 8.0) / 3.5, 0.0, 1.0)
        glint = np.sin(t * 1.7 + age * 11.3)
        dust = np.where((kind == PINE) & (glint > 0.90), 0.48 * settle, 0.0)
        fresh = np.maximum(fresh, dust)
    return np.clip(fresh, 0.0, 1.0).astype(np.float32)


def glow(leaves: np.ndarray, kind: np.ndarray, pulse: np.ndarray) -> np.ndarray:
    """Glow map for tree leaves and pulsing bulbs."""
    out = np.zeros(kind.shape, dtype=np.float32)
    out[leaves] = 0.08
    lights = kind == BULB
    if np.any(lights):
        out[lights] = 0.35 + 0.65 * pulse
    return out


def crown(frame: Grid, t: float) -> None:
    """Render the radiant glowing five-pointed golden-yellow ASCII star at the apex."""
    if t < 6.8:
        return

    appear = min(1.0, (t - 6.8) / 2.2)
    pulse = 0.86 + 0.14 * math.sin(t * 3.8)
    strength = appear * pulse

    cx = frame.cols * 0.50
    cy = frame.rows * 0.145
    outer_r = 5.4 * (0.45 + 0.55 * appear)
    inner_r = outer_r * 0.40

    # Sample star polygon interior densely in grid space
    y_min = max(0, int(math.floor(cy - outer_r - 2)))
    y_max = min(frame.rows, int(math.ceil(cy + outer_r + 2)))
    x_min = max(0, int(math.floor(cx - outer_r * 1.25 - 2)))
    x_max = min(frame.cols, int(math.ceil(cx + outer_r * 1.25 + 2)))

    # 5-pointed star vertices (pointing straight up)
    verts = []
    for k in range(10):
        ang = -math.pi / 2.0 + k * (math.pi / 5.0)
        r = outer_r if (k % 2 == 0) else inner_r
        verts.append((cx + r * 1.18 * math.cos(ang), cy + r * math.sin(ang)))

    def _inside_poly(px: float, py: float) -> bool:
        inside = False
        n = len(verts)
        j = n - 1
        for i in range(n):
            xi, yi = verts[i]
            xj, yj = verts[j]
            if ((yi > py) != (yj > py)) and (
                px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi
            ):
                inside = not inside
            j = i
        return inside

    for r in range(y_min, y_max):
        for c in range(x_min, x_max):
            if _inside_poly(float(c), float(r)):
                dx = (c - cx) / max(1e-3, outer_r * 1.18)
                dy = (r - cy) / max(1e-3, outer_r)
                dist = math.sqrt(dx * dx + dy * dy)
                core = max(0.0, 1.0 - dist)
                # Warm white-gold center -> bright yellow-gold tips
                col = np.array(
                    [
                        255.0 * min(1.0, strength * (0.95 + 0.15 * core)),
                        (212.0 + 43.0 * core) * strength,
                        (72.0 + 165.0 * (core ** 1.6)) * strength,
                    ],
                    dtype=np.float32,
                )
                if core > 0.55:
                    ch = ord("#") if (r + c) % 2 == 0 else ord("*")
                elif core > 0.25:
                    ch = ord("*") if (r + c) % 2 == 0 else ord("+")
                else:
                    ch = ord("+") if (r + c) % 2 == 0 else ord("=")
                frame.chars[r, c] = ch
                frame.rgb[r, c] = col
                frame.lamps[r, c] = max(frame.lamps[r, c], 0.72 * strength)
                frame.glow[r, c] = max(frame.glow[r, c], 0.96 * strength)


# ---------------------------------------------------------------------------
# Frame Rasterizer (ASCII + Additive Bloom + macOS Code Editor)
# ---------------------------------------------------------------------------
def _tokenize_python_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    """Simple, crisp syntax highlighter matching the reel's color theme."""
    KW = (199, 146, 234)      # soft purple: import, from, def, return
    FN = (125, 207, 255)      # cyan/blue: function/class names
    STR = (152, 195, 121)     # green: strings
    NUM = (130, 190, 255)     # light blue: numeric literals
    IDENT = (224, 228, 235)   # crisp off-white
    CONST = (240, 200, 120)   # warm gold: ALL_CAPS constants
    PUNCT = (165, 172, 185)   # muted gray operators/brackets

    keywords = {"import", "from", "as", "def", "return", "in", "for", "if", "else"}
    tokens: list[tuple[str, tuple[int, int, int]]] = []
    pattern = re.compile(
        r'("(?:\\.|[^"])*"|\'(?:\\.|[^\'])*\'|\b\d*\.?\d+\b|\b[A-Za-z_][A-Za-z0-9_]*\b|\s+|.)'
    )
    matches = list(pattern.finditer(line))
    for idx, m in enumerate(matches):
        tok = m.group(0)
        if tok.isspace():
            tokens.append((tok, IDENT))
        elif tok[0] in ('"', "'"):
            tokens.append((tok, STR))
        elif tok in keywords:
            tokens.append((tok, KW))
        elif re.fullmatch(r"\d*\.?\d+", tok):
            tokens.append((tok, NUM))
        elif tok.isupper() and len(tok) >= 2 and tok.replace("_", "").isalpha():
            tokens.append((tok, CONST))
        elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", tok):
            # Look ahead to see if it's followed by '(' -> function call
            nxt = ""
            for j in range(idx + 1, len(matches)):
                s = matches[j].group(0)
                if not s.isspace():
                    nxt = s
                    break
            tokens.append((tok, FN if nxt == "(" else IDENT))
        else:
            tokens.append((tok, PUNCT))
    return tokens


class FrameRenderer:
    """Renders the full vertical split-screen frame (ASCII tree + code panel)."""

    def __init__(
        self,
        width: int = VIDEO_W,
        height: int = VIDEO_H,
        code_lines: Optional[list[str]] = None,
        show_code: bool = True,
        filename: str = "christmas.py",
    ):
        self.width = width
        self.height = height
        self.show_code = show_code
        self.filename = filename
        self.code_lines = code_lines or []

        self.scene_h = int(height * 0.695) if show_code else height
        self.cell_w = width / GRID_COLS
        self.cell_h = self.scene_h / GRID_ROWS

        font_px = max(8, int(round(min(self.cell_w * 1.62, self.cell_h * 0.96))))
        self.font = _find_monospace_font(font_px, bold=True)

        code_font_px = max(10, int(round(width * 0.0255)))
        self.code_font = _find_monospace_font(code_font_px, bold=False)
        self.title_font = _find_monospace_font(max(10, int(round(width * 0.022))), bold=True)

        self._base_code_panel = self._build_code_chrome() if show_code else None

    def _build_code_chrome(self) -> tuple[Image.Image, tuple[int, int, int, int]]:
        """Pre-render the static rounded macOS IDE frame once for speed."""
        margin_x = int(self.width * 0.068)
        top_y = self.scene_h + int(self.height * 0.012)
        bottom_y = self.height - int(self.height * 0.014)
        panel_w = self.width - 2 * margin_x
        panel_h = bottom_y - top_y
        radius = int(self.width * 0.024)

        panel = Image.new("RGBA", (panel_w, panel_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(panel)
        d.rounded_rectangle(
            [0, 0, panel_w - 1, panel_h - 1],
            radius=radius,
            fill=(26, 26, 31, 255),
            outline=(56, 56, 66, 255),
            width=2,
        )

        # Top header bar
        bar_h = int(panel_h * 0.115)
        dot_r = max(4, int(self.width * 0.0085))
        dot_cy = bar_h // 2 + 2
        dot_x0 = int(panel_w * 0.045)
        dot_gap = int(dot_r * 3.1)
        for i, col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
            cx = dot_x0 + i * dot_gap
            d.ellipse([cx - dot_r, dot_cy - dot_r, cx + dot_r, dot_cy + dot_r], fill=col)

        # Subtle title centered in top bar
        title = self.filename
        tb = d.textbbox((0, 0), title, font=self.title_font)
        tw = tb[2] - tb[0]
        th = tb[3] - tb[1]
        tx = (panel_w - tw) // 2 + int(dot_r * 0.8)
        ty = (bar_h - th) // 2 - 2
        # Tiny file icon left of filename
        ix = tx - int(dot_r * 2.5)
        iy = dot_cy - int(dot_r * 1.1)
        d.rounded_rectangle(
            [ix, iy, ix + int(dot_r * 1.7), iy + int(dot_r * 2.2)],
            radius=2,
            fill=(165, 178, 210),
        )
        d.text((tx, ty), title, font=self.title_font, fill=(215, 220, 232))

        # Divider line below titlebar
        d.line([(16, bar_h), (panel_w - 16, bar_h)], fill=(45, 45, 54), width=1)

        # Subtle right-side menu icons
        rx = panel_w - int(panel_w * 0.06)
        for k in range(3):
            d.ellipse([rx + k * 7 - 2, dot_cy - 2, rx + k * 7 + 2, dot_cy + 2], fill=(120, 124, 138))

        return panel, (margin_x, top_y, panel_w, bar_h)

    def _draw_code_panel(self, canvas: Image.Image, t: float, length: float) -> None:
        if not self.show_code or not self.code_lines or self._base_code_panel is None:
            return

        chrome, (px, py, pw, bar_h) = self._base_code_panel
        panel = chrome.copy()
        d = ImageDraw.Draw(panel)

        # Calculate typing progress across the full reel length
        total_chars = sum(len(line) + 1 for line in self.code_lines)
        type_progress = min(1.0, max(0.0, (t - 0.15) / max(1.0, length - 1.4)))
        chars_shown = int(total_chars * type_progress)

        visible_lines = []
        rem = chars_shown
        cursor_line = 0
        cursor_col = 0
        for idx, line in enumerate(self.code_lines):
            if rem <= 0:
                break
            take = min(len(line), rem)
            visible_lines.append((idx + 1, line[:take]))
            cursor_line = idx
            cursor_col = take
            rem -= len(line) + 1

        if not visible_lines:
            visible_lines = [(1, "")]

        line_h = int(self.height * 0.0242)
        inner_top = bar_h + int(line_h * 0.45)
        inner_bottom = panel.height - int(line_h * 0.45)
        max_rows = max(1, (inner_bottom - inner_top) // line_h)

        # Auto-scroll to keep the active typing line visible
        start_idx = max(0, len(visible_lines) - max_rows)
        shown = visible_lines[start_idx:]

        num_x = int(pw * 0.04)
        code_x0 = int(pw * 0.115)

        for row_i, (lineno, text) in enumerate(shown):
            y = inner_top + row_i * line_h
            d.text((num_x, y), f"{lineno:>2}", font=self.code_font, fill=(92, 98, 114))
            x = code_x0
            for tok, col in _tokenize_python_line(text):
                d.text((x, y), tok, font=self.code_font, fill=col)
                bbox = d.textbbox((0, 0), tok, font=self.code_font)
                x += max(0, bbox[2] - bbox[0])

            # Draw glowing orange typing cursor at end of active line
            if lineno == cursor_line + 1 and (int(t * 2.4) % 2 == 0 or type_progress < 1.0):
                cw = max(3, int(self.width * 0.0042))
                d.rectangle(
                    [x + 1, y + 2, x + 1 + cw, y + int(line_h * 0.86)],
                    fill=(255, 148, 56),
                )

        canvas.paste(panel, (px, py), panel)

    def render(self, frame: Grid, t: float, length: float = 20.0) -> Image.Image:
        """Rasterize a Grid + code panel into an RGB PIL Image."""
        canvas = Image.new("RGB", (self.width, self.height), (0, 0, 0))
        glow_layer = Image.new("RGB", (self.width, self.height), (0, 0, 0))

        draw = ImageDraw.Draw(canvas)
        gdraw = ImageDraw.Draw(glow_layer)

        rows, cols = np.nonzero(frame.chars != ord(" "))
        chars = frame.chars[rows, cols]
        rgb = np.clip(frame.rgb[rows, cols], 0.0, 255.0).astype(np.uint8)
        lamps = np.clip(frame.lamps[rows, cols], 0.0, 1.5)
        glows = np.clip(frame.glow[rows, cols], 0.0, 1.5)

        cw, ch = self.cell_w, self.cell_h
        for i in range(rows.size):
            r = int(rows[i])
            c = int(cols[i])
            x = int(c * cw + cw * 0.14)
            y = int(r * ch)
            glyph_ch = chr(int(chars[i]))
            col = (int(rgb[i, 0]), int(rgb[i, 1]), int(rgb[i, 2]))
            draw.text((x, y), glyph_ch, font=self.font, fill=col)

            amp = float(max(lamps[i], glows[i]))
            if amp > 0.12:
                br = min(255, int(col[0] * amp * 1.15))
                bg = min(255, int(col[1] * amp * 1.12))
                bb = min(255, int(col[2] * amp * 1.08))
                if lamps[i] > 0.2:
                    rad = int(cw * (0.45 + 0.55 * min(1.0, float(lamps[i]))))
                    cx_p = int(c * cw + cw * 0.5)
                    cy_p = int(r * ch + ch * 0.5)
                    gdraw.ellipse(
                        [cx_p - rad, cy_p - rad, cx_p + rad, cy_p + rad],
                        fill=(br, bg, bb),
                    )
                else:
                    gdraw.text((x, y), glyph_ch, font=self.font, fill=(br, bg, bb))

        # Two-stage soft additive radial bloom (downscaled for speed & lushness)
        small_w = max(1, self.width // 3)
        small_h = max(1, self.scene_h // 3)
        crop_glow = glow_layer.crop((0, 0, self.width, self.scene_h))
        g_tight = crop_glow.resize((small_w, small_h), Image.BILINEAR).filter(
            ImageFilter.GaussianBlur(radius=max(2.0, self.width * 0.0045))
        ).resize((self.width, self.scene_h), Image.BILINEAR)
        g_wide = crop_glow.resize((small_w, small_h), Image.BILINEAR).filter(
            ImageFilter.GaussianBlur(radius=max(5.0, self.width * 0.0125))
        ).resize((self.width, self.scene_h), Image.BILINEAR)

        base_arr = np.asarray(canvas.crop((0, 0, self.width, self.scene_h)), dtype=np.float32)
        tight_arr = np.asarray(g_tight, dtype=np.float32)
        wide_arr = np.asarray(g_wide, dtype=np.float32)
        blended = np.clip(base_arr + tight_arr * 1.08 + wide_arr * 0.88, 0.0, 255.0).astype(
            np.uint8
        )
        canvas.paste(Image.fromarray(blended, mode="RGB"), (0, 0))

        # Draw macOS code editor panel below
        self._draw_code_panel(canvas, t, length)
        return canvas


# ---------------------------------------------------------------------------
# Export / Preview Helpers
# ---------------------------------------------------------------------------
def _load_code_lines(script_path: Optional[Path] = None) -> list[str]:
    if script_path is None:
        script_path = Path(__file__).resolve().parent / "christmas.py"
    if script_path.exists():
        raw = script_path.read_text(encoding="utf-8").splitlines()
        # Keep only the clean reel snippet (lines up to `return frame`)
        out = []
        for line in raw:
            out.append(line)
            if line.strip() == "return frame":
                break
        return out
    return []


def export(
    frame_fn: Callable[[float], Grid],
    fps: int = 60,
    length: float = 20.0,
    output_path: str = "Christmas.mp4",
    width: int = VIDEO_W,
    height: int = VIDEO_H,
    audio_path: Optional[str] = None,
) -> Path:
    """Export the 9:16 vertical reel MP4 using ffmpeg piped directly from Python."""
    out = Path(output_path).resolve()
    code_lines = _load_code_lines()
    renderer = FrameRenderer(width=width, height=height, code_lines=code_lines, show_code=True)

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{width}x{height}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "-",
    ]
    if audio_path and os.path.exists(audio_path):
        cmd += ["-i", audio_path, "-shortest", "-c:a", "aac", "-b:a", "192k"]
    cmd += [
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "medium",
        "-crf",
        "18",
        str(out),
    ]

    total_frames = int(round(fps * length))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for idx in range(total_frames):
            t = idx / float(fps)
            frame = frame_fn(t)
            img = renderer.render(frame, t, length=length)
            proc.stdin.write(img.tobytes())
            if (idx + 1) % max(1, fps) == 0 or idx + 1 == total_frames:
                pct = (idx + 1) * 100.0 / total_frames
                print(f"\rExporting {out.name}: {idx + 1}/{total_frames} ({pct:.1f}%)", end="", flush=True)
        print()
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed with exit code {ret}")
    return out


def save_preview(
    frame_fn: Callable[[float], Grid],
    times: tuple[float, ...] = (3.5, 9.0, 14.5, 19.2),
    out_dir: str = "preview",
    width: int = 720,
    height: int = 1280,
    length: float = 20.0,
) -> list[Path]:
    """Save crisp PNG preview snapshots across the 20s timeline."""
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    code_lines = _load_code_lines()
    renderer = FrameRenderer(width=width, height=height, code_lines=code_lines, show_code=True)
    saved = []
    for t in times:
        img = renderer.render(frame_fn(t), t, length=length)
        p = dest / f"frame_{t:04.1f}s.png"
        img.save(p)
        saved.append(p)
        print(f"Saved preview: {p}")
    return saved


def play(
    frame_fn: Callable[[float], Grid],
    length: float = 20.0,
    width: int = 540,
    height: int = 960,
    audio_path: Optional[str] = None,
) -> None:
    """Open a live Tkinter window playing the animation smoothly (Esc to exit)."""
    import time
    import tkinter as tk
    from PIL import ImageTk

    # Optional looping background music on Windows via winsound
    if audio_path and os.path.exists(audio_path) and sys.platform == "win32":
        try:
            import winsound

            winsound.PlaySound(audio_path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
        except Exception:
            pass

    code_lines = _load_code_lines()
    renderer = FrameRenderer(width=width, height=height, code_lines=code_lines, show_code=True)

    root = tk.Tk()
    root.title("Christmas Tree in ASCII — christmas.py")
    root.configure(bg="black")
    root.resizable(False, False)

    label = tk.Label(root, bg="black", bd=0, highlightthickness=0)
    label.pack()

    state = {"start": time.perf_counter(), "paused": False, "offset": 0.0}

    def _close(_event=None):
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        root.destroy()

    def _toggle_pause(_event=None):
        if state["paused"]:
            state["start"] = time.perf_counter() - state["offset"]
            state["paused"] = False
        else:
            state["offset"] = time.perf_counter() - state["start"]
            state["paused"] = True

    def _restart(_event=None):
        state["start"] = time.perf_counter()
        state["offset"] = 0.0
        state["paused"] = False

    root.bind("<Escape>", _close)
    root.bind("<space>", _toggle_pause)
    root.bind("r", _restart)
    root.protocol("WM_DELETE_WINDOW", _close)

    def _tick():
        if not root.winfo_exists():
            return
        if state["paused"]:
            t = state["offset"] % length
        else:
            elapsed = time.perf_counter() - state["start"]
            # Hold completed shimmering tree smoothly after typing finishes
            t = elapsed if elapsed <= length else (15.0 + (elapsed - length) % 5.0)

        img = renderer.render(frame_fn(t), min(t, length), length=length)
        photo = ImageTk.PhotoImage(img)
        label.configure(image=photo)
        label.image = photo  # type: ignore[attr-defined]
        root.after(16, _tick)

    _tick()
    root.mainloop()
