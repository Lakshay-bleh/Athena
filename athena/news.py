#!/usr/bin/python3
"""Notifications of the phone on this desktop, from the apps you switched on in Athena there.
"Reply" opens a small box, and only its Send sends.
door.py passes them on and starts this when needed. Nothing is written down: when the phone's goes,
the screen locks or this ends, it is gone here too."""

import json, os, socket, subprocess, sys, threading, time
from pathlib import Path
from athena import asone, door

# seconds without any before it ends, and the longest one stays
SOCK, QUIET, KEEP = (
    "news.sock",
    60,
    3600,
)


def locked():
    return "true" in asone.run(
        "gdbus",
        "call",
        "--session",
        "--timeout",
        "2",
        "--dest",
        "org.gnome.ScreenSaver",
        "--object-path",
        "/org/gnome/ScreenSaver",
        "--method",
        "org.gnome.ScreenSaver.GetActive",
    )


def plain(w):
    """Only what is needed, and only so much of it."""
    out = {
        k: " ".join(str(w.get(k) or "").split()) if k != "text" else str(w.get(k) or "").strip()
        for k in ("id", "app", "title", "text")
    }
    return {
        **{k: v[:n] for (k, v), n in zip(out.items(), (40, 60, 120, 600))},
        "t": w["t"],
        "reply": bool(w.get("reply")),
        **({"call": True} if w.get("call") else {}),
    }


