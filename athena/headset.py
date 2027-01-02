#!/usr/bin/python3
"""A running call goes on at this laptop, which is a hands-free headset to the phone, like the one
in a car. Android itself then sends the call here, whatever app it belongs to; nobody is called
again.
The phone is paired once, from the Athena app. Nothing has to be switched on for a call, and only
the hands-free part is connected, so music and other sounds stay on the phone.
The call's name, its picture and hanging up go over the Wi-Fi line to the Athena app, see
Headset.java there.
headset.py keep <what the phone said>: holds one call here until it ends. headset.py agent: pairs.
headset.py test: tries the way without a call."""

import json, math, os, queue, re, signal, socket, struct, subprocess, sys, threading, time
from pathlib import Path
from athena import HERE

NOTE = Path(os.environ.get("ATHENA_HEADSET") or Path.home() / ".config/grab-throw/headset.json")
GATE = "0000111f-0000-1000-8000-00805f9b34fb"  # the phone's side of hands-free
ONCE = "Set calls up once: in Athena on {phone}, tap “Calls on the laptop”. This call goes on at {phone}."
ASLEEP = "The laptop can't reach {phone} over Bluetooth. See that Bluetooth is on there."
AGAIN = "{phone} has forgotten this laptop. In Athena there, tap “Calls on the laptop” once more. The call goes on at {phone}."


