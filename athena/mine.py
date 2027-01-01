#!/usr/bin/python3
"""Your own hand signs for hand control. Shown for two seconds, a sign is kept as 22 numbers: how
far the parts of the hand are from each other. No picture is saved, and nothing leaves this laptop.
The signs that are built in always come first. One of your own is only looked for when the hand has
none of their shapes.
mine.py: the window. mine.py learn: watches for a new sign, one line of JSON for each thing it
sees."""

import collections, json, math, os, signal, subprocess, sys, threading, time
from pathlib import Path
from athena import signs

FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "grab-throw/signs.json"
PAIRS = (
    (0, 4),
    (0, 8),
    (0, 12),
    (0, 16),
    (0, 20),
    (0, 6),
    (0, 10),
    (0, 14),
    (0, 18),
    (4, 8),
    (4, 12),
    (4, 20),
    (8, 12),
    (12, 16),
    (16, 20),
    (8, 20),
    (4, 5),
    (4, 17),
    (8, 5),
    (12, 9),
    (16, 13),
    (20, 17),
)
# so near is the sign itself; two signs must be this far from each other. A fist and a fist with the
# thumb out are .27
SAME, APART = (
    0.16,
    0.24,
)
STILL = 0.075  # how much the numbers may tremble while a sign is learned
SECONDS, ENOUGH, MOST = 1.6, 12, 12  # to stand still; pictures in that time; signs in all
KNOWN = {
    "point": "pointing",
    "two": "two fingers",
    "thumb": "the thumb",
    "open": "the open hand",
    "fist": "the fist",
}


def numbers(w):
    """The same for a left and a right hand, near or far, however it is turned. w: the hand's 21
    points in space."""
    palm = math.dist(w[0], w[9]) or 1
    return [round(math.dist(w[a], w[b]) / palm, 3) for a, b in PAIRS]


def apart(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / len(a))


def load():
    """Only what is whole. A sign whose action is gone does nothing."""
    try:
        l = json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []
    good = lambda s: (
        isinstance(s, dict)
        and s.get("name")
        and s.get("do") in set(signs.DOES.values())
        and isinstance(s.get("is"), list)
        and len(s["is"]) == len(PAIRS)
        and all(isinstance(x, (int, float)) for x in s["is"])
    )
    return [s for s in l if good(s)][:MOST] if isinstance(l, list) else []


