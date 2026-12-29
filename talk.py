#!/usr/bin/python3
"""A call that runs on this laptop goes on at the phone: the same call, not a new one. The website or app keeps it and notices nothing, but its loudspeaker and microphone are the phone's now.
For that its sound is led through two silent places of the laptop's own sound system, and both go over the line that call.py uses the other way. The call's window is the picture on the phone; a tap there is a click in it.
Closing it on the phone, or losing the phone, brings the sound back here at once.
talk.py go <line> <window's program> <window's number>: keeps one call there until it ends. talk.py show <port> <number>: the picture, on its own."""
import json, os, re, signal, socket, struct, subprocess, sys, threading, time
from pathlib import Path

HERE, OUT, MIC = Path(__file__).resolve(), "athena_there", "athena_from_there"
WHERE = {"sink": ("sink-inputs", "move-sink-input", "@DEFAULT_SINK@"), "source": ("source-outputs", "move-source-output", "@DEFAULT_SOURCE@")}

def sound(*a):
    try: return subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.TimeoutExpired): return ""

def told(what):
    try: return json.loads(sound("-f", "json", "list", what) or "[]")
    except ValueError: return []

def family(pid):
    """The program and all it started; a browser plays its sound in a program of its own."""
    kids = {}
    for p in Path("/proc").glob("[0-9]*/stat"):
        try: kids.setdefault(int(p.read_text().rsplit(")", 1)[1].split()[1]), []).append(int(p.parent.name))
        except (OSError, IndexError, ValueError): pass
    out, line = set(), [pid]
    while line:
        n = line.pop()
        if n not in out: out.add(n); line += kids.get(n, [])
    return out

def streams(pid):
    """What this program plays and hears now: {"sink": {number: place}, "source": {…}}."""
    mine, out = family(pid), {}
    for k, (what, _, _) in WHERE.items(): out[k] = {s["index"]: s.get(k) for s in told(what) if str(s.get("properties", {}).get("application.process.id", "")).isdigit() and int(s["properties"]["application.process.id"]) in mine and not s.get("corked")}
    return out

def running(pid):
    """A call is what plays and listens at the same time."""
    s = pid and sound("list", "short", "source-outputs").strip() and streams(pid); return bool(s and s["sink"] and s["source"])

