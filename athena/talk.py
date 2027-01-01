#!/usr/bin/python3
"""A call that runs on this laptop goes on at the phone: the same call, not a new one. The website
or app keeps it and notices nothing, but its loudspeaker and microphone are the phone's now.
For that its sound is led through two silent places of the laptop's own sound system, and both go
over Athena's own sealed line to its app there. Wireless debugging is not needed. The call's window
is the picture on the phone; a tap there is a click in it.
Closing it on the phone, or losing the phone, brings the sound back here at once.
talk.py go <door> <window's program> <window's number>: keeps one call there until it ends. talk.py
show <number>: the picture, on its own."""

import json, os, re, signal, socket, struct, subprocess, sys, threading, time
from collections import deque
from pathlib import Path
from athena import HERE

OUT, MIC = "athena_there", "athena_from_there"
WHERE = {
    "sink": ("sink-inputs", "move-sink-input", "@DEFAULT_SINK@"),
    "source": ("source-outputs", "move-source-output", "@DEFAULT_SOURCE@"),
}


def sound(*a):
    try:
        return subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def told(what):
    try:
        return json.loads(sound("-f", "json", "list", what) or "[]")
    except ValueError:
        return []


def family(pid):
    """The program and all it started; a browser plays its sound in a program of its own."""
    kids = {}
    for p in Path("/proc").glob("[0-9]*/stat"):
        try:
            kids.setdefault(int(p.read_text().rsplit(")", 1)[1].split()[1]), []).append(
                int(p.parent.name)
            )
        except (OSError, IndexError, ValueError):
            pass
    out, line = set(), [pid]
    while line:
        n = line.pop()
        if n not in out:
            out.add(n)
            line += kids.get(n, [])
    return out


def streams(pid):
    """What this program plays and hears now: {"sink": {number: place}, "source": {…}}."""
    mine, out = family(pid), {}
    for k, (what, _, _) in WHERE.items():
        out[k] = {
            s["index"]: s.get(k)
            for s in told(what)
            if str(s.get("properties", {}).get("application.process.id", "")).isdigit()
            and int(s["properties"]["application.process.id"]) in mine
            and not s.get("corked")
        }
    return out


def running(pid):
    """A call is what plays and listens at the same time."""
    s = pid and sound("list", "short", "source-outputs").strip() and streams(pid)
    return bool(s and s["sink"] and s["source"])


waiting = {}  # calls that may go now: their address there, and the door that waits for the phone


def door_for(name):
    """The address the phone calls, with a key for this one call. It travels only over the sealed
    line of the throw."""
    import base64, secrets
    from urllib.parse import quote
    from athena import carry, phone

    key = secrets.token_bytes(32)
    srv = socket.create_server((carry.my_address(phone.address()), 0))
    ip, port = srv.getsockname()[:2]
    url = f"athena:call/{quote(name, safe='')}/{ip}/{port}/{base64.urlsafe_b64encode(key).decode()}"
    waiting.clear()
    waiting[url] = (srv, key)
    return url


def move(item, ctx):
    """The phone has opened its side and calls. Returns (it is there, what to say)."""
    from athena import own

    srv, key = waiting.pop(item["value"], (None, b""))
    if not srv:
        return False, own.words("The call could not be moved. It goes on here.")
    p = subprocess.Popen(
        [
            sys.executable,
            str(HERE),
            "talk.py",
            "go",
            str(srv.fileno()),
            str(ctx.get("pid") or 0),
            str(ctx.get("num") or 0),
        ],
        pass_fds=(srv.fileno(),),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        start_new_session=True,
    )
    srv.close()
    late = threading.Timer(45, p.terminate)
    late.start()  # the phone may have to ask you for its microphone first
    try:
        p.stdin.write(key.hex() + "\n")
        p.stdin.close()
        said = json.loads(p.stdout.readline() or "{}")
    except (OSError, ValueError):
        said = {}
    late.cancel()
    return (
        (True, "")
        if said.get("there")
        else (
            False,
            own.words((said.get("why") or "{phone} didn't take the call.") + " It goes on here."),
        )
    )


