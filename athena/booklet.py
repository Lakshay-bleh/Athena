#!/usr/bin/python3
"""An open book on the screen for the pages of a booklet: a folder with 01.jpg, 02.jpg ... Pages
lift, bend and turn over, by key, by wheel or by hand.
booklet.py [folder] [page]. Without a folder it opens the shelf with all of them. New pages may
arrive while it is open.
Drawn with OpenGL on the ordinary graphics chip. Needs GTK 4.14; without it, book.py opens the PDF
instead."""

import bisect, ctypes, json, math, os, re, socket, subprocess, sys, threading, time
from pathlib import Path
from athena import shelf

HERE = Path(__file__).resolve().parent
APP = "in.grabthrow.Book"


def sock():
    return (
        Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        / "grab-throw/book.sock"
    )


def say(wait=2, **m):
    """Tells the viewer that runs. None when there is none."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(wait)
            s.connect(str(sock()))
            s.sendall((json.dumps(m) + "\n").encode())
            return json.loads(s.makefile("r").readline() or "null")
    except (OSError, ValueError):
        return None


# ---- the book itself: which side shows what, and how a sheet bends. No window needed, so this part
# is tested by itself.


def leaves(n):
    """The sheets of a book with n pages, each as (front, back). Boards at both ends; page 1 lies on
    the right, as in every book."""
    pages = [("page", i) for i in range(1, n + 1)] + ([("blank", 0)] if n % 2 else [])
    return [(("cover", 0), ("end", 0)), *zip(pages[::2], pages[1::2]), (("end", 1), ("back", 0))]


def place(n):
    return n // 2 + 1  # so many sheets are turned when page n shows


def shown(turned, n):
    """The pages that lie open: (left, right), 0 for none."""
    l = leaves(n)
    side = lambda f: f[1] if f[0] == "page" else 0
    return side(l[turned - 1][1]) if turned else 0, side(l[turned][0]) if turned < len(l) else 0


def smooth(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def bend(t, stiff=False):
    """The slope of a sheet at the fold and at its free edge, 0 flat on the right, pi flat on the
    left. Paper is led by its edge, so the edge runs ahead; a board stays straight."""
    return (
        (math.pi * smooth(t),) * 2
        if stiff
        else (math.pi * smooth((t - 0.2) / 0.8), math.pi * smooth(t / 0.8))
    )


def edge(t, stiff=False):
    """Where the free edge is: along the page and above it, in page widths. The sheet is an arc
    between its two slopes."""
    a, b = bend(t, stiff)
    d = b - a
    return (
        (math.cos(a), math.sin(a))
        if abs(d) < 1e-3
        else ((math.sin(b) - math.sin(a)) / d, (math.cos(a) - math.cos(b)) / d)
    )


def reach(stiff, high, steps=200):
    """For the hand: how far a sheet is turned when its edge is seen at a place. high: how much
    nearer things look that are one page width up."""
    xs, last = [], 9
    for i in range(steps + 1):
        x, z = edge(i / steps, stiff)
        last = min(last - 1e-6, x / (1 - z * high))
        xs.append(-last)
    return lambda x: min(1, max(0, bisect.bisect_left(xs, -x) / steps))


def aspect(sizes):
    """The shape of the book: the middle one of its pages, so that one odd picture doesn't
    decide."""
    a = sorted(w / h for w, h in sizes)
    return min(1.5, max(0.55, a[len(a) // 2])) if a else 0.75


def fit(w, h, book):
    """Where a picture lies on its page (x, y, width, height in parts of the page). Nothing is ever
    cut off."""
    a = w / h
    return (
        ((1 - a / book) / 2, 0, a / book, 1) if a < book else (0, (1 - book / a) / 2, 1, book / a)
    )


def plan(now, goal, most=6):
    """Sheets to turn, in order, and those in the middle of a long way that are skipped unseen."""
    way = list(range(now, goal)) if goal > now else list(range(now - 1, goal - 1, -1))
    return (way, []) if len(way) <= most else (way[: most - 1] + way[-1:], way[most - 1 : -1])


def even(a):
    """Takes the shadows of the photo off the paper, only for showing it. a: height x width x 3.
    Anything that isn't mostly pale paper stays as it is, and so does what is dark: a table, a
    binding, ink."""
    try:
        import cv2, numpy as np
    except ImportError:
        return a
    h, w = a.shape[:2]
    k = 300 / max(h, w)
    small = cv2.resize(
        a, (max(8, round(w * k)), max(8, round(h * k))), interpolation=cv2.INTER_AREA
    )
    paper = cv2.GaussianBlur(
        cv2.medianBlur(cv2.dilate(small, np.ones((7, 7), np.uint8)), 21), (0, 0), 6
    ).astype(np.float32)
    light = paper.mean(2)
    near = small.mean(2) > 0.8 * light
    pale = np.ptp(paper, 2) < 0.3 * light
    if (near & pale & (light > 85)).mean() < 0.55:
        return a
    gain = np.array((247, 244, 237), np.float32) / np.maximum(paper, 1)
    some = np.clip((light - 70) / 45, 0, 1)[..., None]
    gain = 1 + (np.clip(gain, 1, 2.1) - 1) * some
    return cv2.multiply(
        a, cv2.resize(gain, (w, h), interpolation=cv2.INTER_LINEAR), dtype=cv2.CV_8U
    )


# ---- drawing

VERT = """#version 300 es
precision highp float; in vec2 at; out vec2 uv; out float slope; out vec3 spot;
uniform float A, T, twist, stiff, lift, grow; uniform vec4 view; uniform vec2 pan;
const float PI = 3.14159265;
float ease(float t) { t = clamp(t, 0., 1.); return t * t * (3. - 2. * t); }
void main() {
  float t = clamp(T + twist * (at.y - .5) * 4. * T * (1. - T), 0., 1.), a = PI * ease(mix((t - .2) / .8, t, stiff)), b = PI * ease(mix(t / .8, t, stiff)), d = b - a, p = a + d * at.x;
  vec2 q = abs(d) < .001 ? at.x * vec2(cos(a), sin(a)) : vec2(sin(p) - sin(a), cos(a) - cos(p)) / d;
  uv = at; slope = p; spot = vec3(q.x * A * (1. + grow / A), (at.y - .5) * (1. + 2. * grow), q.y * A + lift);
  vec2 s = (spot.xy - pan) * view.xy; float w = 1. - spot.z * view.z; gl_Position = vec4(s.x, -s.y, -spot.z * .2 * w, w);
}"""
FRAG = """#version 300 es
precision highp float; in vec2 uv; in float slope; in vec3 spot; out vec4 color;
uniform sampler2D front, back; uniform vec4 frontAt, backAt; uniform vec3 frontTone, backTone; uniform vec2 have; uniform float A, still, board, last, night; uniform int casts; uniform vec4 shade[8];
vec3 read(sampler2D s, vec2 p) { vec2 x = dFdx(p), y = dFdy(p); return (texture(s, p + x * .125 + y * .375, -1.).rgb + texture(s, p - x * .125 - y * .375, -1.).rgb + texture(s, p + x * .375 - y * .125, -1.).rgb + texture(s, p - x * .375 + y * .125, -1.).rgb) * .25; }
vec3 face(sampler2D s, vec4 r, vec3 tone, float there, vec2 p) {
  vec2 q = (p - r.xy) / r.zw, e = min(q, 1. - q) * r.zw / max(fwidth(p), vec2(1e-5)); vec3 c = read(s, clamp(q, .001, .999)); return mix(tone, c, there * clamp(min(e.x, e.y) + .5, 0., 1.)); }
