"""The straight way into the phone: Android's own Wireless debugging, allowed once by you with a
picture code. Only this laptop can use it.
It lets a running call go on here with its own sound and screen, and closes the app that was thrown.
Without it everything else works as before.
direct.py pair: shows the picture code, in Athena's window."""

import json, os, re, secrets, subprocess, sys, threading, time
from pathlib import Path
from athena import own, phone, redmi

APP, HERE = "in.grabthrow.helper", Path(__file__).resolve().parent
KNOWN = Path.home() / ".cache/grab-throw/direct"  # it was allowed once


def adb(*a, t=5):
    try:
        r = subprocess.run(["adb", *a], capture_output=True, text=True, timeout=t)
        return r.returncode == 0, r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def seen(kind, wait=1.5):
    """{name: address} of the phones that announce themselves: "connect" or "pairing". Asked from
    the system's own finder, because the adb of Debian and Ubuntu can't."""
    try:
        out = subprocess.run(
            ["/usr/bin/python3", str(HERE / "direct.py"), "seen", kind, str(wait)],
            capture_output=True,
            text=True,
            timeout=wait + 4,
        ).stdout
        found = json.loads(out or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        found = {}
    for n, a in re.findall(
        r"(\S+)\s+_adb-tls-" + kind + r"\._tcp\.?\s+(\S+:\d+)", adb("mdns", "services")[1]
    ):
        found.setdefault(n, a)
    return found


def browse(kind, wait):
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    found = {}
    loop = GLib.MainLoop()

    def ask(name, *a):
        return bus.call_sync(
            "org.freedesktop.Avahi",
            "/",
            "org.freedesktop.Avahi.Server",
            name,
            GLib.Variant(*a),
            None,
            0,
            3000,
            None,
        )

    def one(_b, _who, _path, _i, _signal, v):
        face, proto, name, kind_, domain, _f = v.unpack()
        try:
            a = ask(
                "ResolveService", "(iisssiu)", (face, proto, name, kind_, domain, 0, 0)
            ).unpack()
            found[name] = f"{a[7]}:{a[8]}"
        except GLib.Error:
            pass  # it has just gone

    bus.signal_subscribe(
        "org.freedesktop.Avahi",
        "org.freedesktop.Avahi.ServiceBrowser",
        "ItemNew",
        None,
        None,
        0,
        one,
    )
    ask(
        "ServiceBrowserNew",
        "(iissu)",
        (-1, 0, "_athena._tcp" if kind == "athena" else f"_adb-tls-{kind}._tcp", "", 0),
    )
    GLib.timeout_add(int(wait * 1000), loop.quit)
    loop.run()
    return found


def here(ip):
    """The open line to this address, as adb calls it."""
    for l in adb("devices", "-l")[1].splitlines():
        m = re.match(r"(\S+)\s+device\b", l)
        if (
            m
            and m[1] != redmi.REDMI
            and (
                m[1].startswith(ip + ":")
                or m[1].startswith("adb-")
                and ip in adb("-s", m[1], "shell", "ip -4 -o addr show scope global")[1]
            )
        ):
            return m[1]


def sweep(ip):
    """A line that died while the phone slept stays in adb's list and keeps a new one from
    opening."""
    for l in adb("devices")[1].splitlines():
        m = re.match(r"(\S+)\s+(?!device\b)\w", l)
        if m and m[1] != redmi.REDMI and m[1].startswith(ip + ":"):
            adb("disconnect", m[1])


def own_port():
    """The Athena app's own port on the phone; adb has no business there."""
    from athena import door

    try:
        return int(door.LINE.read_text())
    except (OSError, ValueError):
        return 0


def serial(wake=False):
    """Finds the phone, and connects when it is only waiting for that. wake: asks the Athena app
    there to switch its side on first. Only for a throw somebody makes, never by itself:
    Android shows a message each time, and that can interrupt what plays."""
    ip = phone.address()
    if not ip or not KNOWN.exists():
        return None
    s = here(ip)
    if s:
        return s
    sweep(ip)
    if wake:
        from athena import door

        try:
            wake = door.ask(ip, "straight", 4).get("ok") is True
        except Exception as e:
            print("not switched on", type(e).__name__, flush=True)
            wake = False  # older than 3.21, or not there
    for n in range(4 if wake else 1):
        if n:
            time.sleep(0.5)
        for a in seen("connect").values():
            if a.startswith(ip + ":"):
                adb("connect", a)
        s = here(ip)
        if s:
            return s


def sh(s, command, t=6):
    return adb("-s", s, "shell", command, t=t)[1]


def tasks(s):
    """Every open app: (its number, its group's number, its name, the display it is on)."""
    out, root, screen = [], None, None
    for l in sh(s, "am stack list").splitlines():
        m = re.match(r"RootTask id=(\d+).*displayId=(\d+)", l)
        if m:
            root, screen = int(m[1]), int(m[2])
            continue
        m = re.match(r"\s+taskId=(\d+): ([\w.]+)/", l)
        if m and root is not None:
            out.append((int(m[1]), root, m[2], screen))
    return out


def close(app):
    """Closes the app on the phone as if you had swiped it away. Its alarms and messages keep
    working. One that shares the screen with another is left alone."""
    if not re.fullmatch(r"[\w.]+", app or "") or app == APP:
        return False
    s = serial(wake=True)
    if not s:
        return False
    mine = [t for t in tasks(s) if t[2] == app and t[3] == 0][:1]
    if not mine or mine[0][0] != mine[0][1]:
        return False
    return end(s, mine[0][0])


def end(s, task):
    """Android takes a moment, and at times a second asking."""
    for _ in range(10):
        sh(s, f"am stack remove {task}")
        if not any(t[0] == task for t in tasks(s)):
            return True
        time.sleep(0.2)
    return False


# Allowing it once
def code():
    """Android's own way: the phone reads the name and the password from the picture, then waits
    under that name."""
    name, word = "athena-" + secrets.token_hex(4), secrets.token_hex(6)
    return name, word, f"WIFI:T:ADB;S:{name};P:{word};;"


def finish(address, word):
    """The phone has read the picture. Returns True when the line is open."""
    if "Successfully paired" not in adb("pair", address, word, t=15)[1]:
        return False
    KNOWN.parent.mkdir(parents=True, exist_ok=True)
    KNOWN.touch()
    ip = address.rsplit(":", 1)[0].strip("[]")
    end = time.time() + 12
    while time.time() < end:
        for a in seen("connect").values():
            if a.startswith(ip + ":"):
                adb("connect", a)
        s = here(ip)
        if s:
            # so that Athena can switch it back on after a restart
            sh(s, f"pm grant {APP} android.permission.WRITE_SECURE_SETTINGS")
            sh(s, "settings put global adb_allowed_connection_time 0")
            # else Android forgets this laptop after a week without it; "Forget" in Wireless
            # debugging still ends it
            return True
        time.sleep(0.5)
    return False


def drawn(text):
    """The code as a PNG. The window's Python may lack what draws it."""
    python = os.environ.get("ATHENA_PYTHON") or str(HERE / ".venv/bin/python")
    return subprocess.run(
        [python, str(HERE / "direct.py"), "drawn"],
        input=text.encode(),
        capture_output=True,
        timeout=20,
        check=True,
    ).stdout


def window(Page):
    """Fills a page of Athena's window, see frame.py."""
    from gi.repository import GLib, Gdk, Gtk

    name, word, text = code()
    stop = [False]

    def show():
        w = Page(
            "Connect the phone",
            '.pair { background: #FFE6EE; color: #8A2F55; } .pair .big { font-family: "Patrick Hand", "Noto Sans"; font-size: 24pt; } .pair .say { font-size: 12pt; } .pair picture { background: white; border-radius: 18px; padding: 14px; } .pair.dark { background: #2A2028; color: #FFC4D1; }',
            ["pair"],
        )
        big, say = (
            Gtk.Label(label="Connect your phone", css_classes=["big"]),
            Gtk.Label(
                label=own.words(
                    "On {phone}: Settings, Developer options, Wireless debugging, then “Pair device with QR code”. Once is enough; it stays until you remove this laptop there."
                ),
                css_classes=["say"],
                wrap=True,
                justify=Gtk.Justification.CENTER,
                max_width_chars=42,
            ),
        )
        pic = Gtk.Picture()
        pic.set_size_request(290, 290)
        pic.set_halign(Gtk.Align.CENTER)
        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            valign=Gtk.Align.CENTER,
            vexpand=True,
            margin_start=26,
            margin_end=26,
            margin_bottom=26,
        )
        for part in (big, say, pic):
            box.append(part)
        w.fill(box)

        def tell(a, b, end):
            big.set_label(a)
            say.set_label(b)
            pic.set_visible(not end)
            end and GLib.timeout_add(3500, lambda: w.close())
            return False

        def wait():
            try:
                png = drawn(text)
            except (OSError, subprocess.SubprocessError):
                GLib.idle_add(
                    tell, "That didn't work", "Athena > Check & fix tells what is missing.", False
                )
                return
            GLib.idle_add(
                lambda: pic.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(png))) and False
            )
            while not stop[0]:
                a = seen("pairing").get(name)
                if a and not stop[0]:
                    GLib.idle_add(tell, "Connecting…", "", False)
                    good = finish(a, word)
                    GLib.idle_add(
                        tell,
                        *(
                            (
                                "Connected!",
                                "It stays that way. Thrown apps close on the phone.",
                                True,
                            )
                            if good
                            else ("That didn't work", "Go back and try once more.", False)
                        ),
                    )
                    return

        w.connect("close-request", lambda *_: stop.__setitem__(0, True))
        w.present()
        threading.Thread(target=wait, daemon=True).start()

    show()


if __name__ == "__main__":
    if sys.argv[1:] == ["pair"]:
        from athena import home

        sys.exit(home.main(["--page", "wireless"]))
    elif sys.argv[1:] == ["drawn"]:
        from athena import meet

        sys.stdout.buffer.write(meet.drawn(sys.stdin.read()))
    elif sys.argv[1:2] == ["seen"]:
        print(json.dumps(browse(sys.argv[2], float(sys.argv[3]))))
