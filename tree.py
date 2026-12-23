"""3D Animated ASCII Christmas Tree in 100% Pure Python (Stdlib Only).

Features:
- True 3D perspective projection with Z-buffering and 24-bit RGB ANSI TrueColor
- Layered pine boughs with normal-based ASCII shading & twinkling ornaments
- Sweeping multicolor aurora / festive light waves (4 live-switchable themes)
- Counter-rotating golden celestial rune dial base & orbiting upper halo ring
- Leaping starlight ASCII reindeer with stardust particle trail (auto + [R] key)
- Procedural ambient celesta music loop synthesized in pure Python ([M] key)
"""

from __future__ import annotations

import argparse
import colorsys
import ctypes
import math
import os
import random
import shutil
import sys
import time
from dataclasses import dataclass

from audio import AmbientPlayer

try:
    import msvcrt
except ImportError:
    msvcrt = None


# ---------------------------------------------------------------------------
# Terminal & Platform Helpers
# ---------------------------------------------------------------------------

def enable_windows_ansi() -> None:
    """Enable VT100 TrueColor ANSI escape sequences on Windows consoles."""
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def setup_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def read_key() -> str | None:
    """Non-blocking single-key reader (Windows msvcrt)."""
    if msvcrt is None or not msvcrt.kbhit():
        return None
    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0") and msvcrt.kbhit():
        msvcrt.getwch()
        return None
    return ch.lower()


# ---------------------------------------------------------------------------
# Color & Theme System
# ---------------------------------------------------------------------------

