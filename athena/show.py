#!/usr/bin/python3
"""This laptop's screen on another device. The other one knocks at the door (door.py) and says
"screen"; the person here allows it once, see screens.py; then pictures go out as H.264 and its
finger comes back.
A sign with "Stop" stays on the screen the whole time. It ends with the lock of this laptop.
Nothing waits in a line: a new picture is made only when the ones before have arrived, and then of
what the screen shows at that moment.

athena show.py check   says in one sentence whether it works here."""

import json, os, struct, subprocess, sys, threading, time
from collections import deque
from athena import HERE, door

SYSTEM = "/usr/bin/python3"  # GStreamer belongs to the system's own Python
JSON, PICTURE = 0, 4  # the same numbers as in Showing.java
SECOND = 30  # pictures
LARGEST = (1920, 1200)
ZERO = "tune=zerolatency speed-preset=superfast key-int-max=900 vbv-buf-capacity=150 threads=4"
# the line, the name of its rate, how many bits one of it is. Only the first was tried
ENCODERS = (
    (f"x264enc name=coder {ZERO} bitrate={{}}", "bitrate", 1000),
    (
        "openh264enc name=coder complexity=low rate-control=bitrate gop-size=900 bitrate={} "
        "! h264parse config-interval=-1",
        "bitrate",
        1,
    ),
    (
        "vah264enc name=coder rate-control=cbr b-frames=0 ref-frames=1 key-int-max=900 "
        "target-usage=7 bitrate={} ! h264parse config-interval=-1",
        "bitrate",
        1000,
    ),
)