class Line:
    """Sealed like every throw, see Wire.java. Both sides always send sound, so silence on it means
    the other one is gone."""

    JSON, CARD, SOUND, QUIET = 0, 1, 3, 6

    def __init__(self, srv, key, patience=40):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.box, self.lock, self.over, self.c = (
            AESGCM(key),
            threading.Lock(),
            threading.Event(),
            None,
        )
        end = time.time() + patience
        while time.time() < end:
            srv.settimeout(max(0.1, end - time.time()))
            try:
                self.c, _ = srv.accept()
            except OSError:
                break
            self.sent = self.got = 0
            self.c.settimeout(self.QUIET)
            self.c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.c.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
            try:
                self.first = self.read()
                return
            except Exception:
                self.c.close()
                self.c = None  # someone else knocked
        self.first = (self.JSON, b"{}")

    def read(self):
        def exact(n):
            b = b""
            while len(b) < n:
                p = self.c.recv(n - len(b))
                if not p:
                    raise OSError("closed")
                b += p
            return b

        (n,) = struct.unpack(">I", exact(4))
        if not 17 <= n <= 1 << 16:
            raise OSError("bad size")
        p = self.box.decrypt(struct.pack(">IQ", 1, self.got), exact(n), None)
        self.got += 1
        return p[0], p[1:]

    def send(self, kind, what):
        try:
            with self.lock:
                c = self.box.encrypt(struct.pack(">IQ", 0, self.sent), bytes([kind]) + what, None)
                self.sent += 1
                self.c.sendall(struct.pack(">I", len(c)) + c)
        except OSError:
            self.over.set()

    def say(self, **m):
        self.send(self.JSON, json.dumps(m).encode())

    def close(self):
        self.over.set()
        try:
            self.c and self.c.shutdown(socket.SHUT_RDWR)
            self.c and self.c.close()
        except OSError:
            pass


class Flow:
    """Sound on its way. What waits longer than it must is thrown away, or both would talk past each
    other after every hiccup of the Wi-Fi."""

    def __init__(self, out, over):
        self.parts, self.more, self.least, self.looks = (
            deque(maxlen=20),
            threading.Condition(),
            99,
            0,
        )
        threading.Thread(target=self._go, args=(out, over), daemon=True).start()

    def put(self, p):
        with self.more:
            self.parts.append(p)
            self.more.notify()
            self.least, self.looks = min(self.least, len(self.parts)), self.looks + 1
            if self.looks == 30:
                for _ in range(self.least - 1):
                    self.parts.popleft()
                self.least, self.looks = 99, 0

    def _go(self, out, over):
        try:
            while not over.is_set():
                with self.more:
                    while not self.parts:
                        if over.is_set():
                            return
                        self.more.wait(0.5)
                    p = self.parts.popleft()
                out(p)
        except (OSError, ValueError):
            over.set()


