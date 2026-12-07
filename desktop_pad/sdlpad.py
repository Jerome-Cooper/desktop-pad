"""Game controller input through SDL2 (ctypes, no extra Python package needed).

SDL's GameController API maps hundreds of controllers (Xbox, PlayStation,
Switch Pro, 8BitDo, Logitech, Steam Deck, ...) onto one standard layout:
buttons are named by *position* (``a`` = bottom face button, ``b`` = right,
``x`` = left, ``y`` = top), so a PlayStation Cross acts like an Xbox A.
The bundled community database (data/gamecontrollerdb.txt) adds mappings for
controllers SDL does not know out of the box.
"""
import ctypes
import ctypes.util
import os
import sys

# SDL_GameControllerButton order
BUTTONS = ["a", "b", "x", "y", "back", "guide", "start", "ls", "rs", "lb", "rb",
           "up", "down", "left", "right", "misc1", "paddle1", "paddle2", "paddle3",
           "paddle4", "touchpad"]
# SDL_GameControllerAxis order
AXES = ["lx", "ly", "rx", "ry", "lt", "rt"]
# SDL_GameControllerType -> family used for button labels
TYPE_FAMILY = {1: "xbox", 2: "xbox", 3: "playstation", 4: "playstation",
               5: "nintendo", 6: "generic", 7: "playstation", 8: "generic",
               9: "generic", 10: "generic", 11: "nintendo", 12: "nintendo",
               13: "nintendo"}

# Virtual devices made by desktop-pad itself or by tools it drives
IGNORE_NAMES = ("Desktop Pad", "desktop-pad", "gamepad-osk")
OWN_VPAD_ID = (0x1209, 0x5044)

SDL_INIT_JOYSTICK = 0x200
SDL_INIT_GAMECONTROLLER = 0x2000
SDL_INIT_EVENTS = 0x4000
SDL_QUIT = 0x100
SDL_CONTROLLERAXISMOTION = 0x650
SDL_CONTROLLERBUTTONDOWN = 0x651
SDL_CONTROLLERBUTTONUP = 0x652
SDL_CONTROLLERDEVICEADDED = 0x653
SDL_CONTROLLERDEVICEREMOVED = 0x654


class _Event(ctypes.Structure):
    _fields_ = [("raw", ctypes.c_uint8 * 64)]


def _load_sdl():
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if sys.platform == "win32":
        base = getattr(sys, "_MEIPASS", here)
        candidates += [os.path.join(base, "SDL2.dll"), os.path.join(here, "SDL2.dll"), "SDL2.dll"]
    else:
        candidates += [ctypes.util.find_library("SDL2-2.0") or "", "libSDL2-2.0.so.0",
                       ctypes.util.find_library("SDL2") or ""]
    err = None
    for c in candidates:
        if not c:
            continue
        try:
            return ctypes.CDLL(c)
        except OSError as e:
            err = e
    raise RuntimeError(f"SDL2 library not found ({err}). Install SDL2 (sdl2 / sdl2-compat / libsdl2-2.0-0).")


