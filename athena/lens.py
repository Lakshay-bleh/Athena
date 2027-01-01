"""Which camera watches the hand on Linux, and how it is opened. Built in or plugged in, whatever
its size, shape or speed: what comes out is always a colour picture of 640x480.
    athena cameras                the cameras of this laptop, and which one is used
    athena cameras use 2          that one from now on; also "auto", or "off" for an old Android
    phone
Nothing is switched on for the list: the driver is only asked what a camera could do.
"camera" in the settings is "auto", a path such as /dev/video0 or /dev/v4l/by-id/...,
"pipewire:NAME", or the address of a network camera."""

import errno, fcntl, json, os, re, select, shutil, socket, struct, subprocess, sys
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit
from athena import own

W, H = 640, 480  # what the hand finder is measured with, and the shape its sums expect
# beside a picture of another shape. Just under eyes.LIT, so that it never makes a dark room look
# light
SHADE = 100
SYS, DEV = Path("/sys/class/video4linux"), Path("/dev")
# the phone as this laptop's webcam, see webcam.py. That one never watches the hand by itself
OURS = "Athena"


# what there is


class Cam(NamedTuple):
    path: str  # /dev/video0, or pipewire:NAME
    name: str
    # camera, capture (card), virtual, infrared, raw, or "" when it gives no pictures at all
    kind: str
    keep: str = ""  # what belongs in the settings: this stays the same when the number changes
    # where it is plugged in. A camera with an infrared eye has two of these entries on one port
    port: str = ""
    fixed: bool = False  # built in
    modes: tuple = ()  # (format, width, height, pictures a second)


# linux/videodev2.h
QUERYCAP, ENUM_FMT, SIZES, SPEEDS, G_FMT, S_FMT = (
    0x80685600,
    0xC0405602,
    0xC02C564A,
    0xC034564B,
    0xC0D05604,
    0xC0D05605,
)
# RAW: the driver leaves the sensor's setup to somebody else, see "raw" below
CAPTURE, TUNER, CONVERTS, RAW = (
    0x1 | 0x1000,
    0x10000,
    0x8000 | 0x4000,
    0x20000000,
)
# infrared and depth
GREY = {
    "GREY",
    "Y10 ",
    "Y12 ",
    "Y14 ",
    "Y16 ",
    "Y10B",
    "Y10P",
    "Y8I ",
    "Y12I",
    "Z16 ",
    "INZI",
    "CNF4",
}
# what OpenCV takes from a camera, the best first: MJPG leaves room on the cable for a second camera
COLOUR = (
    "MJPG",
    "YUYV",
    "JPEG",
    "UYVY",
    "YVYU",
    "NV12",
    "NV21",
    "YU12",
    "YV12",
    "BGR3",
    "RGB3",
    "XR24",
    "AR24",
)
# straight from the sensor
BAYER = {
    "BA81",
    "GBRG",
    "GRBG",
    "RGGB",
    "BYR2",
    "ip3b",
    "ip3g",
    "ip3G",
    "ip3r",
    *(a + b for a in ("BG", "GB", "BA", "GR", "RG") for b in ("10", "12", "14", "16")),
    *(a + b for a in ("pB", "pG", "pg", "pR") for b in ("AA", "CC", "EE")),
    *(a + b + "8" for a in "ab" for b in ("BA", "GA", "gA", "RA")),
}
INFRARED = re.compile(r"\bIR\b|_IR\b|infra-?red|depth|\bToF\b|: .* I$", re.I)
CARD = re.compile(
    r"hdmi|capture|cam ?link|elgato|\bUSB ?(3\.?\d? ?)?Video\b(?!.*cam)|grabber|\bTV\b|DVB", re.I
)


def ask(path):
    """(driver, name, what it can do, its modes), as the driver says it. The camera stays off."""
    n = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        said = fcntl.ioctl(n, QUERYCAP, bytes(104))
        all_, own_ = struct.unpack_from("2I", said, 84)
        can = own_ if all_ & 0x80000000 else all_
        text = lambda a, b: said[a:b].split(b"\0")[0].decode("utf-8", "replace")
        return (
            text(0, 16),
            text(16, 48),
            can,
            _modes(n, 9 if can & 0x1000 else 1)
            if can & CAPTURE and not can & (CONVERTS | RAW)
            else (),
        )
    finally:
        os.close(n)


