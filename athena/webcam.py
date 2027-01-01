#!/usr/bin/python3
"""The phone as this laptop's webcam and microphone, over Athena's own sealed line. "Use as webcam"
on the phone starts it, see Webcam.java there; door.py brings it here.
The picture goes into a v4l2loopback camera when one is loaded and free, because every app can
choose that. Else it becomes a PipeWire camera. The microphone is a source of the sound system. Both
are there only while the phone sends.
Nothing waits in a line: what comes too late is dropped, so the picture is never behind.

athena webcam check   says in one sentence whether it works here, and what is missing.
athena webcam stop    ends it. The phone's camera goes off too."""

import fcntl, json, os, signal, struct, subprocess, sys, threading, time
from collections import deque
from pathlib import Path
from athena import HERE

RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "grab-throw"
SYSTEM = "/usr/bin/python3"  # GStreamer belongs to the system's own Python
NAME, SINK, SOURCE = "Athena", "athena_phone", "athena_phone_microphone"
JSON, SOUND, PICTURE = 0, 3, 4  # the same numbers as in Webcam.java
WIDE, TALL = 1280, 720
RAW = f"video/x-raw,format=YUY2,width={WIDE},height={TALL},pixel-aspect-ratio=1/1,framerate=60/1"
# one thread: each further one would keep a picture back
DECODERS = (
    "avdec_h264 max-threads=1",
    "h264parse ! openh264dec",
    "h264parse ! vah264dec",
)


# where the picture goes


def loopbacks():
    """Cameras of the v4l2loopback driver that nobody writes to: [(path, name)]. A real camera is
    never opened for this."""
    out = []
    for d in sorted(
        Path("/sys/devices/virtual/video4linux").glob("video*"), key=lambda d: int(d.name[5:] or 0)
    ):
        dev = f"/dev/{d.name}"
        try:
            n = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
            try:
                said = fcntl.ioctl(n, 0x80685600, bytes(104))  # VIDIOC_QUERYCAP
            finally:
                os.close(n)
        except OSError:
            continue
        driver, card = (
            said[a:b].split(b"\0")[0].decode("utf-8", "replace") for a, b in ((0, 16), (16, 48))
        )
        can = struct.unpack_from("I", said, 88)[0]
        if "loopback" in driver and can & 2:
            out.append((dev, card))  # 2: takes a picture. With a writer it no longer says so
    return out


def hands_camera():
    """The camera that watches the hand. It is never taken for this."""
    from athena import lens, own

    return (
        lens.path()
        if own.CAMERA and not own.CAMERA.startswith("/dev/")
        else os.path.realpath(own.CAMERA or "/dev/video10")
    )