class Controllers:
    """Opens every connected controller and yields normalised events.

    Events: ("added", info), ("removed", info), ("button", name, pressed),
    ("axis", name, value) with sticks in -1..1 (y down = positive) and
    triggers in 0..1.
    """

    def __init__(self, mapping_file=None):
        self.sdl = sdl = _load_sdl()
        sdl.SDL_GetError.restype = ctypes.c_char_p
        sdl.SDL_GameControllerOpen.restype = ctypes.c_void_p
        sdl.SDL_GameControllerOpen.argtypes = [ctypes.c_int]
        sdl.SDL_GameControllerName.restype = ctypes.c_char_p
        sdl.SDL_GameControllerName.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerGetJoystick.restype = ctypes.c_void_p
        sdl.SDL_GameControllerGetJoystick.argtypes = [ctypes.c_void_p]
        sdl.SDL_JoystickInstanceID.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerClose.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerGetType.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerGetVendor.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerGetVendor.restype = ctypes.c_uint16
        sdl.SDL_GameControllerGetProduct.argtypes = [ctypes.c_void_p]
        sdl.SDL_GameControllerGetProduct.restype = ctypes.c_uint16
        sdl.SDL_GameControllerAddMapping.argtypes = [ctypes.c_char_p]
        sdl.SDL_SetHint.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        sdl.SDL_WaitEventTimeout.argtypes = [ctypes.POINTER(_Event), ctypes.c_int]
        sdl.SDL_PollEvent.argtypes = [ctypes.POINTER(_Event)]
        self.has_path = hasattr(sdl, "SDL_GameControllerPath")
        if self.has_path:
            sdl.SDL_GameControllerPath.restype = ctypes.c_char_p
            sdl.SDL_GameControllerPath.argtypes = [ctypes.c_void_p]

        hints = {
            "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "1",   # we never have focus
            "SDL_GAMECONTROLLER_USE_BUTTON_LABELS": "0",   # positional A/B on Nintendo pads
            "SDL_NO_SIGNAL_HANDLERS": "1",
        }
        if sys.platform.startswith("linux"):
            # Use the kernel drivers (xpad, hid-playstation, hid-nintendo, ...)
            # through evdev rather than raw HID, so we never fight Steam or a
            # game for the HID device, and can see when a game opens it.
            hints["SDL_JOYSTICK_HIDAPI"] = "0"
        for k, v in hints.items():
            sdl.SDL_SetHint(k.encode(), v.encode())
        if sdl.SDL_Init(SDL_INIT_GAMECONTROLLER | SDL_INIT_JOYSTICK | SDL_INIT_EVENTS) != 0:
            raise RuntimeError("SDL_Init failed: " + (sdl.SDL_GetError() or b"").decode())
        self.added_mappings = self.load_mappings(mapping_file)
        self.pads = {}      # instance id -> info dict
        self.state = {}     # instance id -> {"axes": {...}}
        self._ev = _Event()

    def load_mappings(self, path=None):
        path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "data", "gamecontrollerdb.txt")
        if not os.path.exists(path):
            return 0
        plat = {"win32": "Windows", "darwin": "Mac OS X"}.get(sys.platform, "Linux")
        n = 0
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or f"platform:{plat}," not in line:
                    continue
                if self.sdl.SDL_GameControllerAddMapping(line.encode()) >= 0:
                    n += 1
        return n

    # ---------------------------------------------------------------- devices
    def _open(self, index):
        if not self.sdl.SDL_IsGameController(index):
            return None
        gc = self.sdl.SDL_GameControllerOpen(index)
        if not gc:
            return None
        iid = self.sdl.SDL_JoystickInstanceID(self.sdl.SDL_GameControllerGetJoystick(gc))
        if iid in self.pads:
            return None
        name = (self.sdl.SDL_GameControllerName(gc) or b"Controller").decode(errors="replace")
        if name.startswith(IGNORE_NAMES) or (
                self.sdl.SDL_GameControllerGetVendor(gc), self.sdl.SDL_GameControllerGetProduct(gc)) == OWN_VPAD_ID:
            self.sdl.SDL_GameControllerClose(gc)      # our own virtual devices
            return None
        path = None
        if self.has_path:
            p = self.sdl.SDL_GameControllerPath(gc)
            path = p.decode() if p else None
        info = {
            "id": iid, "gc": gc,
            "name": name,
            "family": TYPE_FAMILY.get(self.sdl.SDL_GameControllerGetType(gc), "generic"),
            "vendor": self.sdl.SDL_GameControllerGetVendor(gc),
            "product": self.sdl.SDL_GameControllerGetProduct(gc),
            "path": path,
        }
        self.pads[iid] = info
        self.state[iid] = {"axes": {a: 0.0 for a in AXES}}
        return info

    def _close(self, iid):
        info = self.pads.pop(iid, None)
        self.state.pop(iid, None)
        if info:
            self.sdl.SDL_GameControllerClose(info["gc"])
        return info

    def axes(self):
        """Merged axes over all controllers (largest magnitude wins)."""
        out = {a: 0.0 for a in AXES}
        for st in self.state.values():
            for a, v in st["axes"].items():
                if abs(v) > abs(out[a]):
                    out[a] = v
        return out

    def family(self):
        for info in self.pads.values():
            return info["family"]
        return "xbox"

    # ---------------------------------------------------------------- events
    def events(self, timeout_ms):
        """Wait up to timeout_ms for input, then return all pending events."""
        out = []
        ev = self._ev
        got = self.sdl.SDL_WaitEventTimeout(ctypes.byref(ev), int(timeout_ms))
        while got:
            out.extend(self._convert(ev))
            got = self.sdl.SDL_PollEvent(ctypes.byref(ev))
        return out

    def _convert(self, ev):
        raw = bytes(ev.raw)
        etype = int.from_bytes(raw[0:4], "little")
        which = int.from_bytes(raw[8:12], "little", signed=True)
        if etype == SDL_CONTROLLERDEVICEADDED:
            info = self._open(which)
            return [("added", info)] if info else []
        if etype == SDL_CONTROLLERDEVICEREMOVED:
            info = self._close(which)
            return [("removed", info)] if info else []
        if which not in self.pads:
            return []
        if etype == SDL_CONTROLLERAXISMOTION:
            axis = raw[12]
            value = int.from_bytes(raw[16:18], "little", signed=True)
            if axis >= len(AXES):
                return []
            name = AXES[axis]
            v = max(0.0, value / 32767) if name in ("lt", "rt") else max(-1.0, value / 32767)
            self.state[which]["axes"][name] = v
            return [("axis", name, v)]
        if etype in (SDL_CONTROLLERBUTTONDOWN, SDL_CONTROLLERBUTTONUP):
            b = raw[12]
            if b >= len(BUTTONS):
                return []
            return [("button", BUTTONS[b], etype == SDL_CONTROLLERBUTTONDOWN)]
        if etype == SDL_QUIT:
            return [("quit",)]
        return []

    def close(self):
        for iid in list(self.pads):
            self._close(iid)
        self.sdl.SDL_Quit()