def _each(n, call, make):
    """The driver counts things up from 0, until it says there is no more."""
    for i in range(200):
        try:
            yield fcntl.ioctl(n, call, make(i))
        except OSError:
            return


def _modes(n, kind):
    out = []
    for f in _each(n, ENUM_FMT, lambda i: struct.pack("2I", i, kind) + bytes(56)):
        code = f[44:48]
        sizes = []
        for s in _each(n, SIZES, lambda i: struct.pack("I4s", i, code) + bytes(36)):
            how, *v = struct.unpack_from("7I", s, 8)
            if how == 1:
                sizes.append(tuple(v[:2]))
                continue
            a, b, x, c, d, y = v  # any size between two, in steps
            sizes += {
                (b, d),
                *(
                    (w, h)
                    for w, h in ((640, 480), (1280, 720))
                    if a <= w <= b
                    and c <= h <= d
                    and not (w - a) % (x or 1)
                    and not (h - c) % (y or 1)
                ),
            }
            break
        for w, h in sizes or [(0, 0)]:
            speeds = []
            for s in (
                _each(n, SPEEDS, lambda i: struct.pack("I4s2I", i, code, w, h) + bytes(36))
                if w
                else ()
            ):
                how, *v = struct.unpack_from("7I", s, 16)
                fast = v[1] / v[0] if v[0] else 0
                if how == 1:
                    speeds.append(fast)
                    continue
                slow = v[3] / v[2] if v[2] else 0
                speeds += [30.0, fast] if slow <= 30 <= fast else [fast]
                break
            out += [(code.decode("latin-1"), w, h, round(x, 2)) for x in speeds or [0]]
    return tuple(out)


def _text(f):
    try:
        return f.read_text().strip()
    except OSError:
        return ""


def _port(name):
    """The device behind /dev/video..., and whether it is built in. For USB that is the whole
    camera, not one of its parts."""
    at = Path(os.path.realpath(SYS / name / "device"))
    usb = next((d for d in (at, *at.parents) if (d / "idVendor").exists()), None)
    return str(usb or at), not usb or _text(usb / "removable") == "fixed"


def _kind(driver, name, can, modes, virtual):
    if not can & CAPTURE or can & CONVERTS:
        return ""
    codes = {m[0] for m in modes}
    if can & RAW or codes and codes <= BAYER:
        return "raw"
    if INFRARED.search(name) or codes and codes <= GREY:
        return "infrared"
    if virtual or "loopback" in driver:
        return "virtual"
    return "capture" if can & TUNER or CARD.search(name) else "camera"


def everything():
    """Every /dev/video..., also those that give no pictures."""
    out = []
    try:
        names = sorted(
            (d.name for d in SYS.iterdir() if re.fullmatch(r"video\d+", d.name)),
            key=lambda n: int(n[5:]),
        )
    except OSError:
        return out  # no camera was ever plugged in
    for n in names:
        path, name, (port, fixed) = str(DEV / n), _text(SYS / n / "name") or n, _port(n)
        virtual = "/virtual/" in os.path.realpath(SYS / n)
        try:
            driver, card, can, modes = ask(path)
            name = card if len(card) > len(name) else name
        except OSError:
            # it may not be asked now; trouble() says why
            driver, can, modes = (
                "",
                0 if _text(SYS / n / "index") not in ("", "0") else 1,
                (),
            )
        half, _, rest = name.partition(": ")
        # "HP Camera: HP Cam" says it twice; "Camera: IR Camera" doesn't
        name = half if rest and half.startswith(rest) else name
        out.append(
            Cam(
                path,
                name,
                _kind(driver, name, can, modes, virtual),
                "",
                port,
                fixed and not virtual,
                modes,
            )
        )
    links = [
        (str(l), os.path.realpath(l))
        for d in ("by-id", "by-path")
        for l in sorted((DEV / "v4l" / d).glob("*"))
    ]
    # these share one by-id name
    twins = lambda c: (
        sum(o.name == c.name and o.kind == c.kind for o in out) > 1
        or any(o.port == c.port and o.kind and o is not c for o in out)
    )
    return [
        c._replace(
            keep=next(
                (
                    l
                    for l, to in links
                    if to == os.path.realpath(c.path) and ("/by-path/" in l or not twins(c))
                ),
                c.path,
            )
        )
        for c in out
    ]


