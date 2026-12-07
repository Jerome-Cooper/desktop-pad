"""Linux overlay: GTK4 + gtk4-layer-shell window that never takes keyboard focus.

Reads JSON state lines on stdin from the daemon. The text box in the centre
mirrors the focused text field of the app you are typing into, read through
AT-SPI (the accessibility interface screen readers use).
Started by the daemon with LD_PRELOAD=libgtk4-layer-shell.so (required by
gtk4-layer-shell when it is loaded through GObject introspection).
"""
import json
import subprocess
import sys
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as LS

from . import render

try:
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
except (ValueError, ImportError):
    Atspi = None


class Overlay(Gtk.Application):
    def __init__(self, opts):
        super().__init__(application_id="io.github.desktoppad.overlay")
        self.opts = opts
        self.chars = list(opts["chars"])
        self.per_lap = opts["per_lap"]
        self.scale = opts.get("scale", 1.0)
        self.state = {"v": 0, "sel": -1, "pos": 0.0, "text": "", "cur": 0, "family": "xbox"}
        self.f = 0.0
        self.animating = False
        self.last_frame = None
        self.focus = None
        self.field = None

    def do_activate(self):
        self.hold()
        w, h = render.size(self.scale)
        win = Gtk.Window(application=self)
        win.set_decorated(False)
        win.set_default_size(w, h)
        if LS.is_supported():
            LS.init_for_window(win)
            LS.set_layer(win, LS.Layer.OVERLAY)
            LS.set_keyboard_mode(win, LS.KeyboardMode.NONE)
            LS.set_namespace(win, "desktop-pad")
        else:
            print("desktop-pad: this desktop has no layer-shell support (GNOME/X11); "
                  "the keyboard overlay will be a normal window", file=sys.stderr)
            win.set_can_focus(False)
        css = Gtk.CssProvider()
        css.load_from_data(b"window { background: transparent; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.area = Gtk.DrawingArea()
        self.area.set_content_width(w)
        self.area.set_content_height(h)
        self.area.set_draw_func(self.draw)
        win.set_child(self.area)
        self.win = win
        if self.opts.get("read_field", True):
            self.setup_atspi()
        threading.Thread(target=self.reader, daemon=True).start()

    # ------------------------------------------------------------ text field
    def setup_atspi(self):
        if Atspi is None:
            return
        # ask apps to expose their accessibility tree
        subprocess.run(["busctl", "--user", "set-property", "org.a11y.Bus", "/org/a11y/bus",
                        "org.a11y.Status", "IsEnabled", "b", "true"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            Atspi.set_timeout(250, 1000)
            self.listener = Atspi.EventListener.new(self.on_atspi)
            for ev in ("object:state-changed:focused", "object:text-caret-moved",
                       "object:text-changed:insert", "object:text-changed:delete"):
                self.listener.register(ev)
        except Exception as e:
            print("desktop-pad: AT-SPI unavailable:", e, file=sys.stderr)

    def on_atspi(self, ev):
        try:
            src = ev.source
            if ev.type.startswith("object:state-changed:focused"):
                if ev.detail1:
                    self.focus = src if self.editable(src) else None
            elif src is not None and self.editable(src):
                self.focus = src
            if self.state["v"]:
                self.refresh_field()
                self.area.queue_draw()
        except Exception:
            pass

    @staticmethod
    def editable(acc):
        try:
            return acc.get_state_set().contains(Atspi.StateType.EDITABLE) and \
                acc.get_text_iface() is not None
        except Exception:
            return False

    def refresh_field(self):
        acc, self.field = self.focus, None
        if acc is None or Atspi is None:
            return
        try:
            n = Atspi.Text.get_character_count(acc)
            caret = Atspi.Text.get_caret_offset(acc)
            lo = max(0, caret - 200)
            text = Atspi.Text.get_text(acc, lo, min(n, caret + 200))
            pw = acc.get_role() == Atspi.Role.PASSWORD_TEXT
            app = acc.get_application()
            self.field = (text, caret - lo, pw, app.get_name() if app else "")
        except Exception:
            self.focus = None

    # ------------------------------------------------------------ state + animation
    def reader(self):
        for line in sys.stdin:
            try:
                st = json.loads(line)
            except ValueError:
                continue
            GLib.idle_add(self.apply, st)
        GLib.idle_add(self.quit)

    def apply(self, st):
        was = self.state.get("v")
        self.state.update(st)
        if self.state["v"] and not was:
            self.f = float(self.state.get("pos", 0.0))
            self.win.present()
        elif not self.state["v"] and was:
            self.win.set_visible(False)
        if self.state["v"]:
            self.refresh_field()
            GLib.timeout_add(60, self.late_refresh)    # typed keys arrive a moment later
        if not self.animating:
            self.animating = True
            self.last_frame = None
            self.area.add_tick_callback(self.animate)
        self.area.queue_draw()
        return False

    def late_refresh(self):
        if self.state["v"]:
            self.refresh_field()
            self.area.queue_draw()
        return False

    def animate(self, area, clock):
        t = clock.get_frame_time() / 1e6
        dt = 0.016 if self.last_frame is None else min(0.05, t - self.last_frame)
        self.last_frame = t
        target = float(self.state.get("pos", 0.0))
        self.f += (target - self.f) * min(1.0, dt * 18)
        area.queue_draw()
        if abs(target - self.f) < 0.001:
            self.f = target
            self.animating = False
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def draw(self, _area, cr, w, h):
        render.draw(cr, self.state, self.f, self.chars, self.per_lap, self.field, self.scale)


def main(opts):
    Overlay(opts).run([])