def store(l):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(f".{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(l, f, ensure_ascii=False)
    os.replace(new, FILE)


class Own:
    """Reads the built-in signs, and yours where those say nothing."""

    def __init__(self, l=None):
        self.l = load() if l is None else l
        self.does = {f"own {i}": s["do"] for i, s in enumerate(self.l)}

    def read(self, p, w, W=640, H=480):
        said = signs.read(p, w, W, H)
        if said or not self.l or signs.shape(w):
            return said  # also when it is a known shape that points nowhere
        n = numbers(w)
        near = sorted((apart(n, s["is"]), i) for i, s in enumerate(self.l))
        if near[0][0] > SAME or len(near) > 1 and near[1][0] < near[0][0] * 1.3:
            return ""  # between two of yours: neither
        return f"own {near[0][1]}"


def middle(rows):
    return [round(sum(c) / len(c), 3) for c in zip(*rows)]


class Learn:
    """Takes hands until one stands still, and says what is wrong with it."""

    def __init__(self, have):
        self.have, self.rows = have, collections.deque()

    def feed(self, w, t):
        """w: a hand's points in space or None. Returns (how far it is, 0 to 1; the finished numbers
        or None; what is wrong or "")."""
        if w is None:
            if self.rows and t - self.rows[-1][0] > 0.4:
                self.rows.clear()
            return 0, None, ""
        self.rows.append((t, numbers(w), signs.shape(w)))
        while len(self.rows) > 1 and (
            t - self.rows[0][0] > SECONDS or apart(self.rows[0][1], self.rows[-1][1]) > 3 * STILL
        ):
            self.rows.popleft()  # it changed: from here on it counts anew
        long = t - self.rows[0][0]
        share = min(1, long / (SECONDS * 0.9), len(self.rows) / ENOUGH)
        if share < 1:
            return share, None, ""
        m = middle([r[1] for r in self.rows])
        if sum(apart(r[1], m) for r in self.rows) / len(self.rows) > STILL:
            return 0.6, None, "Hold it a little more still."
        why = self.wrong(m)
        return (0 if why else 1), None if why else m, why

    def wrong(self, m):
        """Why these numbers can't be a sign of their own. "" when they can."""
        is_ = collections.Counter(r[2] for r in self.rows)
        name, n = is_.most_common(1)[0]
        for known, n in is_.items():
            if known and n > 0.15 * len(self.rows):
                return f"That is too much like {KNOWN[known]}, which has its use already. Show another one."
        near = min(((apart(m, s["is"]), s["name"]) for s in self.have), default=(9, ""))
        return (
            f"That is too much like your sign “{near[1]}”. Show another one."
            if near[0] < APART
            else ""
        )


def learn(look, read, say, have, clock=time.time, longest=40):
    """Until a sign is learned, the time is over or no picture comes. Returns its numbers or
    None."""
    began, bad, l, told = clock(), 0, Learn(have), ""
    while (t := clock()) - began < longest:
        frame = read()
        if frame is None:
            bad += 1
            if bad > 20:
                say({"t": "no", "why": "The camera gives no picture."})
                return None
            time.sleep(0.02)
            continue
        bad, t = 0, clock()
        seen = look(frame, int((t - began) * 1000))
        share, done, why = l.feed(seen[1] if seen else None, t)
        # mirrored, as people know themselves
        say(
            {
                "t": "hand",
                "share": round(share, 2),
                "at": [[round(1 - x, 3), round(y, 3)] for x, y, *_ in seen[0]] if seen else [],
            }
        )
        if why != told and (why or share == 0):
            told = why
            say({"t": "why", "why": why})
        if done:
            say({"t": "learned", "is": done})
            return done
    say({"t": "no", "why": "No new sign was seen. Try again with more light."})
    return None


def watch(say=lambda m: print(json.dumps(m), flush=True)):
    """With the same camera as hand control, and never at the same time as that or a throw. A throw
    ends it."""
    import fcntl
    from athena import control, pick, throw

    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    lock = open(pick.RUN / "lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return say(
            {"t": "no", "why": "The camera is busy with a throw or hand control. End that first."}
        )
    camera = control.Camera()
    off = lambda *_: (camera.stop_phone(), os._exit(0))
    signal.signal(signal.SIGUSR1, off)
    signal.signal(signal.SIGTERM, off)
    lock.truncate(0)
    lock.write(f"{os.getpid()} hands")
    lock.flush()
    threading.Thread(
        target=lambda: (sys.stdin.read(), off()), daemon=True
    ).start()  # the window was closed
    try:
        os.environ["OPENCV_LOG_LEVEL"] = "OFF"
        import cv2

        if wrong := camera.start(cv2):
            return say({"t": "no", "why": wrong})
        look = control.finder(cv2).look
        say({"t": "ready"})
        learn(look, camera.read, say, load())
    except Exception as e:
        print("not learned", repr(e), file=sys.stderr)
        say({"t": "no", "why": "That didn't work. Try again."})
    finally:
        camera.stop()
        lock.truncate(0)


# the window

STYLE = """window.mine { background: #FFF6F1; color: #3B1F33; }
.mine .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 30px; } .mine .say { font-size: 16px; }
.mine .row { background: white; border-radius: 16px; padding: 10px 16px; font-size: 16px; } .mine .hand { background: white; border-radius: 18px; }
.mine button.go { background: #FF9DB5; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 19px; border-radius: 16px; padding: 3px 20px; }"""
BONES = (
    (0, 1, 2, 3, 4),
    (0, 5, 6, 7, 8),
    (5, 9, 10, 11, 12),
    (9, 13, 14, 15, 16),
    (0, 17, 18, 19, 20),
    (13, 17),
)
WORDS = {
    "next": "Next slide",
    "previous": "Slide back",
    "louder": "Louder",
    "quieter": "Quieter",
    "scroll up": "Scroll up",
    "scroll down": "Scroll down",
    "screenshot": "Screenshot",
    "play": "Play or pause",
    "mirror": "Show the phone's screen",
}


def window():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk

    app = Adw.Application(application_id="in.grabthrow.Mine")
    acts = list(dict.fromkeys(signs.DOES.values()))
    run = [None]

    def show(app):
        if app.get_active_window():
            app.get_active_window().present()
            return
        css = Gtk.CssProvider()
        css.load_from_data(STYLE, -1)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        w = Adw.ApplicationWindow(
            application=app,
            title="My hand signs",
            default_width=480,
            default_height=640,
            css_classes=["mine"],
        )
        text = lambda cls: Gtk.Label(
            css_classes=[cls], wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=42
        )
        big, say, rows = (
            text("big"),
            text("say"),
            Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8),
        )
        hand, now = (
            Gtk.DrawingArea(css_classes=["hand"], halign=Gtk.Align.CENTER, visible=False),
            {"at": [], "share": 0},
        )
        hand.set_size_request(320, 240)
        name, what = (
            Gtk.Entry(placeholder_text="A name for it", max_length=24),
            Gtk.DropDown.new_from_strings([WORDS.get(a, a) for a in acts]),
        )
        form = Gtk.Box(spacing=10, visible=False, halign=Gtk.Align.CENTER)
        form.append(name)
        form.append(what)
        go = Gtk.Button(css_classes=["go"], halign=Gtk.Align.CENTER)
        new = [None]
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            valign=Gtk.Align.CENTER,
            vexpand=True,
            margin_start=28,
            margin_end=28,
            margin_bottom=28,
        )
        for x in (big, say, hand, form, rows, go):
            box.append(x)
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False))
        whole.append(Gtk.ScrolledWindow(child=box, vexpand=True))
        w.set_content(whole)

        def draw(_a, c, W, H):
            """The hand as lines, the way it is remembered. The bar below fills while it stands
            still."""
            c.set_source_rgb(0.23, 0.12, 0.2)
            c.set_line_width(5)
            c.set_line_cap(1)
            c.set_line_join(1)
            if now["at"]:
                for b in BONES:
                    for i in b:
                        c.line_to(now["at"][i][0] * W, now["at"][i][1] * H)
                    c.stroke()
            c.set_source_rgb(1, 0.62, 0.71)
            c.set_line_width(8)
            c.move_to(16, H - 14)
            c.line_to(16 + (W - 32) * now["share"], H - 14)
            c.stroke()

        hand.set_draw_func(draw)

        def home(said=""):
            hand.set_visible(False)
            form.set_visible(False)
            l = load()
            big.set_label("My hand signs")
            rows.set_visible(True)
            say.set_label(
                said
                or "Teach hand control (Super+J) a sign of your own. Only numbers of its shape are kept, here on this laptop."
            )
            while r := rows.get_first_child():
                rows.remove(r)
            for s in l:
                r = Gtk.Box(spacing=12, css_classes=["row"])
                r.append(
                    Gtk.Label(
                        label=f"{s['name']}: {WORDS.get(s['do'], s['do'])}",
                        xalign=0,
                        hexpand=True,
                        wrap=True,
                    )
                )
                b = Gtk.Button(
                    icon_name="user-trash-symbolic", tooltip_text="Forget it", css_classes=["flat"]
                )
                b.connect("clicked", lambda _b, s=s: (store([x for x in load() if x != s]), home()))
                r.append(b)
                rows.append(r)
            go.set_label("Teach a sign")
            go.set_visible(len(l) < MOST)
            go.does = teach

        def end():
            p, run[0] = run[0], None
            if p:
                try:
                    p.stdin.close()
                except OSError:
                    pass

        def teach():
            rows.set_visible(False)
            big.set_label("One moment")
            say.set_label("The camera is starting.")
            go.set_label("Cancel")
            go.does = lambda: (end(), home())
            now.update(at=[], share=0)
            p = run[0] = subprocess.Popen(
                [
                    os.environ.get("ATHENA_PYTHON")
                    or str(Path(__file__).resolve().parent / ".venv/bin/python"),
                    os.path.abspath(__file__),
                    "learn",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )

            def read():
                for line in p.stdout:
                    try:
                        GLib.idle_add(heard, p, json.loads(line))
                    except ValueError:
                        pass
                GLib.idle_add(
                    heard, p, {"t": "no", "why": "The camera was needed for something else."}
                )

            threading.Thread(target=read, daemon=True).start()

        def heard(p, m):
            if run[0] is not p:
                return False
            if m["t"] == "ready":
                big.set_label("Show your sign")
                say.set_label("Hold it still until the line is full.")
                hand.set_visible(True)
            elif m["t"] == "hand":
                now.update(at=m["at"], share=m["share"])
                hand.queue_draw()
            elif m["t"] == "why":
                say.set_label(m["why"] or "Hold it still until the line is full.")
            elif m["t"] == "no":
                end()
                home(m["why"])
            elif m["t"] == "learned":
                end()
                new[0] = m["is"]
                big.set_label("Got it")
                say.set_label("What should it do?")
                form.set_visible(True)
                now["share"] = 1
                hand.queue_draw()
                name.set_text(f"Sign {len(load()) + 1}")
                go.set_label("Keep it")
                go.does = keep
            return False

        def keep():
            store(
                [
                    *load(),
                    {
                        "name": name.get_text().strip() or "My sign",
                        "do": acts[what.get_selected()],
                        "is": new[0],
                    },
                ]
            )
            home("It works the next time you press Super+J.")

        go.connect("clicked", lambda _b: go.does())
        home()
        w.connect("close-request", lambda _w: (end(), False)[1])
        w.present()

    app.connect("activate", show)
    app.run([])


if __name__ == "__main__":
    watch() if sys.argv[1:] == ["learn"] else window()
