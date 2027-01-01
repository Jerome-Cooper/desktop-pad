"""Linux helpers: game detection, notifications, overlay launch, grid keyboard."""
import ctypes
import ctypes.util
import os
import re
import shutil
import struct
import subprocess
import sys
import time

_libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
IN_OPEN, IN_CLOSE_WRITE, IN_CLOSE_NOWRITE = 0x20, 0x08, 0x10

# Processes that open controllers but are not games
NOT_GAMES = {"kwin_wayland", "kwin_x11", "steam", "steamwebhelper", "gamepad-osk",
             "input-remapper", "input-remapper-", "antimicrox", "jstest-gtk", "evtest",
             "gnome-shell", "Xwayland", "systemd-logind", "upowerd", "desktop-pad",
             # Web browsers open every controller for the web Gamepad API as soon as
             # it is touched, even with no game page open.
             "brave", "chrome", "chromium", "firefox", "librewolf", "floorp", "zen",
             "waterfox", "vivaldi", "opera", "msedge", "thorium", "epiphany",
             "falkon", "qutebrowser", "Isolated Web Co", "WebKitWebProces"}
STEAM_VIRTUAL = ("28de", "11ff")      # Steam Input's virtual gamepad = a game is running


def controller_nodes(path, sysfs="/sys/class/input", dev="/dev"):
    """Every device node of the controller behind an event node.

    The kernel offers one pad as /dev/input/eventN, /dev/input/jsN and
    /dev/hidrawN. Proton and many SDL games only open the hidraw one."""
    nodes = {path}
    device = os.path.join(sysfs, os.path.basename(path), "device")
    try:
        nodes |= {f"{dev}/input/{n}" for n in os.listdir(device) if re.fullmatch(r"js\d+", n)}
    except OSError:
        pass
    try:
        nodes |= {f"{dev}/{n}" for n in os.listdir(os.path.join(device, "device", "hidraw"))}
    except OSError:                     # not a HID device (e.g. xpad over USB)
        pass
    return nodes


