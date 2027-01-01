"""Drawing on a page: a pen, a marker and an eraser, with undo. Nothing on the disk changes before
you save."""

import math

COLORS = (
    ("Ink", "#28305E"),
    ("Red", "#E8432E"),
    ("Blue", "#2F6BFF"),
    ("Green", "#2E9E5B"),
    ("Pink", "#FF5C93"),
    ("Yellow", "#FFC93C"),
)
WIDTHS = (0.0028, 0.0055, 0.011)  # of the page's height


class Strokes:
    """What was drawn, in parts of the page's height, and the way back. A step is ("+", stroke) or
    ("-", {place: stroke})."""

    def __init__(self):
        self.all, self.done, self.undone = [], [], []

    def add(self, s):
        self.all.append(s)
        self.done.append(("+", s))
        self.undone.clear()

    def rub(self, x, y, near=0.012):
        """Takes away every stroke that is touched here."""
        gone = {i: s for i, s in enumerate(self.all) if touches(s, x, y, near)}
        if gone:
            self.all = [s for i, s in enumerate(self.all) if i not in gone]
            self.done.append(("-", gone))
            self.undone.clear()
        return bool(gone)

    def undo(self):
        if not self.done:
            return
        what, s = step = self.done.pop()
        self.undone.append(step)
        if what == "+":
            self.all.remove(s)
        else:
            for i in sorted(s):
                self.all.insert(i, s[i])

    def redo(self):
        if not self.undone:
            return
        what, s = step = self.undone.pop()
        self.done.append(step)
        if what == "+":
            self.all.append(s)
        else:
            self.all = [o for i, o in enumerate(self.all) if i not in s]


def touches(s, x, y, near):
    p, near = s["at"], near + s["wide"] / 2
    if len(p) == 1:
        return math.dist(p[0], (x, y)) <= near
    for (a, b), (c, d) in zip(p, p[1:]):
        l = (c - a) ** 2 + (d - b) ** 2
        t = 0 if not l else max(0, min(1, ((x - a) * (c - a) + (y - b) * (d - b)) / l))
        if math.dist((a + t * (c - a), b + t * (d - b)), (x, y)) <= near:
            return True
    return False


def paint(cr, strokes, high):
    """cairo; the page is high units tall."""
    import cairo

    for s in strokes:
        r, g, b = (int(s["color"][i : i + 2], 16) / 255 for i in (1, 3, 5))
        p = [(x * high, y * high) for x, y in s["at"]]
        cr.set_operator(cairo.Operator.MULTIPLY if s["marker"] else cairo.Operator.OVER)
        cr.set_source_rgba(r, g, b, 0.45 if s["marker"] else 1)
        cr.set_line_width(s["wide"] * high)
        cr.set_line_cap(cairo.LineCap.ROUND)
        cr.set_line_join(cairo.LineJoin.ROUND)
        cr.move_to(*p[0])
        if len(p) == 1:
            cr.line_to(*p[0])
        for a, b in zip(p[1:], p[2:]):  # through the middles, so that corners become curves
            (ax, ay), (bx, by) = a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            x, y = cr.get_current_point()
            cr.curve_to(
                x + (ax - x) * 2 / 3,
                y + (ay - y) * 2 / 3,
                bx + (ax - bx) * 2 / 3,
                by + (ay - by) * 2 / 3,
                bx,
                by,
            )
        if len(p) > 1:
            cr.line_to(*p[-1])
        cr.stroke()
    cr.set_operator(cairo.Operator.OVER)


def blank(like=None):
    """A clean lined page, as a JPEG."""
    import cairo

    w, h = like or (1500, 2100)
    f = cairo.ImageSurface(cairo.Format.RGB24, w, h)
    cr = cairo.Context(f)
    cr.set_source_rgb(1, 0.995, 0.97)
    cr.paint()
    cr.set_source_rgb(0.80, 0.86, 0.95)
    cr.set_line_width(max(1, h / 900))
    y = h * 0.1
    while y < h * 0.96:
        cr.move_to(0, y)
        cr.line_to(w, y)
        cr.stroke()
        y += h * 0.035
    cr.set_source_rgb(0.97, 0.72, 0.76)
    cr.move_to(w * 0.11, 0)
    cr.line_to(w * 0.11, h)
    cr.stroke()
    return jpeg(f)


def jpeg(surface):
    import gi

    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk

    surface.flush()
    return bytes(
        Gdk.pixbuf_get_from_surface(
            surface, 0, 0, surface.get_width(), surface.get_height()
        ).save_to_bufferv("jpeg", ["quality"], ["92"])[1]
    )


