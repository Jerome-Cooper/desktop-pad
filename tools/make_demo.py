#!/usr/bin/env python3
"""Render docs/demo.gif and docs/spiral.png with the real spiral renderer.

    python3 tools/make_demo.py      (needs pycairo and ImageMagick's `magick`)
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

import cairo

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from desktop_pad import config, render  # noqa: E402

CHARS = list(config.DEFAULTS["spiral_chars"])
PER_LAP = config.DEFAULTS["spiral_per_lap"]
SCALE = 0.5
FPS = 25


def background(cr, w, h):
    g = cairo.LinearGradient(0, 0, w, h)
    g.add_color_stop_rgb(0, 0.16, 0.22, 0.34)
    g.add_color_stop_rgb(1, 0.30, 0.18, 0.32)
    cr.set_source(g)
    cr.paint()


def timeline():
    """Yields (pos_laps, sel, text) per frame: spin to each letter of 'hello', type it,
    then wind through the laps and back."""
    pos, text = 0.0, ""
    frames = []

    def glide(target, n):
        nonlocal pos
        start = pos
        for i in range(1, n + 1):
            t = i / n
            t = t * t * (3 - 2 * t)
            pos = start + (target - start) * t
            frames.append((pos, round(pos * PER_LAP) % len(CHARS), text))

    def hold(n):
        for _ in range(n):
            frames.append((pos, round(pos * PER_LAP) % len(CHARS), text))

    hold(10)
    for ch in "hello":
        idx = CHARS.index(ch)
        cur = round(pos * PER_LAP)
        # nearest way round to the letter
        delta = (idx - cur + len(CHARS) // 2) % len(CHARS) - len(CHARS) // 2
        if delta:
            glide(pos + delta / PER_LAP, max(6, abs(delta)))
        hold(5)
        text += ch
        hold(7)
    glide(pos + 1.6, 45)
    hold(8)
    glide(pos - 1.6, 45)
    hold(15)
    return frames


def main():
    out_dir = os.path.join(ROOT, "docs")
    os.makedirs(out_dir, exist_ok=True)
    w, h = render.size(SCALE)
    tmp = tempfile.mkdtemp()
    for i, (pos, sel, text) in enumerate(timeline()):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        background(cr, w, h)
        state = {"v": 1, "sel": sel, "pos": pos, "text": text, "cur": len(text), "family": "xbox"}
        render.draw(cr, state, pos, CHARS, PER_LAP, None, SCALE)
        surf.write_to_png(os.path.join(tmp, f"f{i:04d}.png"))
    still = os.path.join(out_dir, "spiral.png")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, *render.size(0.8))
    cr = cairo.Context(surf)
    background(cr, *render.size(0.8))
    render.draw(cr, {"v": 1, "sel": 7, "pos": 7 / PER_LAP, "text": "hello world", "cur": 11,
                     "family": "xbox"}, 7 / PER_LAP, CHARS, PER_LAP, None, 0.8)
    surf.write_to_png(still)
    gif = os.path.join(out_dir, "demo.gif")
    subprocess.run(["magick", "-delay", str(100 // FPS), "-loop", "0", os.path.join(tmp, "f*.png"),
                    "-colors", "96", "-layers", "Optimize", gif], check=True)
    shutil.rmtree(tmp)
    print(gif, os.path.getsize(gif) // 1024, "KB")
    print(still)


if __name__ == "__main__":
    main()
