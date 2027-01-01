"""The grid keyboard's virtual gamepad may exist only while the keyboard is open (Linux only)."""
import os
import subprocess
import sys
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class FakePad:
    alive = 0

    def __init__(self):
        FakePad.alive += 1
        self.device = types.SimpleNamespace(path="/dev/null")

    def close(self):
        FakePad.alive -= 1


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class GridKeyboardTest(unittest.TestCase):
    def setUp(self):
        from desktop_pad import platform_linux as pl
        FakePad.alive = 0
        real = subprocess.Popen
        self.code = "import time; time.sleep(30)"
        for p in (mock.patch.object(pl.shutil, "which", lambda n: "/usr/bin/" + n),
                  mock.patch.object(pl.GridKeyboard, "_make_pad", lambda s: FakePad()),
                  mock.patch.object(pl.subprocess, "Popen",
                                    lambda cmd: real([sys.executable, "-c", self.code]))):
            p.start()
            self.addCleanup(p.stop)
        self.grid = pl.GridKeyboard()
        self.addCleanup(self.grid.close)

    def test_no_pad_until_opened(self):
        self.assertEqual(FakePad.alive, 0)
        self.grid.toggle()
        self.assertTrue(self.grid.still_visible())
        self.assertEqual(FakePad.alive, 1)

    def test_closing_removes_the_pad(self):
        for _ in range(3):
            self.grid.toggle()
            self.assertEqual(FakePad.alive, 1)
            self.grid.toggle()
            self.assertFalse(self.grid.visible)
            self.assertEqual(FakePad.alive, 0)
        self.grid.forward(("button", "a", True))        # a late event must not fail

    def test_keyboard_that_exits_by_itself(self):
        self.code = "pass"
        self.grid.toggle()
        until = time.monotonic() + 5
        while self.grid.still_visible() and time.monotonic() < until:
            time.sleep(0.01)
        self.assertFalse(self.grid.visible)
        self.assertEqual(FakePad.alive, 0)

    def test_no_access_to_uinput(self):
        with mock.patch.object(type(self.grid), "_make_pad", side_effect=PermissionError("uinput")):
            self.grid.toggle()
        self.assertFalse(self.grid.visible)

    def test_close_leaves_nothing_behind(self):
        self.grid.toggle()
        self.grid.close()
        self.assertEqual(FakePad.alive, 0)
        self.assertIsNone(self.grid.pid())


if __name__ == "__main__":
    unittest.main()
