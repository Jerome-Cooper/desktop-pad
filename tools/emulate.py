#!/usr/bin/env python3
"""Emulate popular controllers on Linux (uinput) and check desktop-pad sees them right.

Each profile reproduces what the real kernel driver exposes for that pad:
name, bus/vendor/product/version (so SDL looks up the same mapping it would
for the real thing), button codes and axis ranges.

    python3 tools/emulate.py --check            # test every profile through SDL
    python3 tools/emulate.py --hold dualsense   # leave one fake pad plugged in

Needs write access to /dev/uinput (run with sudo, or after install.sh added
the uaccess rule).
"""
import argparse
import os
import sys
import time

import evdev
from evdev import AbsInfo, UInput, ecodes as E

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

BUS_USB, BUS_BT = 0x03, 0x05

# logical button -> evdev key code, per driver family
XPAD_KEYS = {"a": E.BTN_A, "b": E.BTN_B, "x": E.BTN_X, "y": E.BTN_Y, "lb": E.BTN_TL,
             "rb": E.BTN_TR, "back": E.BTN_SELECT, "start": E.BTN_START, "guide": E.BTN_MODE,
             "ls": E.BTN_THUMBL, "rs": E.BTN_THUMBR}
# hid-playstation / hid-nintendo report by position: SOUTH = bottom, WEST = left ...
POS_KEYS = {"a": E.BTN_SOUTH, "b": E.BTN_EAST, "x": E.BTN_WEST, "y": E.BTN_NORTH,
            "lb": E.BTN_TL, "rb": E.BTN_TR, "back": E.BTN_SELECT, "start": E.BTN_START,
            "guide": E.BTN_MODE, "ls": E.BTN_THUMBL, "rs": E.BTN_THUMBR}


def stick(lo, hi, fuzz=0, flat=0):
    return AbsInfo(0, lo, hi, fuzz, flat, 0)


PROFILES = {
    "xbox360": dict(
        name="Microsoft X-Box 360 pad", bus=BUS_USB, vendor=0x045e, product=0x028e, version=0x0114,
        keys=XPAD_KEYS, sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(-32768, 32767, 16, 128), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 255), trigger_btn=False),
    "xboxone": dict(
        name="Microsoft X-Box One S pad", bus=BUS_USB, vendor=0x045e, product=0x02ea, version=0x0301,
        keys=XPAD_KEYS, sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(-32768, 32767, 16, 128), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 1023), trigger_btn=False),
    "xbox-series-bt": dict(
        name="Xbox Wireless Controller", bus=BUS_BT, vendor=0x045e, product=0x0b13, version=0x0509,
        keys=dict(XPAD_KEYS, c=E.BTN_C, z=E.BTN_Z), sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_Z, "ry": E.ABS_RZ},
        stick_info=stick(0, 65535, 255, 4095), triggers={"lt": E.ABS_BRAKE, "rt": E.ABS_GAS},
        trigger_info=stick(0, 1023), trigger_btn=True),
    "dualshock4": dict(
        name="Sony Interactive Entertainment Wireless Controller", bus=BUS_USB, vendor=0x054c,
        product=0x09cc, version=0x8111, keys=POS_KEYS,
        sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(0, 255), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 255), trigger_btn=True),
    "dualsense": dict(
        name="Sony Interactive Entertainment DualSense Wireless Controller", bus=BUS_USB,
        vendor=0x054c, product=0x0ce6, version=0x8111, keys=POS_KEYS,
        sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(0, 255), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 255), trigger_btn=True),
    "switch-pro": dict(
        name="Nintendo Switch Pro Controller", bus=BUS_USB, vendor=0x057e, product=0x2009,
        version=0x8111, keys=dict(POS_KEYS, capture=E.BTN_Z),
        sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(-32767, 32767, 250, 500), triggers={}, trigger_info=None,
        trigger_btn=True),
    "8bitdo-ultimate-2c-bt": dict(
        name="8BitDo Ultimate 2C Wireless", bus=BUS_BT, vendor=0x2dc8, product=0x301b,
        version=0x0001, keys=dict(XPAD_KEYS, c=E.BTN_C, z=E.BTN_Z),
        sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_Z, "ry": E.ABS_RZ},
        stick_info=stick(0, 255, 0, 15), triggers={"lt": E.ABS_BRAKE, "rt": E.ABS_GAS},
        trigger_info=stick(0, 255), trigger_btn=True),
    "logitech-f310": dict(
        name="Logitech Gamepad F310", bus=BUS_USB, vendor=0x046d, product=0xc21d, version=0x4014,
        keys=XPAD_KEYS, sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(-32768, 32767, 16, 128), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 255), trigger_btn=False),
    "generic-usb": dict(
        # hid-generic numbers unknown pads' buttons sequentially (button 4 = BTN_X)
        name="Generic USB Gamepad", bus=BUS_USB, vendor=0x1234, product=0xbead, version=0x0110,
        keys=XPAD_KEYS, sticks={"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY},
        stick_info=stick(-32768, 32767), triggers={"lt": E.ABS_Z, "rt": E.ABS_RZ},
        trigger_info=stick(0, 255), trigger_btn=False),
}


