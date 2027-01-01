"""The window in your hand, drawn with GTK above everything else and letting every click through.
The same words as shell-ext/card.js.
When the line to throw.py ends for any reason, the real window comes back."""

import functools
import math
import re
import threading
import time

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango, PangoCairo

from athena.laptop import motion

MARGIN, ROUND, DOTS = 46, 12, 22


def plain(win):
    return re.sub(r"[\d:*()]", "", win["title"])  # without clocks and counters


@functools.cache
def layer_shell():
    try:
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import GtkLayerShell

        # this asks the desktop, and has to happen before GTK's loop runs
        return GtkLayerShell if GtkLayerShell.is_supported() else None
    except (ValueError, ImportError):
        return None


def rounded(cr, x, y, wide, high, r):
    cr.new_sub_path()
    for cx, cy, a in (
        (x + wide - r, y + r, -90),
        (x + wide - r, y + high - r, 0),
        (x + r, y + high - r, 90),
        (x + r, y + r, 180),
    ):
        cr.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
    cr.close_path()


class Sheet(Gtk.Window):
    """A see-through window as large as a screen that nobody can click and that never takes the
    keyboard."""

    def __init__(self, draw, layered):
        super().__init__(type=Gtk.WindowType.TOPLEVEL if layered else Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_accept_focus(False)
        see = self.get_screen().get_rgba_visual()
        if see:
            self.set_visual(see)
        self.layers = layer_shell() if layered else None
        if self.layers:
            self.layers.init_for_window(self)
            self.layers.set_namespace(self, "athena")
            self.layers.set_layer(self, self.layers.Layer.OVERLAY)
            self.layers.set_exclusive_zone(self, -1)
            for e in (
                self.layers.Edge.LEFT,
                self.layers.Edge.RIGHT,
                self.layers.Edge.TOP,
                self.layers.Edge.BOTTOM,
            ):
                self.layers.set_anchor(self, e, True)
        self.connect("draw", draw)
        self.connect("realize", lambda *_: self.input_shape_combine_region(cairo.Region()))

    def over(self, monitor):
        g = monitor.get_geometry()
        if self.layers:
            self.layers.set_monitor(self, monitor)
            self.set_size_request(1, 1)
        else:
            self.move(g.x, g.y)
            self.resize(g.width, g.height)
            self.set_size_request(g.width, g.height)
        self.input_shape_combine_region(cairo.Region()) if self.get_realized() else None
        self.show()


def file_icon(path, high):
    try:
        i = Gio.File.new_for_path(path).query_info("standard::icon", 0, None).get_icon()
        return (
            Gtk.IconTheme.get_default()
            .lookup_by_gicon(i, high, Gtk.IconLookupFlags.FORCE_SIZE)
            .load_icon()
        )
    except (GLib.Error, AttributeError):
        return None


def drawn(label, path, wide, high):
    """Files, texts and pictures have no window of their own, so they get a small card with their
    name."""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, wide, high)
    cr = cairo.Context(s)
    cr.set_source_rgb(0.969, 0.961, 0.941)
    cr.paint()
    pic = None
    if path:
        try:
            pic = GdkPixbuf.Pixbuf.new_from_file_at_size(path, wide - 44, int(high * 0.68))
        except GLib.Error:
            pic = file_icon(path, int(high * 0.6))
    if pic:
        Gdk.cairo_set_source_pixbuf(cr, pic, (wide - pic.get_width()) / 2, 22)
        cr.paint()
    text = PangoCairo.create_layout(cr)
    text.set_text(label or "", -1)
    text.set_font_description(Pango.FontDescription(f"Sans Semi-Bold {max(10, high // 24)}"))
    text.set_width((wide - 44) * Pango.SCALE)
    text.set_wrap(Pango.WrapMode.WORD_CHAR)
    text.set_ellipsize(Pango.EllipsizeMode.END)
    text.set_height((-1 if path else -8))
    if path:
        text.set_alignment(Pango.Alignment.CENTER)
    cr.set_source_rgb(0.137, 0.129, 0.114)
    cr.move_to(22, high - 22 - text.get_pixel_size()[1] if path else 22)
    PangoCairo.show_layout(cr, text)
    return Gdk.pixbuf_get_from_surface(s, 0, 0, wide, high)