void main() {
  bool top = still > .5 ? cos(slope) >= 0. : gl_FrontFacing;
  vec3 c = top ? face(front, frontAt, frontTone, have.x, uv) : face(back, backAt, backTone, have.y, vec2(1. - uv.x, uv.y));
  vec2 n = top ? vec2(-sin(slope), cos(slope)) : vec2(sin(slope), -cos(slope)); float light = dot(n, normalize(vec2(-.42, .9)));
  c *= .56 + .44 * clamp(light / .906, 0., 1.12);
  if (board < .5) { float g = uv.x * A; c *= 1. - .34 * exp(-g * 46.) - .13 * exp(-g * 9.); c *= 1. - .035 * smoothstep(.985, 1., uv.x); }
  else if (top == (last > .5)) { float g = uv.x * A; c *= 1. - .22 * exp(-g * 46.) - .12 * exp(-g * 7.); }   // the inside of a cover
  if (still > .5) for (int i = 0; i < casts; i++) {   // the shadow of a sheet that is in the air, softer the higher it is
    float x = mix(shade[i].x, shade[i].y, uv.y), h = shade[i].z, soft = .012 + .42 * h; float k = spot.x > 0. ? 1. - smoothstep(x + .16 * h - soft, x + .16 * h + soft, spot.x) : smoothstep(x - soft, x + soft * .7, spot.x) * step(x, soft);
    c *= 1. - shade[i].w * k; }
  color = vec4(c * night, 1.);
}"""
FLAT = """#version 300 es
precision highp float; in vec2 at; out vec2 p; uniform vec4 box, view; uniform vec2 pan; void main() { p = box.xy + at * box.zw; vec2 s = (p - pan) * view.xy; gl_Position = vec4(s.x, -s.y, 0., 1.); }"""
PLAIN = """#version 300 es
precision highp float; in vec2 p; out vec4 color; uniform vec4 tone, inner; uniform int kind; uniform float lines, soft;
void main() {
  if (kind == 0) { vec2 d = max(inner.xy - p, p - inner.zw); float o = length(max(d, 0.)) + min(max(d.x, d.y), 0.); color = vec4(tone.rgb, tone.a * (1. - smoothstep(-soft, soft, o))); }   // a soft shadow on the desk
  else if (kind == 1) { float u = (p.x - inner.x) / (inner.z - inner.x), n = u * lines, w = fwidth(n), l = mix(.5, smoothstep(.0, .5, abs(fract(n) - .5)), clamp(1.2 - w, 0., 1.)); color = vec4(tone.rgb * (.99 - .3 * u) * (.86 + .14 * l), 1.); }   // the cut edges of the sheets below
  else { vec2 q = (p - .5 * (inner.xy + inner.zw)) / (inner.zw - inner.xy); color = vec4(tone.rgb * (1.04 - .42 * dot(q, q)) + (fract(sin(dot(gl_FragCoord.xy, vec2(12.98, 78.23))) * 43758.5) - .5) / 255., 1.); }
}"""
PAPER, END, CLOTH = (0.965, 0.955, 0.93), (0.74, 0.765, 0.80), (0.135, 0.175, 0.30)


class Draw:
    """OpenGL ES through the system's own library, so nothing has to be installed."""

    def __init__(self):
        g = self.g = ctypes.CDLL("libGLESv2.so.2")
        g.glGetString.restype = ctypes.c_char_p
        g.glGetUniformLocation.restype = ctypes.c_int
        F = ctypes.c_float
        for name, kinds in (
            ("glUniform1f", [ctypes.c_int, F]),
            ("glUniform2f", [ctypes.c_int, F, F]),
            ("glUniform3f", [ctypes.c_int, F, F, F]),
            ("glUniform4f", [ctypes.c_int, F, F, F, F]),
            ("glClearColor", [F] * 4),
            ("glTexParameterf", [ctypes.c_uint, ctypes.c_uint, F]),
        ):
            getattr(g, name).argtypes = kinds
        self.name = (g.glGetString(0x1F01) or b"").decode()
        self.page, self.flat = self.program(VERT, FRAG), self.program(FLAT, PLAIN)
        self.where = {}
        N, M = 40, 10
        p = [v for j in range(M + 1) for i in range(N + 1) for v in (i / N, j / M)]
        k = [
            v
            for j in range(M)
            for i in range(N)
            for q in [j * (N + 1) + i]
            for v in (q, q + N + 1, q + 1, q + 1, q + N + 1, q + N + 2)
        ]
        self.count = len(k)
        v = ctypes.c_uint()
        g.glGenVertexArrays(1, ctypes.byref(v))
        g.glBindVertexArray(v)
        self.vao = v.value
        b = (ctypes.c_uint * 2)()
        g.glGenBuffers(2, b)
        for kind, buf, a in (
            (0x8892, b[0], (F * len(p))(*p)),
            (0x8893, b[1], (ctypes.c_ushort * len(k))(*k)),
        ):
            g.glBindBuffer(kind, buf)
            g.glBufferData(kind, ctypes.c_ssize_t(ctypes.sizeof(a)), a, 0x88E4)
        g.glEnableVertexAttribArray(0)
        g.glVertexAttribPointer(0, 2, 0x1406, 0, 0, None)
        self.fbo = self.size = self.now = None
        self.nothing = self.picture(1, 1, bytes((246, 243, 237, 0)))
        self.endpaper = self.picture(1, 1, bytes((*(int(c * 255) for c in END), 0)))

    def program(self, *src):
        g = self.g
        p = g.glCreateProgram()
        for kind, s in zip((0x8B31, 0x8B30), src):
            h = g.glCreateShader(kind)
            g.glShaderSource(h, 1, ctypes.byref(ctypes.c_char_p(s.encode())), None)
            g.glCompileShader(h)
            g.glAttachShader(p, h)
            ok = ctypes.c_int()
            g.glGetShaderiv(h, 0x8B81, ctypes.byref(ok))
            if not ok:
                log = ctypes.create_string_buffer(2000)
                g.glGetShaderInfoLog(h, 2000, None, log)
                raise RuntimeError(log.value.decode())
        g.glBindAttribLocation(p, 0, b"at")
        g.glLinkProgram(p)
        ok = ctypes.c_int()
        g.glGetProgramiv(p, 0x8B82, ctypes.byref(ok))
        if not ok:
            raise RuntimeError("the shaders don't fit together")
        return p

    def use(self, p):
        self.now = p
        self.g.glUseProgram(p)

    def set(self, **values):
        for n, v in values.items():
            k = (self.now, n)
            at = self.where.get(k)
            if at is None:
                at = self.where[k] = self.g.glGetUniformLocation(
                    self.now, re.sub(r"_(\d)$", r"[\1]", n).encode()
                )
            if isinstance(v, int):
                self.g.glUniform1i(at, v)
            elif isinstance(v, float):
                self.g.glUniform1f(at, v)
            else:
                getattr(self.g, f"glUniform{len(v)}f")(at, *v)

    def picture(self, w, h, data):
        """A texture with smaller copies of itself, so that it stays sharp at every size."""
        g = self.g
        t = ctypes.c_uint()
        g.glGenTextures(1, ctypes.byref(t))
        g.glActiveTexture(0x84C0)
        g.glBindTexture(0x0DE1, t)
        g.glPixelStorei(0x0CF5, 4)
        g.glTexImage2D(0x0DE1, 0, 0x8051, w, h, 0, 0x1907, 0x1401, data)
        g.glGenerateMipmap(0x0DE1)
        for k, v in ((0x2801, 0x2703), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F)):
            g.glTexParameteri(0x0DE1, k, v)
        g.glTexParameterf(0x0DE1, 0x84FE, 4.0)
        return t.value

    def forget(self, t):
        self.g.glDeleteTextures(1, ctypes.byref(ctypes.c_uint(t)))

    def begin(self, w, h):
        """Everything is drawn four times finer at the edges, then put into the window."""
        g = self.g
        old = ctypes.c_int()
        g.glGetIntegerv(0x8CA6, ctypes.byref(old))
        self.out = old.value
        if self.size != (w, h):
            if self.fbo:
                g.glDeleteFramebuffers(1, ctypes.byref(self.fbo))
                g.glDeleteRenderbuffers(2, self.bufs)
            self.fbo, self.bufs, self.size = ctypes.c_uint(), (ctypes.c_uint * 2)(), (w, h)
            g.glGenFramebuffers(1, ctypes.byref(self.fbo))
            g.glGenRenderbuffers(2, self.bufs)
            g.glBindFramebuffer(0x8D40, self.fbo)
            for b, kind, at in ((self.bufs[0], 0x8058, 0x8CE0), (self.bufs[1], 0x81A6, 0x8D00)):
                g.glBindRenderbuffer(0x8D41, b)
                g.glRenderbufferStorageMultisample(0x8D41, 4, kind, w, h)
                g.glFramebufferRenderbuffer(0x8D40, at, 0x8D41, b)
        g.glBindFramebuffer(0x8D40, self.fbo)
        g.glViewport(0, 0, w, h)
        g.glBindVertexArray(self.vao)
        for off in (0x0B71, 0x0B44, 0x0C11):
            g.glDisable(off)
        g.glDepthMask(1)
        g.glEnable(0x0BE2)
        g.glBlendFunc(0x0302, 0x0303)

    def end(self):
        w, h = self.size
        self.g.glBindFramebuffer(0x8CA8, self.fbo)
        self.g.glBindFramebuffer(0x8CA9, self.out)
        self.g.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, 0x4000, 0x2600)
        self.g.glBindFramebuffer(0x8D40, self.out)

    def mesh(self):
        self.g.glDrawElements(4, self.count, 0x1403, None)


