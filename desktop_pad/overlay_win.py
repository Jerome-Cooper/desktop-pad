"""Windows overlay: a per-pixel-alpha layered window that never takes focus.

The spiral is drawn with cairo (shared render.py) into a premultiplied BGRA
buffer and pushed with UpdateLayeredWindow. WS_EX_NOACTIVATE + WS_EX_TRANSPARENT
keep focus and clicks in the app you are typing into. The centre text box
mirrors the focused text field through UI Automation (best effort).
"""
import ctypes
import json
import queue
import sys
import threading
import time
from ctypes import wintypes

import cairo

from . import render

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WS_POPUP = 0x80000000
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOPMOST = 0x80000, 0x20, 0x8
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 2, 0, 1
PM_REMOVE = 1
MONITOR_DEFAULTTONEAREST = 2
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_byte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                   ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
user32.GetDC.restype = wintypes.HDC
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                       ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
                                       ctypes.POINTER(wintypes.POINT), wintypes.COLORREF,
                                       ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
user32.CreateWindowExW.restype = wintypes.HWND


def _dpi_aware():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # per-monitor v2
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _monitor_under_cursor():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    mon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    dpi = 96
    try:
        x, y = ctypes.c_uint(), ctypes.c_uint()
        ctypes.windll.shcore.GetDpiForMonitor(mon, 0, ctypes.byref(x), ctypes.byref(y))
        dpi = x.value or 96
    except Exception:
        pass
    return mi.rcWork, dpi / 96


class FieldReader(threading.Thread):
    """Polls the focused control through UI Automation while the overlay is shown."""

    def __init__(self):
        super().__init__(daemon=True)
        self.active = threading.Event()
        self.field = None
        self.ok = True

    def run(self):
        try:
            import uiautomation as auto
        except Exception as e:
            print("desktop-pad: UI Automation unavailable:", e, file=sys.stderr)
            self.ok = False
            return
        with auto.UIAutomationInitializerInThread():
            while True:
                self.active.wait()
                try:
                    self.field = self.read(auto)
                except Exception:
                    self.field = None
                time.sleep(0.12)

    @staticmethod
    def read(auto):
        c = auto.GetFocusedControl()
        if c is None:
            return None
        pw = bool(getattr(c, "IsPassword", False))
        app = ""
        try:
            app = c.GetTopLevelControl().Name or ""
        except Exception:
            pass
        tp = c.GetPattern(auto.PatternId.TextPattern) if c.IsTextPatternAvailable() else None
        if tp:
            doc = tp.DocumentRange
            text = doc.GetText(2000)
            caret = len(text)
            sel = tp.GetSelection()
            if sel:
                r = doc.Clone()
                r.MoveEndpointByRange(auto.TextPatternRangeEndpoint.End, sel[0],
                                      auto.TextPatternRangeEndpoint.Start)
                caret = len(r.GetText(2000))
            return (text, caret, pw, app)
        if c.IsValuePatternAvailable():
            v = c.GetValuePattern().Value or ""
            return (v, len(v), pw, app)
        return None


class Overlay:
    def __init__(self, opts):
        self.opts = opts
        self.chars = list(opts["chars"])
        self.per_lap = opts["per_lap"]
        self.user_scale = opts.get("scale", 1.0)
        self.state = {"v": 0, "sel": -1, "pos": 0.0, "text": "", "cur": 0, "family": "xbox"}
        self.f = 0.0
        self.q = queue.Queue()
        self.toast = None
        self.toast_until = 0.0
        self.reader = FieldReader() if opts.get("read_field", True) else None
        self.shown = False
        _dpi_aware()
        self._create_window()

    def _create_window(self):
        self._wndproc = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._wndproc, hInstance=hinst, lpszClassName="DesktopPadOverlay")
        user32.RegisterClassW(ctypes.byref(wc))
        ex = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        self.hwnd = user32.CreateWindowExW(ex, "DesktopPadOverlay", "desktop-pad", WS_POPUP,
                                           0, 0, 10, 10, None, None, hinst, None)

    def _blit(self):
        work, dpi_scale = _monitor_under_cursor()
        scale = self.user_scale * dpi_scale
        w, h = render.size(scale)
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        if self.state["v"]:
            render.draw(cr, self.state, self.f, self.chars, self.per_lap,
                        self.reader.field if self.reader else None, scale, sans="Segoe UI",
                        mono="Consolas")
        elif self.toast:
            render.draw_toast(cr, self.toast, scale, sans="Segoe UI")
        surf.flush()
        data = surf.get_data()
        stride = surf.get_stride()

        bmi = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=w, biHeight=-h,
                               biPlanes=1, biBitCount=32, biCompression=0)
        screen = user32.GetDC(None)
        mem = gdi32.CreateCompatibleDC(screen)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, (ctypes.c_char * (stride * h)).from_buffer(data), stride * h)
        old = gdi32.SelectObject(mem, hbmp)
        x = work.left + (work.right - work.left - w) // 2
        y = work.top + (work.bottom - work.top - h) // 2
        pt, size, src = wintypes.POINT(x, y), wintypes.SIZE(w, h), wintypes.POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(self.hwnd, screen, ctypes.byref(pt), ctypes.byref(size), mem,
                                   ctypes.byref(src), 0, ctypes.byref(blend), ULW_ALPHA)
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)

    def _stdin(self):
        for line in sys.stdin:
            try:
                self.q.put(json.loads(line))
            except ValueError:
                pass
        self.q.put(None)

    def run(self):
        threading.Thread(target=self._stdin, daemon=True).start()
        if self.reader:
            self.reader.start()
        msg = wintypes.MSG()
        last_field = None
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            dirty = False
            try:
                while True:
                    st = self.q.get_nowait()
                    if st is None:
                        return
                    if "toast" in st:
                        self.toast, self.toast_until = st["toast"], time.monotonic() + 2.5
                    else:
                        if st.get("v") and not self.state.get("v"):
                            self.f = float(st.get("pos", 0.0))
                        self.state.update(st)
                    dirty = True
            except queue.Empty:
                pass
            if self.toast and time.monotonic() > self.toast_until:
                self.toast, dirty = None, True
            target = float(self.state.get("pos", 0.0))
            if abs(target - self.f) > 0.001:
                self.f += (target - self.f) * 0.28
                dirty = True
            if self.reader:
                if self.state["v"]:
                    self.reader.active.set()
                else:
                    self.reader.active.clear()
                if self.reader.field != last_field:
                    last_field, dirty = self.reader.field, True
            visible = bool(self.state["v"] or self.toast)
            if dirty and visible:
                self._blit()
            if visible != self.shown:
                user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE if visible else SW_HIDE)
                if visible:
                    user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
                self.shown = visible
            time.sleep(0.016 if visible else 0.05)


def main(opts):
    Overlay(opts).run()