class Cards:
    """Everything here runs on GTK's own thread."""

    def __init__(self, desk):
        self.desk, self.m, self.mode, self.owner, self.gaps = desk, None, "", None, []
        self.target, self.real, self.shot, self.guest, self.home_rect = (
            None,
            None,
            None,
            False,
            None,
        )
        self.dark, self.tick, self.landing, self.sheet, self.sign_sheet = 0.0, 0, 0, None, None

    def monitor(self, rect=None):
        d = Gdk.Display.get_default()
        if rect:
            x, y = int(rect[0] + rect[2] / 2), int(rect[1] + rect[3] / 2)
            m = d.get_monitor_at_point(x, y)
        else:
            here = self.desk.front()
            m = (
                d.get_monitor_at_point(
                    int(here["rect"][0] + here["rect"][2] / 2),
                    int(here["rect"][1] + here["rect"][3] / 2),
                )
                if here
                else d.get_primary_monitor()
            )
        return m or d.get_monitor(0)

    def do(self, owner, m):
        do = m.get("do")
        if do == "hello":
            self.owner = owner
            return True
        if do == "left":
            return self.back() if owner is self.owner else False
        if do == "sign":
            return self.sign(m)
        if owner is not self.owner:
            return False
        if do == "grab":
            return self.grab(m)
        if do == "move":
            if self.m and self.mode == "rest":
                self.mode, self.m.pull, self.m.heard = "carry", motion.PULL, None
            if self.m and self.mode == "carry":
                self.m.to(m.get("x", 0.5), m.get("y", 0.5), time.perf_counter())
            return True
        way = {
            "rest": lambda: self.rest(m.get("side")),
            "busy": self.busy,
            "names": lambda: self.name(m),
            "off": lambda: self.off(m.get("side")),
            "on": self.on,
            "back": self.back,
            "land": self.land,
            "gone": self.finish,
            "close": lambda: self.close(m),
        }.get(do)
        return way() if way else False

    def stats(self):
        g = sorted(self.gaps)
        return (
            [
                len(g),
                round(g[len(g) // 2] * 1000, 1),
                round(g[int(len(g) * 0.98)] * 1000),
                round(g[-1] * 1000),
            ]
            if len(g) > 20
            else None
        )

    # ---- the sign: the camera is on, or how much of a file has arrived

    def sign(self, m):
        self.words, self.share = m.get("text") or "", m.get("share")
        if isinstance(self.share, (int, float)):
            self.words = "Almost there!" if self.share >= 0.9 else "On its way…"
        if not self.words:
            if self.sign_sheet:
                self.sign_sheet.hide()
            return True
        if not self.sign_sheet:
            self.sign_sheet = Sheet(self.draw_sign, self.desk.layered)
        self.sign_sheet.over(self.monitor())
        self.sign_sheet.queue_draw()
        return True

    def draw_sign(self, sheet, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        text = PangoCairo.create_layout(cr)
        text.set_text(self.words, -1)
        text.set_font_description(Pango.FontDescription("Sans 11"))
        tw, th = text.get_pixel_size()
        wide, high = tw + 56, th + 18
        x, y = (sheet.get_allocated_width() - wide) / 2, 44
        rounded(cr, x, y, wide, high, high / 2)
        cr.set_source_rgba(0.11, 0.10, 0.09, 0.92)
        cr.fill()
        if isinstance(self.share, (int, float)):
            rounded(cr, x, y, max(high, wide * motion.clamp(self.share, 0, 1)), high, high / 2)
            cr.set_source_rgb(0.95, 0.34, 0.54)
            cr.fill()
        cr.arc(x + 20, y + high / 2, 5, 0, 7)
        cr.set_source_rgb(*((1, 0.35, 0.30) if self.share is None else (1, 1, 1)))
        cr.fill()
        cr.move_to(x + 36, y + 9)
        cr.set_source_rgb(1, 1, 1)
        PangoCairo.show_layout(cr, text)

    # ---- in the hand

    def grab(self, m):
        if self.m:
            self.finish()
        self.gaps, self.real, self.landing = [], None, 0
        if m.get("title"):
            self.target = (
                next((w for w in self.desk.windows() if w["title"].startswith(m["title"])), None)
                or self.target
            )
        self.guest = bool(m.get("picture"))
        mon = self.monitor(None if self.guest or not self.target else self.target["rect"])
        g = mon.get_geometry()
        ax, ay, aw, ah = area = g.x, g.y, g.width, g.height
        item, tab = m.get("item"), m.get("tab")
        if self.guest:
            try:
                pic = GdkPixbuf.Pixbuf.new_from_file(m["picture"])
            except GLib.Error:
                return False
            high = ah * 0.62
            wide = high * pic.get_width() / pic.get_height()
            y = ay + ah * (m["y"] if isinstance(m.get("y"), (int, float)) else 0.5) - high / 2
            home, small, scale = (
                (ax - wide - 40 if m.get("side") == "left" else ax + aw + 40, y, wide, high),
                0.86,
                1.0,
            )
        else:
            pic = None
            if not item and self.target:
                try:
                    pic = GdkPixbuf.Pixbuf.new_from_file((tab or {}).get("shot") or self.shot or "")
                except GLib.Error:
                    pic = None
            if pic:
                x, y, wide, high = self.target["rect"]
                if tab:  # its page lifts out; the window with the other tabs stays
                    top = motion.clamp(tab.get("top") or 0, 0, high / 2)
                    cut = int(top * pic.get_height() / high)
                    pic, y, high = (
                        pic.new_subpixbuf(0, cut, pic.get_width(), pic.get_height() - cut),
                        y + top,
                        high - top,
                    )
                else:
                    self.real = self.target
                home, small, scale = (
                    (x, y, wide, high),
                    min(1, aw * motion.WIDTH / wide, ah * 0.45 / high),
                    1.0,
                )
                if m.get("shot") and self.shot and self.real:
                    try:
                        Gio.File.new_for_path(self.shot).copy(
                            Gio.File.new_for_path(m["shot"]),
                            Gio.FileCopyFlags.OVERWRITE,
                            None,
                            None,
                        )
                    except GLib.Error:
                        pass
            else:
                wide, high = int(aw * motion.WIDTH), int(ah * motion.WIDTH)
                pic = drawn(
                    (item or {}).get("label") or (self.target or {}).get("title"),
                    (item or {}).get("path"),
                    wide,
                    high,
                )
                home, small, scale = (
                    (ax + (aw - wide) / 2, ay + (ah - high) / 2, wide, high),
                    1.0,
                    0.5,
                )
        k = mon.get_scale_factor()
        self.pictures = [self.surface(pic, home[2], k)]
        if small < 0.8:
            self.pictures.append(self.surface(pic, home[2] * small, k))
        self.m = motion.Motion(area, home, small, scale, time.perf_counter())
        self.mode, self.fade, self.seen = "carry", 1.0 if scale == 1 else 0.0, True
        if isinstance(m.get("x"), (int, float)):
            self.m.to(m["x"], m.get("y", 0.5), time.perf_counter())
        if self.sheet:
            self.sheet.destroy()
        self.sheet, self.was = Sheet(self.draw, self.desk.layered), None
        self.sheet.over(mon)
        self.tick = self.sheet.add_tick_callback(self.frame)
        if self.real:
            # first the card is drawn, then the real one goes
            GLib.timeout_add(40, self.vanish, self.real)
        return True

    @staticmethod
    def surface(pic, wide, k):
        wide = max(1, min(pic.get_width(), int(wide * k)))
        return Gdk.cairo_surface_create_from_pixbuf(
            pic.scale_simple(
                wide,
                max(1, int(pic.get_height() * wide / pic.get_width())),
                GdkPixbuf.InterpType.BILINEAR,
            ),
            1,
            None,
        )

    def vanish(self, win):
        if self.real is win and self.mode in ("carry", "rest", "off"):
            self.desk.see_through(win, True)
            self.hidden = win
        return False

    hidden = None

    def appear(self):
        if self.hidden:
            self.desk.see_through(self.hidden, False)
            self.hidden = None

    def frame(self, sheet, _clock):
        m, now = self.m, time.perf_counter()
        if not m:
            return False
        gap = now - m.last
        if 0 < gap and len(self.gaps) < 4000:
            self.gaps.append(gap)
        self.fade = min(1.0, self.fade + gap / 0.16)
        dark = self.dark
        self.dark += motion.clamp(
            (0.43 if self.mode == "carry" else 0.18 if self.mode == "rest" else 0) - self.dark,
            -gap * 1.4,
            gap * 1.35,
        )
        if self.mode in ("back", "become"):
            t = (now - self.since) / (motion.GROW if self.mode == "back" else 0.46)
            m.last = now
            p, (x0, y0, w0, h0), (x1, y1, w1, h1) = motion.ease(t), self.start, self.end
            x, y, wide, high = (
                x0 + (x1 - x0) * p,
                y0 + (y1 - y0) * p,
                w0 + (w1 - w0) * p,
                h0 + (h1 - h0) * p,
            )
            self.sheets = [
                (
                    x + wide / 2,
                    y + high / 2,
                    wide,
                    high,
                    (0, 0, 0),
                    1 - p if self.mode == "become" or not self.real else 1,
                )
            ]
            if t >= 1:
                self.finish()
                return False
        else:
            m.step(now)
            if self.mode == "off" and m.out_of_sight():
                self.seen = False
            wide, high = m.size
            self.sheets = (
                []
                if not self.seen
                else [
                    *(
                        (x, y, wide * s, high * s, tilt, seen)
                        for x, y, s, tilt, seen in reversed(m.ghosts(now))
                    ),
                    (m.x, m.y, wide * m.scale, high * m.scale, tuple(m.tilt), self.fade),
                ]
            )
        ax, ay, aw, ah = m.area
        self.dots = (
            self.sheets
            and self.seen
            and (self.waits or self.mode == "land" and now - self.since > 0.6)
            and now
        )
        spots = [
            c
            for x, y, wide, high, tilt, _ in self.sheets
            for c in motion.corners(x, y, wide, high, tilt)
        ]
        box = None
        if spots:
            xs, ys = [c[0] - ax for c in spots], [c[1] - ay for c in spots]
            box = Gdk.Rectangle()
            box.x, box.y = max(0, int(min(xs)) - MARGIN), max(0, int(min(ys)) - MARGIN)
            box.width, box.height = (
                min(aw, int(max(xs)) + MARGIN) - box.x,
                min(ah, int(max(ys)) + MARGIN) - box.y,
            )
        if abs(self.dark - dark) > 0.001:
            sheet.queue_draw()
        else:  # only what changed
            for r in (self.was, box):
                if r and r.width > 0 and r.height > 0:
                    sheet.queue_draw_area(r.x, r.y, r.width, r.height)
        self.was = box
        return True

    sheets = ()
    dots = waits = False
    names, chosen = (), 0
    edge = None

    def draw(self, sheet, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.02, 0.024, 0.04, max(0, self.dark))
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.m:
            return
        ax, ay = self.m.area[:2]
        for n, (x, y, wide, high, tilt, seen) in enumerate(self.sheets):
            if seen < 0.02 or wide < 2:
                continue
            # flat turning only, but close enough at these small angles
            a, b, _, d = motion.corners(x - ax, y - ay, wide, high, tilt)
            cr.save()
            cr.transform(
                cairo.Matrix(
                    (b[0] - a[0]) / wide,
                    (b[1] - a[1]) / wide,
                    (d[0] - a[0]) / high,
                    (d[1] - a[1]) / high,
                    a[0],
                    a[1],
                )
            )
            if n == len(self.sheets) - 1:
                for i in range(12, 0, -1):
                    rounded(cr, -i * 3, -i * 3 + 9, wide + i * 6, high + i * 6, ROUND + i * 3)
                    cr.set_source_rgba(0, 0, 0, 0.032 * seen)
                    cr.fill()
            rounded(cr, 0, 0, wide, high, ROUND)
            cr.clip()
            pic = next(
                (p for p in reversed(self.pictures) if p.get_width() >= wide * 0.95),
                self.pictures[0],
            )
            cr.scale(wide / pic.get_width(), high / pic.get_height())
            cr.set_source_surface(pic, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)
            cr.paint_with_alpha(seen)
            cr.restore()
        if self.names and self.mode == "carry":
            self.draw_names(cr)
        if self.dots:  # the other side is slow
            x, y, _, high = self.sheets[-1][:4]
            for i in range(3):
                cr.arc(
                    x - ax + (i - 1) * 20,
                    min(y - ay + high / 2 + DOTS, self.m.area[3] - 40),
                    5.5,
                    0,
                    6.2832,
                )
                cr.set_source_rgba(1, 1, 1, 0.59 + 0.41 * math.sin(self.dots * 6 - i * 0.9))
                cr.fill()

    def name(self, m):
        """The devices without a camera, below the card, and the one the hand is on."""
        if not self.m or self.mode != "carry" or not m.get("names"):
            return False
        self.names, self.chosen = (
            [str(n) if len(str(n)) < 23 else str(n)[:21] + "…" for n in m["names"]],
            m.get("on", 0),
        )
        if self.sheet:
            self.sheet.queue_draw()
        return True

    def draw_names(self, cr):
        texts = []
        for n in self.names:
            t = PangoCairo.create_layout(cr)
            t.set_text(n, -1)
            t.set_font_description(Pango.FontDescription("Sans 13"))
            texts.append((t, *t.get_pixel_size()))
        high = max(h for _, _, h in texts) + 18
        wide = sum(w + 44 for _, w, _ in texts) + 8
        x, y = (self.m.area[2] - wide) / 2, self.m.area[3] * 0.93 - high - 16
        rounded(cr, x, y, wide, high + 16, high / 2 + 8)
        cr.set_source_rgba(0.11, 0.10, 0.09, 0.92)
        cr.fill()
        x += 8
        for i, (t, w, h) in enumerate(texts):
            if i == self.chosen:
                rounded(cr, x, y + 8, w + 36, high, high / 2)
                cr.set_source_rgb(1, 0.616, 0.71)
                cr.fill()
            cr.set_source_rgb(*((0.23, 0.12, 0.2) if i == self.chosen else (1, 1, 1)))
            cr.move_to(x + 18, y + 8 + (high - h) / 2)
            PangoCairo.show_layout(cr, t)
            x += w + 44

    # ---- where it goes

    def rest(self, side):
        """The hand has left the picture. The next word of it brings the card back."""
        if not self.m or self.mode != "carry":
            return False
        self.edge, self.mode, self.names = side, "rest", ()
        if self.sheet:
            self.sheet.queue_draw()
        self.m.rest(side)
        return True

    def busy(self):
        self.waits = bool(self.m)
        return self.waits

    def off(self, side):
        """The phone has it now: it flies off this edge and arrives there."""
        if not self.m:
            return False
        if self.mode == "rest":
            side = self.edge  # it is half out there already
        self.waits = False
        ax, _, aw, _ = self.m.area
        half = self.m.size[0] * self.m.small / 2 + 260
        self.m.aim(ax - half if side == "left" else ax + aw + half, self.m.goal[1], self.m.small)
        self.mode, self.names = "off", ()
        if self.sheet:
            self.sheet.queue_draw()
        return True

    def on(self):
        if not self.m:
            return False
        self.m.pull = motion.PULL
        self.seen, self.mode, self.m.heard, self.m.track, self.m.last = (
            True,
            "carry",
            None,
            [],
            time.perf_counter(),
        )
        return True

    def now_at(self):
        wide, high = self.m.size[0] * self.m.scale, self.m.size[1] * self.m.scale
        return self.m.x - wide / 2, self.m.y - high / 2, wide, high

    def back(self):
        if not self.m:
            return False
        if self.guest:
            return self.finish() if self.mode not in ("land", "become") else True
        if self.mode in ("back", "become"):
            return True
        self.waits = False
        self.start, self.mode, self.since, self.seen = (
            self.now_at(),
            "back",
            time.perf_counter(),
            True,
        )
        k = 1 if self.real else 0.6
        wide, high = self.m.size[0] * k, self.m.size[1] * k
        self.end = self.m.home[0] - wide / 2, self.m.home[1] - high / 2, wide, high
        return True

    def land(self):
        """It opens here: the card waits in the middle and turns into its new window. No other
        window is touched."""
        if not self.m:
            return False
        ax, ay, aw, ah = self.m.area
        self.m.aim(ax + aw / 2, ay + ah / 2, 1)
        self.mode, self.since = "land", time.perf_counter()
        self.landing += 1
        mine = self.landing

        def look(before, first):
            end = time.time() + 8
            while time.time() < end and self.landing == mine and self.mode == "land":
                time.sleep(0.06)
                all = self.desk.windows()
                top = all[0] if all and all[0].get("front") else None
                # a new window, or one that came to the front, or a new page in the one in front
                new = next((w for w in all if w["key"] not in before), None) or (
                    top
                    if top and first and (top["key"] != first["key"] or plain(top) != plain(first))
                    else None
                )
                if new and new["rect"][2] > 1:
                    GLib.idle_add(self.become, mine, new)
                    return
            GLib.idle_add(
                lambda: self.landing == mine and self.mode == "land" and self.finish() and False
            )

        all = self.desk.windows()
        threading.Thread(
            target=look, args=({w["key"] for w in all}, all[0] if all else None), daemon=True
        ).start()
        return True

    def become(self, mine, win):
        if self.landing == mine and self.mode == "land" and self.m:
            self.desk.activate(win)
            self.start, self.end, self.mode, self.since = (
                self.now_at(),
                win["rect"],
                "become",
                time.perf_counter(),
            )
        return False

    def close(self, m):
        """The phone has it, so here it closes. An app that asks about unsaved work comes back into
        view with its question."""
        win, hidden, self.hidden = self.target, self.hidden, None
        self.finish()
        if m.get("window") and win:

            def go():
                self.desk.close(win)
                end = time.time() + 1.5
                while time.time() < end and self.desk.find(win["key"]):
                    time.sleep(0.05)
                if hidden:
                    GLib.idle_add(lambda: self.desk.see_through(hidden, False) and False)

            threading.Thread(target=go, daemon=True).start()
            return True
        if hidden:
            self.desk.see_through(hidden, False)
        if m.get("key") and win:
            threading.Thread(
                target=self.close_tab, args=(win["key"], m["key"]), daemon=True
            ).start()
        return True

    def close_tab(self, key, title):
        """Chrome's add-on is silent, so the tab is closed the way a person would. Only if it still
        shows the very page that was thrown."""
        w = self.desk.find(key)
        if w and re.sub(r"^\(\d+\+?\)\s*", "", w["title"]).startswith(title):
            self.desk.close_tab(w)

    def finish(self):
        self.landing += 1
        self.appear()
        if self.sheet:
            self.sheet.destroy()
            self.sheet = None
        self.m = self.real = None
        self.mode, self.sheets, self.dark, self.waits, self.names = "", (), 0.0, False, ()
        return True
