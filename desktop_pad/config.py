"""Settings: defaults, per-platform paths and the optional config.toml."""
import os
import sys

try:
    import tomllib
except ModuleNotFoundError:          # Python < 3.11
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        tomllib = None

IS_WINDOWS = sys.platform == "win32"

DEFAULTS = {
    "mouse_speed": 1800.0,      # px/s at full stick deflection
    "mouse_curve": 2.2,         # >1 = finer control near the centre
    "precision_factor": 0.3,    # mouse speed multiplier while LT is held
    "scroll_speed": 14.0,       # wheel notches/s at full deflection
    "deadzone": 0.15,
    "swap_sticks": False,       # True = right stick moves the mouse, left scrolls
    "hold_toggle_s": 1.0,       # hold Home/Guide/PS this long to toggle desktop mode
    "pause_for_games": True,    # pause while a game uses the controller
    "pause_on_fullscreen": IS_WINDOWS,  # Windows: pause while a fullscreen app is in front
    "grid_keyboard": True,      # Linux: R3 opens gamepad-osk if it is installed
    "notifications": True,
    # Spiral keyboard
    "spiral_chars": "abcdefghijklmnopqrstuvwxyz.,?!'-1234567890@#$%&*()_+=/:;\"~[]",
    "spiral_per_lap": 20,
    "overlay_scale": 1.0,
    "read_text_field": True,    # show the focused text box (accessibility API) in the centre
}

# Desktop-mode bindings. Values: "click:left|right|middle", a key combo such as
# "ctrl+w", or "" for nothing. Buttons are named by position (Xbox letters):
# a = bottom, b = right, x = left, y = top; lb/rb = shoulders; back/start;
# ls/rs = stick clicks are reserved for the keyboards.
DEFAULT_BINDINGS = {
    "a": "click:left",
    "b": "click:right",
    "x": "enter",
    "y": "esc",
    "lb": "back",
    "rb": "forward",
    "start": "meta",
    "back": "meta+tab" if IS_WINDOWS else "meta+w",   # Task View / Overview
}

# Swap buttons for pads SDL does not know, e.g. {"x": "y", "y": "x"}
DEFAULT_REMAP = {}


def config_dir():
    if IS_WINDOWS:
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "desktop-pad")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "desktop-pad")


def config_path():
    return os.path.join(config_dir(), "config.toml")


def load():
    cfg = dict(DEFAULTS)
    bindings = dict(DEFAULT_BINDINGS)
    remap = dict(DEFAULT_REMAP)
    path = config_path()
    if os.path.exists(path) and tomllib:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        bindings.update(data.pop("bindings", {}))
        remap.update(data.pop("remap", {}))
        for k, v in data.items():
            if k in cfg:
                cfg[k] = v
            else:
                print(f"config: unknown setting {k!r} ignored", file=sys.stderr)
    cfg["bindings"] = bindings
    cfg["remap"] = remap
    return cfg


EXAMPLE = '''# desktop-pad settings. Delete a line to go back to the default.

mouse_speed = 1800       # pixels per second at full stick
mouse_curve = 2.2        # higher = finer control near the centre
precision_factor = 0.3   # speed while LT / L2 / ZL is held
scroll_speed = 14        # wheel notches per second at full stick
deadzone = 0.15
swap_sticks = false      # true = right stick moves the mouse
hold_toggle_s = 1.0      # hold Home / Guide / PS to turn desktop mode on/off
pause_for_games = true
overlay_scale = 1.0      # size of the spiral keyboard

# What each button does in desktop mode (named by Xbox position:
# a = bottom, b = right, x = left, y = top).
# Values: "click:left", "click:right", "click:middle", a key combo like
# "ctrl+w" or "alt+f4", or "" to do nothing.
[bindings]
a = "click:left"
b = "click:right"
x = "enter"
y = "esc"
lb = "back"
rb = "forward"
start = "meta"
# back = "meta+w"

# For controllers whose buttons come out swapped:
[remap]
# x = "y"
# y = "x"
'''


def write_example():
    path = config_path()
    if os.path.exists(path):
        return path, False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(EXAMPLE)
    return path, True
