"""Draws the spiral keyboard with cairo. Shared by the Linux and Windows overlays.

Geometry: the key under the stick sits at radius R_SEL. Keys ahead of it wind
inward (radius shrinks by GROW per lap), keys behind wind outward and grow;
both fade with distance. The character list loops forever.
"""
import math

BASE = 1000           # design size of the spiral square (logical px)
HINT_H = 60
R_SEL = 285
GROW = 1.9
AHEAD, BEHIND = 1.05, 0.8
ACCENT = (0.13, 0.62, 0.30)

# Button labels by controller family, keyed by SDL position names
LABELS = {
    "xbox": {"a": "A", "b": "B", "x": "X", "y": "Y", "lb": "LB", "rb": "RB", "lt": "LT", "rt": "RT"},
    "playstation": {"a": "Cross", "b": "Circle", "x": "Square", "y": "Triangle", "lb": "L1", "rb": "R1", "lt": "L2", "rt": "R2"},
    # SDL reports Nintendo pads by position: bottom = "a" is labelled B on the pad
    "nintendo": {"a": "B", "b": "A", "x": "Y", "y": "X", "lb": "L", "rb": "R", "lt": "ZL", "rt": "ZR"},
}
LABELS["generic"] = LABELS["xbox"]


def size(scale=1.0):
    return int(BASE * scale), int((BASE + HINT_H) * scale)


def hints_text(family):
    L = LABELS.get(family, LABELS["xbox"])
    return (f"{L['a']} type · {L['x']} backspace · {L['y']} space · {L['rt']} enter · "
            f"{L['lt']} shift · {L['rb']} caps · {L['lb']} jump · D-pad cursor · {L['b']} close")


def _round_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def draw(cr, state, f, chars, per_lap, field=None, scale=1.0, sans="sans-serif", mono="monospace"):
    """state: dict from the daemon (v, sel, pos, shift, caps, text, cur, family).
    f: animated spiral position in laps. field: (text, caret, is_password, app) or None."""
    cr.save()
    cr.scale(scale, scale)
    n = len(chars)
    step = 2 * math.pi / per_lap
    cx, cy = BASE / 2, BASE / 2
    upper = bool(state.get("shift")) != bool(state.get("caps"))
    fi = f * per_lap
    target_j = round(float(state.get("pos", 0.0)) * per_lap)
    has_sel = state.get("sel", -1) >= 0

    tiles = []
    for j in range(int(math.floor(fi - BEHIND * per_lap)) - 1, int(math.ceil(fi + AHEAD * per_lap)) + 2):
        d = (j - fi) / per_lap
        if -BEHIND < d < AHEAD:
            tiles.append((j, d))
    tiles.sort(key=lambda t: -abs(t[1]))      # far tiles first, near ones on top
    for j, d in tiles:
        r = R_SEL * GROW ** (-d)
        a = j * step - math.pi / 2           # 0 = top, clockwise
        fade = 1 - d / AHEAD if d >= 0 else 1 + d / BEHIND
        fade = max(0.0, min(1.0, fade)) ** 0.9
        th = r * 0.30
        half = step * 0.45
        cr.new_path()
        cr.arc(cx, cy, r + th / 2, a - half, a + half)
        cr.arc_negative(cx, cy, r - th / 2, a + half, a - half)
        cr.close_path()
        is_sel = has_sel and j == target_j
        if is_sel:
            cr.set_source_rgba(*ACCENT, 0.97)
        else:
            g = 0.10 + 0.22 * (1 - fade)
            cr.set_source_rgba(g, g + 0.01, g + 0.03, 0.93 * fade)
        cr.fill()
        ch = chars[j % n]
        label = ch.upper() if upper and ch.isalpha() else ch
        cr.select_font_face(sans, 0, 1)
        cr.set_font_size(r * 0.17)
        cr.set_source_rgba(1, 1, 1, 1.0 if is_sel else 0.95 * fade)
        ext = cr.text_extents(label)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        cr.move_to(x - ext.x_bearing - ext.width / 2, y - ext.y_bearing - ext.height / 2)
        cr.show_text(label)

    _draw_field(cr, cx, cy, state, field, upper, sans, mono)
    _draw_hints(cr, cx, hints_text(state.get("family", "xbox")), sans)
    cr.restore()


def _draw_field(cr, cx, cy, state, field, upper, sans, mono):
    if field:
        text, caret, pw, app = field
        if pw:
            text = "•" * len(text)
        text = text.replace("\n", "⏎")
    else:
        text, app = state.get("text", ""), ""
        caret = state.get("cur", len(text))
    caret = max(0, min(caret, len(text)))
    bw, bh = 330, 92
    x0, y0 = cx - bw / 2, cy - bh / 2
    _round_rect(cr, x0, y0, bw, bh, 16)
    cr.set_source_rgba(0.06, 0.07, 0.09, 0.94)
    cr.fill_preserve()
    cr.set_source_rgba(*ACCENT, 0.8)
    cr.set_line_width(2)
    cr.stroke()

    cr.select_font_face(sans, 0, 1)
    cr.set_font_size(12)
    cr.set_source_rgba(0.55, 0.85, 0.62, 1)
    cr.move_to(x0 + 14, y0 + 22)
    cr.show_text(("ABC" if upper else "abc") + (" CAPS" if state.get("caps") else ""))
    if app:
        cr.select_font_face(sans, 0, 0)
        cr.set_source_rgba(0.6, 0.63, 0.7, 1)
        app = app[:28]
        ext = cr.text_extents(app)
        cr.move_to(x0 + bw - 14 - ext.x_advance, y0 + 22)
        cr.show_text(app)

    cr.select_font_face(mono, 0, 0)
    cr.set_font_size(20)
    cw = cr.text_extents("M").x_advance or 12
    cols = max(4, int((bw - 28) / cw))
    start = max(0, min(caret - cols * 2 // 3, len(text) - cols))
    ty = y0 + 62
    cr.set_source_rgba(1, 1, 1, 1)
    cr.move_to(x0 + 14, ty)
    cr.show_text(text[start:start + cols])
    cr.set_source_rgba(*ACCENT, 1)
    cx_caret = cr.text_extents(text[start:caret]).x_advance
    cr.rectangle(x0 + 14 + cx_caret - 1, ty - 19, 2.5, 25)
    cr.fill()


def _draw_hints(cr, cx, hints, sans):
    cr.select_font_face(sans, 0, 0)
    cr.set_font_size(14)
    ext = cr.text_extents(hints)
    bw, bh = ext.x_advance + 32, 32
    bx, by = cx - bw / 2, BASE + (HINT_H - bh) / 2
    _round_rect(cr, bx, by, bw, bh, bh / 2)
    cr.set_source_rgba(0.06, 0.07, 0.09, 0.92)
    cr.fill()
    cr.set_source_rgba(0.8, 0.82, 0.88, 1)
    cr.move_to(cx - ext.x_advance / 2, by + bh / 2 + 5)
    cr.show_text(hints)


def draw_toast(cr, msg, scale=1.0, sans="sans-serif"):
    """Small message pill in the hint strip (used where there is no notification service)."""
    cr.save()
    cr.scale(scale, scale)
    _draw_hints(cr, BASE / 2, msg, sans)
    cr.restore()