def hsv_to_rgb255(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return int(r * 255), int(g * 255), int(b * 255)


def lerp_rgb(
    c1: tuple[int, int, int], c2: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


THEMES = {
    "1": {
        "name": "Aurora Pastel",
        "wave_strength": 0.78,
        "base_hue": 0.38,
        "hue_span": 0.85,
        "sat": 0.72,
    },
    "2": {
        "name": "Classic Festive",
        "wave_strength": 0.32,
        "base_hue": 0.36,
        "hue_span": 0.16,
        "sat": 0.85,
    },
    "3": {
        "name": "Cyberpunk Neon",
        "wave_strength": 0.90,
        "base_hue": 0.80,
        "hue_span": 0.48,
        "sat": 0.95,
    },
    "4": {
        "name": "Golden Solstice",
        "wave_strength": 0.70,
        "base_hue": 0.10,
        "hue_span": 0.12,
        "sat": 0.78,
    },
}


# ---------------------------------------------------------------------------
# 3D Scene Geometry
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class Point3D:
    x: float
    y: float
    z: float
    kind: str  # "leaf", "trunk", "ornament", "rune_outer", "rune_inner", "star"
    phase: float = 0.0
    char: str = "*"
    color_idx: int = 0


REINDEER_SPRITE = [
    r"          _,,_          ",
    r"         /o  o\   *     ",
    r"    ____/ \__/ \        ",
    r"   /  __        \___    ",
    r"  /__/  \  ____   _ \   ",
    r"        / /    \ \ \_\  ",
    r"       /_/      \_\     ",
]

SHADE_CHARS = ".,:-=+*#%@"
RUNE_GLYPHS = "◈✦☉☽✧⊹❖✧"
ORNAMENT_COLORS = [
    (255, 68, 92),    # Ruby Red
    (255, 212, 82),   # Warm Gold
    (110, 235, 255),  # Ice Cyan
    (255, 130, 225),  # Rose Pink
    (255, 248, 235),  # Pearl White
]


def build_tree_geometry(seed: int = 42) -> list[Point3D]:
    rng = random.Random(seed)
    points: list[Point3D] = []

    # 1. Layered conical pine tree (6 tiers from y=-0.95 up to y=1.35)
    tiers = 6
    y_bottom = -0.88
    y_top = 1.32
    total_h = y_top - y_bottom

    for tier in range(tiers):
        t0 = tier / tiers
        t1 = (tier + 1) / tiers
        tier_y0 = y_bottom + t0 * total_h
        tier_y1 = y_bottom + min(1.0, t1 + 0.05) * total_h
        # Slight overlapping flare per tier
        base_r = (1.0 - t0 * 0.82) * 0.92
        top_r = (1.0 - t1 * 0.88) * 0.62

        num_rings = 9
        for r_idx in range(num_rings):
            frac = r_idx / max(1, num_rings - 1)
            y = tier_y0 + frac * (tier_y1 - tier_y0)
            radius = base_r * (1.0 - frac) + top_r * frac
            count = max(10, int(radius * 46))

            for i in range(count):
                angle = (2.0 * math.pi * i / count) + rng.uniform(-0.08, 0.08)
                # Scalloped organic pine bough contour
                scallop = 1.0 + 0.13 * math.cos(7.0 * angle + tier * 0.9)
                r = radius * scallop * rng.uniform(0.88, 1.03)
                px = r * math.cos(angle)
                pz = r * math.sin(angle)
                py = y + rng.uniform(-0.025, 0.025)

                # Sprinkle ornaments on outer branch tips
                if r_idx in (1, 3, 5) and rng.random() < 0.095:
                    points.append(
                        Point3D(
                            px * 1.04,
                            py,
                            pz * 1.04,
                            kind="ornament",
                            phase=rng.uniform(0.0, math.tau),
                            char=rng.choice(["●", "◈", "o", "✦"]),
                            color_idx=rng.randrange(len(ORNAMENT_COLORS)),
                        )
                    )
                else:
                    points.append(
                        Point3D(
                            px,
                            py,
                            pz,
                            kind="leaf",
                            phase=(py * 2.2 + angle),
                        )
                    )

    # 2. Tree trunk
    for y_step in range(8):
        y = -1.22 + (y_step / 7.0) * 0.36
        for i in range(14):
            ang = (math.tau * i) / 14.0
            r = 0.14
            points.append(
                Point3D(
                    r * math.cos(ang),
                    y,
                    r * math.sin(ang),
                    kind="trunk",
                    char=rng.choice(["|", "#", "‖"]),
                )
            )

    # 3. Golden Celestial Rune Dial Base (wide concentric rings under trunk)
    base_y = -1.25
    for i in range(96):
        ang = math.tau * i / 96.0
        r_outer = 1.28
        char = RUNE_GLYPHS[i % len(RUNE_GLYPHS)] if i % 4 == 0 else ("─" if i % 2 == 0 else "·")
        points.append(
            Point3D(
                r_outer * math.cos(ang),
                base_y,
                r_outer * math.sin(ang),
                kind="rune_outer",
                phase=ang,
                char=char,
            )
        )
    for i in range(64):
        ang = math.tau * i / 64.0
        r_inner = 0.88
        char = "✦" if i % 8 == 0 else ("∘" if i % 2 == 0 else "·")
        points.append(
            Point3D(
                r_inner * math.cos(ang),
                base_y + 0.01,
                r_inner * math.sin(ang),
                kind="rune_inner",
                phase=ang,
                char=char,
            )
        )
    # Radial rune spokes
    for spoke in range(8):
        ang = math.tau * spoke / 8.0
        for s in range(4):
            r = 0.42 + s * 0.14
            points.append(
                Point3D(
                    r * math.cos(ang),
                    base_y,
                    r * math.sin(ang),
                    kind="rune_inner",
                    phase=ang,
                    char="·",
                )
            )

    # 4. Topper Star cluster
    star_y = 1.44
    points.append(Point3D(0.0, star_y, 0.0, kind="star", char="★", phase=0.0))
    for i in range(12):
        ang = math.tau * i / 12.0
        r = 0.12 if i % 2 == 0 else 0.06
        points.append(
            Point3D(
                r * math.cos(ang),
                star_y + r * math.sin(ang) * 0.75,
                0.0,
                kind="star",
                char="✦" if i % 2 == 0 else "·",
                phase=i * 0.5,
            )
        )

    return points


# ---------------------------------------------------------------------------
# Frame Renderer
# ---------------------------------------------------------------------------

class AsciiTreeApp:
    def __init__(self, recipient: str | None = None, start_music: bool = False) -> None:
        self.points = build_tree_geometry()
        self.recipient = recipient
        self.theme_key = "1"
        self.paused = False
        self.show_message = True
        self.player = AmbientPlayer()
        if start_music:
            self.player.start()

        # Starfield & snow particles in normalized [0..1] screen coords
        rng = random.Random(2026)
        self.stars = [
            [rng.random(), rng.random(), rng.uniform(0.5, 2.5), rng.uniform(0, math.tau)]
            for _ in range(95)
        ]
        self.snow = [
            [rng.random(), rng.random(), rng.uniform(0.06, 0.18), rng.uniform(-0.02, 0.02)]
            for _ in range(42)
        ]
        self.stardust: list[list[float]] = []  # [x_norm, y_norm, life, max_life]

        # Reindeer leap state
        self.reindeer_active = False
        self.reindeer_t = 0.0
        self.next_reindeer_at = 5.0

    def trigger_reindeer(self) -> None:
        self.reindeer_active = True
        self.reindeer_t = 0.0

    def render_frame(self, t: float, angle: float, cols: int, rows: int) -> str:
        buf_rows = max(20, rows - 1)
        buf_cols = max(48, cols)

        # Character cell buffer & RGB color buffer & Z-buffer
        chars = [[" "] * buf_cols for _ in range(buf_rows)]
        colors: list[list[tuple[int, int, int] | None]] = [[None] * buf_cols for _ in range(buf_rows)]
        zbuf = [[-1e9] * buf_cols for _ in range(buf_rows)]

        theme = THEMES[self.theme_key]

        # 1. Backdrop: Twinkling stars
        for sx_n, sy_n, speed, phase in self.stars:
            sx = int(sx_n * buf_cols) % buf_cols
            sy = int(sy_n * (buf_rows - 2))
            twinkle = 0.5 + 0.5 * math.sin(t * speed + phase)
            if twinkle > 0.25:
                b = int(75 + 165 * twinkle)
                chars[sy][sx] = "✦" if twinkle > 0.90 else ("·" if twinkle < 0.6 else "*")
                colors[sy][sx] = (b, b, min(255, int(b * 1.15)))

        # 2. Gentle drifting snow
        for flake in self.snow:
            flake[1] = (flake[1] + flake[2] * 0.035) % 1.0
            flake[0] = (flake[0] + flake[3] * 0.035 + 0.001 * math.sin(t + flake[1] * 6.0)) % 1.0
            fx = int(flake[0] * buf_cols) % buf_cols
            fy = int(flake[1] * (buf_rows - 2))
            if chars[fy][fx] == " ":
                chars[fy][fx] = "❄" if flake[2] > 0.15 else "."
                colors[fy][fx] = (175, 205, 235)

        # Camera & projection constants
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        cos_outer = math.cos(angle * 0.65)
        sin_outer = math.sin(angle * 0.65)
        cos_inner = math.cos(-angle * 1.15)
        sin_inner = math.sin(-angle * 1.15)

        pitch = 0.22
        cos_p = math.cos(pitch)
        sin_p = math.sin(pitch)

        scale_y = buf_rows * 0.42
        scale_x = scale_y * 2.05  # Terminal character aspect ratio compensation
        cam_dist = 4.2
        cx = buf_cols * 0.5
        cy = buf_rows * 0.54

        def plot(
            wx: float, wy: float, wz: float, ch: str, rgb: tuple[int, int, int]
        ) -> None:
            # Apply slight camera pitch around X
            ry = wy * cos_p - wz * sin_p
            rz = wy * sin_p + wz * cos_p
            depth = cam_dist + rz
            if depth <= 0.4:
                return
            inv_d = cam_dist / depth
            px = int(cx + wx * scale_x * inv_d * 0.45)
            py = int(cy - ry * scale_y * inv_d * 0.45)
            if 0 <= px < buf_cols and 0 <= py < buf_rows - 1:
                z_val = -depth
                if z_val > zbuf[py][px]:
                    zbuf[py][px] = z_val
                    chars[py][px] = ch
                    colors[py][px] = rgb

        # 3. Project & shade all 3D tree/rune/star points
        for pt in self.points:
            if pt.kind == "rune_outer":
                rx = pt.x * cos_outer - pt.z * sin_outer
                rz = pt.x * sin_outer + pt.z * cos_outer
                ry = pt.y
                glow = 0.65 + 0.35 * math.sin(t * 2.4 + pt.phase * 3.0)
                rgb = (int(255 * glow), int(198 * glow), int(78 * glow))
                plot(rx, ry, rz, pt.char, rgb)
                continue

            if pt.kind == "rune_inner":
                rx = pt.x * cos_inner - pt.z * sin_inner
                rz = pt.x * sin_inner + pt.z * cos_inner
                ry = pt.y
                glow = 0.55 + 0.45 * math.cos(t * 3.0 - pt.phase * 2.0)
                rgb = (int(240 * glow), int(175 * glow), int(65 * glow))
                plot(rx, ry, rz, pt.char, rgb)
                continue

            if pt.kind == "star":
                # Star rotates gently & pulses
                rx = pt.x * cos_a - pt.z * sin_a
                rz = pt.x * sin_a + pt.z * cos_a
                pulse = 0.78 + 0.22 * math.sin(t * 4.5 + pt.phase)
                rgb = (255, int(235 * pulse), int(125 * pulse))
                plot(rx, pt.y, rz, pt.char, rgb)
                continue

            # Standard tree rotation around Y
            rx = pt.x * cos_a - pt.z * sin_a
            rz = pt.x * sin_a + pt.z * cos_a
            ry = pt.y

            if pt.kind == "trunk":
                plot(rx, ry, rz, pt.char, (130, 82, 52))
                continue

            if pt.kind == "ornament":
                twinkle = 0.55 + 0.45 * math.sin(t * 4.0 + pt.phase)
                base_c = ORNAMENT_COLORS[pt.color_idx]
                rgb = (
                    int(base_c[0] * twinkle),
                    int(base_c[1] * twinkle),
                    int(base_c[2] * twinkle),
                )
                plot(rx, ry, rz, pt.char, rgb)
                continue

            # Leaf shading: 3D surface normal lighting + sweeping multicolor aurora wave
            nx, nz = rx, rz
            nlen = math.hypot(nx, nz) + 1e-6
            # Light coming from front-top-left
            light = 0.48 + 0.52 * max(-0.4, (nx / nlen) * -0.45 + (-nz / nlen) * 0.85)
            light = max(0.18, min(1.0, light))

            # Base evergreen color
            pine_rgb = (int(28 * light), int(175 * light), int(88 * light))

            # Sweeping rainbow/pastel wave (signature effect from the reel)
            wave_pos = (ry * 0.42 - t * 0.35 + math.atan2(rz, rx) * 0.12) % 1.0
            wave_hue = theme["base_hue"] + wave_pos * theme["hue_span"]
            wave_rgb = hsv_to_rgb255(wave_hue, theme["sat"], 0.95 * light)

            wave_blend = theme["wave_strength"] * (0.5 + 0.5 * math.sin(ry * 3.8 - t * 2.6 + pt.phase * 0.3))
            final_rgb = lerp_rgb(pine_rgb, wave_rgb, wave_blend)

            shade_idx = min(len(SHADE_CHARS) - 1, max(0, int(light * (len(SHADE_CHARS) - 1))))
            plot(rx, ry, rz, SHADE_CHARS[shade_idx], final_rgb)

        # 4. Orbiting Upper Halo Ring (like the glowing ring around the upper tree)
        halo_y = 0.52 + 0.12 * math.sin(t * 1.4)
        halo_r = 0.72
        for i in range(44):
            ang = math.tau * i / 44.0 + t * 1.8
            hx = halo_r * math.cos(ang)
            hz = halo_r * math.sin(ang)
            hy = halo_y + 0.08 * math.sin(ang * 2.0 + t * 2.0)
            shimmer = 0.5 + 0.5 * math.sin(ang * 3.0 - t * 4.0)
            ch = "✧" if i % 4 == 0 else "·"
            rgb = lerp_rgb((150, 220, 255), (255, 190, 245), shimmer)
            plot(hx, hy, hz, ch, rgb)

        # 5. Leaping Starlight ASCII Reindeer (periodic or [R] triggered)
        if self.reindeer_active:
            prog = self.reindeer_t / 3.4  # 3.4s leap duration
            if prog >= 1.0:
                self.reindeer_active = False
            else:
                rx_c = int((0.12 + 0.76 * prog) * buf_cols) - len(REINDEER_SPRITE[0]) // 2
                arc = math.sin(math.pi * prog)
                ry_c = int((0.62 - 0.34 * arc) * buf_rows)

                # Emit stardust trail
                if random.random() < 0.75:
                    self.stardust.append([
                        (rx_c + 4) / max(1, buf_cols),
                        (ry_c + 3) / max(1, buf_rows),
                        0.0,
                        random.uniform(0.6, 1.2),
                    ])

                for row_i, line in enumerate(REINDEER_SPRITE):
                    yy = ry_c + row_i
                    if not (0 <= yy < buf_rows - 1):
                        continue
                    for col_i, ch in enumerate(line):
                        if ch == " ":
                            continue
                        xx = rx_c + col_i
                        if 0 <= xx < buf_cols:
                            glow = 0.75 + 0.25 * math.sin(t * 8.0 + col_i * 0.4)
                            chars[yy][xx] = ch
                            colors[yy][xx] = (int(240 * glow), int(248 * glow), 255)

        # Update & draw stardust trail
        alive_dust: list[list[float]] = []
        for dx, dy, age, max_age in self.stardust:
            age += 0.045
            if age < max_age:
                alive_dust.append([dx, dy + 0.002, age, max_age])
                px = int(dx * buf_cols)
                py = int(dy * buf_rows)
                if 0 <= px < buf_cols and 0 <= py < buf_rows - 1 and chars[py][px] == " ":
                    fade = 1.0 - age / max_age
                    chars[py][px] = "✦" if fade > 0.5 else "·"
                    colors[py][px] = (int(255 * fade), int(225 * fade), int(150 * fade))
        self.stardust = alive_dust

        # 6. Top Gift Dedication Banner (toggleable with [W])
        if self.show_message and buf_rows >= 22:
            title = (
                f"✦ coded in pure python — a gift for {self.recipient} ✦"
                if self.recipient
                else "✦ i asked python to code me a gift ✦"
            )
            tx = max(0, (buf_cols - len(title)) // 2)
            for idx, ch in enumerate(title[:buf_cols]):
                if ch != " ":
                    chars[1][tx + idx] = ch
                    shimmer = 0.75 + 0.25 * math.sin(t * 2.5 + idx * 0.15)
                    colors[1][tx + idx] = (int(255 * shimmer), int(240 * shimmer), int(215 * shimmer))

        # 7. Assemble ANSI TrueColor frame string
        out_lines: list[str] = ["\x1b[H"]
        for r in range(buf_rows - 1):
            row_parts: list[str] = []
            last_rgb: tuple[int, int, int] | None = None
            for c in range(buf_cols):
                ch = chars[r][c]
                rgb = colors[r][c]
                if rgb is None or ch == " ":
                    if last_rgb is not None:
                        row_parts.append("\x1b[0m")
                        last_rgb = None
                    row_parts.append(" ")
                else:
                    if rgb != last_rgb:
                        row_parts.append(f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m")
                        last_rgb = rgb
                    row_parts.append(ch)
            if last_rgb is not None:
                row_parts.append("\x1b[0m")
            out_lines.append("".join(row_parts))

        # 8. Minimalist bottom HUD
        music_tag = "ON" if self.player.playing else "OFF"
        pause_tag = "PAUSED" if self.paused else "LIVE"
        hud = (
            f" [{theme['name']}]  "
            f"[1-4] Theme  [R] Reindeer  [M] Music:{music_tag}  "
            f"[W] Title  [Space] {pause_tag}  [Q] Quit "
        )
        hud = hud[:buf_cols].center(buf_cols)
        out_lines.append(f"\x1b[38;2;150;165;190m{hud}\x1b[0m")

        return "\n".join(out_lines)

    def run(self, max_seconds: float | None = None) -> None:
        enable_windows_ansi()
        setup_stdout()

        # Enter alternate screen & hide cursor
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")
        sys.stdout.flush()

        start_time = time.perf_counter()
        last_time = start_time
        angle = 0.0
        elapsed = 0.0

        try:
            while True:
                now = time.perf_counter()
                dt = min(0.1, now - last_time)
                last_time = now

                if max_seconds is not None and (now - start_time) >= max_seconds:
                    break

                # Handle keyboard input
                key = read_key()
                if key == "q":
                    break
                elif key in THEMES:
                    self.theme_key = key
                elif key == "r":
                    self.trigger_reindeer()
                elif key == "m":
                    self.player.toggle()
                elif key == "w":
                    self.show_message = not self.show_message
                elif key == " ":
                    self.paused = not self.paused

                if not self.paused:
                    elapsed += dt
                    angle += dt * 0.72
                    if self.reindeer_active:
                        self.reindeer_t += dt
                    elif elapsed >= self.next_reindeer_at:
                        self.trigger_reindeer()
                        self.next_reindeer_at = elapsed + 11.5

                size = shutil.get_terminal_size((100, 34))
                frame = self.render_frame(elapsed, angle, size.columns, size.lines)
                sys.stdout.write(frame)
                sys.stdout.flush()

                # Target ~28 FPS
                frame_time = time.perf_counter() - now
                sleep_for = (1.0 / 28.0) - frame_time
                if sleep_for > 0:
                    time.sleep(sleep_for)
        except KeyboardInterrupt:
            pass
        finally:
            self.player.cleanup()
            sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="3D Animated ASCII Christmas Tree in Pure Python")
    parser.add_argument("--name", type=str, default=None, help="Personalize the gift message with a name")
    parser.add_argument("--music", action="store_true", help="Start with procedural ambient music enabled")
    parser.add_argument("--demo-seconds", type=float, default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    app = AsciiTreeApp(recipient=args.name, start_music=args.music)
    app.run(max_seconds=args.demo_seconds)


if __name__ == "__main__":
    main()
