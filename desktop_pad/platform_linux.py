"""Linux helpers: game detection, notifications, overlay launch, grid keyboard."""
import ctypes
import ctypes.util
import errno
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


class GameWatch:
    """Notices when another program (a game) holds a controller open.

    inotify tells us *that* a controller node was opened or closed; a quick scan
    of /proc then tells us *who* holds it, ignoring ourselves, our helper
    processes and known non-games. A Steam Input virtual gamepad also counts as
    a running game."""

    def __init__(self, own_pids=lambda: set()):
        self.fd = _libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        self.wd = {}
        self.nodes = {}                 # event node -> all nodes of that controller
        self.own_pids = own_pids
        self.dirty = True
        self.last_check = 0.0
        self.busy_since = None
        self.holders = set()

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
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) in own:
                continue
            fd_dir = f"/proc/{pid}/fd"
            try:
                if os.stat(fd_dir).st_uid != uid:
                    continue
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            for fd in fds:
                try:
                    if os.readlink(f"{fd_dir}/{fd}") in paths:
                        with open(f"/proc/{pid}/comm") as f:
                            comm = f.read().strip()
                        if not any(comm.startswith(n) for n in NOT_GAMES):
                            holders.add(f"{comm}[{pid}]")
                        break
                except OSError:
                    continue
        return holders

    def game_active(self):
        """Call ~every tick; cheap unless something changed. Debounced 1.5 s."""
        now = time.monotonic()
        self._drain()
        if self.dirty or (self.holders and now - self.last_check > 2) or now - self.last_check > 5:
            self.dirty = False
            self.last_check = now
            self.holders = self._scan() if self.nodes else set()
            if self._steam_virtual_present():
                self.holders.add("Steam Input")
        if self.holders:
            self.busy_since = self.busy_since or now
            return now - self.busy_since >= 1.5
        self.busy_since = None
        return False

    def describe(self):
        return ", ".join(sorted(self.holders))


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
    controller to a standard-layout virtual pad that it reads."""

    def __init__(self):
        from evdev import AbsInfo, UInput, ecodes as E
        self.E = E
        self.available = bool(shutil.which("gamepad-osk"))
        self.visible = False
        self.proc = None
        self.check_at = 0.0
        if not self.available:
            return
        stick = AbsInfo(0, -32768, 32767, 16, 128, 0)
        trig = AbsInfo(0, 0, 255, 0, 0, 0)
        hat = AbsInfo(0, -1, 1, 0, 0, 0)
        self.vpad = UInput({
            E.EV_KEY: [E.BTN_A, E.BTN_B, E.BTN_X, E.BTN_Y, E.BTN_TL, E.BTN_TR, E.BTN_TL2,
                       E.BTN_TR2, E.BTN_SELECT, E.BTN_START, E.BTN_MODE, E.BTN_THUMBL, E.BTN_THUMBR],
            E.EV_ABS: [(E.ABS_X, stick), (E.ABS_Y, stick), (E.ABS_RX, stick), (E.ABS_RY, stick),
                       (E.ABS_Z, trig), (E.ABS_RZ, trig), (E.ABS_HAT0X, hat), (E.ABS_HAT0Y, hat)],
        }, name="Desktop Pad OSK Gamepad", vendor=0x1209, product=0x5044, bustype=E.BUS_VIRTUAL)
        self.path = self.vpad.device.path
        self.BTN = {"a": E.BTN_A, "b": E.BTN_B, "x": E.BTN_X, "y": E.BTN_Y, "lb": E.BTN_TL,
                    "rb": E.BTN_TR, "back": E.BTN_SELECT, "start": E.BTN_START}
        self.AX = {"lx": E.ABS_X, "ly": E.ABS_Y, "rx": E.ABS_RX, "ry": E.ABS_RY,
                   "lt": E.ABS_Z, "rt": E.ABS_RZ}
        self.hat = {"x": 0, "y": 0}

    def pid(self):
        return self.proc.pid if self.proc and self.proc.poll() is None else None

    def toggle(self):
        if not self.available:
            return False
        if not self.pid():
            self.proc = subprocess.Popen(["gamepad-osk", "--daemon", "--device", self.path])
            time.sleep(0.5)
        subprocess.run(["gamepad-osk", "--toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.visible = not self.visible
        self.check_at = time.monotonic() + 1.0
        return True

    def forward(self, ev):
        E = self.E
        if ev[0] == "button":
            name, down = ev[1], ev[2]
            if name in self.BTN:
                self.vpad.write(E.EV_KEY, self.BTN[name], int(down))
            elif name in ("left", "right", "up", "down"):
                axis = "x" if name in ("left", "right") else "y"
                val = (-1 if name in ("left", "up") else 1) if down else 0
                self.hat[axis] = val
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
        """gamepad-osk grabs its device while shown; probe that once a second."""
        if not self.visible or time.monotonic() < self.check_at:
            return self.visible
        self.check_at = time.monotonic() + 1.0
        import evdev
        try:
            d = evdev.InputDevice(self.path)
        except OSError:
            return self.visible
        try:
            d.grab()
            d.ungrab()
            self.visible = False
        except OSError as e:
            self.visible = e.errno == errno.EBUSY
        finally:
            d.close()
        return self.visible

    def close(self):
        if self.pid():
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