class XWindows:
    """Finds Steam's Big Picture window.

    Steam is an X11 program, also on Wayland desktops, so the X server knows its
    windows. This uses libxcb because Xlib ends the whole process when a window
    or the server disappears; libxcb only returns an error."""

    class Cookie(ctypes.Structure):
        _fields_ = [("sequence", ctypes.c_uint)]

    class Screens(ctypes.Structure):
        _fields_ = [("data", ctypes.POINTER(ctypes.c_uint32)), ("rem", ctypes.c_int), ("index", ctypes.c_int)]

    def __init__(self):
        self.conn = None
        self.retry_at = 0.0
        try:
            x = self.x = ctypes.CDLL("libxcb.so.1")
        except OSError:
            self.x = None
            return
        ptr, u8, u32 = ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32
        for name, res, args in (
                ("xcb_connect", ptr, [ctypes.c_char_p, ptr]),
                ("xcb_connection_has_error", ctypes.c_int, [ptr]),
                ("xcb_disconnect", None, [ptr]),
                ("xcb_get_setup", ptr, [ptr]),
                ("xcb_setup_roots_iterator", self.Screens, [ptr]),
                ("xcb_intern_atom", self.Cookie, [ptr, u8, ctypes.c_uint16, ctypes.c_char_p]),
                ("xcb_intern_atom_reply", ptr, [ptr, self.Cookie, ptr]),
                ("xcb_get_property", self.Cookie, [ptr, u8, u32, u32, u32, u32, u32]),
                ("xcb_get_property_reply", ptr, [ptr, self.Cookie, ptr]),
                ("xcb_get_property_value", ptr, [ptr]),
                ("xcb_get_property_value_length", ctypes.c_int, [ptr])):
            f = getattr(x, name)
            f.restype, f.argtypes = res, args
        _libc.free.argtypes = [ptr]

    def close(self):
        if self.conn:
            self.x.xcb_disconnect(self.conn)
        self.conn = None

    def _connect(self):
        if self.conn and not self.x.xcb_connection_has_error(self.conn):
            return True
        self.close()
        if not self.x or not os.environ.get("DISPLAY") or time.monotonic() < self.retry_at:
            return False
        self.conn = self.x.xcb_connect(None, None)
        if self.x.xcb_connection_has_error(self.conn):
            self.close()
            self.retry_at = time.monotonic() + 10
            return False
        self.root = self.x.xcb_setup_roots_iterator(self.x.xcb_get_setup(self.conn)).data[0]
        self.atoms = {}
        return True

    def _atom(self, name):
        if name not in self.atoms:
            reply = self.x.xcb_intern_atom_reply(
                self.conn, self.x.xcb_intern_atom(self.conn, 0, len(name), name.encode()), None)
            if not reply:
                return 0
            self.atoms[name] = ctypes.cast(reply, ctypes.POINTER(ctypes.c_uint32))[2]
            _libc.free(reply)
        return self.atoms[name]

    def prop(self, window, name):
        """Raw bytes of a window property; empty if it, or the window, does not exist."""
        reply = self.x.xcb_get_property_reply(
            self.conn, self.x.xcb_get_property(self.conn, 0, window, self._atom(name), 0, 0, 4096), None)
        if not reply:
            return b""
        data = ctypes.string_at(self.x.xcb_get_property_value(reply),
                                self.x.xcb_get_property_value_length(reply))
        _libc.free(reply)
        return data

    def ids(self, window, name):
        data = self.prop(window, name)
        return struct.unpack(f"={len(data) // 4}I", data[:len(data) // 4 * 4])

    def is_steam(self, window):
        return b"steam" in self.prop(window, "WM_CLASS").lower().split(b"\0")

    def is_big_picture(self, window):
        if not self.is_steam(window):
            return False
        title = (self.prop(window, "_NET_WM_NAME") or self.prop(window, "WM_NAME")).decode("utf-8", "replace")
        # Some languages translate the name away; there, fullscreen has to do.
        return ("Big Picture" in title.replace("\xa0", " ").replace("-", " ")
                or self._atom("_NET_WM_STATE_FULLSCREEN") in self.ids(window, "_NET_WM_STATE"))

    def big_picture(self):
        """(Big Picture is open, one of Steam's own windows is in front)"""
        if not self._connect():
            return False, False
        opened = any(self.is_big_picture(w) for w in self.ids(self.root, "_NET_CLIENT_LIST"))
        return opened, opened and any(self.is_steam(w) for w in self.ids(self.root, "_NET_ACTIVE_WINDOW"))


class GameWatch:
    """Notices when another program (a game) holds a controller open.

    inotify tells us *that* a controller node was opened or closed; a quick scan
    of /proc then tells us *who* holds it, ignoring ourselves, our helper
    processes and known non-games. A Steam Input virtual gamepad also counts as
    a running game.

    Steam itself holds every controller all the time, so that says nothing. It
    only counts while Big Picture is in front, or is open behind a game that was
    started from Steam (which may still be loading)."""

    def __init__(self, own_pids=lambda: set()):
        self.fd = _libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        self.wd = {}
        self.nodes = {}                 # event node -> all nodes of that controller
        self.own_pids = own_pids
        self.dirty = True
        self.last_check = 0.0
        self.busy_since = None
        self.holders = set()
        self.windows = XWindows()
        self.windows_check = 0.0
        self.steam = self.steam_game = False        # processes seen by the last scan
        self.bp_open = self.bp_front = False

    @property
    def paths(self):
        return set().union(*self.nodes.values())

    def watch(self, path):
        if not path or path in self.nodes or not path.startswith("/dev/input/"):
            return
        self.nodes[path] = controller_nodes(path)
        for node in self.nodes[path]:
            # A node we may not watch is still found by the periodic scan.
            wd = _libc.inotify_add_watch(self.fd, node.encode(), IN_OPEN | IN_CLOSE_WRITE | IN_CLOSE_NOWRITE)
            if wd >= 0:
                self.wd[wd] = node
        self.dirty = True

    def unwatch(self, path):
        gone = self.nodes.pop(path, set()) - self.paths
        for wd, node in list(self.wd.items()):
            if node in gone:
                _libc.inotify_rm_watch(self.fd, wd)
                del self.wd[wd]
        self.dirty = True

    def _drain(self):
        try:
            while os.read(self.fd, 4096):
                self.dirty = True
        except (BlockingIOError, OSError):
            pass

    @staticmethod
    def _steam_virtual_present():
        base = "/sys/class/input"
        try:
            for name in os.listdir(base):
                if not name.startswith("input"):
                    continue
                try:
                    with open(f"{base}/{name}/id/vendor") as v, open(f"{base}/{name}/id/product") as p:
                        if (v.read().strip(), p.read().strip()) == STEAM_VIRTUAL:
                            return True
                except OSError:
                    continue
        except OSError:
            pass
        return False

    def _scan(self):
        own = {os.getpid()} | set(self.own_pids())
        holders = set()
        uid = os.getuid()
        paths = self.paths
        self.steam = self.steam_game = False
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) in own:
                continue
            fd_dir = f"/proc/{pid}/fd"
            try:
                if os.stat(fd_dir).st_uid != uid:
                    continue
                with open(f"/proc/{pid}/comm") as f:
                    comm = f.read().strip()
                self.steam |= comm == "steam"
                self.steam_game |= comm == "reaper"         # Steam's parent process for each game
                if any(comm.startswith(n) for n in NOT_GAMES):
                    continue
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            for fd in fds:
                try:
                    if os.readlink(f"{fd_dir}/{fd}") in paths:
                        holders.add(f"{comm}[{pid}]")
                        break
                except OSError:
                    continue
        return holders

    def _check_big_picture(self, now):
        if not self.steam:
            self.bp_open = self.bp_front = False
            self.windows.close()            # don't keep an otherwise unused Xwayland alive
        elif now - self.windows_check >= 0.25:
            self.windows_check = now
            was_front = self.bp_front
            self.bp_open, self.bp_front = self.windows.big_picture()
            if was_front and not self.bp_front:
                self.dirty = True           # find out now whether a game took its place

    def in_big_picture(self):
        return self.bp_front or (self.bp_open and self.steam_game)

    def game_active(self):
        """Call ~every tick; cheap unless something changed. Programs that hold the
        controller are debounced by 1.5 s, Big Picture counts at once."""
        now = time.monotonic()
        self._drain()
        self._check_big_picture(now)
        if self.dirty or (self.holders and now - self.last_check > 2) or now - self.last_check > 5:
            self.dirty = False
            self.last_check = now
            self.holders = self._scan() if self.nodes else set()
            if self._steam_virtual_present():
                self.holders.add("Steam Input")
        if self.holders:
            self.busy_since = self.busy_since or now
        else:
            self.busy_since = None
        if self.in_big_picture():
            return True
        return self.busy_since is not None and now - self.busy_since >= 1.5

    def describe(self):
        return ", ".join(sorted(self.holders)) or ("Steam Big Picture" if self.in_big_picture() else "")


def notify(msg, enabled=True):
    print(msg, flush=True)
    if enabled and shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "desktop-pad", "-i", "input-gaming", "-t", "2500",
                          "desktop-pad", msg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def layer_shell_lib():
    for name in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so"):
        for d in ("/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu",
                  "/usr/local/lib"):
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
    return ctypes.util.find_library("gtk4-layer-shell")


def overlay_env():
    env = dict(os.environ)
    lib = layer_shell_lib()
    if lib:
        env["LD_PRELOAD"] = (lib + " " + env.get("LD_PRELOAD", "")).strip()
    return env


class GridKeyboard:
    """Optional grid keyboard: gamepad-osk (https://github.com/0x90shell/gamepad-osk).

    gamepad-osk reads a gamepad itself, so while it is open we forward the
    controller to a standard-layout virtual pad that it reads.

    That pad exists only while the keyboard is open. Games count every gamepad
    they find as a player, so one that is always there takes player 1's place."""

    def __init__(self):
        self.available = bool(shutil.which("gamepad-osk"))
        self.visible = False
        self.proc = None
        self.vpad = None

    def _make_pad(self):
        from evdev import AbsInfo, UInput, ecodes as E
        self.E = E
        stick = AbsInfo(0, -32768, 32767, 16, 128, 0)
        trig = AbsInfo(0, 0, 255, 0, 0, 0)
        hat = AbsInfo(0, -1, 1, 0, 0, 0)
        self.BTN = {"a": E.BTN_A, "b": E.BTN_B, "x": E.BTN_X, "y": E.BTN_Y, "lb": E.BTN_TL,
                    "rb": E.BTN_TR, "back": E.BTN_SELECT, "start": E.BTN_START}
        self.AX = {"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY,
                   "lt": E.ABS_Z, "rt": E.ABS_RZ}
        return UInput({
            E.EV_KEY: [E.BTN_A, E.BTN_B, E.BTN_X, E.BTN_Y, E.BTN_TL, E.BTN_TR, E.BTN_TL2,
                       E.BTN_TR2, E.BTN_SELECT, E.BTN_START, E.BTN_MODE, E.BTN_THUMBL, E.BTN_THUMBR],
            E.EV_ABS: [(E.ABS_X, stick), (E.ABS_Y, stick), (E.ABS_RX, stick), (E.ABS_RY, stick),
                       (E.ABS_Z, trig), (E.ABS_RZ, trig), (E.ABS_HAT0X, hat), (E.ABS_HAT0Y, hat)],
        }, name="Desktop Pad OSK Gamepad", vendor=0x1209, product=0x5044, bustype=E.BUS_VIRTUAL)

    def pid(self):
        return self.proc.pid if self.proc and self.proc.poll() is None else None

    def toggle(self):
        if not self.available:
            return False
        if self.visible:
            self.hide()
        else:
            self.show()
        return True

    def show(self):
        self._stop()                    # a keyboard that is still closing
        try:
            self.vpad = self._make_pad()
            path = self.vpad.device.path
            until = time.monotonic() + 1.0
            while not os.access(path, os.R_OK) and time.monotonic() < until:
                time.sleep(0.01)        # udev has not given us access yet
            # Without --daemon it opens at once and exits when it is closed.
            self.proc = subprocess.Popen(["gamepad-osk", "--device", path])
        except Exception as e:           # evdev has its own error types too
            print(f"grid keyboard: {e}", file=sys.stderr, flush=True)
            self.hide()
            return
        self.visible = True

    def hide(self):
        """Closes the keyboard and removes the virtual pad."""
        self.visible = False
        if self.pid():
            self.proc.terminate()
        if self.vpad:
            self.vpad.close()
            self.vpad = None

    def forward(self, ev):
        if not self.vpad:
            return
        E = self.E
        if ev[0] == "button":
            name, down = ev[1], ev[2]
            if name in self.BTN:
                self.vpad.write(E.EV_KEY, self.BTN[name], int(down))
            elif name in ("left", "right", "up", "down"):
                axis = "x" if name in ("left", "right") else "y"
                val = (-1 if name in ("left", "up") else 1) if down else 0
                self.vpad.write(E.EV_ABS, E.ABS_HAT0X if axis == "x" else E.ABS_HAT0Y, val)
            else:
                return
        elif ev[0] == "axis":
            name, v = ev[1], ev[2]
            if name in ("lt", "rt"):
                self.vpad.write(E.EV_ABS, self.AX[name], int(v * 255))
                self.vpad.write(E.EV_KEY, E.BTN_TL2 if name == "lt" else E.BTN_TR2, int(v > 0.5))
            else:
                self.vpad.write(E.EV_ABS, self.AX[name], int(v * 32767))
        self.vpad.syn()

    def still_visible(self):
        """gamepad-osk exits when it is closed with its own button."""
        if self.visible and not self.pid():
            self.hide()
        return self.visible

    def _stop(self):
        self.hide()
        if self.proc:
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def close(self):
        self._stop()
