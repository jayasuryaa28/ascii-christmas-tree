# Magical 3D ASCII Christmas Tree 2026

An interactive, silky-smooth 3D ASCII Christmas tree experience written in Python with **NumPy**, **Pillow**, and **Tkinter**.

![Magical 3D ASCII Christmas Tree](preview_deluxe/smooth_magical.png)

## Features

### `christmas_deluxe.py` — Full-Screen Interactive Winter Scene
- **Ultra-fast vectorized glyph blitter** with pre-rendered ASCII alpha atlas & quarter-resolution silky bloom
- **Drifting Aurora Borealis**, **pearl-silver crescent moon**, **shooting stars**, and **3-layer parallax snowfall**
- **Floating golden bokeh fireflies** and **rotating 4-point cross-flare star crown**
- **Clean cedar wood trunk** with a swirling **golden stardust ring** and warm radial snow reflection pool
- **Celebratory ASCII fireworks bursts** (automatic + press `F` anytime!)
- **3 Live Lighting Themes** (press `T`):
  - *Classic Gold & Ruby*
  - *Frozen Ice Palace*
  - *Candy Cane Sparkle*

### `christmas.py` + `winter.py` — Split-Screen Reel Mode
- Vertical 9:16 split-screen animation matching the classic ASCII reel aesthetic:
  - Top: Rotating 3D ASCII pine tree, twinkling fairy lights, red & gold baubles, frost growth wave, glowing 5-pointed star
  - Bottom: macOS-style dark code editor typing `christmas.py` line-by-line (lines 1–45)
- Supports `--preview` (PNG snapshots) and `--export` (1080×1920 60 FPS `Christmas.mp4` via `ffmpeg`)

## Quick Start

```bash
pip install -r requirements.txt

# Run the full-screen interactive magical experience
python christmas_deluxe.py

# Run the classic split-screen reel version
python christmas.py

# Export 1080x1920 MP4 (requires ffmpeg on PATH)
python christmas.py --export
```

## Interactive Controls (`christmas_deluxe.py`)

| Control | Action |
|---|---|
| Mouse Drag / `←` `→` | Spin the 3D tree |
| `T` | Cycle lighting themes |
| `F` | Launch festive fireworks burst |
| `Space` | Pause / Resume |
| `R` | Replay bottom-up growth animation |
| `Esc` | Exit |