def cover(name, count, wide, tall):
    """The front board: ink blue cloth with a paper label. Without a name, the back board. Returns
    (width, height, pixels)."""
    import cairo, gi, numpy as np

    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo

    s = cairo.ImageSurface(cairo.FORMAT_RGB24, wide, tall)
    c = cairo.Context(s)
    c.set_source_rgb(*CLOTH)
    c.paint()
    if name is not None:
        m = re.match(r"Notes (\d+) (\w+) (\d\d)\.(\d\d)", name)
        title, small = ("Notes", f"{m[1]} {m[2]}, {m[3]}:{m[4]}") if m else (name, "")
        small = "\n".join(x for x in (small, f"{count} page{'s' * (count != 1)}") if x)
        w, h = wide * 0.56, tall * 0.235
        x, y = (wide - w) / 2, tall * 0.2
        c.set_source_rgb(0.955, 0.94, 0.905)
        c.rectangle(x, y, w, h)
        c.fill()
        c.set_source_rgba(*CLOTH, 0.55)
        c.set_line_width(max(1, wide * 0.0022))
        g = wide * 0.018
        c.rectangle(x + g, y + g, w - 2 * g, h - 2 * g)
        c.stroke()
        c.set_source_rgb(0.11, 0.13, 0.20)
        for text, font, size, top in (
            (title, "Noto Serif", 0.038, 0.22),
            (small, "Noto Sans", 0.0165, 0.56),
        ):
            l = PangoCairo.create_layout(c)
            f = Pango.FontDescription(font)
            f.set_absolute_size(tall * size * Pango.SCALE)
            l.set_font_description(f)
            l.set_width(int((w - 4 * g) * Pango.SCALE))
            l.set_alignment(Pango.Alignment.CENTER)
            l.set_ellipsize(Pango.EllipsizeMode.END)
            l.set_height(-2)
            l.set_spacing(int(tall * 0.006 * Pango.SCALE))
            l.set_text(text, -1)
            c.move_to(x + 2 * g, y + h * top)
            PangoCairo.show_layout(c, l)
    s.flush()
    a = np.ndarray((tall, s.get_stride() // 4, 4), np.uint8, s.get_data())[:, :wide, 2::-1].astype(
        np.float32
    )
    weave = np.random.default_rng(4).normal(0, 1, (tall, wide))
    weave = sum(np.roll(weave, i, 0) + np.roll(weave, i, 1) for i in range(3)) * 1.1
    cloth = (a.mean(2) < 90)[..., None]
    a += weave[..., None] * np.where(cloth, 1.3, 0.3)
    hinge = np.exp(-(((np.arange(wide) / wide - 0.055) / 0.008) ** 2)) * 0.3
    a *= (1 - (hinge if name is not None else hinge[::-1]))[None, :, None]
    out = np.zeros((tall, (wide * 3 + 3) // 4 * 4), np.uint8)
    out[:, : wide * 3] = np.clip(a, 0, 255).astype(np.uint8).reshape(tall, -1)
    return wide, tall, out.tobytes()


def app():
    import gi

    for n, v in (("Gtk", "4.0"), ("Adw", "1"), ("GdkPixbuf", "2.0")):
        gi.require_version(n, v)
    from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk
    from athena import own

    FAR = 6.5  # how far the eye is, in page heights
    OVER = 0.02  # how much the boards stand out

    class Book(Adw.ApplicationWindow):
        def __init__(self, app, folder, page=0):
            super().__init__(application=app)
            self.folder = Path(folder)
            n = self.folder.name
            self.set_title(n if n.startswith("Notes ") else "Notes " + n)
            self.set_default_size(1280, 860)
            self.maximize()
            self.files, self.stamp, self.sizes, self.A, self.n, self.leaves = (
                {},
                {},
                {},
                0.75,
                0,
                leaves(0),
            )
            self.tex, self.old, self.want, self.busy, self.ready, self.born, self.pen = (
                {},
                [],
                [],
                False,
                [],
                {},
                None,
            )
            self.evened, self.moved = True, False
            self.first, self.since, self.waited = page or 1, time.monotonic(), 0
            self.turned, self.t, self.move, self.skip, self.twist, self.hand, self.panned = (
                0,
                {},
                {},
                set(),
                {},
                None,
                None,
            )
            self.hover, self.hovering, self.last, self.at, self.tick, self.heard = (
                0.0,
                None,
                None,
                (0, 0),
                0,
                0,
            )
            (
                self.zoom,
                self.pan,
                self.was,
                self.rolled,
                self.rolled_at,
                self.used,
                self.frames,
                self.later,
            ) = 1.0, [0.0, 0.0], 1.0, 0.0, 0.0, False, [], 0
            self.title = Adw.WindowTitle(title=self.get_title())
            bar = Adw.HeaderBar(title_widget=self.title)
            home = Gtk.Button(
                icon_name="go-home-symbolic", tooltip_text="All your notes", focusable=False
            )
            home.connect("clicked", lambda _: app.shelf())
            bar.pack_start(home)
            self.kind, self.note = "Photo", ""
            self.cute = Gtk.ToggleButton(
                label="Cute notes",
                tooltip_text="Your notes written again in a round hand. Click again for your own page (C)",
                focusable=False,
                css_classes=["cute"],
            )
            self.cute.connect("toggled", lambda b: self.as_("Cute" if b.get_active() else "Photo"))
            bar.pack_start(self.cute)
            pen = Gtk.Button(
                label="Draw",
                tooltip_text="Draw on this page (D)",
                focusable=False,
                css_classes=["cute"],
            )
            pen.connect("clicked", lambda _: self.draw())
            bar.pack_start(pen)
            menu = Gio.Menu()
            acts = Gio.SimpleActionGroup()
            self.insert_action_group("book", acts)
            for k, t, do in (
                ("name", "Rename…", self.rename),
                ("blank", "Add an empty page", self.blank),
                ("delete", "Delete notebook…", self.delete),
            ):
                a = Gio.SimpleAction.new(k, None)
                a.connect("activate", lambda *_, do=do: do())
                acts.add_action(a)
                menu.append(t, "book." + k)
            bar.pack_end(
                Gtk.MenuButton(
                    icon_name="open-menu-symbolic",
                    menu_model=menu,
                    tooltip_text="This notebook",
                    focusable=False,
                )
            )
            for icon, tip, do in (
                ("document-print-symbolic", "Open as PDF, to print or send", self.paper),
                ("view-fullscreen-symbolic", "Full screen (F)", self.fullscreen),
                ("zoom-in-symbolic", "Larger (+)", lambda: self.closer(1.35)),
                ("zoom-out-symbolic", "Smaller (-)", lambda: self.closer(1 / 1.35)),
            ):
                b = Gtk.Button(icon_name=icon, tooltip_text=tip, focusable=False)
                b.connect("clicked", lambda _b, do=do: do())
                bar.pack_end(b)
            self.area = Gtk.GLArea(hexpand=True, vexpand=True, focusable=True)
            self.area.set_allowed_apis(Gdk.GLAPI.GLES)
            self.area.set_required_version(3, 0)
            for s, f in (
                ("render", self.render),
                ("realize", self.realized),
                ("unrealize", self.gone),
            ):
                self.area.connect(s, f)
            view = Adw.ToolbarView(content=self.area)
            view.add_top_bar(bar)
            self.set_content(view)
            self.connect(
                "notify::fullscreened",
                lambda *_: view.set_reveal_top_bars(not self.is_fullscreen()),
            )
            Adw.StyleManager.get_default().connect(
                "notify::dark", lambda *_: self.area.queue_render()
            )
            k = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
            k.connect("key-pressed", self.key)
            self.add_controller(k)
            d = Gtk.GestureDrag()
            z = Gtk.GestureZoom()
            m = Gtk.EventControllerMotion()
            w = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
            for c, s, f in (
                (d, "drag-begin", self.take),
                (d, "drag-update", self.lead),
                (d, "drag-end", self.let),
                (z, "begin", lambda *_: setattr(self, "was", self.zoom)),
                (z, "scale-changed", lambda g, s: self.closer(self.was * s / self.zoom)),
                (m, "enter", self.near),
                (m, "motion", self.near),
                (m, "leave", lambda *_: self.near(None, -9e9, 0)),
                (w, "scroll", self.wheel),
            ):
                c.connect(s, f)
            for c in (d, z, m, w):
                self.area.add_controller(c)
            self.look()
            self.area.grab_focus()
            self.watch = Gio.File.new_for_path(str(folder)).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None
            )
            self.watch.connect("changed", self.changed)
            GLib.timeout_add(60, self.begin)

        def begin(self):
            """It lies there closed for a moment. Once the first pages can be seen, it opens."""
            late = time.monotonic() - self.since
            l = shown(place(min(self.first, max(1, self.n))), self.n)
            if "cover" not in self.tex and self.waited < 50:
                self.waited += 1
                self.since += 0.06
                return True
            if (
                late < 0.5
                or late < 3
                and not all((n, 0) in self.tex or (n, 1) in self.tex for n in l if n in self.files)
            ):
                return True
            if self.turned == 0 and not self.hand:
                self.go_page(self.first, quiet=True)
            self.first = 1
            return False

        def as_(self, kind):
            """The same book, written again or as it was photographed. It stays open at its page.
            Pages that were never written again are, now."""
            self.kind, self.note = kind, ""
            self.cute.set_label("My own page" if kind == "Cute" else "Cute notes")
            self.look()
            if kind == "Cute" and self.waiting():
                self.write()

        def waiting(self):
            return sum(not (self.folder / "Cute" / f"{n:02}.jpg").exists() for n in self.files)

        def write(self):
            own_ = HERE / ".venv/bin/python"
            try:
                subprocess.Popen(
                    [
                        str(own_ if own_.exists() else sys.executable),
                        str(HERE / "book.py"),
                        "cute",
                        str(self.folder),
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError:
                self.note = "It could not be started"
                self.tell()

        # your changes
        def draw(self):
            """The page that lies open; of two, the one the mouse is on."""
            from athena import book, sketch

            two = [n for n in shown(self.turned, self.n) if n in self.files]
            if not two:
                return
            n = two[-1 if self.at[0] > self.area.get_width() / 2 else 0]
            kind = self.files[n].parent.name
            kind = kind if kind in shelf.KINDS else "Photo"

            def save(jpeg, new):
                try:
                    at, _ = book.write_on(self.folder, n, jpeg, kind, new)
                except (OSError, ValueError) as e:
                    print("not saved", repr(e), flush=True)
                    return "The page could not be saved"
                self.look()
                self.go_page(at)

            self.drawing = sketch.window(self, self.files[n], save)

        def rename(self):
            from athena import book, sketch

            sketch.ask_name(
                self, shelf.name(self.folder)[0], lambda name: book.rename(self.folder, name)
            )

        def blank(self):
            from athena import book, sketch

            n, _ = book.write_on(self.folder, book.free(self.folder), sketch.blank(), new=True)
            self.look()
            self.go_page(n)

        def delete(self):
            from athena import book, sketch

            def yes():
                why = book.trash(self.folder)
                if why:
                    self.note = why
                    self.title.set_subtitle(why)
                else:
                    app.shelf()
                    self.close()

            app = self.get_application()
            sketch.ask_delete(self, shelf.name(self.folder)[0], yes)

        def paper(self):
            f = self.folder / (
                f"{self.folder.name} ({self.kind.lower()}).pdf"
                if self.kind != "Photo"
                else f"{self.folder.name}.pdf"
            )
            subprocess.Popen(
                [
                    "xdg-open",
                    str(f if f.exists() else next(iter(self.folder.glob("*.pdf")), self.folder)),
                ],
                start_new_session=True,
            )

        # what is in the folder
        def changed(self, *_):
            if self.later:
                GLib.source_remove(self.later)
            self.later = GLib.timeout_add(250, self.look, True)

        def look(self, timer=False):
            """Reads the folder again. A page that was taken again is shown new; pages that came
            fade in."""
            if self.later and not timer:
                GLib.source_remove(self.later)
            self.later = 0
            fresh = False
            new = shelf.pages(self.folder, self.kind)
            for n, f in new.items():
                try:
                    st = f.stat()
                except OSError:
                    continue
                mark = (str(f), st.st_mtime_ns, st.st_size)
                if self.stamp.get(n) == mark:
                    continue
                info, w, h = GdkPixbuf.Pixbuf.get_file_info(str(f))
                if not info or not w:
                    continue
                if self.pen:
                    self.born[n] = None  # fades in once its picture is there
                self.stamp[n], self.sizes[n], self.files[n], fresh = mark, (w, h), f, True
                self.drop((n, 0))
                self.drop((n, 1))
            for n in set(self.files) - set(new):
                del self.files[n], self.sizes[n], self.stamp[n]
                self.drop((n, 0))
                self.drop((n, 1))
                fresh = True
            if fresh:
                self.n = max(self.files, default=0)
                self.A = aspect(self.sizes.values())
                self.leaves = leaves(self.n)
                self.drop("cover")
                self.drop("back")
                L = len(self.leaves)
                self.turned = min(self.turned, L)
                self.t = {i: v for i, v in self.t.items() if i < L}
                self.move = {i: v for i, v in self.move.items() if i < L}
                if self.hand and self.hand[0] >= L:
                    self.hand = None
                self.ask()
            self.tell()
            self.area.queue_render()
            return False

        def tell(self):
            l, r = shown(self.turned, self.n)
            left = self.waiting() if self.kind == "Cute" else 0
            if left:
                self.title.set_subtitle(
                    self.note or f"Writing your notes again: {self.n - left} of {self.n} pages done"
                )
                return
            self.title.set_subtitle(
                (f"Pages {l} and {r}" if l and r else f"Page {l or r}") + f" of {self.n}"
                if l or r
                else f"{self.n} page{'s' * (self.n != 1)}"
            )

        # pictures: a small one of many pages quickly, the full one of those that are open. Read in
        # the background, one at a time.
        def drop(self, k):
            if k in self.tex:
                self.old.append(self.tex.pop(k))
            self.ready = [r for r in self.ready if r[0] != k]

        def ask(self):
            mid = self.turned or place(self.first)
            on = lambda far: {
                f[1]
                for i in range(mid - far, mid + far)
                if 0 <= i < len(self.leaves)
                for f in self.leaves[i]
                if f[0] == "page"
            }
            full, small = (
                on(2),
                on(6) | {f[1] for i in self.move for f in self.leaves[i] if f[0] == "page"},
            )
            now = [x for x in shown(self.turned, self.n) if x] or [
                self.first if self.turned == 0 else self.n
            ]
            order = lambda s: sorted(s, key=lambda n: min(abs(n - x) for x in now))
            have = {r[0] for r in self.ready} | set(self.tex)
            self.near_ = small, full
            for k in [
                k
                for k in (*self.tex, *(r[0] for r in self.ready))
                if not isinstance(k, str) and k[0] not in self.near_[k[1]]
            ]:
                self.drop(k)
            self.want = [
                k
                for k in dict.fromkeys(
                    (
                        "cover",
                        *((n, 0) for n in now),
                        *((n, 1) for n in now),
                        *((n, 0) for n in order(small)),
                        *((n, 1) for n in order(full)),
                        "back",
                    )
                )
                if k not in have and (isinstance(k, str) or k[0] in self.files)
            ]
            if self.want and not self.busy:
                self.busy = True
                threading.Thread(target=self.fetch, daemon=True).start()

        def fetch(self):
            try:
                import numpy as np
            except ImportError:
                np = None  # then the photo is shown as it was taken
            while self.want:
                k, evened = self.want[0], self.evened
                mark = got = None
                try:
                    if isinstance(k, str):
                        mark = self.n
                        got = cover(
                            self.folder.name if k == "cover" else None,
                            self.n,
                            int(1100 * self.A),
                            1100,
                        )
                    else:
                        mark = self.stamp[k[0]]
                        w, h = self.sizes[k[0]]
                        s = min(1, (3000 if k[1] else 640) / max(w, h))
                        p = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                            str(self.files[k[0]]), max(1, round(w * s)), max(1, round(h * s)), True
                        )
                        if (
                            p.get_n_channels() != 3
                            or p.get_rowstride() != (p.get_width() * 3 + 3) // 4 * 4
                        ):
                            raise ValueError("not an ordinary picture")
                        got = (
                            p.get_width(),
                            p.get_height(),
                            p.read_pixel_bytes().get_data() + b"\0" * 4,
                        )
                        if evened and np and self.files[k[0]].parent == self.folder:
                            row = p.get_rowstride()
                            a = np.frombuffer(
                                got[2],
                                np.uint8,
                                row * got[1] if len(got[2]) >= row * got[1] else -1,
                            ).reshape(got[1], row)
                            b = even(a[:, : got[0] * 3].reshape(got[1], got[0], 3))
                            out = np.zeros((got[1], row), np.uint8)
                            out[:, : got[0] * 3] = b.reshape(got[1], -1)
                            got = got[0], got[1], out.tobytes()
                except Exception as e:
                    print("not shown", k, repr(e), flush=True)
                GLib.idle_add(self.came, k, got, mark, evened)
                self.want = [x for x in self.want if x != k]
            self.busy = False
            GLib.idle_add(self.again)

        def again(self):
            if self.want and not self.busy:
                self.ask()

        def came(self, k, got, mark, evened):
            if not isinstance(k, str) and k[0] not in self.near_[k[1]]:
                return  # turned on meanwhile
            if (
                got
                and evened == self.evened
                and mark == (self.n if isinstance(k, str) else self.stamp.get(k[0]))
            ):
                self.ready.append((k, got))
                self.area.queue_render()

        def upload(self):
            """One picture at a time, and the large ones only while nothing moves, so that no turn
            ever stutters."""
            for t in self.old:
                self.pen.forget(t)
            self.old = []
            for r in self.ready:
                k, got = r
                if (
                    not isinstance(k, str)
                    and k[1]
                    and (self.move or self.hand)
                    and (k[0], 0) in self.tex
                ):
                    continue
                self.ready.remove(r)
                self.old += [self.tex.pop(k)] if k in self.tex else []
                self.tex[k] = self.pen.picture(*got)
                if not isinstance(k, str) and self.born.get(k[0], 0) is None:
                    self.born[k[0]] = time.monotonic()
                    self.run()
                if self.ready:
                    self.area.queue_render()
                return

        # turning
        def go(self, goal, quiet=False):
            goal = min(len(self.leaves), max(0, goal))
            if self.hand or goal == self.turned:
                return False
            on = goal > self.turned
            way, over = plan(self.turned, goal)
            now = time.monotonic()
            self.skip |= set(over)
            self.skip -= set(way)
            for j, i in enumerate(way):
                f = self.now_(i)
                self.t[i] = f
                self.move[i] = (
                    f,
                    1.0 if on else 0.0,
                    now + 0.085 * j,
                    0.8 if f in (0.0, 1.0) else 0.25 + 0.5 * abs((1.0 if on else 0.0) - f),
                    False,
                )
                self.twist.setdefault(i, 0.22 if on else -0.22)
            self.turned = goal
            self.tell()
            self.ask()
            self.run()
            quiet or self.sound()
            return False

        def go_page(self, n, quiet=False):
            return self.go(place(min(max(1, n), max(1, self.n))), quiet)

        def now_(self, i):
            return self.t.get(i, 1.0 if i < self.turned else 0.0)

        def run(self):
            if not self.tick:
                self.tick = self.area.add_tick_callback(self.step)

        def step(self, *_):
            now = time.monotonic()
            self.frames = self.frames[-600:] + [now]
            for i, (a, b, start, long, free) in list(self.move.items()):
                x = min(1, max(0, (now - start) / long))
                self.t[i] = a + (b - a) * (
                    1 - (1 - x) ** 3 if free else x * x * x * (x * (6 * x - 15) + 10)
                )
                if x >= 1:
                    del self.move[i], self.t[i]
                    self.twist.pop(i, None)
            if not self.move and not self.hand and self.moved:
                self.moved = False
                self.skip = set()
                self.ask()  # what is far away now may go
            self.moved = self.moved or bool(self.move)
            goal = (
                0.05
                if self.hovering and not self.move and not self.hand and self.zoom == 1
                else 0.0
            )
            self.hover += (goal - self.hover) * 0.16
            if abs(goal - self.hover) < 0.001:
                self.hover = goal
            fading = any(b and now - b < 0.7 for b in self.born.values())
            self.area.queue_render()
            if self.move or self.hand or self.hover != goal or fading:
                return True
            self.tick = 0
            self.frames.append(0)
            return False

        def sound(self):
            if own.SOUNDS and time.monotonic() - self.heard > 0.16:
                self.heard = time.monotonic()
                try:
                    subprocess.Popen(
                        ["pw-play", str(HERE / "sounds/page.wav")],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                except OSError:
                    pass

        # hand, keys and wheel
        def middle(self):
            # a closed book lies in the middle too
            return self.A / 2 * (1 - smooth(self.now_(0)) - smooth(self.now_(len(self.leaves) - 1)))

        def scale(self):
            w, h = max(1, self.area.get_width()), max(1, self.area.get_height())
            return min(w / (2 * self.A * 1.1), h / 1.1) * self.zoom

        def spot(self, x, y):
            s = self.scale()
            return (x - self.area.get_width() / 2) / s + self.middle() + self.pan[0], (
                y - self.area.get_height() / 2
            ) / s + self.pan[1]

        def take(self, g, x, y):
            self.pressed = (x, y)
            self.panned = list(self.pan)

        def lead(self, g, dx, dy):
            x, y = self.pressed
            if self.zoom > 1:
                s = self.scale()
                self.pan = [self.panned[0] - dx / s, self.panned[1] - dy / s]
                self.hold()
                return
            if not self.hand:
                px, py = self.spot(x, y)
                on = px > 0
                i = self.turned if on else self.turned - 1
                if (
                    abs(dx) < 7
                    and abs(dy) < 7
                    or self.move
                    or not 0 <= i < len(self.leaves)
                    or abs(px) > self.A * 1.08
                    or abs(py) > 0.6
                ):
                    return
                self.hand = [
                    i,
                    on,
                    px / self.A,
                    reach(i in (0, len(self.leaves) - 1), self.A / FAR),
                    self.now_(i),
                    0.0,
                    time.monotonic(),
                    self.middle(),
                ]
                self.t[i] = 0.0 if on else 1.0
                self.run()
            i, on, start, back, was, speed, then, mid = self.hand
            side = 1 if on else -1
            s = self.scale()
            now = time.monotonic()
            # taken near the fold, a sheet still goes all the way
            e = side + (dx / s / self.A) * 2 / (abs(start) + 1)
            goal = back(max(-1, min(1, e)))
            t = self.t[i] = was + (goal - was) * 0.8
            self.hand[4:7] = t, 0.6 * speed + 0.4 * (t - was) / max(0.004, now - then), now
            self.twist[i] = max(-0.5, min(0.5, (y + dy - self.area.get_height() / 2) / s)) * side

        def let(self, g, dx, dy):
            if self.hand:
                i, on, _, _, t, speed, then, _ = self.hand
                self.hand = None
                over = t + (speed * 0.16 if time.monotonic() - then < 0.12 else 0) > 0.5
                goal = 1.0 if over else 0.0
                was, self.turned = self.turned, i + 1 if over else i
                self.move[i] = (t, goal, time.monotonic(), 0.22 + 0.4 * abs(goal - t), True)
                self.tell()
                self.ask()
                self.run()
                was != self.turned and self.sound()
                return
            if self.zoom > 1 or abs(dx) > 7 or abs(dy) > 7:
                return
            x, y = self.spot(*self.pressed)
            if abs(x) < self.A * 1.1 and abs(y) < 0.56:
                self.go(self.turned + (1 if x > 0 else -1))

        def near(self, _, x, y):
            """A corner lifts a little when the pointer comes near: the page can be taken."""
            self.at = (x, y)
            px, py = self.spot(x, y)
            was = self.hovering
            i = self.turned if px > 0 else self.turned - 1
            corner = (
                self.A * 0.72 < abs(px) < self.A * 1.06
                and 0.3 < abs(py) < 0.56
                and self.zoom == 1
                and 0 <= i < len(self.leaves)
            )
            self.hovering = (i, px > 0, 1 if py > 0 else -1) if corner else None
            self.last = self.hovering or self.last
            if was != self.hovering:
                self.area.set_cursor(Gdk.Cursor.new_from_name("grab", None) if corner else None)
                self.run()

        def wheel(self, c, dx, dy):
            touch, now = c.get_unit() == Gdk.ScrollUnit.SURFACE, time.monotonic()
            if c.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
                self.closer((1.01 if touch else 1.15) ** -dy, self.at)
                return True
            if self.zoom > 1:
                k = (1 if touch else 60) / self.scale()
                self.pan = [self.pan[0] + dx * k, self.pan[1] + dy * k]
                self.hold()
                return True
            if now - self.rolled_at > 0.25:
                self.rolled, self.used = 0.0, False
            self.rolled_at = now
            self.rolled += dx if abs(dx) > abs(dy) else dy
            far = 60 if touch else 0.9
            if abs(self.rolled) > far and not (touch and self.used):
                self.go(self.turned + (1 if self.rolled > 0 else -1))
                self.rolled, self.used = 0.0, True  # one swipe, one page
            return True

        def hold(self):
            self.pan = [
                min(self.A * 1.05, max(-self.A * 1.05, self.pan[0])),
                min(0.55, max(-0.55, self.pan[1])),
            ]
            self.area.queue_render()

        def closer(self, by, at=None):
            """Larger or smaller, around the pointer."""
            w, h = self.area.get_width(), self.area.get_height()
            at = at if at and 0 < at[0] < w else (w / 2, h / 2)
            x, y = self.spot(*at)
            self.zoom = min(6.0, max(1.0, self.zoom * by))
            a, b = self.spot(*at)
            self.pan = [self.pan[0] + x - a, self.pan[1] + y - b] if self.zoom > 1 else [0.0, 0.0]
            self.hold()

        def key(self, _c, k, _code, mods):
            n = (Gdk.keyval_name(k) or "").removeprefix("KP_")
            if mods & (Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK):
                return False
            if self.zoom > 1 and n in ("Up", "Down"):
                self.pan[1] += (0.2 if n == "Down" else -0.2) / self.zoom
                self.hold()
            elif n in ("Right", "Down", "Page_Down", "space"):
                self.go(self.turned + 1)
            elif n in ("Left", "Up", "Page_Up", "BackSpace"):
                self.go(self.turned - 1)
            elif n == "Home":
                self.go(0)
            elif n == "End":
                self.go(place(max(1, self.n)))
            elif n in ("f", "F", "F11"):
                self.unfullscreen() if self.is_fullscreen() else self.fullscreen()
            elif n == "Escape" and self.zoom > 1 or n == "0":
                self.closer(0)
            elif n == "Escape" and self.is_fullscreen():
                self.unfullscreen()
            elif n in ("plus", "equal", "Add"):
                self.closer(1.35, self.at)
            elif n in ("minus", "Subtract"):
                self.closer(1 / 1.35, self.at)
            elif n in ("c", "C") and not mods & Gdk.ModifierType.CONTROL_MASK:
                self.cute.set_active(not self.cute.get_active())
            elif n in ("d", "D") and not mods & Gdk.ModifierType.CONTROL_MASK:
                self.draw()
            elif n in ("o", "O"):
                self.evened = not self.evened
                self.ready = []
                [self.drop(k) for k in list(self.tex) if not isinstance(k, str)]
                self.ask()  # the photo as it was taken
            elif n in ("w", "q") and mods & Gdk.ModifierType.CONTROL_MASK:
                self.close()
            else:
                return False
            return True

        # one picture of the book
        def realized(self, area):
            area.make_current()
            try:
                if area.get_error():
                    raise RuntimeError(area.get_error().message)
                self.pen = Draw()
                self.tex, self.old = {}, []
                self.ask()
            except Exception as e:
                print("no drawing:", repr(e), flush=True)
                GLib.idle_add(self.instead)

        def gone(self, area):
            self.pen, self.tex, self.old = None, {}, []

        def instead(self):
            subprocess.Popen(
                ["xdg-open", str(next(iter(self.folder.glob("*.pdf")), self.folder))],
                start_new_session=True,
            )
            self.close()

        def face(self, f):
            """(texture, where the picture lies, paper colour, how much of the picture shows)"""
            kind, n = f
            whole = (0.0, 0.0, 1.0, 1.0)
            if kind in ("cover", "back"):
                return self.tex.get(kind), whole, CLOTH, 1.0 if kind in self.tex else 0.0
            t = (self.tex.get((n, 1)) or self.tex.get((n, 0))) if kind == "page" else None
            if kind == "end":
                k = OVER / (1 + 2 * OVER)
                return (
                    self.pen.endpaper,
                    ((1 - n) * OVER / self.A, k, 1 - OVER / self.A, 1 - 2 * k),
                    CLOTH,
                    1.0,
                )
            if not t:
                return None, whole, PAPER, 0.0
            b = self.born.get(n, 0)
            return (
                t,
                fit(*self.sizes[n], self.A),
                PAPER,
                0.0 if b is None else smooth((time.monotonic() - b) / 0.6),
            )

        def sheet(self, i, t, twist=0.0, lift=0.0, still=True):
            d = self.pen
            board = float(i in (0, len(self.leaves) - 1))
            a, b = map(self.face, self.leaves[i])
            for unit, x in ((0x84C0, a), (0x84C1, b)):
                d.g.glActiveTexture(unit)
                d.g.glBindTexture(0x0DE1, x[0] or d.nothing)
            d.set(
                T=float(t),
                twist=0.0 if board else float(twist),
                stiff=board,
                board=board,
                last=float(i > 0),
                grow=OVER * board,
                lift=float(lift),
                still=float(still),
                front=0,
                back=1,
                frontAt=a[1],
                backAt=b[1],
                frontTone=a[2],
                backTone=b[2],
                have=(a[3], b[3]),
            )
            d.mesh()

        def rect(self, kind, box, tone, inner, lines=1.0, soft=1.0):
            self.pen.set(
                kind=kind, box=box, tone=tone, inner=inner, lines=float(lines), soft=float(soft)
            )
            self.pen.mesh()

        def render(self, area, _ctx):
            d, k = self.pen, area.get_scale_factor()
            w, h = area.get_width(), area.get_height()
            if not d or min(w, h) < 2:
                return True
            self.upload()
            d.begin(w * k, h * k)
            g, A, L, dark, s = (
                d.g,
                self.A,
                len(self.leaves),
                Adw.StyleManager.get_default().get_dark(),
                self.scale(),
            )
            view = (2 * s / w, 2 * s / h, 1 / FAR, 0.0)
            pan = (self.middle() + self.pan[0], self.pan[1])
            air = {
                i: (self.t[i], self.twist.get(i, 0.0))
                for i in set(self.move) | ({self.hand[0]} if self.hand else set())
                if 0 < self.t.get(i, 0) < 1
            }
            if (
                self.hover > 0.001
                and self.last
                and not self.move
                and not self.hand
                and self.last[0] == (self.turned if self.last[1] else self.turned - 1) < L
            ):
                i, on, low = self.last
                air[i] = (self.hover if on else 1 - self.hover, (1.6 if on else -1.6) * low)
            rest = [i for i in range(L) if i not in air and i not in self.skip]
            left = [i for i in rest if self.now_(i) >= 1]
            right = [i for i in rest if self.now_(i) <= 0]
            g.glClearColor(0.0, 0.0, 0.0, 1.0)
            g.glClear(0x4100)
            d.use(d.flat)
            d.set(view=view, pan=pan)
            b = (pan[0] - w / s / 2, pan[1] - h / s / 2, w / s, h / s)
            self.rect(
                2,
                b,
                (0.125, 0.122, 0.118, 1.0) if dark else (0.875, 0.86, 0.83, 1.0),
                (b[0], b[1], b[0] + b[2], b[1] + b[3]),
            )
            if "cover" not in self.tex and self.waited < 50 and not self.turned:
                d.end()
                return True  # an empty desk until the book has its cover
            x0, x1 = -(A + OVER) * smooth(self.now_(0)), (A + OVER) * (1 - smooth(self.now_(L - 1)))
            for soft, down, much in ((0.10, 0.035, 0.30), (0.018, 0.008, 0.32)):
                self.rect(
                    0,
                    (x0 - 0.3, -0.9, x1 - x0 + 0.6, 1.8),
                    (0.0, 0.0, 0.0, much * (1.5 if dark else 1)),
                    (
                        x0 + soft * 0.4,
                        -0.5 - OVER + down,
                        x1 - soft * 0.4 + 0.01,
                        0.5 + OVER + down,
                    ),
                    soft=soft,
                )
            night = 0.93 if dark else 1.0
            d.use(d.page)
            d.set(A=A, view=view, pan=pan, night=night, casts=min(8, len(air)))
            for j, (i, (t, tw)) in enumerate(list(air.items())[:8]):
                c = [
                    edge(
                        min(1, max(0, t + q * (0 if i in (0, L - 1) else tw) * 2 * t * (1 - t))),
                        i in (0, L - 1),
                    )
                    for q in (-1, 1)
                ]
                d.set(
                    **{
                        f"shade_{j}": (
                            c[0][0] * A,
                            c[1][0] * A,
                            (c[0][1] + c[1][1]) / 2 * A,
                            0.34 * math.sin(math.pi * smooth(t)),
                        )
                    }
                )
            for pile, board, sign in ((left, 0, -1), (right, L - 1, 1)):
                if board not in pile:
                    continue
                d.use(d.page)
                self.sheet(board, float(board == 0))
                n = sum(0 < i < L - 1 for i in pile)
                if n:
                    out = (A + min(0.004 + 0.0012 * n, OVER * 0.72)) * sign
                    a = A * 0.9 * sign
                    d.use(d.flat)
                    self.rect(
                        1,
                        (min(a, out), -0.5, abs(out - a), 1.0),
                        (*(c * night for c in PAPER), 1.0),
                        (A * sign, -0.5, out, 0.5),
                        lines=min(9, n + 1),
                    )
            d.use(d.page)
            if left and left[-1]:
                self.sheet(left[-1], 1.0)
            if right and right[0] < L - 1:
                self.sheet(right[0], 0.0)
            if air:
                g.glClear(0x100)
                g.glEnable(0x0B71)
                for i in sorted(air, key=lambda i: air[i][0]):
                    self.sheet(
                        i,
                        *air[i],
                        lift=0.001 + 0.0008 * (i if air[i][0] > 0.5 else L - i) / L,
                        still=False,
                    )
                g.glDisable(0x0B71)
            d.end()
            return True

    class App(Adw.Application):
        def __init__(self):
            super().__init__(application_id=APP, flags=Gio.ApplicationFlags.NON_UNIQUE)

        def do_activate(self):
            shelf.dress()
            at = sock()
            at.parent.mkdir(parents=True, exist_ok=True)
            at.unlink(missing_ok=True)
            self.srv = Gio.SocketService()
            self.srv.add_address(
                Gio.UnixSocketAddress.new(str(at)),
                Gio.SocketType.STREAM,
                Gio.SocketProtocol.DEFAULT,
                None,
            )
            self.srv.connect("incoming", self.asked)
            self.srv.start()
            self.open_(*self.first) if self.first else self.shelf()

        def open_(self, folder, page):
            w = Book(self, folder, page)
            w.set_visible(True)
            return w  # not present(): that only asks for attention when nobody clicked

        def shelf(self):
            w = next(
                (w for w in self.get_windows() if not isinstance(w, Book)), None
            ) or shelf.window(
                self, lambda f: self.do_({"do": "page", "folder": str(f), "page": 1, "front": True})
            )
            w.present()

        def asked(self, _s, con, _o):
            i = Gio.DataInputStream.new(con.get_input_stream())
            i.read_line_async(0, None, self.answer, con)
            return False

        def answer(self, i, res, con):
            try:
                a = self.do_(json.loads(i.read_line_finish_utf8(res)[0] or "{}"))
            except Exception as e:
                a = {"ok": False, "why": repr(e)}
            try:
                con.get_output_stream().write_all((json.dumps(a) + "\n").encode(), None)
                con.close(None)
            except GLib.Error:
                pass

        def do_(self, m):
            f = Path(m["folder"]).resolve() if m.get("folder") else None
            w = next(
                (w for w in self.get_windows() if isinstance(w, Book) and f in (None, w.folder)),
                None,
            )
            if m.get("do") == "shelf":
                self.shelf()
                return {"ok": True}
            if m.get("do") == "gone":
                w and w.close()
                return {"ok": True}
            if m.get("do") == "look":
                if w:
                    w.note = str(m.get("note") or w.note)
                    w.look()
                return {"ok": True}
            if m.get("do") == "page" and f:
                if not f.is_dir():
                    return {"ok": False, "why": "no such folder"}
                if not w:
                    w = self.open_(f, int(m.get("page") or 1))
                else:
                    w.look()
                    w.go_page(int(m.get("page") or 1))
                    m.get(
                        "front"
                    ) and w.present()  # the open book turns by itself, without taking the keyboard
                return {"ok": True, "window": w.get_title()}
            if m.get("do") != "where":
                return {"ok": False, "why": "unknown"}
            if not w:
                return {"ok": True, "open": False}
            a = {
                "ok": True,
                "open": True,
                "window": w.get_title(),
                "folder": str(w.folder),
                "pages": w.n,
                "kind": w.kind,
                "shown": shown(w.turned, w.n),
                "moving": bool(w.move or w.hand),
            }
            if m.get("more"):
                a.update(
                    frames=[
                        round((q - p) * 1000, 1) for p, q in zip(w.frames, w.frames[1:]) if p and q
                    ],
                    chip=w.pen and w.pen.name,
                    zoom=w.zoom,
                    sharp=sorted(k[0] for k in w.tex if not isinstance(k, str) and k[1]),
                    pictures=len(w.tex),
                    full=w.is_fullscreen(),
                )
                w.frames = []
            return a

    return App


def main(args):
    folder = Path(args[0]).resolve() if args else None
    page = int(args[1]) if len(args) > 1 else 1
    if folder and not folder.is_dir():
        print("No booklet found.")
        return 1
    if (
        a := say(do="page", folder=str(folder), page=page, front=True)
        if folder
        else say(do="shelf")
    ) and a.get("ok"):
        return 0
    if os.path.exists(m := "/usr/share/glvnd/egl_vendor.d/50_mesa.json"):
        # the chip that runs the desktop, never the second card
        os.environ.setdefault("__EGL_VENDOR_LIBRARY_FILENAMES", m)
    a = app()()
    a.first = folder and (folder, page)
    return a.run([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