class FakePad:
    def __init__(self, key):
        p = self.p = PROFILES[key]
        keys = sorted(set(p["keys"].values()) | ({E.BTN_TL2, E.BTN_TR2} if p["trigger_btn"] else set()))
        hat = AbsInfo(0, -1, 1, 0, 0, 0)
        absinfo = [(c, p["stick_info"]) for c in p["sticks"].values()]
        absinfo += [(c, p["trigger_info"]) for c in p["triggers"].values()]
        absinfo += [(E.ABS_HAT0X, hat), (E.ABS_HAT0Y, hat)]
        self.ui = UInput({E.EV_KEY: keys, E.EV_ABS: absinfo}, name=p["name"], bustype=p["bus"],
                         vendor=p["vendor"], product=p["product"], version=p["version"],
                         phys=f"emulated/{key}")
        self.centre()

    def centre(self):
        si = self.p["stick_info"]
        for c in self.p["sticks"].values():
            self.ui.write(E.EV_ABS, c, (si.min + si.max) // 2)
        self.ui.syn()

    def button(self, name, down):
        self.ui.write(E.EV_KEY, self.p["keys"][name], int(down)); self.ui.syn()

    def dpad(self, name, down):
        axis, val = {"up": (E.ABS_HAT0Y, -1), "down": (E.ABS_HAT0Y, 1),
                     "left": (E.ABS_HAT0X, -1), "right": (E.ABS_HAT0X, 1)}[name]
        self.ui.write(E.EV_ABS, axis, val if down else 0); self.ui.syn()

    def axis(self, name, v):
        """v in -1..1 for sticks, 0..1 for triggers."""
        p = self.p
        if name in p["sticks"]:
            si = p["stick_info"]
            self.ui.write(E.EV_ABS, p["sticks"][name], int(round((si.min + si.max) / 2 + v * (si.max - si.min) / 2)))
        elif name in p["triggers"]:
            ti = p["trigger_info"]
            self.ui.write(E.EV_ABS, p["triggers"][name], int(round(ti.min + v * (ti.max - ti.min))))
            if p["trigger_btn"]:
                self.ui.write(E.EV_KEY, E.BTN_TL2 if name == "lt" else E.BTN_TR2, int(v > 0.5))
        elif p["trigger_btn"]:      # digital-only triggers (Switch Pro ZL/ZR)
            self.ui.write(E.EV_KEY, E.BTN_TL2 if name == "lt" else E.BTN_TR2, int(v > 0.5))
        self.ui.syn()

    def close(self):
        self.ui.close()


def check(keys):
    from desktop_pad.sdlpad import Controllers
    ctl = Controllers()
    ctl.events(300)
    results = {}
    for key in keys:
        fake = FakePad(key)
        info = None
        t0 = time.time()
        while time.time() - t0 < 4 and not info:
            for e in ctl.events(100):
                if e[0] == "added" and e[1]["name"] != "" and e[1].get("path") != None:
                    info = e[1]
        problems = []
        if not info:
            results[key] = ("NOT DETECTED", "", [])
            fake.close()
            continue
        ctl.events(50)

        def collect(action, settle=0.06):
            action()
            time.sleep(settle)
            return ctl.events(40)

        for b in [k for k in ("a", "b", "x", "y", "lb", "rb", "back", "start", "guide", "ls", "rs")
                  if k in fake.p["keys"]]:
            got = collect(lambda: fake.button(b, True))
            collect(lambda: fake.button(b, False))
            names = [e[1] for e in got if e[0] == "button" and e[2]]
            if names != [b]:
                problems.append(f"{b}->{names}")
        for d in ("up", "down", "left", "right"):
            got = collect(lambda: fake.dpad(d, True))
            collect(lambda: fake.dpad(d, False))
            names = [e[1] for e in got if e[0] == "button" and e[2]]
            if names != [d]:
                problems.append(f"dpad {d}->{names}")
        for ax, v in (("lx", 1), ("ly", -1), ("rx", -1), ("ry", 1), ("lt", 1), ("rt", 1)):
            got = collect(lambda: fake.axis(ax, v))
            seen = ctl.axes()
            if ax in ("lt", "rt") and not fake.p["triggers"] and fake.p["trigger_btn"]:
                ok = seen[ax] > 0.5      # digital trigger
            else:
                ok = abs(seen[ax] - v) < 0.1
            others = [a for a, val in seen.items() if a != ax and abs(val) > 0.3]
            if not ok or others:
                problems.append(f"{ax}={seen[ax]:+.2f}" + (f" (also {others})" if others else ""))
            collect(lambda: fake.axis(ax, 0))
        results[key] = ("ok" if not problems else "MISMATCH", f"{info['name']} [{info['family']}]", problems)
        fake.close()
        t0 = time.time()
        while time.time() - t0 < 2 and info["id"] in ctl.pads:
            ctl.events(100)
    ctl.close()
    width = max(len(k) for k in results)
    bad = 0
    for k, (status, seen_as, problems) in results.items():
        bad += status != "ok"
        print(f"{k:<{width}}  {status:<12} {seen_as}")
        for p in problems:
            print(f"{'':<{width}}    {p}")
    return bad


def desktop_pad_running():
    """A running desktop-pad would turn the fake button presses into real clicks/keys."""
    for p in evdev.list_devices():
        try:
            d = evdev.InputDevice(p)
        except OSError:
            continue
        name = d.name
        d.close()
        if name == "Desktop Pad Keyboard":
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", nargs="*", metavar="PROFILE", help="test profiles (default: all)")
    ap.add_argument("--hold", metavar="PROFILE", help="create one fake pad and keep it until Ctrl+C")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--force", action="store_true", help="run --check even though desktop-pad is running")
    a = ap.parse_args()
    if not a.list and not a.hold and not a.force and desktop_pad_running():
        sys.exit("desktop-pad is running: its virtual keyboard/mouse would act on the fake presses.\n"
                 "Stop it first (systemctl --user stop desktop-pad) or pass --force.")
    if a.list:
        print("\n".join(PROFILES))
    elif a.hold:
        fake = FakePad(a.hold)
        print(f"{PROFILES[a.hold]['name']} plugged in; Ctrl+C to unplug")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            fake.close()
    else:
        sys.exit(1 if check(a.check or list(PROFILES)) else 0)


if __name__ == "__main__":
    main()