def move(item, ctx):
    """Returns (it is there, what to say)."""
    import direct, own
    s = direct.serial(wake=True)
    if not s: return False, own.words("{phone} doesn't answer over Wireless debugging. The call goes on here.")
    p = subprocess.Popen([sys.executable, str(HERE), "go", s, str(ctx.get("pid") or 0), str(ctx.get("num") or 0)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    late = threading.Timer(20, p.terminate); late.start()
    try: said = json.loads(p.stdout.readline() or "{}")
    except ValueError: said = {}
    late.cancel(); return (True, "") if said.get("there") else (False, own.words((said.get("why") or "The call could not be moved.") + " It goes on here."))

class Places:
    """The two silent places. Whatever happens to this program, they go, and the call has its loudspeaker and microphone back."""
    def __init__(self, pid):
        self.pid, self.was, self.modules = pid, {"sink": {}, "source": {}}, []
        self.names = {k: {x["index"]: x["name"] for x in told(k + "s")} for k in WHERE}; self.usual = {k: sound(f"get-default-{k}").strip() for k in WHERE}
        for n in (OUT, MIC):
            m = sound("load-module", "module-null-sink", f"sink_name={n}", "rate=48000", "channels=2", "sink_properties=device.description=Athena").strip()
            if m.isdigit(): self.modules.append(m)
        r, self.w = os.pipe(); os.set_inheritable(r, True)
        subprocess.Popen(["sh", "-c", f"trap '' TERM INT HUP; read x <&{r}; for m in {' '.join(self.modules)}; do pactl unload-module $m; done"], pass_fds=(r,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); os.close(r)
    def good(self): return len(self.modules) == 2
    def lead(self):
        """Also what the call opens later, as after a change of its microphone. Returns whether the call still plays or listens."""
        now, here = streams(self.pid), {k: {x["name"]: x["index"] for x in told(k + "s")} for k in WHERE}
        for k, to in (("sink", OUT), ("source", MIC + ".monitor")):
            for n, at in now[k].items():
                if to in here[k] and at != here[k][to]: self.was[k].setdefault(n, at); sound(WHERE[k][1], str(n), to)
        return bool(now["sink"] or now["source"])
    def back(self):
        for k in WHERE:
            for n in streams(self.pid)[k]:
                old = self.names[k].get(self.was[k].get(n)); sound(WHERE[k][1], str(n), WHERE[k][2] if not old or old == self.usual[k] else old)
        for m in self.modules: sound("unload-module", m)

def go(s, pid, num):
    import call, direct
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    say = lambda **m: print(json.dumps(m), flush=True); line = view = places = None; port = 0
    try:
        port = int(direct.adb("-s", s, "forward", "tcp:0", "localabstract:athena-call")[1].strip() or 0)
        line = call.Sound(s, "here"); view = subprocess.Popen(["/usr/bin/python3", str(HERE), "show", str(port), str(num)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if not line.ready(): return say(there=False, why=line.why or "The phone's microphone could not be used.")
        if "up" not in view.stdout.readline(): return say(there=False, why="The call's picture did not open there.")
        places = Places(pid)
        if not places.good() or not places.lead(): return say(there=False, why="The call's sound could not be moved.")
        line.start(["--device=" + OUT + ".monitor"], ["--device=" + MIC]); view.stdin.write("on\n"); view.stdin.flush(); say(there=True); os.close(1); os.open(os.devnull, os.O_WRONLY)
        still = time.time()
        while view.poll() is None and not line.over.wait(.5):
            if places.lead(): still = time.time()
            elif time.time() - still > 4:
                try: view.stdin.write("over\n"); view.stdin.flush(); view.wait(2)
                except (OSError, subprocess.TimeoutExpired): pass
    finally:
        places and places.back(); line and line.stop()
        if view and view.poll() is None: view.terminate()
        if port: direct.adb("-s", s, "forward", "--remove", f"tcp:{port}")

def show(port, num):
    """The desktop itself gives the window's picture. The next one is sent when the phone has shown the last, so the picture is never late."""
    import gi
    gi.require_version("Gst", "1.0"); from gi.repository import Gio, GLib, Gst
    end = time.time() + 14; s = None; got = b""
    while time.time() < end and not got:   # adb answers at once, also when nobody is there yet
        try: s = socket.create_connection(("127.0.0.1", port), 3); s.settimeout(2); got = s.recv(6)
        except OSError: got = b""
        if not got: time.sleep(.3)
    if not got: return
    s.settimeout(None); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); loop, bus = GLib.MainLoop(), Gio.bus_get_sync(Gio.BusType.SESSION); lock = threading.Lock(); st = {"free": True, "pic": None, "heard": time.time(), "cast": None, "remote": None, "stream": None, "size": None}
    def send(kind, what=b""):
        with lock:
            try: s.sendall(kind + struct.pack(">I", len(what)) + what)
            except OSError: loop.quit()
    def ask(name, path, face, what, sig=None, *a): return bus.call_sync(name, path, face, what, GLib.Variant(sig, a) if sig else None, None, 0, 4000, None).unpack()
    M = "org.gnome.Mutter."
    def flow():
        if st["free"] and st["pic"]: p, st["pic"], st["free"] = st["pic"], None, False; threading.Thread(target=send, args=(b"J", p), daemon=True).start()
        return False
    def fresh(sink):
        b = sink.emit("pull-sample"); c = b.get_caps().get_structure(0); d = b.get_buffer(); st["pic"], st["size"] = d.extract_dup(0, d.get_size()), (c.get_value("width"), c.get_value("height")); GLib.idle_add(flow); return Gst.FlowReturn.OK
    def tap(x, y):
        try:
            with socket.socket(socket.AF_UNIX) as c:   # only when this window can be brought to the front: a click must never land in another
                c.settimeout(1.5); c.connect(os.path.join(os.environ["XDG_RUNTIME_DIR"], "grab-throw", "card.sock")); c.sendall((json.dumps({"do": "raise", "num": num}) + "\n").encode())
                if not json.loads(c.makefile().readline() or "{}").get("ok"): return
            time.sleep(.15); r, (w, h) = st["remote"], st["whole"]
            ask(M + "RemoteDesktop", r, M + "RemoteDesktop.Session", "NotifyPointerMotionAbsolute", "(sdd)", st["stream"], x * w, y * h); time.sleep(.05)
            for down in (True, False): ask(M + "RemoteDesktop", r, M + "RemoteDesktop.Session", "NotifyPointerButton", "(ib)", 0x110, down); time.sleep(.06)
        except (OSError, ValueError, KeyError, TypeError, GLib.Error): pass
    def listen():
        try:
            for l in s.makefile():
                st["heard"] = time.time(); w = l.split()
                if w[:1] == ["ok"]: st["free"] = True; GLib.timeout_add(60, flow)   # some 12 pictures a second
                elif w[:1] == ["tap"] and len(w) == 3 and st["remote"]: threading.Thread(target=tap, args=(float(w[1]), float(w[2])), daemon=True).start()
        except (OSError, ValueError): pass
        loop.quit()
    def orders():
        for l in sys.stdin:
            if l == "on\n": send(b"S")
            if l == "over\n": send(b"E"); break
        time.sleep(.2); loop.quit()
    def picture():
        Gst.init(None); r = ask(M + "RemoteDesktop", "/org/gnome/Mutter/RemoteDesktop", M + "RemoteDesktop", "CreateSession")[0]
        ident = ask(M + "RemoteDesktop", r, "org.freedesktop.DBus.Properties", "Get", "(ss)", M + "RemoteDesktop.Session", "SessionId")[0]
        c = ask(M + "ScreenCast", "/org/gnome/Mutter/ScreenCast", M + "ScreenCast", "CreateSession", "(a{sv})", {"remote-desktop-session-id": GLib.Variant("s", ident)})[0]
        t = ask(M + "ScreenCast", c, M + "ScreenCast.Session", "RecordWindow", "(a{sv})", {"window-id": GLib.Variant("t", num), "cursor-mode": GLib.Variant("u", 0)})[0]
        def born(_b, _w, _p, _f, _s, v):
            pipe = st["cast"] = Gst.parse_launch(f"pipewiresrc path={v.unpack()[0]} do-timestamp=true ! videoconvert name=c ! videoscale ! video/x-raw,width=[16,1280],height=[16,1280],pixel-aspect-ratio=1/1 ! jpegenc quality=72 ! appsink name=a emit-signals=true max-buffers=1 drop=true sync=false")
            def size(pad, _x):
                k = pad.get_current_caps()
                if k: q = k.get_structure(0); st["whole"] = q.get_value("width"), q.get_value("height")
            pipe.get_by_name("c").get_static_pad("sink").connect("notify::caps", size); pipe.get_by_name("a").connect("new-sample", fresh); pipe.set_state(Gst.State.PLAYING)
        bus.signal_subscribe(None, M + "ScreenCast.Stream", "PipeWireStreamAdded", t, None, 0, born); ask(M + "RemoteDesktop", r, M + "RemoteDesktop.Session", "Start"); st["remote"], st["stream"] = r, t
    def alive():
        if time.time() - st["heard"] > 9: loop.quit()   # the phone is out of reach, and nobody should talk to nobody
        threading.Thread(target=send, args=(b"P",), daemon=True).start(); return True
    try: bus.call_sync("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "Inhibit", GLib.Variant("(susu)", ("Athena", 0, "A call goes on at the phone", 4)), None, 0, 2000, None)   # an idle laptop must not fall asleep; ends with this program
    except GLib.Error: pass
    for f in (listen, orders): threading.Thread(target=f, daemon=True).start()
    GLib.timeout_add(2500, alive)
    if num:
        try: picture()
        except GLib.Error as e: print("no picture", e.message, file=sys.stderr, flush=True)
    print("up", flush=True); loop.run(); st["cast"] and st["cast"].set_state(Gst.State.NULL); s.close()

if __name__ == "__main__":
    if sys.argv[1:2] == ["go"]: go(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    elif sys.argv[1:2] == ["show"]: show(int(sys.argv[2]), int(sys.argv[3]))
