"""Platform-independent behaviour: desktop mode, the spiral keyboard, motion.

Controller events arrive in SDL's standard layout (buttons named by position,
see sdlpad.py); output goes through an Output object (uinput or SendInput).
"""
import json
import math
import subprocess
import sys
import time

MOUSE_PREFIX = "click:"


def parse_binding(value, out):
    """'click:left' -> ('click', 'left'); 'ctrl+w' -> ('keys', ['ctrl','w']); '' -> None."""
    value = (value or "").strip().lower()
    if not value:
        return None
    if value.startswith(MOUSE_PREFIX):
        btn = value[len(MOUSE_PREFIX):]
        if btn in ("left", "right", "middle"):
            return ("click", btn)
        print(f"config: unknown mouse button in {value!r}", file=sys.stderr)
        return None
    keys = [k.strip() for k in value.split("+") if k.strip()]
    bad = [k for k in keys if not out.known_key(k)]
    if bad:
        print(f"config: unknown key(s) {bad} in {value!r}", file=sys.stderr)
        return None
    return ("keys", keys)


class OverlayLink:
    """Runs the overlay (spiral drawing) as a child process fed JSON on stdin."""

    def __init__(self, opts, env=None):
        self.opts = opts
        self.env = env
        self.proc = None
        self.sent = None

    def command(self):
        arg = json.dumps(self.opts)
        if getattr(sys, "frozen", False):
            return [sys.executable, "--overlay", arg]
        return [sys.executable, "-m", "desktop_pad", "--overlay", arg]

    def start(self):
        kw = {}
        if sys.platform == "win32":
            kw["creationflags"] = 0x08000000          # CREATE_NO_WINDOW
        self.proc = subprocess.Popen(self.command(), stdin=subprocess.PIPE, text=True,
                                     encoding="utf-8", env=self.env, **kw)
        self.sent = None

    def pid(self):
        return self.proc.pid if self.proc and self.proc.poll() is None else None

    def send(self, obj, force=False):
        if not force and obj == self.sent:
            return
        if not self.pid():
            self.start()
        try:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()
            self.sent = dict(obj)
        except (BrokenPipeError, OSError):
            self.proc = None

    def close(self):
        if self.pid():
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            self.proc.terminate()


