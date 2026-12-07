"""Windows output: mouse + keyboard through SendInput.

Typing uses KEYEVENTF_UNICODE, so characters come out right on any keyboard
layout. Note: Windows does not let a normal program send input to windows of
programs running as administrator.
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]

NAMES = {
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "ctrl": 0xA2, "alt": 0xA4, "shift": 0xA0, "meta": 0x5B,
    "back": 0xA6, "forward": 0xA7, "menu": 0x5D,
    "volumeup": 0xAF, "volumedown": 0xAE, "mute": 0xAD,
    "playpause": 0xB3, "next": 0xB0, "prev": 0xB1, "printscreen": 0x2C,
}
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    NAMES[_c] = ord(_c.upper())
for _i in range(1, 13):
    NAMES[f"f{_i}"] = 0x6F + _i
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x5D}

MOUSE_FLAGS = {"left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
               "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
               "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)}


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags, dx=0, dy=0, data=0):
    i = INPUT(type=INPUT_MOUSE)
    i.mi = MOUSEINPUT(dx, dy, ctypes.c_uint32(data).value, flags, 0, 0)
    return i


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    i.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


class Output:
    @staticmethod
    def known_key(name):
        return name in NAMES

    def move(self, dx, dy):
        if dx or dy:
            _send(_mouse(MOUSEEVENTF_MOVE, dx, dy))

    def scroll(self, v, h):
        """v/h in hi-res units (120 = one notch); v > 0 scrolls up. Windows
        accepts fractional notches directly."""
        if v:
            _send(_mouse(MOUSEEVENTF_WHEEL, data=int(v)))
        if h:
            _send(_mouse(MOUSEEVENTF_HWHEEL, data=int(h)))

    def button(self, name, down):
        dn, up = MOUSE_FLAGS[name]
        _send(_mouse(dn if down else up))

    def key(self, name, down, repeat=False):
        vk = NAMES[name]
        flags = (0 if down or repeat else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
        _send(_key(vk=vk, flags=flags))

    def type_char(self, ch):
        if ch == "\n":
            self.key("enter", True); self.key("enter", False)
            return
        units = ch.encode("utf-16-le")
        downs = [_key(scan=int.from_bytes(units[i:i + 2], "little"), flags=KEYEVENTF_UNICODE)
                 for i in range(0, len(units), 2)]
        ups = [_key(scan=d.ki.wScan, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP) for d in downs]
        _send(*downs, *ups)

    def close(self):
        pass
