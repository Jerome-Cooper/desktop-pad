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
            event = "/dev/input/event-test"      # a real node may be open in some other program
            w.nodes[event] = {event, hidraw.name}
            self.assertEqual(w._scan(), set())
            game = subprocess.Popen([sys.executable, "-c",
                                     f"f = open({hidraw.name!r}); print('open', flush=True); input()"],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                game.stdout.readline()
                self.assertTrue(any(h.endswith(f"[{game.pid}]") for h in w._scan()))
            finally:
                game.communicate(b"\n")
            w.unwatch(event)
            self.assertEqual(w.paths, set())

    def steam(self, windows, front, game=False):
        """A GameWatch that sees Steam running with these {id: (class, title, states)}."""
        w = self.pl.GameWatch()
        x = w.windows
        props = {1: {"_NET_CLIENT_LIST": list(windows), "_NET_ACTIVE_WINDOW": [front]}}
        for i, (cls, title, states) in windows.items():
            props[i] = {"WM_CLASS": f"steamwebhelper\0{cls}\0".encode() if cls == "steam" else cls.encode(),
                        "_NET_WM_NAME": title.encode(), "_NET_WM_STATE": states}
        x.root = 1
        x._connect = lambda: True
        x._atom = lambda name: 99 if name == "_NET_WM_STATE_FULLSCREEN" else 0
        x.prop = lambda win, name: props.get(win, {}).get(name, b"")
        x.ids = lambda win, name: props.get(win, {}).get(name, [])
        x.close = lambda: None
        w.props = props

        def scan():
            w.steam, w.steam_game = True, game
            return set()
        w._scan = scan
        w._steam_virtual_present = lambda: False
        w.nodes["/dev/input/event22"] = {"/dev/input/event22"}
        w.game_active()                     # the first scan finds Steam
        w.windows_check = 0.0
        return w

    BIG = ("steam", "Steam Big Picture Mode", [])
    OTHER = ("konsole", "Steam Big Picture Mode", [99])

    def test_big_picture_in_front_pauses_at_once(self):
        w = self.steam({5: self.BIG, 6: self.OTHER}, 5)
        self.assertTrue(w.game_active())
        self.assertEqual(w.describe(), "Steam Big Picture")

    def test_big_picture_title_in_other_languages(self):
        for title, states in (("Big-Picture-Modus", []), ("Modo Big\xa0Picture de Steam", []),
                              ("Steamin televisiotila", [99])):
            self.assertTrue(self.steam({5: ("steam", title, states)}, 5).game_active(), title)

    def test_normal_steam_window_is_still_desktop(self):
        self.assertFalse(self.steam({5: ("steam", "Steam", [])}, 5).game_active())

    def test_only_steam_counts_as_big_picture(self):
        self.assertFalse(self.steam({6: self.OTHER}, 6).game_active())

    def test_leaving_big_picture_resumes(self):
        w = self.steam({5: self.BIG, 6: self.OTHER}, 5)
        self.assertTrue(w.game_active())
        w.props[1]["_NET_ACTIVE_WINDOW"] = [6]
        w.windows_check = 0.0
        self.assertFalse(w.game_active())

    def test_game_loading_from_big_picture_stays_paused(self):
        self.assertTrue(self.steam({5: self.BIG, 7: ("steam_app_1", "Game", [])}, 7, game=True).game_active())

    def test_game_started_from_the_desktop_is_not_big_picture(self):
        self.assertFalse(self.steam({7: ("steam_app_1", "Game", [])}, 7, game=True).game_active())


if __name__ == "__main__":
    unittest.main()