class Places:
    """The two silent places. Whatever happens to this program, they go, and the call has its
    loudspeaker and microphone back."""

    def __init__(self, pid):
        self.pid, self.was, self.modules = pid, {"sink": {}, "source": {}}, []
        self.names = {k: {x["index"]: x["name"] for x in told(k + "s")} for k in WHERE}
        self.usual = {k: sound(f"get-default-{k}").strip() for k in WHERE}
        for n in (OUT, MIC):
            m = sound(
                "load-module",
                "module-null-sink",
                f"sink_name={n}",
                "rate=48000",
                "channels=2",
                "sink_properties=device.description=Athena",
            ).strip()
            if m.isdigit():
                self.modules.append(m)
        r, self.w = os.pipe()
        os.set_inheritable(r, True)
        subprocess.Popen(
            [
                "sh",
                "-c",
                f"trap '' TERM INT HUP; read x <&{r}; for m in {' '.join(self.modules)}; do pactl unload-module $m; done",
            ],
            pass_fds=(r,),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        os.close(r)

    def good(self):
        return len(self.modules) == 2

    def lead(self):
        """Also what the call opens later, as after a change of its microphone. Returns whether the
        call still plays or listens."""
        now, here = (
            streams(self.pid),
            {k: {x["name"]: x["index"] for x in told(k + "s")} for k in WHERE},
        )
        for k, to in (("sink", OUT), ("source", MIC + ".monitor")):
            for n, at in now[k].items():
                if to in here[k] and at != here[k][to]:
                    self.was[k].setdefault(n, at)
                    sound(WHERE[k][1], str(n), to)
        return bool(now["sink"] or now["source"])

    def back(self):
        for k in WHERE:
            for n in streams(self.pid)[k]:
                old = self.names[k].get(self.was[k].get(n))
                sound(WHERE[k][1], str(n), WHERE[k][2] if not old or old == self.usual[k] else old)
        for m in self.modules:
            sound("unload-module", m)


def go(fd, pid, num):
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    key = bytes.fromhex(sys.stdin.readline().strip())
    srv = socket.socket(fileno=fd)
    say = lambda **m: print(json.dumps(m), flush=True)
    line = view = places = None
    tools = []
    try:
        line = Line(srv, key)
        srv.close()
        first = json.loads(line.first[1])
        if first.get("t") != "ready":
            return say(there=False, why=first.get("why"))
        places = Places(pid)
        if not places.good() or not places.lead():
            line.say(t="over")
            return say(there=False, why="The call's sound could not be moved.")
        form = [
            "--raw",
            "--format=s16le",
            "--rate=48000",
            "--channels=1",
            "--client-name=Athena",
            "--stream-name=Call",
        ]
        hear = subprocess.Popen(
            ["parec", *form, "--latency-msec=10", "--device=" + OUT + ".monitor"],
            stdout=subprocess.PIPE,
            bufsize=0,
        )
        talk = subprocess.Popen(
            ["pacat", "--playback", *form, "--latency-msec=20", "--device=" + MIC],
            stdin=subprocess.PIPE,
            bufsize=0,
        )
        tools = [hear, talk]
        try:
            import fcntl

            fcntl.fcntl(talk.stdin, fcntl.F_SETPIPE_SZ, 4096)
        except OSError:
            pass
        view = (
            subprocess.Popen(
                ["/usr/bin/python3", str(HERE), "talk.py", "show", str(num)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )
            if num
            else None
        )

        def order(l):
            try:
                view.stdin.write(l)
            except (OSError, AttributeError):
                pass

        there, here = (
            Flow(lambda p: line.send(line.SOUND, p), line.over),
            Flow(lambda p: talk.stdin.write(p), line.over),
        )

        def listen():
            while p := hear.stdout.read(960):
                there.put(p)
            line.over.set()

        def heard():
            try:
                while True:
                    kind, p = line.read()
                    if kind == line.SOUND:
                        here.put(p)
                        continue
                    m = json.loads(p)
                    if m.get("t") == "ok":
                        order(b"next\n")
                    elif m.get("t") == "tap":
                        order(b"tap %f %f\n" % (float(m["x"]), float(m["y"])))
            except Exception:
                line.over.set()  # it was closed there, or the phone is out of reach

        def pictures():
            f = os.fdopen(os.dup(view.stdout.fileno()), "rb")
            while len(n := f.read(4)) == 4:
                line.send(line.CARD, f.read(struct.unpack(">I", n)[0]))

        for f in (listen, heard, *([pictures] if view else [])):
            threading.Thread(target=f, daemon=True).start()
        line.say(t="on")
        say(there=True)
        os.close(1)
        os.open(os.devnull, os.O_WRONLY)
        still = time.time()
        while not line.over.wait(0.5):
            if places.lead():
                still = time.time()
            elif time.time() - still > 4:
                line.say(t="over")
                break
    finally:
        places and places.back()
        line and line.close()
        for p in (view, *tools):
            if p and p.poll() is None:
                p.terminate()


def show(num):
    """The desktop itself gives the window's picture. The next one is sent when the phone has shown
    the last, so the picture is never late."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gio, GLib, Gst

    loop, bus = GLib.MainLoop(), Gio.bus_get_sync(Gio.BusType.SESSION)
    st = {"free": True, "pic": None, "remote": None}
    M = "org.gnome.Mutter."

    def ask(name, path, face, what, sig=None, *a):
        return bus.call_sync(
            name, path, face, what, GLib.Variant(sig, a) if sig else None, None, 0, 4000, None
        ).unpack()

    def flow():
        if st["free"] and st["pic"]:
            p, st["pic"], st["free"] = st["pic"], None, False
            try:
                sys.stdout.buffer.write(struct.pack(">I", len(p)) + p)
                sys.stdout.buffer.flush()
            except OSError:
                loop.quit()
        return False

    def fresh(sink):
        d = sink.emit("pull-sample").get_buffer()
        st["pic"] = d.extract_dup(0, d.get_size())
        GLib.idle_add(flow)
        return Gst.FlowReturn.OK

    def desk(**m):
        """The window's share of the desktop's picture; it is brought to the front unless only its
        size is asked."""
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(1.5)
                c.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], "grab-throw", "card.sock"))
                c.sendall((json.dumps({"do": "raise", "num": num, **m}) + "\n").encode())
                return json.loads(c.makefile().readline() or "{}").get("ok")
        except (OSError, ValueError, KeyError):
            pass

    def cut():
        """Without the empty rest beside a window that is smaller than the screen."""
        part, (w, h) = desk(look=True), st["whole"]
        if isinstance(part, list) and len(part) == 2:
            a, b = (min(n, max(16, round(n * float(k)))) for n, k in zip((w, h), part))
            st["cut"] = a, b
            st["cutter"].set_property("right", w - a)
            st["cutter"].set_property("bottom", h - b)
        return True

    def tap(x, y):
        try:
            if not desk():
                # only when this window can be brought to the front: a click must never land in
                # another
                return
            time.sleep(0.15)
            r, (w, h) = st["remote"], st["cut"]
            ask(
                M + "RemoteDesktop",
                r,
                M + "RemoteDesktop.Session",
                "NotifyPointerMotionAbsolute",
                "(sdd)",
                st["stream"],
                x * w,
                y * h,
            )
            time.sleep(0.05)
            for down in (True, False):
                ask(
                    M + "RemoteDesktop",
                    r,
                    M + "RemoteDesktop.Session",
                    "NotifyPointerButton",
                    "(ib)",
                    0x110,
                    down,
                )
                time.sleep(0.06)
        except (OSError, ValueError, KeyError, TypeError, GLib.Error):
            pass

    def orders():
        for l in sys.stdin:
            w = l.split()
            if w == ["next"]:
                st["free"] = True
                GLib.timeout_add(60, flow)  # some 12 pictures a second
            elif w[:1] == ["tap"] and st["remote"]:
                tap(float(w[1]), float(w[2]))
        loop.quit()

    try:
        # an idle laptop must not fall asleep; ends with this program
        bus.call_sync(
            "org.gnome.SessionManager",
            "/org/gnome/SessionManager",
            "org.gnome.SessionManager",
            "Inhibit",
            GLib.Variant("(susu)", ("Athena", 0, "A call goes on at the phone", 4)),
            None,
            0,
            2000,
            None,
        )
    except GLib.Error:
        pass
    Gst.init(None)
    r = ask(
        M + "RemoteDesktop", "/org/gnome/Mutter/RemoteDesktop", M + "RemoteDesktop", "CreateSession"
    )[0]
    ident = ask(
        M + "RemoteDesktop",
        r,
        "org.freedesktop.DBus.Properties",
        "Get",
        "(ss)",
        M + "RemoteDesktop.Session",
        "SessionId",
    )[0]
    c = ask(
        M + "ScreenCast",
        "/org/gnome/Mutter/ScreenCast",
        M + "ScreenCast",
        "CreateSession",
        "(a{sv})",
        {"remote-desktop-session-id": GLib.Variant("s", ident)},
    )[0]
    t = ask(
        M + "ScreenCast",
        c,
        M + "ScreenCast.Session",
        "RecordWindow",
        "(a{sv})",
        {"window-id": GLib.Variant("t", num), "cursor-mode": GLib.Variant("u", 0)},
    )[0]

    def born(_b, _w, _p, _f, _s, v):
        pipe = st["cast"] = Gst.parse_launch(
            f"pipewiresrc path={v.unpack()[0]} do-timestamp=true ! videoconvert name=c ! videocrop name=cut ! videoscale ! video/x-raw,width=[16,1280],height=[16,1280],pixel-aspect-ratio=1/1 ! jpegenc quality=65 ! appsink name=a emit-signals=true max-buffers=1 drop=true sync=false"
        )

        def size(pad, _x):
            k = pad.get_current_caps()
            if k:
                q = k.get_structure(0)
                st["whole"] = st["cut"] = q.get_value("width"), q.get_value("height")
                GLib.idle_add(lambda: cut() and False)

        st["cutter"] = pipe.get_by_name("cut")
        GLib.timeout_add(3000, lambda: cut() if "whole" in st else True)
        pipe.get_by_name("c").get_static_pad("sink").connect("notify::caps", size)
        pipe.get_by_name("a").connect("new-sample", fresh)
        pipe.set_state(Gst.State.PLAYING)

    bus.signal_subscribe(None, M + "ScreenCast.Stream", "PipeWireStreamAdded", t, None, 0, born)
    ask(M + "RemoteDesktop", r, M + "RemoteDesktop.Session", "Start")
    st["remote"], st["stream"] = r, t
    # a laptop without a mouse gets its pointer now, not with the first tap
    ask(
        M + "RemoteDesktop",
        r,
        M + "RemoteDesktop.Session",
        "NotifyPointerMotionRelative",
        "(dd)",
        0.0,
        0.0,
    )
    threading.Thread(target=orders, daemon=True).start()
    loop.run()


if __name__ == "__main__":
    if sys.argv[1:2] == ["go"]:
        go(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    elif sys.argv[1:2] == ["show"]:
        show(int(sys.argv[2]))
