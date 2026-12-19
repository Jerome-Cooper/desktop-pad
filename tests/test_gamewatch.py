"""Game detection must cover every device node of a controller (Linux only)."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class GameWatchTest(unittest.TestCase):
    def setUp(self):
        from desktop_pad import platform_linux
        self.pl = platform_linux

    def test_nodes_include_js_and_hidraw(self):
        with tempfile.TemporaryDirectory() as sysfs:
            os.makedirs(f"{sysfs}/event22/device/js1")
            os.makedirs(f"{sysfs}/event22/device/event22")
            os.makedirs(f"{sysfs}/event22/device/device/hidraw/hidraw15")
            self.assertEqual(self.pl.controller_nodes("/dev/input/event22", sysfs),
                             {"/dev/input/event22", "/dev/input/js1", "/dev/hidraw15"})

    def test_nodes_without_hid(self):
        with tempfile.TemporaryDirectory() as sysfs:
            os.makedirs(f"{sysfs}/event5/device/device")
            self.assertEqual(self.pl.controller_nodes("/dev/input/event5", sysfs), {"/dev/input/event5"})

    def test_game_holding_only_hidraw_is_found(self):
        with tempfile.NamedTemporaryFile() as hidraw:
            w = self.pl.GameWatch()
            w.nodes["/dev/input/event22"] = {"/dev/input/event22", hidraw.name}
            self.assertEqual(w._scan(), set())
            game = subprocess.Popen([sys.executable, "-c",
                                     f"f = open({hidraw.name!r}); print('open', flush=True); input()"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                game.stdout.readline()
                self.assertTrue(any(h.endswith(f"[{game.pid}]") for h in w._scan()))
            finally:
                game.communicate(b"\n")
            w.unwatch("/dev/input/event22")
            self.assertEqual(w.paths, set())


if __name__ == "__main__":
    unittest.main()
