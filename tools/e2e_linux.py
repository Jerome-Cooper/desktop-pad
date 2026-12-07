#!/usr/bin/env python3
"""End-to-end test on Linux: fake controllers -> running desktop-pad -> virtual mouse/keyboard.

Start desktop-pad first (as your user), then run this as root:
    sudo python3 tools/e2e_linux.py [profile ...]
desktop-pad's virtual mouse and keyboard are grabbed during the test, so
nothing reaches the desktop.
"""
import math
import os
import sys
import threading
import time

import evdev
from evdev import ecodes as E

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emulate import FakePad  # noqa: E402


def find(name):
    for p in evdev.list_devices():
        d = evdev.InputDevice(p)
        if d.name == name:
            return d
        d.close()
    raise SystemExit(f"{name!r} not found: is desktop-pad running?")


class Recorder:
    def __init__(self):
        self.devs = [find("Desktop Pad Mouse"), find("Desktop Pad Keyboard")]
        for d in self.devs:
            d.grab()
        self.events = []
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while not self.stop:
            for d in self.devs:
                try:
                    for e in d.read():
                        if e.type in (E.EV_KEY, E.EV_REL):
                            self.events.append((e.type, e.code, e.value))
                except BlockingIOError:
                    pass
            time.sleep(0.002)

    def take(self):
        ev, self.events = self.events, []
        return ev

    def close(self):
        self.stop = True
        self.t.join()
        for d in self.devs:
            d.ungrab()


def run(profile, rec, chars="abcdefghijklmnopqrstuvwxyz", per_lap=20):
    pad = FakePad(profile)
    time.sleep(1.5)                 # let SDL notice the new controller
    rec.take()
    fails = []

    def press(name, hold=0.08):
        pad.button(name, True); time.sleep(hold); pad.button(name, False); time.sleep(0.15)

    def keys_down(evs):
        return [c for t, c, v in evs if t == E.EV_KEY and v == 1]

    press("a")
    if E.BTN_LEFT not in keys_down(rec.take()):
        fails.append("A/Cross -> left click")
    press("x")
    if E.KEY_ENTER not in keys_down(rec.take()):
        fails.append("X/Square -> Enter")
    pad.axis("lx", 0.9); time.sleep(0.3); pad.axis("lx", 0); time.sleep(0.1)
    dx = sum(v for t, c, v in rec.take() if t == E.EV_REL and c == E.REL_X)
    if dx <= 50:
        fails.append(f"left stick right -> mouse moved {dx}px")
    pad.axis("ry", -0.9); time.sleep(0.3); pad.axis("ry", 0); time.sleep(0.1)
    sv = sum(v for t, c, v in rec.take() if t == E.EV_REL and c == E.REL_WHEEL_HI_RES)
    if sv <= 0:
        fails.append(f"right stick up -> scroll {sv}")
    pad.dpad("down", True); time.sleep(0.08); pad.dpad("down", False); time.sleep(0.15)
    if E.KEY_DOWN not in keys_down(rec.take()):
        fails.append("D-pad down -> Down arrow")

    # spiral keyboard: L3, point at 'h', press A, close with B
    press("ls"); time.sleep(0.3)
    ang = chars.index("h") * 2 * math.pi / per_lap
    pad.axis("lx", math.sin(ang)); pad.axis("ly", -math.cos(ang)); time.sleep(0.25)
    pad.axis("lx", 0); pad.axis("ly", 0); time.sleep(0.1)
    rec.take()
    press("a")
    typed = keys_down(rec.take())
    if typed != [E.KEY_H]:
        fails.append(f"spiral -> typed {[E.KEY[k] for k in typed]} (want KEY_H)")
    press("b"); time.sleep(0.3)
    press("x")
    if E.KEY_ENTER not in keys_down(rec.take()):
        fails.append("B did not close the spiral")
    pad.close()
    time.sleep(0.8)
    return fails


def main():
    profiles = sys.argv[1:] or ["xboxone", "dualsense", "switch-pro", "8bitdo-ultimate-2c-bt"]
    rec = Recorder()
    bad = 0
    try:
        for p in profiles:
            fails = run(p, rec)
            bad += bool(fails)
            print(f"{p:<24} {'ok' if not fails else 'FAIL'}")
            for f in fails:
                print(f"    {f}")
    finally:
        rec.close()
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