class Core:
    def __init__(self, cfg, out, pads, watch, notify, overlay, grid=None):
        self.cfg = cfg
        self.out = out
        self.pads = pads
        self.watch = watch
        self.notify = notify
        self.overlay = overlay
        self.grid = grid
        self.bindings = {b: parse_binding(v, out) for b, v in cfg["bindings"].items()}
        self.remap = {k.lower(): v.lower() for k, v in cfg["remap"].items()}
        self.chars = list(cfg["spiral_chars"])
        self.per_lap = int(cfg["spiral_per_lap"])
        self.step = 2 * math.pi / self.per_lap

        self.enabled = True
        self.paused = False
        self.held = {}             # button -> binding being held
        self.arrow_repeat = {}     # key -> next repeat time
        self.btn_repeat = {}       # spiral action button -> next repeat time
        self.guide_down_at = None
        self.guide_fired = False
        self.alt_tab = False
        self.rt_on = False
        self.lt_on = False
        self.acc = [0.0, 0.0, 0.0, 0.0]
        self.last_tick = time.monotonic()
        self.spin_cum = 0.0
        self.spin_prev = None
        self.wheel = {"v": 0, "sel": -1, "pos": 0.0, "shift": False, "caps": False,
                      "text": "", "cur": 0, "family": "xbox"}

    # ------------------------------------------------------------ helpers
    def active(self):
        return self.enabled and not self.paused

    def tap(self, *keys):
        for k in keys:
            self.out.key(k, True)
        for k in reversed(keys):
            self.out.key(k, False)

    def release_all(self):
        for b, binding in list(self.held.items()):
            self._binding(binding, False)
        self.held.clear()
        for k in self.arrow_repeat:
            self.out.key(k, False)
        self.arrow_repeat.clear()
        self.btn_repeat.clear()
        if self.alt_tab:
            self.out.key("alt", False)
            self.alt_tab = False

    def _binding(self, binding, down):
        if binding[0] == "click":
            self.out.button(binding[1], down)
        else:
            keys = binding[1]
            for k in (keys if down else reversed(keys)):
                self.out.key(k, down)

    def push(self):
        self.wheel["family"] = self.pads.family()
        self.overlay.send(self.wheel)

    # ------------------------------------------------------------ events
    def handle(self, ev):
        kind = ev[0]
        if kind == "added":
            info = ev[1]
            self.watch.watch(info.get("path"))
            self.notify(f"{info['name']} connected: L3 = keyboard, hold Home/Guide/PS = on/off")
            return
        if kind == "removed":
            self.watch.unwatch(ev[1].get("path"))
            self.release_all()
            return
        if kind == "button":
            ev = ("button", self.remap.get(ev[1], ev[1]), ev[2])
            name, down = ev[1], ev[2]
            if name == "guide":
                self.guide_down_at, self.guide_fired = (time.monotonic(), False) if down else (None, False)
                return
            if not self.active():
                return
            if name == "ls" and down:
                if self.grid and self.grid.visible:
                    self.grid.toggle()
                self.wheel_toggle()
                return
            if name == "rs" and not self.wheel["v"]:
                if down and self.grid and self.cfg["grid_keyboard"]:
                    self.release_all()
                    self.grid.toggle()
                return
        elif kind == "axis" and not self.active():
            return
        if not self.active():
            return
        if self.wheel["v"]:
            self.wheel_event(ev)
        elif self.grid and self.grid.visible:
            if ev[0] == "button" and ev[1] in ("ls", "rs"):
                return
            self.grid.forward(ev)
            if ev[0] == "button" and ev[1] == "b" and not ev[2]:
                self.grid.hide()               # B closes gamepad-osk
        else:
            self.desktop_event(ev)

    def desktop_event(self, ev):
        if ev[0] == "button":
            name, down = ev[1], ev[2]
            if name in ("up", "down", "left", "right"):
                self.arrow(name, down)
            elif name in self.bindings and self.bindings[name]:
                if down:
                    self.held[name] = self.bindings[name]
                    self._binding(self.bindings[name], True)
                elif name in self.held:
                    self._binding(self.held.pop(name), False)
        elif ev[0] == "axis" and ev[1] == "rt":
            self.window_switcher(self._trigger("rt", ev[2]))

    def _trigger(self, name, v):
        attr = name + "_on"
        on = getattr(self, attr)
        on = v > 0.6 if not on else v > 0.4
        setattr(self, attr, on)
        return on

    def window_switcher(self, pressed):
        """RT held = Alt held: first press shows the switcher, D-pad cycles."""
        if pressed and not self.alt_tab:
            self.alt_tab = True
            self.out.key("alt", True)
            self.tap("tab")
        elif not pressed and self.alt_tab:
            self.alt_tab = False
            self.out.key("alt", False)

    def arrow(self, name, down):
        if self.alt_tab and name in ("left", "right"):
            if down:
                self.tap("shift", "tab") if name == "left" else self.tap("tab")
            return
        if down:
            self.out.key(name, True)
            self.arrow_repeat[name] = time.monotonic() + 0.4
        else:
            self.arrow_repeat.pop(name, None)
            self.out.key(name, False)

    # ------------------------------------------------------------ spiral keyboard
    def wheel_toggle(self, show=None):
        show = (not self.wheel["v"]) if show is None else show
        self.release_all()
        self.spin_cum, self.spin_prev = 0.0, None
        self.wheel.update(v=int(show), sel=-1, pos=0.0, shift=False, text="", cur=0)
        self.push()

    def buf_insert(self, ch):
        w = self.wheel
        c = w["cur"]
        w["text"] = (w["text"][:c] + ch + w["text"][c:])[-300:]
        w["cur"] = min(len(w["text"]), c + 1)

    def wheel_action(self, name):
        w = self.wheel
        if name == "a" and w["sel"] >= 0:
            ch = self.chars[w["sel"]]
            if ch.isalpha() and w["shift"] != w["caps"]:
                ch = ch.upper()
            self.out.type_char(ch)
            self.buf_insert(ch)
        elif name == "x":
            self.tap("backspace")
            if w["cur"] > 0:
                c = w["cur"]
                w["text"] = w["text"][:c - 1] + w["text"][c:]
                w["cur"] = c - 1
        elif name == "y":
            self.out.type_char(" ")
            self.buf_insert(" ")
        self.push()

    def wheel_event(self, ev):
        w = self.wheel
        if ev[0] == "button":
            name, down = ev[1], ev[2]
            if name in ("a", "x", "y"):
                if down:
                    self.wheel_action(name)
                    self.btn_repeat[name] = time.monotonic() + 0.45
                else:
                    self.btn_repeat.pop(name, None)
            elif name == "b" and down:
                self.wheel_toggle(False)
            elif name == "rb" and down:
                w["caps"] = not w["caps"]
                self.push()
            elif name == "lb" and down:
                self.spin_cum += 2 * math.pi          # jump one lap
                self.spin_select()
            elif name == "rs":
                self.out.button("left", down)
            elif name in ("left", "right", "up", "down"):
                if down and name in ("left", "right"):
                    w["cur"] = max(0, min(len(w["text"]), w["cur"] + (1 if name == "right" else -1)))
                    self.push()
                self.arrow(name, down)
        elif ev[0] == "axis":
            name, v = ev[1], ev[2]
            if name == "rt":
                was = self.rt_on
                if self._trigger("rt", v) and not was:
                    self.tap("enter")
                    w["text"], w["cur"] = "", 0
                    self.push()
            elif name == "lt":
                sh = self._trigger("lt", v)
                if sh != w["shift"]:
                    w["shift"] = sh
                    self.push()
            elif name in ("lx", "ly"):
                self.spin()

    def spin(self):
        ax = self.pads.axes()
        x, y = ax["lx"], ax["ly"]
        if self.cfg["swap_sticks"]:
            x, y = ax["rx"], ax["ry"]
        mag = math.hypot(x, y)
        if mag > 0.55:
            ang = math.atan2(x, -y) % (2 * math.pi)       # 0 = up, clockwise
            if self.spin_prev is None:                     # fresh push: snap on this lap
                k = round((self.spin_cum - ang) / (2 * math.pi))
                self.spin_cum = ang + 2 * math.pi * k
            else:
                self.spin_cum += (ang - self.spin_prev + math.pi) % (2 * math.pi) - math.pi
            self.spin_prev = ang
            self.spin_select()
        elif mag < 0.35:
            self.spin_prev = None

    def spin_select(self):
        sel = round(self.spin_cum / self.step) % len(self.chars)
        pos = round(self.spin_cum / (2 * math.pi), 3)
        if sel != self.wheel["sel"] or abs(pos - self.wheel["pos"]) >= 0.004:
            self.wheel["sel"], self.wheel["pos"] = sel, pos
            self.push()

    # ------------------------------------------------------------ periodic
    def tick(self):
        """Runs every loop iteration. Returns True while something is moving."""
        now = time.monotonic()
        dt = min(0.05, now - self.last_tick)
        self.last_tick = now
        cfg = self.cfg

        if self.guide_down_at and not self.guide_fired and now - self.guide_down_at >= cfg["hold_toggle_s"]:
            self.guide_fired = True
            self.enabled = not self.enabled
            self.release_all()
            if not self.enabled:
                if self.wheel["v"]:
                    self.wheel_toggle(False)
                if self.grid and self.grid.visible:
                    self.grid.toggle()
            self.notify("Desktop mode ON" if self.enabled else
                        "Desktop mode OFF (hold Home/Guide/PS to turn it back on)")

        if cfg["pause_for_games"]:
            game = self.watch.game_active()
            if game != self.paused:
                self.paused = game
                self.release_all()
                if game and self.wheel["v"]:
                    self.wheel_toggle(False)
                if game and self.grid and self.grid.visible:
                    self.grid.toggle()
                self.notify(f"Paused: {self.watch.describe() or 'a game'} is using the controller"
                            if game else "Desktop mode resumed")

        if self.grid and self.grid.visible:
            self.grid.still_visible()
            return True
        if not self.active():
            return False

        for b, t in list(self.btn_repeat.items()):
            if now >= t:
                self.wheel_action(b)
                self.btn_repeat[b] = now + 0.07
        for k, t in list(self.arrow_repeat.items()):
            if now >= t:
                self.out.key(k, True, repeat=True)
                self.arrow_repeat[k] = now + 0.05

        ax = self.pads.axes()
        wheel = bool(self.wheel["v"])
        mouse_x, mouse_y, scroll_x, scroll_y = ax["lx"], ax["ly"], ax["rx"], ax["ry"]
        if cfg["swap_sticks"]:
            mouse_x, mouse_y, scroll_x, scroll_y = scroll_x, scroll_y, mouse_x, mouse_y
        if wheel:                     # spiral uses the pointing stick; other one = mouse
            mouse_x, mouse_y, scroll_x, scroll_y = scroll_x, scroll_y, 0.0, 0.0

        def shape(v, curve):
            dz = cfg["deadzone"]
            m = abs(v)
            if m < dz:
                return 0.0
            m = ((m - dz) / (1 - dz)) ** curve
            return m if v > 0 else -m

        moving = False
        speed = cfg["mouse_speed"] * (cfg["precision_factor"] if self.lt_on and not wheel else 1.0)
        mx = shape(mouse_x, cfg["mouse_curve"]) * speed * dt
        my = shape(mouse_y, cfg["mouse_curve"]) * speed * dt
        if mx or my:
            moving = True
            self.acc[0] += mx
            self.acc[1] += my
            ix, iy = int(self.acc[0]), int(self.acc[1])
            self.acc[0] -= ix
            self.acc[1] -= iy
            if ix or iy:
                self.out.move(ix, iy)
        else:
            self.acc[0] = self.acc[1] = 0.0

        sv = -shape(scroll_y, 1.6) * cfg["scroll_speed"] * 120 * dt
        sh = shape(scroll_x, 1.6) * cfg["scroll_speed"] * 120 * dt
        if sv or sh:
            moving = True
            self.acc[2] += sv
            self.acc[3] += sh
            v, h = int(self.acc[2]), int(self.acc[3])
            self.acc[2] -= v
            self.acc[3] -= h
            if v or h:
                self.out.scroll(v, h)
        else:
            self.acc[2] = self.acc[3] = 0.0
        if not wheel and self.lt_on != (ax["lt"] > 0.5):
            self._trigger("lt", ax["lt"])
        return moving or bool(self.arrow_repeat) or bool(self.btn_repeat) or bool(self.guide_down_at)
