"""Command line entry point."""
import argparse
import json
import os
import signal
import sys

from . import __version__, config

IS_WINDOWS = sys.platform == "win32"


def overlay_opts(cfg):
    return {"chars": cfg["spiral_chars"], "per_lap": int(cfg["spiral_per_lap"]),
            "scale": float(cfg["overlay_scale"]), "read_field": bool(cfg["read_text_field"])}


def run_overlay(arg):
    opts = json.loads(arg)
    if IS_WINDOWS:
        from . import overlay_win
        overlay_win.main(opts)
    else:
        from . import overlay_gtk
        overlay_gtk.main(opts)


def banner():
    import platform
    names = {"Linux": "Linux", "Windows": "Windows", "Darwin": "macOS"}
    system = platform.system()
    return (f"desktop-pad {__version__} on {names.get(system, system or sys.platform)} "
            f"(Python {platform.python_version()})")


def selftest(out_png=None):
    """Checks that the native pieces load (SDL, controller DB, cairo) and renders
    one spiral frame. Does not touch the mouse or keyboard."""
    print(banner(), flush=True)
    import cairo
    from . import render
    from .sdlpad import Controllers
    pads = Controllers()
    print(f"SDL ok, {pads.added_mappings} controller mappings loaded")
    for ev in pads.events(300):
        if ev[0] == "added":
            print(f"controller: {ev[1]['name']} ({ev[1]['family']})")
    pads.close()
    cfg = config.load()
    w, h = render.size(1.0)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    state = {"v": 1, "sel": 3, "pos": 3 / cfg["spiral_per_lap"], "text": "hello", "cur": 5,
             "family": "playstation"}
    render.draw(cr, state, state["pos"], list(cfg["spiral_chars"]), cfg["spiral_per_lap"])
    if out_png:
        surf.write_to_png(out_png)
        print("rendered", out_png)
    print("selftest ok")


def run_daemon():
    cfg = config.load()
    from .core import Core, OverlayLink
    from .sdlpad import Controllers

    if IS_WINDOWS:
        from .output_windows import Output
        from .platform_windows import GameWatch
        out = Output()
        watch = GameWatch(cfg["pause_on_fullscreen"])
        overlay = OverlayLink(overlay_opts(cfg))
        grid = None

        def notify(msg):
            print(msg, flush=True)
            if cfg["notifications"]:
                overlay.send({"toast": msg}, force=True)
    else:
        from . import platform_linux as pl
        from .output_linux import Output
        try:
            out = Output()
        except OSError as e:
            sys.exit(f"desktop-pad: cannot create virtual mouse/keyboard ({e}).\n"
                     "Run the installer (it adds a udev rule for /dev/uinput) or log out and back in.")
        overlay = OverlayLink(overlay_opts(cfg), env=pl.overlay_env())
        grid = pl.GridKeyboard() if cfg["grid_keyboard"] else None
        if grid and not grid.available:
            grid = None
        watch = pl.GameWatch(own_pids=lambda: {p for p in (overlay.pid(), grid.pid() if grid else None) if p})

        def notify(msg):
            pl.notify(msg, cfg["notifications"])

    pads = Controllers()
    core = Core(cfg, out, pads, watch, notify, overlay, grid)
    overlay.start()

    def bye(*_):
        core.release_all()
        overlay.close()
        if grid:
            grid.close()
        out.close()
        pads.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    print(f"desktop-pad {__version__} running; waiting for controllers", flush=True)
    busy = False
    while True:
        for ev in pads.events(8 if busy else 250):
            core.handle(ev)
        busy = core.tick()


def _windows_setup(daemon):
    """No-console Windows build: send output to a log file; allow one instance."""
    if getattr(sys, "frozen", False) and sys.stdout is None:
        d = os.path.join(os.environ.get("LOCALAPPDATA", "."), "desktop-pad")
        os.makedirs(d, exist_ok=True)
        log = open(os.path.join(d, "overlay.log" if not daemon else "desktop-pad.log"),
                   "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    if daemon:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        global _MUTEX
        _MUTEX = k32.CreateMutexW(None, False, "Local\\desktop-pad-single-instance")
        if ctypes.get_last_error() == 183:                    # ERROR_ALREADY_EXISTS
            print("desktop-pad is already running")
            sys.exit(0)


def main():
    ap = argparse.ArgumentParser(prog="desktop-pad",
                                 description="Use a game controller as mouse and keyboard on the desktop.")
    ap.add_argument("--version", action="version", version=f"desktop-pad {__version__}")
    ap.add_argument("--selftest", nargs="?", const="", metavar="PNG",
                    help="check SDL/cairo load and render one frame (optionally to PNG)")
    ap.add_argument("--write-config", action="store_true", help="create an example config file")
    ap.add_argument("--config-path", action="store_true", help="print where the config file lives")
    ap.add_argument("--overlay", metavar="JSON", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if IS_WINDOWS:
        _windows_setup(daemon=not (a.overlay or a.selftest is not None or a.write_config or a.config_path))
    if a.overlay:
        run_overlay(a.overlay)
    elif a.selftest is not None:
        selftest(a.selftest or None)
    elif a.write_config:
        path, created = config.write_example()
        print(("created " if created else "already exists: ") + path)
    elif a.config_path:
        print(config.config_path())
    else:
        run_daemon()


if __name__ == "__main__":
    main()
