"""Linux output: virtual mouse + keyboard through /dev/uinput (works on Wayland and X11)."""
from evdev import UInput, ecodes as E

NAMES = {
    "enter": E.KEY_ENTER, "esc": E.KEY_ESC, "tab": E.KEY_TAB, "space": E.KEY_SPACE,
    "backspace": E.KEY_BACKSPACE, "delete": E.KEY_DELETE, "insert": E.KEY_INSERT,
    "home": E.KEY_HOME, "end": E.KEY_END, "pageup": E.KEY_PAGEUP, "pagedown": E.KEY_PAGEDOWN,
    "left": E.KEY_LEFT, "right": E.KEY_RIGHT, "up": E.KEY_UP, "down": E.KEY_DOWN,
    "ctrl": E.KEY_LEFTCTRL, "alt": E.KEY_LEFTALT, "shift": E.KEY_LEFTSHIFT, "meta": E.KEY_LEFTMETA,
    "back": E.KEY_BACK, "forward": E.KEY_FORWARD, "menu": E.KEY_COMPOSE,
    "volumeup": E.KEY_VOLUMEUP, "volumedown": E.KEY_VOLUMEDOWN, "mute": E.KEY_MUTE,
    "playpause": E.KEY_PLAYPAUSE, "next": E.KEY_NEXTSONG, "prev": E.KEY_PREVIOUSSONG,
    "printscreen": E.KEY_SYSRQ,
}
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    NAMES[_c] = getattr(E, "KEY_" + _c.upper())
for _i in range(1, 13):
    NAMES[f"f{_i}"] = getattr(E, f"KEY_F{_i}")

# Characters typed by the spiral keyboard (US layout): char -> (key, shift)
CHAR_KEYS = {" ": (E.KEY_SPACE, False)}
for _c in "abcdefghijklmnopqrstuvwxyz":
    CHAR_KEYS[_c] = (NAMES[_c], False)
    CHAR_KEYS[_c.upper()] = (NAMES[_c], True)
for _c, _s in zip("1234567890", "!@#$%^&*()"):
    CHAR_KEYS[_c] = (NAMES[_c], False)
    CHAR_KEYS[_s] = (NAMES[_c], True)
for _plain, _shifted, _k in [("-", "_", E.KEY_MINUS), ("=", "+", E.KEY_EQUAL),
                             ("[", "{", E.KEY_LEFTBRACE), ("]", "}", E.KEY_RIGHTBRACE),
                             (";", ":", E.KEY_SEMICOLON), ("'", '"', E.KEY_APOSTROPHE),
                             ("`", "~", E.KEY_GRAVE), ("\\", "|", E.KEY_BACKSLASH),
                             (",", "<", E.KEY_COMMA), (".", ">", E.KEY_DOT),
                             ("/", "?", E.KEY_SLASH)]:
    CHAR_KEYS[_plain] = (_k, False)
    CHAR_KEYS[_shifted] = (_k, True)

MOUSE_BUTTONS = {"left": E.BTN_LEFT, "right": E.BTN_RIGHT, "middle": E.BTN_MIDDLE}


class Output:
    def __init__(self):
        self.mouse = UInput({E.EV_REL: [E.REL_X, E.REL_Y, E.REL_WHEEL, E.REL_HWHEEL,
                                        E.REL_WHEEL_HI_RES, E.REL_HWHEEL_HI_RES],
                             E.EV_KEY: list(MOUSE_BUTTONS.values())},
                            name="Desktop Pad Mouse")
        keys = set(NAMES.values()) | {k for k, _ in CHAR_KEYS.values()}
        self.kbd = UInput({E.EV_KEY: sorted(keys)}, name="Desktop Pad Keyboard")
        self.notch = [0, 0]

    @staticmethod
    def known_key(name):
        return name in NAMES

    def move(self, dx, dy):
        if dx:
            self.mouse.write(E.EV_REL, E.REL_X, dx)
        if dy:
            self.mouse.write(E.EV_REL, E.REL_Y, dy)
        self.mouse.syn()

    def scroll(self, v, h):
        """v/h in hi-res units (120 = one wheel notch); v > 0 scrolls up."""
        for i, (n, hi, lo) in enumerate(((v, E.REL_WHEEL_HI_RES, E.REL_WHEEL),
                                        (h, E.REL_HWHEEL_HI_RES, E.REL_HWHEEL))):
            if not n:
                continue
            self.mouse.write(E.EV_REL, hi, n)
            self.notch[i] += n
            whole = int(self.notch[i] / 120)
            if whole:                      # legacy notches for apps without hi-res
                self.mouse.write(E.EV_REL, lo, whole)
                self.notch[i] -= whole * 120
        self.mouse.syn()

    def button(self, name, down):
        self.mouse.write(E.EV_KEY, MOUSE_BUTTONS[name], int(down))
        self.mouse.syn()

    def key(self, name, down, repeat=False):
        self.kbd.write(E.EV_KEY, NAMES[name], 2 if repeat else int(down))
        self.kbd.syn()

    def type_char(self, ch):
        if ch not in CHAR_KEYS:
            return
        k, sh = CHAR_KEYS[ch]
        if sh:
            self.kbd.write(E.EV_KEY, E.KEY_LEFTSHIFT, 1)
        self.kbd.write(E.EV_KEY, k, 1)
        self.kbd.syn()
        self.kbd.write(E.EV_KEY, k, 0)
        if sh:
            self.kbd.write(E.EV_KEY, E.KEY_LEFTSHIFT, 0)
        self.kbd.syn()

    def close(self):
        self.mouse.close()
        self.kbd.close()