# ---- Bluetooth, asked from BlueZ. No password is needed for any of this.
def bus(path, iface, method, *a, wait=4):
    """(it worked, the answer or what went wrong)."""
    try:
        r = subprocess.run(
            [
                "busctl",
                "--system",
                "--json=short",
                f"--timeout={wait}",
                "call",
                "org.bluez",
                path,
                iface,
                method,
                *a,
            ],
            capture_output=True,
            text=True,
            timeout=wait + 2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, "timeout"
    if r.returncode:
        return False, r.stderr.strip()
    try:
        return True, json.loads(r.stdout)["data"] if r.stdout.strip() else None
    except (ValueError, KeyError):
        return True, None


def radios():
    """(the adapter's path, what it says, {path: what each known device says})."""
    ok, all = bus("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
    if not ok or not all:
        return None, {}, {}
    plain = lambda d: {k: v.get("data") for k, v in d.items()}
    adapters = {
        p: plain(i["org.bluez.Adapter1"]) for p, i in all[0].items() if "org.bluez.Adapter1" in i
    }
    at = next(iter(sorted(adapters)), None)
    return (
        at,
        adapters.get(at, {}),
        {
            p: plain(i["org.bluez.Device1"])
            for p, i in all[0].items()
            if "org.bluez.Device1" in i and p.startswith(f"{at}/")
        },
    )


def set_radio(at, name, kind, value):
    return bus(
        at, "org.freedesktop.DBus.Properties", "Set", "ssv", "org.bluez.Adapter1", name, kind, value
    )


def noted():
    try:
        a = json.loads(NOTE.read_text())["address"]
        return a if re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", a) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def keep_note(**k):
    old = {}
    try:
        old = json.loads(NOTE.read_text())
    except (OSError, ValueError):
        pass
    NOTE.parent.mkdir(parents=True, exist_ok=True)
    new = NOTE.with_suffix(".new")
    new.write_text(json.dumps({**old, **k}))
    new.chmod(0o600)
    new.replace(NOTE)


def state():
    """What stands between a call and this laptop: "ready", "once" (never set up), "again" (one side
    has forgotten the other), "no radio". Nothing is connected for this."""
    a = noted()
    if not a:
        return "once"
    at, me, known = radios()
    if not at:
        return "no radio"
    d = next((d for d in known.values() if d.get("Address") == a), None)
    return "ready" if d and d.get("Paired") else "again"


class Link:
    """The hands-free line to the phone. Once it is open, a small guard closes it even when this
    program is killed, and the call is back at the phone."""

    def __init__(self, address):
        self.address, self.path, self.was_off, self.guard = address, None, False, None

    def up(self):
        """None when it is open, else why not, for a person."""
        at, me, known = radios()
        if not at:
            return "This laptop has no Bluetooth."
        self.path = next(
            (p for p, d in known.items() if d.get("Address") == self.address and d.get("Paired")),
            None,
        )
        if not self.path:
            return AGAIN
        if not me.get("Powered"):
            if not set_radio(at, "Powered", "b", "true")[0]:
                return "Switch Bluetooth on on the laptop."
            self.was_off = True
            time.sleep(0.5)
        off = (
            f"; busctl --system call org.bluez {at} org.freedesktop.DBus.Properties Set ssv org.bluez.Adapter1 Powered b false"
            if self.was_off
            else ""
        )
        self.guard = subprocess.Popen(
            [
                "sh",
                "-c",
                f"trap '' TERM INT HUP; read x; busctl --system --timeout=5 call org.bluez {self.path} org.bluez.Device1 DisconnectProfile s {GATE}{off}",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        ok, why = bus(self.path, "org.bluez.Device1", "ConnectProfile", "s", GATE, wait=14)
        if ok or "AlreadyConnected" in why or "Already Connected" in why:
            return None
        print("not connected", why, file=sys.stderr, flush=True)
        self.down()
        if re.search(r"key.missing|auth|refused|not.available|unavailable", why, re.I):
            return AGAIN
        return ASLEEP

    def again(self):
        """Tries to open it once more after it broke. The guard is still there."""
        ok, why = bus(self.path, "org.bluez.Device1", "ConnectProfile", "s", GATE, wait=6)
        return ok or "AlreadyConnected" in why or "Already Connected" in why

    def there(self):
        ok, r = bus(
            self.path,
            "org.freedesktop.DBus.Properties",
            "Get",
            "ss",
            "org.bluez.Device1",
            "Connected",
        )
        return bool(ok and r and r[0].get("data"))

    def down(self):
        g, self.guard = self.guard, None
        if g:
            try:
                g.stdin.close()
                g.wait(8)
            except (OSError, subprocess.TimeoutExpired):
                pass


# ---- The sound. PipeWire makes these two streams only while the phone really sends a call, so they
# are the proof that it moved.
def pactl(*a):
    try:
        return subprocess.run(["pactl", *a], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def placed(what, n, name):
    """Whether this stream is at that sink or source."""
    key = "sink" if what == "sink-inputs" else "source"
    try:
        return next(
            s[key] for s in json.loads(pactl("-f", "json", "list", what)) if s["index"] == n
        ) == next(
            p["index"]
            for p in json.loads(pactl("-f", "json", "list", key + "s"))
            if p["name"] == name
        )
    except (ValueError, KeyError, StopIteration):
        return False


class Sound:
    def __init__(self, address):
        self.address, self.key, self.modules, self.at, self.mute, self.lead = (
            address,
            address.replace(":", "_"),
            [],
            (None, None),
            False,
            threading.Lock(),
        )
        self.tries = 0

    def streams(self):
        """The numbers of (the other person's voice, what the phone hears from here)."""

        def find(what):
            try:
                all = json.loads(pactl("-f", "json", "list", what) or "[]")
            except ValueError:
                return None
            return next(
                (
                    s["index"]
                    for s in all
                    if (p := s.get("properties") or {}).get("api.bluez5.address") == self.address
                    or self.key in str(p.get("node.name"))
                ),
                None,
            )

        return find("sink-inputs"), find("source-outputs")

    def here(self):
        return all(n is not None for n in self.streams())

    def lead_here(self):
        """Through this laptop's own echo canceller, so the other person doesn't hear themselves.
        Without it the streams go to the usual loudspeaker and microphone by themselves."""
        with self.lead:
            now = self.streams()
            if None in now:
                return False
            if now != self.at:
                self.at, self.tries = now, 0
                pactl("set-source-output-mute", str(now[1]), str(int(self.mute)))
            elif self.tries >= 8 or self.led(now):
                return True  # after that someone wants it elsewhere
            self.tries += 1
            if not self.modules:
                m = pactl(
                    "load-module",
                    "module-echo-cancel",
                    "aec_method=webrtc",
                    "source_name=athena_mic",
                    "sink_name=athena_out",
                    "source_properties=device.description=Athena",
                    "sink_properties=device.description=Athena",
                ).strip()
                if m.isdigit():
                    self.modules.append(m)
            if self.modules:
                pactl("move-sink-input", str(now[0]), "athena_out")
                pactl("move-source-output", str(now[1]), "athena_mic")
            return True

    def led(self, now):
        """Whether both really go through it: right after it was made it may not take them yet."""
        if not self.modules:
            return True
        return placed("sink-inputs", now[0], "athena_out") and placed(
            "source-outputs", now[1], "athena_mic"
        )

    def silent(self, on):
        self.mute = on
        n = self.streams()[1]
        if n is not None:
            pactl("set-source-output-mute", str(n), str(int(on)))

    def stop(self):
        if self.mute:
            self.silent(False)
        for m in self.modules:
            pactl("unload-module", m)
        self.modules = []


class Ear:
    """How loud the other person's voice is that comes out here, 0 to 100, for the bar in the call's
    window and for the diary. It is measured and thrown away, never kept; the microphone is not
    looked at."""

    def __init__(self):
        self.p, self.at, self.now, self.top = None, None, 0, 0

    def follow(self, stream):
        if stream == self.at and self.p and self.p.poll() is None:
            return
        self.stop()
        self.at = stream
        try:
            p = self.p = subprocess.Popen(
                [
                    "parec",
                    f"--monitor-stream={stream}",
                    "--raw",
                    "--format=s16le",
                    "--rate=8000",
                    "--channels=1",
                    "--latency-msec=60",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return

        def read():
            while len(b := p.stdout.read(1600)) == 1600:
                self.now = level(b)
                self.top = max(self.top, self.now)
            self.now = 0
            p.stdout.close()

        threading.Thread(target=read, daemon=True).start()

    def stop(self):
        p, self.p, self.at = self.p, None, None
        if p:
            p.terminate()
            p.wait(2)


def level(pcm):
    """From -50 dB, which is a quiet room, to full."""
    x = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    loud = math.sqrt(sum(v * v for v in x) / max(1, len(x))) / 32768
    return max(0, min(100, round(100 + 40 * math.log10(loud)))) if loud > 0.003 else 0


# ---- WhatsApp can move a call by itself, but only one of a group or of a call link; then it really
# ends on the phone. A call between two people has to come over Bluetooth.
def browser(wait=3, **order):
    """What WhatsApp in Chrome says: "ready", "here", "asked" or "none"."""
    from athena import boxed, pick

    said = []
    for f in boxed.sockets(pick.RUN):
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(wait)
                c.connect(str(f))
                c.sendall(json.dumps({"do": "join", **order}).encode())
                a = json.loads(c.recv(65536) or b"{}")
                said.append(a.get("state") if isinstance(a, dict) else None)
        except (OSError, ValueError):
            pass
    return next((x for x in ("here", "asked", "ready") if x in said), "none")


# ---- The line to the Athena app: who it is, hanging up, the picture of a video call.
class Far:
    """Hears {"t": "call", ...}, ("face", jpeg) and ("look", jpeg). It comes back by itself after
    the app or the Wi-Fi was gone; the sound does not depend on it."""

    def __init__(self, ip, app, video=False):
        self.ip, self.app, self.video, self.heard, self.over, self.s, self.box, self.lock = (
            ip,
            app,
            video,
            queue.Queue(),
            False,
            None,
            None,
            threading.Lock(),
        )
        threading.Thread(target=self._run, daemon=True).start()

    def _open(self):
        import hashlib, hmac
        from athena import door
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key, port = (
            bytes.fromhex(json.loads(door.NOTE.read_text())["key"]),
            int(door.LINE.read_text()),
        )
        s = socket.create_connection((self.ip, port), 3)
        s.settimeout(8)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        theirs, mine = door.exact(s, 16), os.urandom(16)
        s.sendall(mine)
        self.box, self.sent, self.got, self.s = (
            AESGCM(hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest()),
            0,
            0,
            s,
        )
        self.say(ask="call", app=self.app, video=self.video)

    def say(self, **m):
        try:
            with self.lock:
                c = self.box.encrypt(
                    struct.pack(">IQ", 0, self.sent), b"\0" + json.dumps(m).encode(), None
                )
                self.sent += 1
                self.s.sendall(struct.pack(">I", len(c)) + c)
            return True
        except (OSError, AttributeError):
            return False

    def _run(self):
        from athena import door

        while not self.over:
            try:
                self._open()
                while not self.over:
                    (n,) = struct.unpack(">I", door.exact(self.s, 4))
                    if not 17 <= n <= 1 << 22:
                        raise OSError("bad size")
                    p = self.box.decrypt(
                        struct.pack(">IQ", 1, self.got), door.exact(self.s, n), None
                    )
                    self.got += 1
                    if p[0] == 0:
                        self.heard.put(json.loads(p[1:]))
                    elif self.heard.qsize() < 4:
                        # an old picture is of no use
                        self.heard.put(("face" if p[0] == 1 else "look", p[1:]))
            except Exception as e:
                if not self.over:
                    print("line to the phone", type(e).__name__, file=sys.stderr, flush=True)
                    self.heard.put({"t": "lost"})
                    time.sleep(1.5)
            finally:
                self.s and self.s.close()

    def stop(self):
        self.over = True
        try:
            self.s and self.s.close()
        except OSError:
            pass


# ---- One call
def move(w, early=None, front=lambda: None):
    """w: what the phone said. Returns (it is here, what to say), or None when this way was never
    set up."""
    if not noted():
        early and early.cancel()
        return None
    return (early or Early(w)).go()


class Early:
    """Starts to connect while the hand is still on its way, because Bluetooth takes one to three
    seconds. Letting go of this object's line gives everything back."""

    def __init__(self, w):
        self.p = subprocess.Popen(
            [
                sys.executable,
                str(HERE),
                "headset.py",
                "keep",
                json.dumps({k: w.get(k) for k in ("app", "label", "title", "video")}),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
        )

    def go(self, wait=34):
        from athena import own

        late = threading.Timer(wait, self.p.terminate)
        late.start()
        try:
            self.p.stdin.write("go\n")
            self.p.stdin.flush()
            said = json.loads(self.p.stdout.readline() or "{}")
        except (OSError, ValueError):
            said = {}
        late.cancel()
        return (
            (True, "")
            if said.get("here")
            else (
                False,
                own.words(said.get("why") or "The call could not move. It goes on at {phone}."),
            )
        )

    def cancel(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass


OWN_WAY = {"com.whatsapp", "com.whatsapp.w4b"}
WAKE = float(os.environ.get("ATHENA_WAKE", 18))  # seconds a call waits for the phone's Bluetooth


def hint():
    from athena import own

    try:
        subprocess.Popen(
            [
                "notify-send",
                "-e",
                "-a",
                "Athena",
                "-t",
                "12000",
                "Athena",
                own.words(
                    "Bluetooth is off on {phone}. Switch it on there and the call comes over by itself."
                ),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


# seconds: how long a broken line is opened again by itself, and how long to wait in between
TRY, PAUSE = (
    25,
    3,
)


def keep(w):
    """Holds one call. Told "go" on stdin when the hand has let go here; when stdin ends before
    that, everything goes back."""
    from athena import phone, diary

    told = lambda **m: print(json.dumps(m), flush=True)
    go, off = threading.Event(), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: off.set())

    def orders():
        for l in sys.stdin:
            if l.strip() == "go":
                go.set()
        if not go.is_set():
            off.set()

    threading.Thread(target=orders, daemon=True).start()
    link, sound, ear, far, card = Link(noted()), Sound(noted()), Ear(), None, None
    heard, face, group = {}, None, []
    began, how = 0, None
    asked = hinted = False

    def listen():
        nonlocal heard, face
        while not far.heard.empty():
            m = far.heard.get()
            if isinstance(m, tuple):
                face = m if m[0] == "face" else face
                card and card.tell(*m)
            elif m.get("t") == "call":
                heard = m
                card and card.tell(m)
                if w.get("app") in OWN_WAY and m.get("name") and not group:
                    group.append(None)
                    threading.Thread(
                        target=lambda: group.append(browser(name=m["name"])), daemon=True
                    ).start()
            elif m.get("t") == "lost":
                card and card.tell({"t": "lost"})

    try:
        # the phone says whose call it is while the hand is still on its way
        far = Far(phone.address(), w.get("app") or "", bool(w.get("video")))
        why = link.up()
        end = time.time() + WAKE
        # Bluetooth is off there. The phone asks to switch it on, and the call comes as soon as that
        # is done
        while why == ASLEEP and time.time() < end and not off.is_set():
            asked = asked or far.say(do="radio")
            if go.is_set() and not hinted:
                hinted = True
                hint()
            listen()
            off.wait(1)
            why = link.up()
        while not go.wait(0.05):
            if off.is_set():
                return
            listen()
        listen()
        if group:
            end = time.time() + 2.5
            while len(group) < 2 and time.time() < end:
                time.sleep(0.05)
            if group[-1] == "ready" and browser(name=heard["name"], press=True) == "asked":
                end, state = time.time() + 9, ""
                while time.time() < end and state != "here":
                    time.sleep(0.3)
                    state = browser(name=heard["name"])
                diary.note("call in WhatsApp itself", here=state == "here")
                # else Chrome is in front and still wants to know something, such as the microphone
                return told(here=True)
        if why:
            return told(here=False, why=why)
        began = time.time()
        nudged = 0
        # Android may leave the call where it is; then the call's own sound menu is used, on the
        # phone
        while not sound.here():
            t = time.time() - began
            listen()
            if t > 2 + 4 * nudged and nudged < 2:
                nudged += 1
                far.say(do="route", name=socket.gethostname())
            if off.is_set() or t > 11 or heard.get("on") is False and t > 2:
                began = 0
                return told(
                    here=False,
                    why="There is no call in an app now."
                    if heard.get("on") is False
                    else "{phone} didn't hand the call over. Pick Bluetooth in the call's own sound menu there, or go on at {phone}.",
                )
            time.sleep(0.12)
        sound.lead_here()
        card = Card(w, off, far, sound)
        face and card.tell(*face)
        heard and card.tell(heard)
        told(here=True)
        os.close(1)
        os.open(os.devnull, os.O_WRONLY)
        gone = away = last = 0
        trying = None
        breaks = 0
        while not off.wait(0.15) and card.runs():
            listen()
            if heard.get("on") is False:
                how = "ended"
                break
            if sound.lead_here():
                if away:
                    card.tell({"t": "back"})
                gone = away = 0
                ear.follow(sound.at[0])
                card.tell({"t": "level", "at": ear.now})
                continue
            now = time.time()
            gone = gone or now
            if now - gone < 1.5:
                continue
            # still open: somebody chose another place for the sound on the phone, and that is left
            # as it is
            open_ = link.there()
            if not away or away != (1 if open_ else 2):
                breaks += not away
                away = 1 if open_ else 2
                ear.stop()
                card.tell({"t": "away", "why": "chosen" if open_ else "line"})
            busy = trying and trying.is_alive()
            wish = card.wish.is_set()
            if wish and open_:
                card.wish.clear()
                far.say(do="route", name=socket.gethostname())
            elif not open_ and not busy and now - last > PAUSE and (wish or now - gone < TRY):
                card.wish.clear()
                last = now
                trying = threading.Thread(target=link.again, daemon=True)
                trying.start()
        else:
            how = "window closed"
        diary.note(
            "call over", how=how, lasted=round(time.time() - began), loudest=ear.top, breaks=breaks
        )
        card.close()
    finally:
        ear.stop()
        sound.stop()
        link.down()
        far and far.stop()
        card and card.close()


class Card:
    """The call's window, a small program of its own (callcard.py). Closing it gives the call back
    to the phone."""

    def __init__(self, w, off, far, sound):
        self.wish = threading.Event()  # the button that brings the call back here
        self.p = subprocess.Popen(
            [
                "/usr/bin/python3",
                *([c] if (c := os.environ.get("ATHENA_CALLCARD")) else [str(HERE), "callcard.py"]),
                json.dumps(w),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        def read():
            for l in self.p.stdout:
                try:
                    m = json.loads(l)
                except ValueError:
                    continue
                if m.get("do") == "mute":
                    sound.silent(bool(m.get("on")))
                elif m.get("do") == "again":
                    self.wish.set()
                elif m.get("do") in ("hangup", "tap", "watch"):
                    far.say(**m)
            off.set()

        threading.Thread(target=read, daemon=True).start()

    def runs(self):
        return self.p.poll() is None

    def tell(self, m, picture=None):
        """One line of JSON; after a picture's line its bytes follow."""
        try:
            self.p.stdin.write(
                (
                    json.dumps(m if picture is None else {"t": m, "size": len(picture)}) + "\n"
                ).encode()
                + (picture or b"")
            )
            self.p.stdin.flush()
        except (OSError, ValueError):
            pass

    def close(self):
        if self.runs():
            self.p.terminate()


# ---- Setting it up, once, from the phone's app: see visit() in door.py
def pair(bonded=False, wait=60):
    """Yields what the phone's app has to know. bonded: the phone is paired with this laptop
    already."""
    at, me, known = radios()
    if not at:
        yield {"t": "begun", "ok": False, "why": "This laptop has no Bluetooth."}
        return
    if not me.get("Powered") and not set_radio(at, "Powered", "b", "true")[0]:
        yield {"t": "begun", "ok": False, "why": "Switch Bluetooth on on the laptop first."}
        return
    phones = [
        (p, d) for p, d in known.items() if d.get("Paired") and GATE in (d.get("UUIDs") or [])
    ]
    mine = [x for x in phones if x[1]["Address"] == noted()] or (phones if len(phones) == 1 else [])
    hello = {
        "t": "headset",
        "address": me.get("Address"),
        "name": me.get("Alias") or socket.gethostname(),
    }
    if mine and bonded:
        keep_note(address=mine[0][1]["Address"])
        yield {**hello, "paired": True}
        yield {"t": "begun", "ok": True}
        return
    old = next((p for p, d in known.items() if noted() and d.get("Address") == noted()), None)
    if old:
        # the phone has forgotten it, so the old key would only be in the way
        bus(at, "org.bluez.Adapter1", "RemoveDevice", "o", old)
    p = subprocess.Popen(
        ["/usr/bin/python3", str(HERE), "headset.py", "agent", str(wait)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    lines = queue.Queue()
    threading.Thread(
        target=lambda: ([lines.put(l) for l in p.stdout], lines.put(None)), daemon=True
    ).start()
    end = time.time() + wait + 3
    try:
        while time.time() < end:
            try:
                l = lines.get(timeout=4)
            except queue.Empty:
                yield {"t": "wait"}
                continue
            if l is None:
                break
            m = json.loads(l)
            if m["t"] == "open":
                yield hello
            elif m["t"] == "code":
                yield m
            elif m["t"] == "paired":
                keep_note(address=m["address"], tried=None)
                yield {"t": "begun", "ok": True}
                return
        yield {
            "t": "begun",
            "ok": False,
            "why": "The phone and the laptop didn't find each other. Tap again and choose Pair on the phone.",
        }
    finally:
        p.stdin.close()


def undo():
    """The phone says that it was not the one that paired."""
    at, _, known = radios()
    a = noted()
    NOTE.unlink(missing_ok=True)
    for p, d in known.items():
        if a and d.get("Address") == a:
            bus(at, "org.bluez.Adapter1", "RemoveDevice", "o", p)


def agent(wait):
    """Answers BlueZ while the phone pairs. Only the first phone, only now; every wish to connect
    something else, such as music, is turned down."""
    from gi.repository import Gio, GLib

    con = (
        Gio.bus_get_sync(Gio.BusType.SYSTEM)
        if "DBUS_SYSTEM_BUS_ADDRESS" not in os.environ
        else Gio.DBusConnection.new_for_address_sync(
            os.environ["DBUS_SYSTEM_BUS_ADDRESS"],
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None,
            None,
        )
    )
    say = lambda **m: print(json.dumps(m), flush=True)
    loop = GLib.MainLoop()
    who = [None]
    at, me, _ = radios()
    xml = (
        "<node><interface name='org.bluez.Agent1'><method name='Release'/><method name='Cancel'/>"
        + "".join(
            f"<method name='{n}'>"
            + "".join(f"<arg direction='in' type='{t}'/>" for t in a)
            + (f"<arg direction='out' type='{o}'/>" if o else "")
            + "</method>"
            for n, a, o in (
                ("RequestPinCode", "o", "s"),
                ("DisplayPinCode", "os", ""),
                ("RequestPasskey", "o", "u"),
                ("DisplayPasskey", "ouq", ""),
                ("RequestConfirmation", "ou", ""),
                ("RequestAuthorization", "o", ""),
                ("AuthorizeService", "os", ""),
            )
        )
        + "</interface></node>"
    )

    def asked(_c, _s, _p, _i, method, args, call):
        a = args.unpack()
        if method in ("RequestConfirmation", "RequestAuthorization") and who[0] in (None, a[0]):
            who[0] = a[0]
            say(t="code", code=f"{a[1]:06d}" if len(a) > 1 else "")
            return call.return_value(None)
        if method in ("Release", "Cancel"):
            who[0] = None if method == "Cancel" else who[0]
            return call.return_value(None)
        call.return_dbus_error("org.bluez.Error.Rejected", "not now")

    con.register_object(
        "/in/grabthrow/agent", Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], asked, None, None
    )
    ask = lambda path, iface, m, v: con.call_sync(
        "org.bluez", path, iface, m, v, None, 0, 5000, None
    )
    setting = lambda k, v: ask(
        at,
        "org.freedesktop.DBus.Properties",
        "Set",
        GLib.Variant("(ssv)", ("org.bluez.Adapter1", k, v)),
    )
    was = {k: bool(me.get(k)) for k in ("Pairable", "Discoverable")}
    ask(
        "/org/bluez",
        "org.bluez.AgentManager1",
        "RegisterAgent",
        GLib.Variant("(os)", ("/in/grabthrow/agent", "DisplayYesNo")),
    )
    ask(
        "/org/bluez",
        "org.bluez.AgentManager1",
        "RequestDefaultAgent",
        GLib.Variant("(o)", ("/in/grabthrow/agent",)),
    )

    def look():
        d = who[0] and radios()[2].get(who[0])
        if d and d.get("Paired") and GATE in (d.get("UUIDs") or []):
            say(t="paired", address=d["Address"])
            GLib.timeout_add(2500, loop.quit)
            return False  # a moment longer, to turn down what the phone wants to connect now
        return True

    try:
        setting("Pairable", GLib.Variant("b", True))
        setting("Discoverable", GLib.Variant("b", True))
        say(t="open")
        GLib.timeout_add(400, look)
        GLib.timeout_add(int(wait * 1000), loop.quit)
        GLib.io_add_watch(0, GLib.IO_HUP, lambda *_: GLib.timeout_add(2500, loop.quit) and False)
        loop.run()
    finally:
        for k, v in was.items():
            try:
                setting(k, GLib.Variant("b", v))
            except GLib.Error:
                pass


# ---- Trying it without a call: the phone's app plays a note as if it were a call, and listens for
# one from here
RATE, PHONE_NOTE, LAPTOP_NOTE = 16000, 880, 1250


def share(pcm, note, rate=RATE):
    """How much of the sound is this one note, 0 to 1."""
    x = struct.unpack(f"<{len(pcm) // 2}h", pcm[: len(pcm) // 2 * 2])
    whole = sum(v * v for v in x)
    if not x or whole / len(x) < 400:
        return 0
    a = sum(v * math.cos(2 * math.pi * note * i / rate) for i, v in enumerate(x))
    b = sum(v * math.sin(2 * math.pi * note * i / rate) for i, v in enumerate(x))
    return min(1, 2 * (a * a + b * b) / (len(x) * whole))


def listen(stream, seconds=1.2):
    """Records only this one stream, never the microphone."""
    p = subprocess.Popen(
        [
            "parec",
            f"--monitor-stream={stream}",
            "--raw",
            "--format=s16le",
            f"--rate={RATE}",
            "--channels=1",
            "--latency-msec=30",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    t = threading.Timer(seconds + 2, p.kill)
    t.start()
    try:
        b = p.stdout.read(int(seconds * RATE) * 2)
    finally:
        t.cancel()
        p.terminate()
    return b


def test(wait=9):
    """Yields each step as {"state", "text"}. "tone" tells the phone that the line is open."""
    good = lambda t: {"t": "step", "state": "ok", "text": t}
    bad = lambda t: {"t": "step", "state": "you", "text": t}
    from athena import own

    s = state()
    if s in ("once", "again"):
        yield {"t": "again"}  # the phone pairs then, and asks once more
    if s != "ready":
        yield bad(
            {
                "once": "Tap “Calls on the laptop” first",
                "again": "The phone and the laptop have to be paired once more",
                "no radio": "This laptop has no Bluetooth",
            }[s]
        )
        return
    link, sound = Link(noted()), Sound(noted())
    box = None
    try:
        why = link.up()
        if why:
            yield bad(own.words(why.split(" The call")[0]))
            return
        yield good("The laptop reaches your phone over Bluetooth")
        yield {"t": "tone", "note": PHONE_NOTE, "listen": LAPTOP_NOTE}
        end = time.time() + wait
        while not sound.here():
            if time.time() > end:
                yield bad("Your phone didn't send its call sound to the laptop")
                return
            time.sleep(0.15)
        yield good("Call sound arrives on the laptop")
        voice, ear = sound.streams()
        box = pactl(
            "load-module",
            "module-null-sink",
            "sink_name=athena_try",
            "sink_properties=device.description=Athena",
        ).strip()
        for _ in range(15):  # what was just made may not take it yet
            pactl("move-source-output", str(ear), "athena_try.monitor")
            time.sleep(0.1)
            if placed("source-outputs", ear, "athena_try.monitor"):
                break
        play = subprocess.Popen(
            [
                "pacat",
                "--playback",
                "--raw",
                "--format=s16le",
                f"--rate={RATE}",
                "--channels=1",
                "--device=athena_try",
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        def sing():
            try:
                play.stdin.write(
                    b"".join(
                        struct.pack(
                            "<h", int(9000 * math.sin(2 * math.pi * LAPTOP_NOTE * i / RATE))
                        )
                        for i in range(RATE * 7)
                    )
                )
                play.stdin.close()
            except OSError:
                pass

        threading.Thread(target=sing, daemon=True).start()
        heard = max(share(listen(voice), PHONE_NOTE) for _ in range(2))
        yield (
            good("The other person can be heard here")
            if heard > 0.4
            else bad("The line is open, but no sound came through it")
        )
        yield {"t": "sing"}
        time.sleep(3)
        play.terminate()
        if heard > 0.4:
            keep_note(tried=time.strftime("%d %b"))
    finally:
        if box and box.isdigit():
            pactl("unload-module", box)
        sound.stop()
        link.down()


if __name__ == "__main__":
    if sys.argv[1:2] == ["keep"]:
        keep(json.loads(sys.argv[2]))
    elif sys.argv[1:2] == ["agent"]:
        agent(float(sys.argv[2]))
    elif sys.argv[1:2] == ["test"]:
        for x in test():
            print(json.dumps(x), flush=True)
