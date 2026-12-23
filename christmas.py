import numpy as np
from winter import Grid, Winter, build, visible
from winter import sunlight, shade, frost, glow
from winter import twinkle, bulbs, shimmer
from winter import crown, export
from winter import BULB, GLASS, PINE, WHITE

FPS, LENGTH = 60, 20
tree = build()
snow = Winter()

def christmas_tree(t):
    frame = Grid()
    snow.fill(frame, t)
    cells, ids = visible(tree, t)
    born = tree.born[ids]
    age = t - born
    kind = tree.kind[ids]
    glyph = tree.glyph[ids]
    ink = tree.ink[ids]
    leaves = kind == PINE
    glass = kind == GLASS
    lights = kind == BULB
    light = sunlight(tree.normal[ids], t)
    level = shade(kind, light)
    pulse = twinkle(t, born[lights])
    glyph[lights] = bulbs(pulse)
    level[lights] = .79 + .71 * pulse
    color = ink * level[:, None]
    color[glass] += shimmer(light[glass])
    color[lights] += pulse[:, None] * [0, 16, 54]
    fresh = frost(kind, age, t)
    glyph[fresh > .34] = ord("#")
    color += (WHITE - color) * fresh[:, None]
    row, col = np.unravel_index(
        cells, frame.chars.shape)
    frame.chars[row, col] = glyph
    frame.rgb[row, col] = color
    lamps = row[lights], col[lights]
    frame.lamps[lamps] = .09 + .91 * pulse
    halo = glow(leaves, kind, pulse)
    frame.glow[row, col] = np.maximum(
        halo, .98 * fresh)
    crown(frame, t)
    return frame


if __name__ == "__main__":
    import os
    import sys
    from winter import play, save_preview

    audio_wav = "music.wav" if os.path.exists("music.wav") else None
    audio_m4a = "music.m4a" if os.path.exists("music.m4a") else audio_wav

    if "--preview" in sys.argv:
        save_preview(christmas_tree, length=LENGTH)
    elif "--export" in sys.argv:
        export(
            christmas_tree,
            fps=FPS,
            length=LENGTH,
            output_path="Christmas.mp4",
            audio_path=audio_m4a,
        )
    else:
        play(christmas_tree, length=LENGTH, audio_path=audio_wav)
