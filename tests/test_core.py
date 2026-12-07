"""Core logic tests with stand-in devices (no SDL, uinput or display needed)."""
import math
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from desktop_pad import config  # noqa: E402
from desktop_pad.core import Core  # noqa: E402
from desktop_pad.sdlpad import AXES  # noqa: E402


class FakeOut:
    KEYS = {"enter", "esc", "back", "forward", "meta", "w", "tab", "alt", "shift", "backspace",
            "left", "right", "up", "down", "ctrl"}

    def __init__(self):
        self.log = []
        self.typed = ""
        self.moved = [0, 0]
        self.scrolled = [0, 0]

    def known_key(self, name):
        return name in self.KEYS

    def move(self, dx, dy):
        self.moved[0] += dx
        self.moved[1] += dy

    def scroll(self, v, h):
        self.scrolled[0] += v
        self.scrolled[1] += h

    def button(self, name, down):
        self.log.append(("click", name, down))

    def key(self, name, down, repeat=False):
        self.log.append(("key", name, down))

    def type_char(self, ch):
        self.typed += ch


class FakePads:
    def __init__(self):
        self.ax = {a: 0.0 for a in AXES}

    def axes(self):
        return dict(self.ax)

    def family(self):
        return "xbox"


class FakeWatch:
    busy = False

    def watch(self, p):
        pass

    def unwatch(self, p):
        pass

    def game_active(self):
        return self.busy

    def describe(self):
        return "test game"


class FakeOverlay:
    def __init__(self):
        self.last = None

    def send(self, obj, force=False):
        self.last = dict(obj)


def make(**overrides):
    cfg = dict(config.DEFAULTS, bindings=dict(config.DEFAULT_BINDINGS), remap={})
    cfg.update(overrides)
    out, pads, watch, ov = FakeOut(), FakePads(), FakeWatch(), FakeOverlay()
    core = Core(cfg, out, pads, watch, lambda m: None, ov)
    return core, out, pads, watch, ov


def press(core, name):
    core.handle(("button", name, True))
    core.handle(("button", name, False))


def point(core, pads, angle):
    pads.ax["lx"], pads.ax["ly"] = math.sin(angle), -math.cos(angle)
    core.handle(("axis", "lx", pads.ax["lx"]))
    core.handle(("axis", "ly", pads.ax["ly"]))


class DesktopMode(unittest.TestCase):
    def test_buttons(self):
        core, out, *_ = make()
        press(core, "a")
        press(core, "x")
        self.assertIn(("click", "left", True), out.log)
        self.assertIn(("click", "left", False), out.log)
        self.assertIn(("key", "enter", True), out.log)

    def test_combo_binding(self):
        core, out, *_ = make()
        press(core, "back")           # meta+w (Linux) / meta+tab (Windows)
        downs = [e[1] for e in out.log if e[0] == "key" and e[2]]
        self.assertEqual(downs[0], "meta")
        self.assertEqual(len(downs), 2)

    def test_mouse_and_scroll(self):
        core, out, pads, *_ = make()
        pads.ax["lx"] = 1.0
        pads.ax["ry"] = -1.0
        core.tick()
        time.sleep(0.03)
        core.tick()
        self.assertGreater(out.moved[0], 0)
        self.assertGreater(out.scrolled[0], 0)

    def test_window_switcher(self):
        core, out, *_ = make()
        core.handle(("axis", "rt", 1.0))
        self.assertIn(("key", "alt", True), out.log)
        core.handle(("button", "right", True))
        core.handle(("axis", "rt", 0.0))
        self.assertIn(("key", "alt", False), out.log)

    def test_remap(self):
        core, out, *_ = make()
        core.remap = {"x": "y"}
        press(core, "x")
        self.assertIn(("key", "esc", True), out.log)

    def test_game_pause(self):
        core, out, pads, watch, _ = make()
        watch.busy = True
        core.tick()
        press(core, "a")
        self.assertEqual(out.log, [])


class Spiral(unittest.TestCase):
    def test_point_and_type(self):
        core, out, pads, _, ov = make()
        press(core, "ls")
        self.assertEqual(ov.last["v"], 1)
        point(core, pads, 7 * 2 * math.pi / 20)      # 'h'
        press(core, "a")
        self.assertEqual(out.typed, "h")
        self.assertEqual(ov.last["text"], "h")

    def test_spin_one_and_a_quarter_laps(self):
        core, out, pads, *_ = make()
        press(core, "ls")
        for deg in range(0, 451, 5):
            point(core, pads, math.radians(deg))
        press(core, "a")
        self.assertEqual(out.typed, core.chars[25])   # 25 steps of 18 degrees

    def test_spin_back_wraps(self):
        core, out, pads, *_ = make()
        press(core, "ls")
        for deg in range(0, -91, -5):
            point(core, pads, math.radians(deg))
        press(core, "a")
        self.assertEqual(out.typed, core.chars[-5])

    def test_shift_backspace_space_enter(self):
        core, out, pads, *_ = make()
        press(core, "ls")
        point(core, pads, 0)                          # 'a'
        core.handle(("axis", "lt", 1.0))
        press(core, "a")
        core.handle(("axis", "lt", 0.0))
        press(core, "y")
        press(core, "x")
        core.handle(("axis", "rt", 1.0))
        self.assertEqual(out.typed, "A ")
        self.assertIn(("key", "backspace", True), out.log)
        self.assertIn(("key", "enter", True), out.log)

    def test_b_closes(self):
        core, out, pads, _, ov = make()
        press(core, "ls")
        press(core, "b")
        self.assertEqual(ov.last["v"], 0)
        press(core, "x")                              # back in desktop mode
        self.assertIn(("key", "enter", True), out.log)


if __name__ == "__main__":
    unittest.main()
