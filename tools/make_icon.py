#!/usr/bin/env python3
"""Draws the app icon (a small spiral of key tiles) to packaging/windows/desktop-pad.ico
and docs/icon.png. Needs pycairo and ImageMagick's `magick`."""
import math
import os
import subprocess
import tempfile

import cairo

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ACCENT = (0.13, 0.62, 0.30)


def draw(size):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(s)
    cr.scale(size / 256, size / 256)
    r = 46
    cr.new_sub_path()
    for a, (x, y) in enumerate([(256 - r, r), (256 - r, 256 - r), (r, 256 - r), (r, r)]):
        cr.arc(x, y, r, (a - 1) * math.pi / 2, a * math.pi / 2)
    cr.close_path()
    cr.set_source_rgb(0.12, 0.13, 0.15)
    cr.fill()
    # 14 tiles winding inward, the first one green
    n = 14
    for i in range(n):
        t = i / n
        ang = -math.pi / 2 + t * 2 * math.pi * 1.25
        rad = 92 - 52 * t
        w = 30 - 14 * t
        cr.save()
        cr.translate(128 + rad * math.cos(ang), 128 + rad * math.sin(ang))
        cr.rotate(ang + math.pi / 2)
        cr.rectangle(-w / 2, -w / 2, w, w)
        if i == 0:
            cr.set_source_rgb(*ACCENT)
        else:
            g = 0.85 - 0.45 * t
            cr.set_source_rgba(g, g, g, 1 - 0.6 * t)
        cr.fill()
        cr.restore()
    return s


def main():
    tmp = tempfile.mkdtemp()
    pngs = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        p = os.path.join(tmp, f"{size}.png")
        draw(size).write_to_png(p)
        pngs.append(p)
    draw(256).write_to_png(os.path.join(ROOT, "docs", "icon.png"))
    ico = os.path.join(ROOT, "packaging", "windows", "desktop-pad.ico")
    subprocess.run(["magick", *pngs, ico], check=True)
    print(ico)


if __name__ == "__main__":
    main()