class Pace:
    """How many pictures are on their way and how fine they are. Knows nothing of GStreamer."""

    BEST, LEAST = 10_000_000, 800_000  # bits a second
    MOST = 4  # on their way at once
    SLOW, QUICK = 0.11, 0.06  # seconds there and back

    def __init__(self, now=0.0):
        self.rate, self.way, self.off = 6_000_000, 0.0, deque()
        self.changed, self.was = now, 0.0

    def may(self):
        return len(self.off) < self.MOST

    def sent(self, now):
        self.off.append(now)

    def arrived(self, now):
        if not self.off:
            return
        took = now - self.off.popleft()
        self.way = self.way + (took - self.way) * 0.2 if self.way else took

    def change(self, now):
        """The new rate, or None when it stays. Down at once, up again only after calm seconds."""
        late = max(self.way, now - self.off[0] if self.off else 0)
        if late > self.SLOW and self.rate > self.LEAST and now - self.changed > 0.5:
            self.rate = max(self.LEAST, self.rate * 2 // 3)
        elif late < self.QUICK and self.rate < self.BEST and now - self.changed > 3:
            self.rate = min(self.BEST, self.rate * 5 // 4)
        else:
            return None
        self.changed = now
        return self.rate


def fit(wide, high, most):
    """The largest even size of this shape in the other one's screen, never larger than it is."""
    k = min(1, most[0] / wide, most[1] / high)
    return max(2, round(wide * k / 2) * 2), max(2, round(high * k / 2) * 2)


def room(wide, high):
    """What the other screen has room for: it may be turned while it looks, so the long side counts
    for the long side."""
    try:
        long, short = sorted((int(wide), int(high)), reverse=True)
    except (TypeError, ValueError, OverflowError):
        return LARGEST
    return min(LARGEST[0], max(640, long)), min(LARGEST[1], max(360, short))


# the picture: a small program of its own, so that a fault in it never takes the door along


def encoder():
    from gi.repository import Gst

    has = lambda line: all(Gst.ElementFactory.find(p.split()[0]) for p in line.split(" ! "))
    return next((e for e in ENCODERS if has(e[0])), None)


def parts():
    """What is missing here, for a person. None when nothing is."""
    try:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst
    except (ImportError, ValueError):
        return "GStreamer for Python is missing. On Ubuntu and Debian: sudo apt install python3-gst-1.0"
    Gst.init(None)
    if not Gst.ElementFactory.find("pipewiresrc"):
        return "GStreamer can't read the screen here. On Ubuntu and Debian: sudo apt install gstreamer1.0-pipewire"
    if not encoder():
        return "GStreamer can't make H.264 here. On Ubuntu and Debian: sudo apt install gstreamer1.0-plugins-ugly"


class Film:
    """From the screen to H.264. Two lines: the first only keeps the newest picture, the second gets
    one when the pace allows it."""

    def __init__(self, source, most, say):
        from gi.repository import Gst

        self.Gst, self.most, self.say, self.size = Gst, most, say, None
        self.pace, self.lock = Pace(time.monotonic()), threading.Condition()
        self.whole, self.over = True, False
        line, self.rate_, self.unit = encoder()
        self.source = source
        self.hand = Gst.parse_launch(
            "appsrc name=in is-live=true format=time do-timestamp=true ! videoconvertscale "
            "n-threads=2 ! capsfilter name=size ! "
            f"{line.format(self.pace.rate // self.unit)} ! video/x-h264,stream-format=byte-stream,"
            "alignment=au ! appsink name=out sync=false"
        )
        self.into, self.out, self.coder = map(self.hand.get_by_name, ("in", "out", "coder"))
        self.hand.set_state(Gst.State.PLAYING)
        self.open()

    def open(self):
        self.eye = self.Gst.parse_launch(
            f"{self.source} ! appsink name=new sync=false max-buffers=1 drop=true"
        )
        self.new = self.eye.get_by_name("new")
        self.eye.set_state(self.Gst.State.PLAYING)

    def hear(self, m):
        """What the other one says about the pictures."""
        with self.lock:
            if m.get("t") == "ok":
                self.pace.arrived(time.monotonic())
            elif m.get("t") == "whole":
                self.whole = True
            self.lock.notify()

    def end(self):
        with self.lock:
            self.over = True
            self.lock.notify()

    def trouble(self):
        """The first fault of either line, or None."""
        for p in (self.eye, self.hand):
            m = p.get_bus().pop_filtered(self.Gst.MessageType.ERROR | self.Gst.MessageType.EOS)
            if m:
                return m.parse_error()[0].message if m.type == self.Gst.MessageType.ERROR else "end"

    def shape(self, sample):
        """Another size of the screen: the rest of the line follows it."""
        caps = sample.get_caps()
        s = caps.get_structure(0)
        size = s.get_value("width"), s.get_value("height")
        if size == self.size:
            return
        self.size = size
        w, h = fit(*size, self.most)
        self.into.set_property("caps", caps)
        self.hand.get_by_name("size").set_property(
            "caps",
            self.Gst.Caps.from_string(
                f"video/x-raw,format=I420,width={w},height={h},pixel-aspect-ratio=1/1"
            ),
        )
        self.say(JSON, json.dumps({"t": "size", "w": w, "h": h}).encode())

    def push(self, sample, whole):
        Gst = self.Gst
        self.shape(sample)
        if whole:
            ask = Gst.Structure.new_from_string("GstForceKeyUnit,all-headers=(boolean)true")
            self.into.get_static_pad("src").push_event(
                Gst.Event.new_custom(Gst.EventType.CUSTOM_DOWNSTREAM, ask)
            )
        b = sample.get_buffer().copy()
        b.pts = b.dts = b.duration = Gst.CLOCK_TIME_NONE
        self.into.emit("push-buffer", b)

    def deliver(self):
        """What the encoder made goes out at once."""
        Gst = self.Gst
        while s := self.out.emit("pull-sample"):
            b = s.get_buffer()
            whole = not b.has_flags(Gst.BufferFlags.DELTA_UNIT)
            self.say(PICTURE, bytes([whole]) + b.extract_dup(0, b.get_size()))

    def run(self):
        """Until the end. Returns what went wrong, or "". A screen on which nothing moves gives no
        pictures: then the last one is sent again a few times, finer each time, and after that
        once a second."""
        threading.Thread(target=self.deliver, daemon=True).start()
        last, at, again, tries = None, 0.0, 0, 0
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.over or self.pace.may(), 0.5)
                if self.over:
                    return ""
                may, whole = self.pace.may(), self.whole
            if why := self.trouble():
                # PipeWire tells of a new picture a moment before everybody there knows it
                if last or tries > 10:
                    return why
                tries += 1
                self.eye.set_state(self.Gst.State.NULL)
                time.sleep(0.15)
                self.open()
                continue
            now = time.monotonic()
            if (rate := self.pace.change(now)) is not None:
                self.coder.set_property(self.rate_, rate // self.unit)
            if not may:
                continue
            time.sleep(max(0, at + 1 / SECOND - now))
            fresh = self.new.emit("try-pull-sample", 50 * self.Gst.MSECOND)
            again = 0 if fresh else again + 1
            if not (fresh or last and (whole or 2 < again < 9 or time.monotonic() - at > 1)):
                continue
            last = fresh or last
            at = time.monotonic()
            with self.lock:
                self.pace.sent(at)
                if whole:
                    self.whole = False
            self.push(last, whole)


def film(wide, high, begin=None):
    """Runs in the system's Python. Pictures and words go to stdout: length, kind, content. What the
    other device says comes on stdin, a line of JSON each. When stdin ends, so does this."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst

    out, lock = os.fdopen(os.dup(1), "wb", 0), threading.Lock()
    os.dup2(2, 1)  # whatever a library prints doesn't get between the pictures

    def say(kind, body):
        with lock:
            try:
                out.write(struct.pack(">I", len(body) + 1) + bytes([kind]) + body)
            except OSError:
                os._exit(0)

    def no(why):
        say(JSON, json.dumps({"t": "no", "why": why}).encode())
        return 1

    if why := parts():
        return no(why)
    from athena import screencast

    try:
        cast = (begin or screencast.begin)()
    except screencast.No as e:
        return no(str(e))
    f = Film(cast.line(), (int(wide), int(high)), say)
    threading.Thread(target=GLib.MainLoop().run, daemon=True).start()

    def listen():
        for l in sys.stdin:
            f.hear(json.loads(l))
        f.end()

    threading.Thread(target=listen, daemon=True).start()
    why = f.run()
    if why:
        print("film", why, file=sys.stderr, flush=True)
        return no("The laptop stopped showing its screen.")
    return 0


# one look, from start to end. From here on in Athena's own Python


def ours(*args, **more):
    return subprocess.Popen([SYSTEM, str(HERE), "show.py", *args], start_new_session=True, **more)


def missing():
    """Why this laptop can't show its screen, or None."""
    try:
        return ours("parts", stdout=subprocess.PIPE, text=True).communicate(timeout=15)[0].strip()
    except (OSError, subprocess.TimeoutExpired):
        return "GStreamer for Python is missing."


def open_film(wide, high):
    """Starts the pictures: (the program, None) or (None, why not)."""
    p = ours("film", str(wide), str(high), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    late = threading.Timer(75, p.kill)  # the desktop may ask something of its own
    late.start()
    try:
        first = part(p.stdout)
    except (OSError, ValueError, struct.error):
        first = {"t": "no", "why": "The laptop could not show its screen."}
    late.cancel()
    if first.get("t") == "size":
        return p, first
    p.stdin.close()
    p.wait(5)
    return None, str(first.get("why"))


def piece(f):
    """One message of the film."""
    n = f.read(4)
    if len(n) < 4:
        raise OSError("closed")
    return f.read(struct.unpack(">I", n)[0])


def part(f):
    return json.loads(piece(f)[1:])


class Sign:
    """What stays on this screen as long as somebody sees it, with "Stop". The desktop add-on draws
    it; on other desktops, and with an older add-on, it is a message that comes back when somebody
    closes it."""

    def __init__(self, text, stopped):
        self.text, self.stopped, self.off, self.note = text, stopped, False, None
        self.line, a = door.tell("card.sock", 3, do="shown", text=text)
        if self.line and not a.get("ok"):
            self.line.close()
            self.line = None
        threading.Thread(target=self.drawn if self.line else self.message, daemon=True).start()

    def drawn(self):
        self.line.settimeout(None)
        try:
            for l in self.line.makefile("r"):
                if json.loads(l).get("stop"):
                    return self.stopped()
        except (OSError, ValueError):
            pass
        if not self.off:
            self.message()  # the add-on was switched off in the middle

    def message(self):
        order = ["notify-send", "-a", "Athena", "-u", "critical", "--action=stop=Stop"]
        while not self.off:
            began = time.monotonic()
            try:
                self.note = subprocess.Popen(
                    [*order, "Athena", self.text], stdout=subprocess.PIPE, text=True
                )
                said = self.note.communicate()[0].strip()
            except OSError:
                said = "stop"
            if self.off:
                return
            # never without a sign: when none can be shown, nothing else is either
            if said == "stop" or time.monotonic() - began < 0.5:
                return self.stopped()

    def end(self):
        self.off = True
        if self.line:
            try:
                self.line.shutdown(2)
            except OSError:
                pass
            self.line.close()
        if self.note and self.note.poll() is None:
            self.note.terminate()


class Finger:
    """The other one's finger and keys on this screen, over the same way as remote.touch()."""

    def __init__(self):
        self.line = self.said = None

    def able(self):
        """Whether this desktop can do it at all."""
        line, a = door.tell("card.sock", 2, do="touch", able=True)
        line and line.close()
        return bool(a.get("ok") and a.get("at"))

    def do(self, m):
        """False when it was not taken."""
        from athena import remote

        m = remote.move(m)
        if not m:
            return True
        if not self.line:
            self.line, a = door.tell("card.sock", 3, do="touch", begin=True, quiet=True)
            if not self.line or not a.get("ok"):
                self.end()
                return False
            self.said = self.line.makefile("r")
        try:
            self.line.sendall((json.dumps({"do": "touch", **m}) + "\n").encode())
            return bool(json.loads(self.said.readline() or "{}").get("ok"))
        except (OSError, ValueError):
            self.end()
            return False

    def end(self):
        if self.line:
            self.line.close()
        self.line = self.said = None


def arrive(w, line, who):
    """w: {"t": "screen", "w": .., "h": ..}: how large the other one's screen is. who: see
    screens.who. line: a mates.Wire."""
    from athena import locked, screens

    lock, over, why = threading.Lock(), threading.Event(), ["The laptop stopped it."]

    def say(**m):
        with lock:
            line.say(**m)

    def no(text):
        say(t="begun", ok=False, why=text)

    if sys.platform != "linux":
        return no("Only a Linux laptop can show its screen, for now.")
    if locked.now():
        return no("Unlock the laptop first.")
    if text := missing():
        return no(text)
    if text := screens.let_in(who, lambda: say(t="asks")):
        return no(text)
    film_, first = open_film(*room(w.get("w"), w.get("h")))
    if not film_:
        return no(first)
    finger, steers = Finger(), lambda: screens.steers(who)
    able, asking, told = finger.able(), threading.Lock(), [0.0]

    def end(text=None):
        if text:
            why[0] = text
        over.set()

    def send():
        """Pictures on their way out, as they are."""
        try:
            while not over.is_set():
                p = piece(film_.stdout)
                with lock:
                    line.send(p[1:], p[0])
        except (OSError, ValueError):
            end(None if over.is_set() or film_.poll() is None else "The screen went away.")

    def tell(m):
        try:
            film_.stdin.write(json.dumps(m).encode() + b"\n")
            film_.stdin.flush()
        except (OSError, ValueError):
            end()

    def wish():
        """It would like to touch too. One question at a time."""
        if not asking.acquire(blocking=False):
            return
        try:
            ok = able and (steers() or screens.hand_over(who))
            say(t="steer", ok=ok, why="" if ok else NOT if able else screens.NEVER)
        except OSError:
            end()
        finally:
            asking.release()

    def look():
        """Everything that may end it from this side."""
        begun = time.monotonic()
        while not over.wait(0.5):
            if not screens.may(who["mark"]):
                end("The laptop doesn't show its screen to this device any more.")
            elif time.monotonic() - begun > 1:
                begun = time.monotonic()
                try:
                    say(t="here")
                except OSError:
                    end()
        try:
            say(t="over", why=why[0])
            line.s.shutdown(2)
        except OSError:
            pass

    sign = Sign(f"{who['name']} sees this screen", end)
    locked.watch(lambda: end("The laptop was locked."), over=over.is_set)
    n, began = 0, time.monotonic()
    try:
        say(t="begun", ok=True, w=first["w"], h=first["h"], steer=able and steers(), able=able)
        for work in (send, look):
            threading.Thread(target=work, daemon=True).start()
        while not over.is_set():
            m = line.hear()
            t = m.get("t")
            if t in ("ok", "whole"):
                n += t == "ok"
                tell({"t": t})
            elif t == "wish":
                threading.Thread(target=wish, daemon=True).start()
            elif t == "over":
                break
            elif not t and not (able and steers() and finger.do(m)):
                if time.monotonic() - told[0] > 2:
                    told[0] = time.monotonic()
                    say(t="why", text=NOT if able else screens.NEVER)
    finally:
        from athena import diary

        over.set()
        sign.end()
        finger.end()
        try:
            film_.stdin.close()
            film_.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            film_.kill()
        took = time.monotonic() - began
        # numbers only: how quick it was
        diary.note("screen", to=who["kind"], seconds=round(took), a_second=round(n / took, 1))


NOT = "The laptop only lets this device look."


if __name__ == "__main__":
    what = sys.argv[1:2]
    if what == ["film"]:
        os._exit(film(*sys.argv[2:4]))
    elif what == ["parts"]:
        print(parts() or "")
    elif what == ["check"]:
        print(missing() or "Other devices can see this laptop's screen, when you let them")
    else:
        print(__doc__)
        sys.exit(2)