def shared():
    """Cameras that only PipeWire can open: recent Intel laptops give raw pictures of the sensor,
    and libcamera behind PipeWire makes real ones out of them."""
    try:
        said = json.loads(
            subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    out = []
    for o in said if isinstance(said, list) else ():
        p = ((o.get("info") or {}).get("props") or {}) if isinstance(o, dict) else {}
        name = str(p.get("node.name") or "")
        if p.get("media.class") != "Video/Source" or not name.startswith("libcamera_input"):
            continue
        label = str(p.get("node.description") or p.get("node.nick") or "Built-in camera")
        at = p.get("api.libcamera.location")
        out.append(
            (
                at == "back",
                Cam(
                    f"pipewire:{name}",
                    label,
                    "infrared" if INFRARED.search(label) else "camera",
                    f"pipewire:{name}",
                    "",
                    at in ("front", "back"),
                ),
            )
        )
    return [c for _, c in sorted(out, key=lambda x: x[0])]


def cameras():
    """Those that can watch a hand, the best first."""
    here = everything()
    good = [c for c in here if c.kind in ("camera", "capture", "virtual") and c.name != OURS]
    if not any(c.kind == "camera" for c in good):
        good += [c for c in shared() if c.kind == "camera"]
    # then the built-in one looks at the keys
    closed = any("closed" in _text(f) for f in Path("/proc/acpi/button/lid").glob("*/state"))
    return sorted(
        good, key=lambda c: (("camera", "capture", "virtual").index(c.kind), c.fixed == closed)
    )


# which one


def far(setting):
    return bool(re.match(r"[a-z][a-z0-9+.-]*://", setting, re.I))  # the address of a network camera


def shown(setting):
    """How a setting may be shown or written down. The address of a network camera can hold a name
    and a password."""
    return "a network camera" if far(setting) else setting


def choose(setting=None):
    """The camera to open: a Cam, an address or a film as text, or None."""
    want = str(own.CAMERA if setting is None else setting)
    want = f"/dev/video{want}" if want.isdigit() else want
    if far(want) or os.path.isfile(want) and Path(os.path.realpath(want)).parent != DEV:
        return want
    if want.startswith("pipewire:"):
        return Cam(want, "", "camera", want)
    if want == "auto":
        return next(iter(cameras()), None)
    here = everything()
    real = os.path.realpath(want)
    it = next((c for c in here if c.path == real), None)
    if it and it.kind and (it.kind not in ("infrared", "raw") or "/v4l/" in want):
        return it
    number = re.fullmatch(r"/dev/video\d+", want)
    if not it and not number:
        return None  # a certain camera was chosen and isn't plugged in
    all_ = cameras()
    # an entry without pictures, or the infrared eye, belongs to a camera that has them
    near = [c for c in all_ if it and c.port == it.port]
    # a number says little: after replugging it can be another camera, or none
    return next(
        iter(near or (all_ if number else [])), it if it and it.kind == "infrared" else None
    )


def there():
    return choose() is not None


def path():
    """The /dev/video... that watches the hand, or "" when it has none."""
    c = choose()
    return c.path if isinstance(c, Cam) and not c.path.startswith("pipewire:") else ""


# what is wrong


def users(path):
    """Programs that hold this camera, by name. Only one's own can be seen."""
    out = set()
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if int(d.name) != os.getpid() and any(
                os.path.realpath(f) == path for f in (d / "fd").iterdir()
            ):
                out.add(_text(d / "comm"))
        except OSError:
            pass
    return sorted(out - {"", "pipewire", "wireplumber"})  # these two hold every camera, used or not


COVERED = "The camera's picture is black. Is its cover closed, or is it switched off with a key?"


def busy(path):
    """Whether somebody takes pictures with it now. Setting the format it has already changes
    nothing, and is refused then."""
    try:
        n = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as e:
        return e.errno == errno.EBUSY
    try:
        fcntl.ioctl(n, S_FMT, fcntl.ioctl(n, G_FMT, struct.pack("I", 1) + bytes(204)))
        return False
    except OSError as e:
        return e.errno == errno.EBUSY
    finally:
        os.close(n)


def trouble():
    """One sentence about what keeps the camera from working, or None. It is not switched on for
    this."""
    c = choose()
    if isinstance(c, str):
        if not far(c):
            return None
        try:
            u = urlsplit(c)
            at = (
                u.hostname,
                u.port
                or {"rtsp": 554, "rtsps": 322, "https": 443, "rtmp": 1935}.get(
                    u.scheme.lower(), 80
                ),
            )
        except ValueError:
            at = None, 0
        if not at[0]:
            return "The address of the network camera has a mistake in it"
        try:
            socket.create_connection(at, 3).close()
            return None
        except OSError:
            return "The network camera doesn't answer. See that it is on and in the same network"
    if c is None:
        here = everything()
        kinds = {x.kind for x in here}
        if own.CAMERA != "auto" and not re.fullmatch(r"\d+|/dev/video\d+", own.CAMERA):
            return "The camera you chose isn't plugged in. Plug it in, or choose another"
        if "raw" in kinds:
            return "This laptop's camera only works through PipeWire and libcamera, and they don't offer it. See docs/cameras.md"
        if "infrared" in kinds:
            return "There is only an infrared camera here, for unlocking with the face. Plug in a webcam"
        return "There is no camera here. Plug in a webcam, or use an old phone as one"
    if c.path.startswith("pipewire:"):
        return (
            None
            if shutil.which("gst-launch-1.0")
            else "This camera needs GStreamer. On Ubuntu and Debian: sudo apt install gstreamer1.0-tools gstreamer1.0-pipewire"
        )
    if not os.access(c.path, os.R_OK | os.W_OK):
        return "This account isn't allowed to use the camera. Adding it to the group “video” helps, then log in again"
    if c.kind != "virtual" and busy(c.path):
        who = users(c.path)
        return f"The camera is in use by {' and '.join(f'“{w}”' for w in who[:2]) if who else 'another program'}. End it there and try again"
    return None


def why():
    """After it gave no picture: what is wrong, for a person. Never holds an address."""
    said = trouble()
    c = None if said else choose()
    if said:
        return said + "."
    if isinstance(c, str):
        return (
            "The network camera answers but gives no picture. Check its address, name and password in the settings file."
            if far(c)
            else "That film can't be played."
        )
    who = () if c.path.startswith("pipewire:") else users(c.path)
    if who:
        return f"The camera gives no picture. “{who[0]}” may be using it."
    return "The camera gives no picture. " + (
        "Look for a switch or key that turns it off."
        if c.fixed
        else "Unplug it and plug it in again."
    )


# opening it


def best(modes, zoom=1):
    """The modes worth trying, the best first: fast enough to follow a hand, big enough, then 4:3,
    then the smallest of these."""

    def rank(m):
        code, w, h, fps = m
        fps = fps or 30
        small = zoom * min(W / w, H / h) - 1  # how much it would have to be blown up
        return (
            0 if fps >= 24 else 1 if fps >= 14 else 2,
            max(0, round(small, 2)),
            abs(w / h - W / H) > 0.05,
            w * h,
            abs(fps - 30),
            COLOUR.index(code) if code in COLOUR else 99,
        )

    good = [m for m in modes if m[1] and m[2]]
    colour = [m for m in good if m[0] in COLOUR]
    return sorted(colour or [m for m in good if m[0] in GREY], key=rank)


class Nothing:
    """In the place of a camera that isn't there."""

    def isOpened(self):
        return False

    def read(self):
        return False, None

    def release(self):
        pass


FAILED = {}  # camera: how often it was opened and gave no picture. The next try takes another mode


class Straight:
    """A camera whose pictures come out the right way up, in colour and as 640x480."""

    def __init__(self, cap, key=None):
        self.cap, self.key, self.good, self.n, self.light, self.top = cap, key, False, 0, False, 1.0

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        ok, f = self.cap.read()
        if not ok or f is None or not getattr(f, "size", 0):
            return False, None
        try:
            f = self.turned(f)
            out = fitted(f)
        except Exception:
            return False, None  # half a picture
        if not self.good:
            self.good = True
            FAILED.pop(self.key, None)
        if not self.light:
            self.n += 1
            self.light = float(f[::8, ::8].max()) > 16
        return True, out

    def covered(self):
        # black for so long: its cover is closed, or a key switched it off
        return self.n > 20 and not self.light

    def turned(self, f):
        import cv2, numpy as np

        if f.dtype != np.uint8:
            self.top = max(self.top * 0.98, float(np.percentile(f[::4, ::4], 99.5)), 1.0)
            f = np.clip(f * (255 / self.top), 0, 255).astype(np.uint8)  # 10 to 16 bits
        if f.ndim == 2 or f.shape[2] == 1:
            f = cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)
        elif f.shape[2] == 4:
            f = cv2.cvtColor(f, cv2.COLOR_BGRA2BGR)
        if own.TURN:
            f = cv2.rotate(
                f,
                {
                    90: cv2.ROTATE_90_CLOCKWISE,
                    180: cv2.ROTATE_180,
                    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
                }[own.TURN],
            )
        if own.MIRROR:
            f = cv2.flip(f, 1)
        if own.ZOOM > 1:
            h, w = f.shape[:2]
            a, b = int(w / own.ZOOM), int(h / own.ZOOM)
            f = f[(h - b) // 2 : (h - b) // 2 + b, (w - a) // 2 : (w - a) // 2 + a]
        return f

    def release(self):
        if not self.good and self.key:
            FAILED[self.key] = FAILED.get(self.key, 0) + 1
        self.cap.release()


def fitted(f):
    """The whole picture inside 640x480. What another shape leaves free is plain, so that nothing is
    squeezed: a squeezed hand is not measured rightly."""
    h, w = f.shape[:2]
    if (w, h) == (W, H):
        return f
    import cv2, numpy as np

    k = min(W / w, H / h)
    a, b = min(W, round(w * k)), min(H, round(h * k))
    f = cv2.resize(f, (a, b), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    if (a, b) == (W, H):
        return f
    out = np.full((H, W, 3), SHADE, np.uint8)
    x, y = (W - a) // 2, (H - b) // 2
    out[y : y + b, x : x + a] = f
    return out


class Pipe:
    """Pictures from PipeWire. OpenCV can't ask there, so GStreamer does and hands them over one by
    one."""

    SIZE = W * H * 3

    def __init__(self, source):
        self.p = None
        try:
            self.p = subprocess.Popen(
                [
                    "gst-launch-1.0",
                    "-q",
                    *source,
                    "!",
                    "queue",
                    "leaky=downstream",
                    "max-size-buffers=1",
                    "!",
                    "videoconvert",
                    "!",
                    "videoscale",
                    "!",
                    f"video/x-raw,format=BGR,width={W},height={H},pixel-aspect-ratio=1/1",
                    "!",
                    "fdsink",
                    "fd=1",
                    "sync=false",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass

    def isOpened(self):
        return bool(self.p) and self.p.poll() is None

    def read(self):
        import numpy as np

        if not self.p:
            return False, None
        n, got = self.p.stdout.fileno(), bytearray()
        while len(got) < self.SIZE:
            if not select.select([n], [], [], 3)[0]:
                return False, None
            part = os.read(n, self.SIZE - len(got))
            if not part:
                return False, None
            got += part
        return True, np.frombuffer(got, np.uint8).reshape(H, W, 3)

    def release(self):
        if not self.p:
            return
        self.p.terminate()
        try:
            self.p.wait(2)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()


def open(cv2):
    """The camera from the settings, ready to read. When there is none, or it can't be opened,
    isOpened() says so and why() says why."""
    os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
    # both write the address of a network camera into their complaints
    cv2.utils.logging.setLogLevel(0)
    c = choose()
    if c is None:
        return Nothing()
    if isinstance(c, str):
        if not far(c):
            return Straight(cv2.VideoCapture(c))
        # nothing is kept back; eyes.Newest throws away what is late all the same
        os.environ.setdefault(
            "OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|fflags;nobuffer|flags;low_delay"
        )
        try:
            return Straight(
                cv2.VideoCapture(
                    c,
                    cv2.CAP_FFMPEG,
                    [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000],
                )
            )
        except cv2.error:
            return Nothing()  # what it says could hold the address
    if c.path.startswith("pipewire:"):
        return Straight(Pipe(["pipewiresrc", f"target-object={c.path[9:]}"]))
    cap = cv2.VideoCapture(c.path, cv2.CAP_V4L2)
    tries = [*best(c.modes, own.ZOOM)[:3], None]
    mode = tries[FAILED.get(c.path, 0) % len(tries)]
    code, w, h, fps = mode or ("MJPG", W, H, 30)
    for k, v in (
        (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*code)),
        (cv2.CAP_PROP_FRAME_WIDTH, w),
        (cv2.CAP_PROP_FRAME_HEIGHT, h),
        (cv2.CAP_PROP_FPS, fps or 30),
    ):
        cap.set(k, v)
    return Straight(cap, c.path)


# by hand


def listed():
    """For the settings window: what to keep, its name, and its path now."""
    seen = cameras()
    same = [c.name for c in seen]
    return [
        {
            "keep": c.keep or c.path,
            "path": c.path,
            "name": f"{c.name} ({c.path.rsplit('/', 1)[-1]})" if same.count(c.name) > 1 else c.name,
            "kind": c.kind,
        }
        for c in seen
    ]


def use(what):
    """Writes it into the settings and leaves everything else there as it is. Returns what was
    said."""
    all_ = listed()
    if what.isdigit():
        if not 1 <= int(what) <= len(all_):
            return f"There is no number {what} in the list."
        what, name = all_[int(what) - 1]["keep"], all_[int(what) - 1]["name"]
    elif what in ("auto", "off"):
        name = {"auto": "whichever camera is there", "off": "an old Android phone"}[what]
    elif far(what) or what.startswith(("/", "pipewire:")):
        name = shown(what)
    else:
        return "Say a number from the list, a path, an address, “auto” or “off”."
    f = own.file()
    try:
        conf = json.loads(f.read_text()) if f.exists() else {}
    except ValueError:
        return f"There is a mistake in {f}, so nothing was changed."
    if what == "off":
        conf.pop("camera", None)
    else:
        conf["camera"] = what
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = f.with_name(".config.json.new")
    new.touch(0o600)
    new.write_text(json.dumps(conf, indent=2) + "\n")
    os.replace(new, f)
    return f"Athena now watches with {name}."


def main(args):
    if args == ["list", "--json"]:
        print(json.dumps(listed()))
        return 0
    if len(args) == 2 and args[0] == "use":
        print(use(args[1]))
        return 0
    if args:
        print(__doc__)
        return 2
    now = choose() if own.CAMERA else None
    now = now.path if isinstance(now, Cam) else now
    for i, c in enumerate(listed(), 1):
        print(
            f"{'>' if c['path'] == now else ' '} {i}  {c['name']}"
            + {"capture": "  (capture card)", "virtual": "  (another program's picture)"}.get(
                c["kind"], ""
            )
        )
    for c in everything():
        if c.kind in ("infrared", "raw"):
            print(
                f"  -  {c.name}: "
                + (
                    "infrared or depth, not used"
                    if c.kind == "infrared"
                    else "raw pictures of the sensor, not used"
                )
            )
    if isinstance(now, str) and not now.startswith(("/dev/", "pipewire:")):
        print(f"> {shown(now)}")
    said = trouble() if own.CAMERA else "An old Android phone is the camera"
    if said:
        print(said + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