def visit(w):
    """What the phone said at the door. Never shown over a locked screen."""
    w = plain(w)
    if not w["id"]:
        return {"ok": False}
    if w["t"] == "news" and locked():
        return {"ok": True, "shown": False}
    s, a = door.tell(SOCK, 3, **w)
    if s:
        s.close()
        return {"ok": True, "shown": bool(a.get("ok"))}
    if w["t"] != "news":
        return {"ok": True, "shown": False}
    subprocess.Popen(
        ["/usr/bin/python3", str(Path(__file__).resolve())],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    end = time.monotonic() + 6
    while time.monotonic() < end:
        time.sleep(0.1)
        s, a = door.tell(SOCK, 3, **w)
        if s:
            s.close()
            return {"ok": True, "shown": bool(a.get("ok"))}
    return {"ok": True, "shown": False}


def send(id_, text):
    """Answers it on the phone, in the app it came from. Returns what went wrong, for a person, or
    None."""
    # this Python may lack what the line needs
    cmd = [
        os.environ.get("ATHENA_PYTHON") or str(asone.HERE / ".venv/bin/python"),
        str(asone.HERE / "asone.py"),
        "reply",
    ]
    try:
        said = (
            subprocess.run(
                cmd,
                input=json.dumps({"id": id_, "text": text}),
                capture_output=True,
                text=True,
                timeout=30,
            )
            .stdout.strip()
            .splitlines()
        )
    except (OSError, subprocess.TimeoutExpired):
        said = []
    last = said[-1] if said else ""
    return (
        None
        if last == "replied"
        else "It is gone on the phone, so nothing was sent."
        if last == "gone"
        else "Not sent. The phone didn't answer."
    )


def dismiss(id_):
    """Swiped away here, so it goes there too."""
    subprocess.Popen(
        [
            os.environ.get("ATHENA_PYTHON") or str(asone.HERE / ".venv/bin/python"),
            str(asone.HERE / "asone.py"),
            "dismiss",
            id_,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


STYLE = """
.news { background: #FFF6F1; }
.news .who { font-family: "Patrick Hand", "Noto Sans"; font-size: 24px; color: #3B1F33; }
.news .said { font-size: 15px; color: #3B1F33; }
.news .wrong { font-size: 14px; color: #CF3826; }
.news button.go { background: #FF9DB5; color: #3B1F33; font-family: "Patrick Hand", "Noto Sans"; font-size: 19px; border-radius: 16px; padding: 3px 24px; }
.news.dark { background: #2A2028; }
.news.dark .who, .news.dark .said { color: #FBEDE8; }
.news.dark .wrong { color: #FF9DB5; }
"""


def main():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk

    NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"

    class Box(Adw.ApplicationWindow):
        """Where an answer is written."""

        def __init__(self, app, w, done):
            super().__init__(
                application=app,
                title=w["app"],
                default_width=430,
                default_height=240,
                resizable=False,
            )
            self.w, self.done = w, done
            self.text = Gtk.Entry(placeholder_text="Reply", hexpand=True)
            self.text.connect("activate", lambda _: self.go())
            self.button = Gtk.Button(label="Send", css_classes=["go"])
            self.button.connect("clicked", lambda _: self.go())
            who, said = (
                Gtk.Label(label=w["title"] or w["app"], xalign=0, ellipsize=3, css_classes=["who"]),
                Gtk.Label(
                    label=w["text"],
                    xalign=0,
                    wrap=True,
                    lines=4,
                    ellipsize=3,
                    vexpand=True,
                    yalign=0,
                    css_classes=["said"],
                ),
            )
            self.wrong = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=["wrong"])
            row = Gtk.Box(spacing=10)
            row.append(self.text)
            row.append(self.button)
            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=10,
                margin_top=4,
                margin_bottom=20,
                margin_start=22,
                margin_end=22,
            )
            for x in (who, said, self.wrong, row):
                box.append(x)
            view = Adw.ToolbarView(
                content=box,
                css_classes=[
                    "news",
                    *(["dark"] if Adw.StyleManager.get_default().get_dark() else []),
                ],
            )
            view.add_top_bar(Adw.HeaderBar())
            self.set_content(view)
            keys = Gtk.EventControllerKey()
            keys.connect(
                "key-pressed", lambda _, k, *a: k == Gdk.KEY_Escape and (self.close() or True)
            )
            self.add_controller(keys)
            self.set_focus(self.text)

        def go(self):
            text = self.text.get_text().strip()
            if not text or not self.button.get_sensitive():
                return
            for x in (self.button, self.text):
                x.set_sensitive(False)
            threading.Thread(
                target=lambda: GLib.idle_add(self.sent, send(self.w["id"], text)), daemon=True
            ).start()

        def sent(self, wrong):
            if wrong is None:
                self.done(self.w["id"])
                self.close()
                return False
            for x in (self.button, self.text):
                x.set_sensitive(True)
            self.wrong.set_text(wrong)
            self.wrong.set_visible(True)
            self.text.grab_focus_without_selecting()
            return False

    class News:
        def __init__(self, app):
            self.pressed = set()
            # what the phone calls it: (number here, what it says, since when)
            self.app, self.shown, self.last = (
                app,
                {},
                time.monotonic(),
            )
            app.hold()
            css = Gtk.CssProvider()
            css.load_from_data(STYLE, -1)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            self.bus.signal_subscribe(NAME, NAME, None, PATH, None, 0, self.happened)
            self.bus.signal_subscribe(
                None,
                "org.gnome.ScreenSaver",
                "ActiveChanged",
                None,
                None,
                0,
                lambda *a: a[5].unpack()[0] and self.clear(),
            )
            path = door.RUN / SOCK
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            self.srv = Gio.SocketService()
            self.srv.add_address(
                Gio.UnixSocketAddress.new(str(path)),
                Gio.SocketType.STREAM,
                Gio.SocketProtocol.DEFAULT,
                None,
            )
            self.srv.connect("incoming", self.asked)
            self.srv.start()
            GLib.timeout_add_seconds(10, self.tidy)

        def asked(self, _, conn, *a):
            lines = Gio.DataInputStream.new(conn.get_input_stream())

            def read(s, r):
                ok = False
                try:
                    w = json.loads(s.read_line_finish_utf8(r)[0] or "{}")
                    if w.get("t") == "news":
                        ok = self.show(w)
                    elif w.get("t") == "newsgone":
                        ok = self.take(w.get("id"))
                except (ValueError, GLib.Error) as e:
                    print("not shown", type(e).__name__, flush=True)
                try:
                    conn.get_output_stream().write_all(
                        (json.dumps({"ok": ok}) + "\n").encode(), None
                    )
                except GLib.Error:
                    pass

            lines.read_line_async(0, None, read)
            self.keep = (conn, lines)
            return True

        def call(self, how, args):
            return self.bus.call_sync(NAME, PATH, NAME, how, args, None, 0, 3000, None)

        def show(self, w):
            """The same one again changes in its place."""
            old = self.shown.get(w["id"], (0,))[0]
            if not old and len(self.shown) > 40:
                return False
            acts = ["reply", "Reply", "default", "Reply"] if w["reply"] else []
            # a call stays until it is taken or over
            hints = {
                "category": GLib.Variant("s", "call.incoming" if w.get("call") else "im.received"),
                **({"urgency": GLib.Variant("y", 2)} if w.get("call") else {}),
            }
            n = self.call(
                "Notify",
                GLib.Variant(
                    "(susssasa{sv}i)",
                    (
                        w["app"],
                        old,
                        "phone-symbolic",
                        w["title"] or w["app"],
                        GLib.markup_escape_text(w["text"], -1),
                        acts,
                        hints,
                        -1,
                    ),
                ),
            ).unpack()[0]
            self.shown[w["id"]] = (n, w, time.monotonic())
            self.last = time.monotonic()
            return True

        def take(self, id_):
            one = self.shown.pop(id_, None)
            self.last = time.monotonic()
            if one:
                try:
                    self.call("CloseNotification", GLib.Variant("(u)", (one[0],)))
                except GLib.Error:
                    pass  # it was gone already
            return bool(one)

        def clear(self):
            for k in list(self.shown):
                self.take(k)
            for x in self.app.get_windows():
                x.close()

        def happened(self, _, sender, path, iface, signal, args):
            n = args.unpack()
            one = next((v for v in self.shown.values() if v[0] == n[0]), None)
            if not one:
                return
            if signal == "ActionInvoked" and one[1]["reply"]:
                self.pressed.add(n[0])
                Box(self.app, one[1], self.take).present()
            elif signal == "NotificationClosed":
                self.shown.pop(one[1]["id"], None)
                self.last = time.monotonic()
                if n[1] == 2 and n[0] not in self.pressed and not one[1].get("call"):
                    # 2: by a person. A press on "Reply" closes it the same way, but there it must
                    # stay until the answer is sent
                    dismiss(one[1]["id"])
                self.pressed.discard(n[0])

        def tidy(self):
            for k, v in list(self.shown.items()):
                if time.monotonic() - v[2] > KEEP:
                    self.take(k)
            if (
                not self.shown
                and not self.app.get_windows()
                and time.monotonic() - self.last > QUIET
            ):
                self.srv.stop()
                (door.RUN / SOCK).unlink(missing_ok=True)
                self.app.quit()
            return True

    app = Adw.Application(application_id="in.grabthrow.News")
    app.connect("activate", lambda a: hasattr(a, "news") or setattr(a, "news", News(a)))
    return app.run([])


if __name__ == "__main__":
    sys.exit(main())