def window(parent, f, save):
    """save(jpeg, new) keeps the page and returns what went wrong, or None. new: as a page of its
    own."""
    import cairo
    from gi.repository import Adw, Gdk, GdkPixbuf, Gtk

    pix = GdkPixbuf.Pixbuf.new_from_file(str(f)).apply_embedded_orientation()
    W, H = pix.get_width(), pix.get_height()
    me = Adw.Window(
        transient_for=parent, title="Draw on this page", default_width=900, default_height=980
    )
    ink = Strokes()
    now = {"tool": "Pen", "color": COLORS[0][1], "wide": WIDTHS[1], "line": None, "saved": 0}
    base = cairo.ImageSurface(cairo.Format.RGB24, W, H)
    c = cairo.Context(base)
    Gdk.cairo_set_source_pixbuf(c, pix, 0, 0)
    c.paint()
    area = Gtk.DrawingArea(hexpand=True, vexpand=True, focusable=True)

    def fit():
        w, h = max(1, area.get_width()), max(1, area.get_height())
        k = min((w - 32) / W, (h - 32) / H)
        return k, (w - W * k) / 2, (h - H * k) / 2

    def draw(_a, cr, _w, _h):
        k, x, y = fit()
        cr.translate(x, y)
        cr.scale(k, k)
        cr.set_source_surface(base, 0, 0)
        cr.paint()
        cr.rectangle(0, 0, W, H)
        cr.clip()
        paint(cr, ink.all + [now["line"]] * bool(now["line"]), H)

    area.set_draw_func(draw)

    def spot(px, py):
        k, x, y = fit()
        return (px - x) / k / H, (py - y) / k / H

    def shown():
        undo.set_sensitive(bool(ink.done))
        redo.set_sensitive(bool(ink.undone))
        [b.set_sensitive(bool(ink.all)) for b in keep]
        area.queue_draw()

    def down(g, x, y):
        p = spot(x, y)
        g.set_state(Gtk.EventSequenceState.CLAIMED)
        if now["tool"] == "Eraser":
            ink.rub(*p)
            shown()
            return
        m = now["tool"] == "Marker"
        now["line"] = {
            "at": [p],
            "color": now["color"],
            "wide": now["wide"] * (5 if m else 1),
            "marker": m,
        }
        area.queue_draw()

    def move(g, dx, dy):
        _, x, y = g.get_start_point()
        p = spot(x + dx, y + dy)
        if now["tool"] == "Eraser":
            ink.rub(*p) and shown()
        elif now["line"] and math.dist(p, now["line"]["at"][-1]) > 0.0012:
            now["line"]["at"].append(p)
            area.queue_draw()

    def up(*_):
        if now["line"]:
            ink.add(now["line"])
            now["line"] = None
        shown()

    d = Gtk.GestureDrag()
    d.connect("drag-begin", down)
    d.connect("drag-update", move)
    d.connect("drag-end", up)
    d.connect("cancel", up)
    area.add_controller(d)

    bar = Adw.HeaderBar()
    tools = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER, margin_top=8, margin_bottom=10)
    first = None
    for t, key in (("Pen", "P"), ("Marker", "M"), ("Eraser", "E")):
        b = Gtk.ToggleButton(
            label=t, group=first, active=not first, tooltip_text=f"{t} ({key})", focusable=False
        )
        first = first or b
        b.connect("toggled", lambda b, t=t: b.get_active() and now.update(tool=t))
        tools.append(b)
        now[t] = b
    css = Gtk.CssProvider()
    css.load_from_data(
        "".join(
            f".ink{i} {{ background: {c}; min-width: 26px; min-height: 26px; padding: 0; border-radius: 99px; }}\n"
            for i, (_, c) in enumerate(COLORS)
        )
        + ".inks button:checked { box-shadow: 0 0 0 3px @window_bg_color, 0 0 0 5px @accent_color; }",
        -1,
    )
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 601)
    inks = Gtk.Box(
        spacing=10, css_classes=["inks"], margin_start=12, margin_end=12, valign=Gtk.Align.CENTER
    )
    one = None
    for i, (n, color) in enumerate(COLORS):
        b = Gtk.ToggleButton(
            group=one,
            active=not one,
            css_classes=[f"ink{i}"],
            tooltip_text=n,
            focusable=False,
            valign=Gtk.Align.CENTER,
        )
        one = one or b
        b.connect("toggled", lambda b, c=color: b.get_active() and now.update(color=c))
        inks.append(b)
    tools.append(inks)
    one = None
    for n, w in zip(("Thin", "Medium", "Thick"), WIDTHS):
        b = Gtk.ToggleButton(label=n, group=one, active=w == WIDTHS[1], focusable=False)
        one = one or b
        b.connect("toggled", lambda b, w=w: b.get_active() and now.update(wide=w))
        tools.append(b)
    undo, redo = (
        Gtk.Button(icon_name=f"edit-{n}-symbolic", tooltip_text=t, focusable=False)
        for n, t in (("undo", "Undo (Ctrl+Z)"), ("redo", "Redo (Ctrl+Shift+Z)"))
    )
    undo.connect("clicked", lambda _: (ink.undo(), shown()))
    redo.connect("clicked", lambda _: (ink.redo(), shown()))
    bar.pack_start(undo)
    bar.pack_start(redo)
    toast = Adw.ToastOverlay(child=area)

    def store(new):
        out = cairo.ImageSurface(cairo.Format.RGB24, W, H)
        cr = cairo.Context(out)
        cr.set_source_surface(base, 0, 0)
        cr.paint()
        paint(cr, ink.all, H)
        why = save(jpeg(out), new)
        if why:
            toast.add_toast(Adw.Toast(title=why))
        else:
            now["saved"] = 1
            me.close()

    keep = [
        Gtk.Button(
            label="Save",
            css_classes=["suggested-action"],
            tooltip_text="On this page (Ctrl+S)",
            focusable=False,
        ),
        Gtk.Button(label="Save as a new page", focusable=False),
    ]
    for b, new in zip(keep, (False, True)):
        b.connect("clicked", lambda _, new=new: store(new))
        bar.pack_end(b)

    def leave(*_):
        if now["saved"] or not ink.all:
            return False
        ask = Adw.MessageDialog(
            transient_for=me,
            modal=True,
            heading="Leave without saving?",
            body="Your drawing on this page would be lost.",
        )
        for k, t in (("stay", "Keep drawing"), ("go", "Leave"), ("save", "Save")):
            ask.add_response(k, t)
        ask.set_response_appearance("go", Adw.ResponseAppearance.DESTRUCTIVE)
        ask.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        ask.connect(
            "response",
            lambda _d, r: (
                store(False)
                if r == "save"
                else (now.update(saved=1), me.close())
                if r == "go"
                else None
            ),
        )
        ask.present()
        return True

    me.connect("close-request", leave)

    def key(_c, k, _code, mods):
        n, ctrl = (Gdk.keyval_name(k) or "").lower(), mods & Gdk.ModifierType.CONTROL_MASK
        if ctrl and n == "z":
            ink.redo() if mods & Gdk.ModifierType.SHIFT_MASK else ink.undo()
            shown()
        elif ctrl and n == "y":
            ink.redo()
            shown()
        elif ctrl and n == "s":
            ink.all and store(False)
        elif n == "escape":
            me.close()
        elif not ctrl and n in ("p", "m", "e"):
            now[{"p": "Pen", "m": "Marker", "e": "Eraser"}[n]].set_active(True)
        else:
            return False
        return True

    k = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    k.connect("key-pressed", key)
    me.add_controller(k)
    view = Adw.ToolbarView(content=toast)
    view.add_top_bar(bar)
    view.add_bottom_bar(tools)
    me.set_content(view)
    me.ink, me.store, me.fit = ink, store, fit
    shown()
    me.present()
    return me


def ask_name(parent, name, then):
    from gi.repository import Adw, Gtk

    e = Gtk.Entry(text=name, max_length=60, activates_default=True)
    d = Adw.MessageDialog(
        transient_for=parent, modal=True, heading="Name of this notebook", extra_child=e
    )
    d.add_response("no", "Cancel")
    d.add_response("yes", "Rename")
    d.set_response_appearance("yes", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("yes")
    d.connect("response", lambda _d, r: r == "yes" and then(e.get_text()))
    d.present()
    e.grab_focus()
    return d


def ask_delete(parent, name, then):
    from gi.repository import Adw

    d = Adw.MessageDialog(
        transient_for=parent,
        modal=True,
        heading=f"Delete “{name}”?",
        body="It goes to the trash here and disappears from your phone.",
    )
    d.add_response("no", "Cancel")
    d.add_response("yes", "Delete")
    d.set_response_appearance("yes", Adw.ResponseAppearance.DESTRUCTIVE)
    d.connect("response", lambda _d, r: r == "yes" and then())
    d.present()
    return d