def parts():
    """Which GStreamer parts are here. Runs in the system's Python."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    has = lambda line: all(Gst.ElementFactory.find(p.split()[0]) for p in line.split(" ! "))
    return {
        "decoder": next((d for d in DECODERS if has(d)), None),
        "pipewire": has("pipewiresink"),
        "v4l2": has("v4l2sink"),
    }


def look():
    try:
        return json.loads(
            subprocess.run(
                [SYSTEM, str(HERE), "webcam.py", "parts"],
                capture_output=True,
                text=True,
                timeout=15,
            ).stdout
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def where(has=None):
    """(kind, device, its name in other apps), or (None, "", what is missing)."""
    has = has or look()
    if not has:
        return (
            None,
            "",
            "GStreamer for Python is missing. On Ubuntu and Debian: sudo apt install python3-gst-1.0",
        )
    if not has["decoder"]:
        return (
            None,
            "",
            "GStreamer can't read H.264 here. On Ubuntu and Debian: sudo apt install gstreamer1.0-libav",
        )
    mine = [l for l in loopbacks() if os.path.realpath(l[0]) != hands_camera()]
    if mine and has["v4l2"]:
        return "v4l2", *mine[0]
    if has["pipewire"]:
        return "pipewire", "", NAME
    return (
        None,
        "",
        "GStreamer can't make a camera here. On Ubuntu and Debian: sudo apt install gstreamer1.0-pipewire",
    )


def check():
    """(state, one sentence) for Check & fix."""
    kind, _, name = where()
    if kind == "v4l2":
        return "ok", f"The phone can be this laptop's webcam. Apps call it “{name}”"
    if kind:
        return (
            "tip",
            "The phone can be the webcam in apps that take a PipeWire camera. Zoom and most others need the v4l2loopback driver too, see docs/webcam.md",
        )
    return "tip", "The phone can't be the webcam yet. " + name


# the picture: a small program of its own, so that a fault in it never takes the door along


def show(kind, dev):
    """Pictures come on stdin: length, kind, content. When stdin ends, the camera is gone."""
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import Gst

    Gst.init(None)
    has = parts()
    props = f"media.class=Video/Source,media.role=Camera,node.name={SINK}_camera,node.description={NAME}"
    to = (
        f'v4l2sink device="{dev}" sync=false'
        if kind == "v4l2"
        else f'pipewiresink mode=provide sync=false async=false client-name={NAME} stream-properties="properties,{props}"'
    )
    pipe = Gst.parse_launch(
        f"appsrc name=in is-live=true do-timestamp=true format=time caps=video/x-h264,stream-format=byte-stream,alignment=au ! {has['decoder']} ! queue leaky=downstream max-size-buffers=1 max-size-bytes=0 max-size-time=0"
        f" ! videoconvert ! videoflip name=turn ! videoscale add-borders=true ! videoconvert ! {RAW.rsplit(',', 1)[0]} ! appsink name=out sync=false max-buffers=1 drop=true"
    )
    lens = [None]

    def open_():
        """The camera itself, apart from the decoder: when an app asks for a size that isn't there
        PipeWire closes it, and then only this part begins again."""
        # Without drop-allocation PipeWire lends its few buffers to the converter and gets them back
        # late: 2 pictures a second, each 1.6 seconds old, instead of 60 of 17 ms
        p = Gst.parse_launch(
            f"appsrc name=in is-live=true do-timestamp=true format=time max-buffers=1 leaky-type=downstream caps={RAW} ! identity drop-allocation=true ! {to}"
        )
        if p.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            return False
        lens[0] = p
        return True

    def pass_on():
        out = pipe.get_by_name("out")
        while True:
            q = out.emit("pull-sample")
            if not q:
                return
            p = lens[0]
            if p:
                b = q.get_buffer().copy()
                b.pts = b.dts = Gst.CLOCK_TIME_NONE
                p.get_by_name("in").emit("push-buffer", b)

    def mend():
        tries = deque(maxlen=20)
        while True:
            p = lens[0]
            m = p.get_bus().timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.ERROR)
            tries.append(time.monotonic())
            if not m or kind == "v4l2" or len(tries) == 20 and tries[-1] - tries[0] < 10:
                print("trouble", m and m.parse_error()[0].message, file=sys.stderr, flush=True)
                os._exit(1)
            lens[0] = None
            p.set_state(Gst.State.NULL)
            if not open_():
                os._exit(1)

    into, turn, bus, f = (
        pipe.get_by_name("in"),
        pipe.get_by_name("turn"),
        pipe.get_bus(),
        sys.stdin.buffer,
    )
    if not open_() or pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
        print("failed", flush=True)
        return 1
    print("ready", flush=True)

    def trouble():
        m = bus.timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.ERROR)
        if m:
            print("trouble", m.parse_error()[0].message, file=sys.stderr, flush=True)
            os._exit(1)

    for work in (trouble, pass_on, mend):
        threading.Thread(target=work, daemon=True).start()
    while len(n := f.read(4)) == 4:
        p = f.read(struct.unpack(">I", n)[0])
        if p[0] == PICTURE:
            into.emit("push-buffer", Gst.Buffer.new_wrapped(p[2:]))
        elif p[0] == JSON:
            turn.set_property("method", {90: 1, 180: 2, 270: 3}.get(json.loads(p[1:]).get("by"), 0))
    pipe.set_state(Gst.State.NULL)
    return 0


class Feed:
    """Pictures on their way into the camera. Each builds on the one before, so when too many wait
    they all go, and the phone is asked for a whole one."""

    MOST = 6

    def __init__(self, out, whole, gone):
        self.out, self.whole, self.gone = out, whole, gone
        self.line, self.more, self.lost, self.off = deque(), threading.Condition(), True, False
        self.thread = threading.Thread(target=self._go, daemon=True)
        self.thread.start()

    def put(self, p):
        """p: kind, whether it stands alone, content; or words about the picture, which are never
        dropped."""
        ask = False
        with self.more:
            if p[0] == PICTURE:
                if sum(q[0] == PICTURE for q in self.line) >= self.MOST:
                    self.line = deque(q for q in self.line if q[0] != PICTURE)
                    self.lost = True
                if self.lost and not p[1]:
                    ask = True
                else:
                    self.lost = False
                    self.line.append(p)
            else:
                self.line.append(p)
            self.more.notify()
        if ask:
            self.whole()

    def _go(self):
        try:
            while True:
                with self.more:
                    while not self.line and not self.off:
                        self.more.wait()
                    if self.off:
                        return
                    p = self.line.popleft()
                self.out.write(struct.pack(">I", len(p)) + p)
                self.out.flush()
        except (OSError, ValueError):
            self.gone()

    def end(self):
        with self.more:
            self.off = True
            self.more.notify()


# the sound


def pactl(*a):
    try:
        return subprocess.run(
            ["pactl", *a], capture_output=True, text=True, timeout=4
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


class Microphone:
    """A silent place the phone's sound is played into, and a microphone that listens there. A small
    shell takes both away, whatever happens to this program."""

    FORM = [
        "--raw",
        "--format=s16le",
        "--rate=48000",
        "--channels=1",
        "--client-name=Athena",
        "--stream-name=Microphone",
    ]

    def __init__(self, over):
        from athena import talk

        self.modules, self.tool, self.flow = [], None, None
        for old in pactl("list", "short", "modules").splitlines():  # left behind by a crash
            if SINK in old:
                pactl("unload-module", old.split()[0])
        for m in (
            (
                "module-null-sink",
                f"sink_name={SINK}",
                "rate=48000",
                "channels=1",
                f"sink_properties=device.description={NAME}",
            ),
            (
                "module-remap-source",
                f"master={SINK}.monitor",
                f"source_name={SOURCE}",
                f"source_properties=device.description={NAME}",
            ),
        ):
            n = pactl("load-module", *m)
            if n.isdigit():
                self.modules.insert(0, n)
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
        if len(self.modules) == 2:
            try:
                self.tool = subprocess.Popen(
                    ["pacat", "--playback", *self.FORM, "--latency-msec=20", "--device=" + SINK],
                    stdin=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=0,
                )
            except OSError:
                pass
        if self.tool:
            try:
                fcntl.fcntl(self.tool.stdin, fcntl.F_SETPIPE_SZ, 4096)
            except OSError:
                pass
            self.flow = talk.Flow(lambda p: self.tool.stdin.write(p), over)

    def good(self):
        return bool(self.flow)

    def put(self, p):
        self.flow and self.flow.put(p)

    def end(self):
        if self.tool:
            self.tool.terminate()
        if self.w is not None:
            os.close(self.w)
            self.w = None


# whether anybody looks


class Unused:
    """A camera nobody looks at goes off by itself: soon after a meeting, later when none has begun
    yet."""

    NEVER, AFTER = 600, 180

    def __init__(self, now):
        self.last, self.was = now, False

    def over(self, used, now):
        if used:
            self.last, self.was = now, True
        return now - self.last > (self.AFTER if self.was else self.NEVER)


def used(kind, dev, but=()):
    """Whether an app has the camera open. When nobody can tell, it counts as used."""
    if kind == "v4l2":
        for d in Path("/proc").glob("[0-9]*"):
            if int(d.name) in but:
                continue
            try:
                if any(os.readlink(f) == dev for f in (d / "fd").iterdir()):
                    return True
            except OSError:
                pass
        return False
    try:
        all_ = json.loads(
            subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return True
    info = lambda o: o.get("info") or {}
    mine = [
        o["id"] for o in all_ if (info(o).get("props") or {}).get("node.name") == SINK + "_camera"
    ]
    return not mine or any(
        o.get("type", "").endswith(":Link") and info(o).get("output-node-id") in mine for o in all_
    )


# one webcam, from start to end


def running():
    """The small program of the webcam that is on now, or None."""
    try:
        pid = int((RUN / "webcam").read_text())
        return pid if b"webcam.py" in Path(f"/proc/{pid}/cmdline").read_bytes() else None
    except (OSError, ValueError):
        return None


def stop():
    pid = running()
    if not pid:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    end = time.time() + 2
    while running() and time.time() < end:
        time.sleep(0.05)
    return True


def open_camera(kind, dev):
    """Starts the camera. None when it doesn't come up."""
    p = subprocess.Popen(
        [SYSTEM, str(HERE), "webcam.py", "show", kind, dev],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    late = threading.Timer(12, p.kill)
    late.start()
    said = p.stdout.readline().strip()
    late.cancel()
    if said == b"ready":
        return p
    p.kill()
    p.wait()
    return None


def tell(text, stopped):
    """The message with "Stop" on it. Returns the program that shows it."""
    from athena import own

    try:
        p = subprocess.Popen(
            ["notify-send", "-a", "Athena", "--action=stop=Stop", "Athena", own.words(text)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except OSError:
        return None

    def wait():
        if p.stdout.read().strip() == "stop":
            stopped()

    threading.Thread(target=wait, daemon=True).start()
    return p


def arrive(w, hear, say, every=10):
    """w: {"t": "webcam", "mic": bool}. Then sound and pictures, until one side ends."""
    kind, dev, name = where()
    if not kind:
        return say({"t": "begun", "ok": False, "why": name})
    stop()  # the same phone again, after its app was closed in the middle
    camera = open_camera(kind, dev)
    if not camera:
        return say(
            {
                "t": "begun",
                "ok": False,
                "why": "The laptop could not start its camera. Check & fix says more.",
            }
        )
    over, lock, why = threading.Event(), threading.Lock(), ["The laptop ended it."]
    mic = card = feed = slow = None
    n, gaps, began, last = 0, deque(maxlen=20000), 0, 0

    def answer(m):
        try:
            with lock:
                say(m)
        except OSError:
            over.set()

    def end(text=None):
        if text:
            why[0] = text
        over.set()

    asked = [0]

    def whole():
        if time.monotonic() - asked[0] > 0.5:
            asked[0] = time.monotonic()
            answer({"t": "whole"})

    def watch():
        nobody, next_ = Unused(time.monotonic()), time.monotonic() + every
        while not over.wait(0.25):
            if camera.poll() is not None:
                end()
            elif time.monotonic() > next_:
                next_ = time.monotonic() + every
                if nobody.over(used(kind, dev, (camera.pid, os.getpid())), time.monotonic()):
                    end("Nobody on the laptop uses the camera any more.")
        answer({"t": "over", "why": why[0]})

    try:
        RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
        (RUN / "webcam").write_text(str(camera.pid))
        feed = Feed(camera.stdin, whole, end)
        mic = Microphone(threading.Event()) if w.get("mic") else None
        answer(
            {
                "t": "begun",
                "ok": True,
                "name": name,
                "mic": bool(mic and mic.good()),
                **({"driver": False} if kind == "pipewire" else {}),
            }
        )
        threading.Thread(target=watch, daemon=True).start()
        card = tell(
            f"{{phone}} is the webcam now. Choose “{name}” as the camera"
            + (f" and “{NAME}” as the microphone." if mic and mic.good() else "."),
            end,
        )
        began = last = time.monotonic()
        while not over.is_set():
            p = hear()
            if p[0] == SOUND:
                mic and mic.put(p[1:])
            elif p[0] == PICTURE and len(p) > 2:
                answer({"t": "ok"})
                feed.put(p)
                now = time.monotonic()
                n and gaps.append(now - last)
                last = now
                n += 1
            elif p[0] == JSON:
                m = json.loads(p[1:])
                if m.get("t") == "over":
                    break
                if m.get("t") == "turn":
                    feed.put(p)
                    answer({"t": "here"})
                    # once a second, so both know that the other is there
                    slow = [m.get(k) for k in ("made", "way")]
    finally:
        from athena import diary

        gaps = sorted(gaps)
        # numbers only: how quick it was
        diary.note(
            "webcam",
            kind=kind,
            a_second=round(n / max(0.1, last - began), 1) if n else 0,
            gap=[round(1000 * gaps[int(len(gaps) * k)]) for k in (0.5, 0.95, 0.999)]
            if gaps
            else None,
            phone=slow,
        )
        over.set()
        feed and feed.end()
        mic and mic.end()
        if camera.poll() is None:
            camera.terminate()
        if card and card.poll() is None:
            card.terminate()
        try:
            if (RUN / "webcam").read_text() == str(camera.pid):
                (RUN / "webcam").unlink()
        except OSError:
            pass
        camera.wait(5)


if __name__ == "__main__":
    what = sys.argv[1:2]
    if what == ["show"]:
        sys.exit(show(*sys.argv[2:4]))
    elif what == ["parts"]:
        print(json.dumps(parts()))
    elif what == ["check"]:
        print(check()[1])
    elif what == ["stop"]:
        sys.exit(0 if stop() else 1)
    else:
        print(__doc__)
        sys.exit(2)
