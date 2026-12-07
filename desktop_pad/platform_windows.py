"""Windows helpers: game detection (fullscreen foreground window)."""
import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]

SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                 "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow",
                 "DesktopPadOverlay"}


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _title(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return buf.value


class GameWatch:
    """Pauses while a fullscreen app (a game) or Steam Big Picture is in front."""

    def __init__(self, fullscreen=True):
        self.fullscreen = fullscreen
        self.last = 0.0
        self.state = False
        self.since = None
        self.what = ""

    def watch(self, path):
        pass

    def unwatch(self, path):
        pass

    def _check(self):
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        title = _title(hwnd)
        if "Big Picture" in title and "Steam" in title:
            self.what = "Steam Big Picture"
            return True
        if not self.fullscreen or _class(hwnd) in SHELL_CLASSES:
            return False
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi))
        m = mi.rcMonitor
        full = r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
        self.what = title or "a fullscreen app"
        return full

    def game_active(self):
        now = time.monotonic()
        if now - self.last >= 0.5:
            self.last = now
            busy = self._check()
            if busy:
                self.since = self.since or now
            else:
                self.since = None
            self.state = bool(self.since and now - self.since >= 1.5)
        return self.state

    def describe(self):
        return self.what
