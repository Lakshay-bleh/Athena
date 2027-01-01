"""Cameras of every kind, all made up: a folder in the place of /sys and /dev, answers in the
driver's own format, and films made with ffmpeg. No real camera is asked or opened.
Run: .venv/bin/python -m unittest test_lens"""

import contextlib, errno, http.server, io, json, os, shutil, socket, struct, subprocess, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
import cv2, numpy as np
from athena import control, eyes, heal, lens, own, ready, throw

WEB = {
    ("MJPG", 640, 480): (30,),
    ("MJPG", 1280, 720): (30,),
    ("MJPG", 1920, 1080): (30,),
    ("YUYV", 640, 480): (30,),
    ("YUYV", 1280, 720): (10,),
}
CAN = 0x04200001


class Desk:
    """A laptop with these cameras: number -> dict(name, usb, modes, ...)."""

    def __init__(self, test, cams):
        d = tempfile.TemporaryDirectory()
        test.addCleanup(d.cleanup)
        self.dir, self.cams, self.held = Path(os.path.realpath(d.name)), cams, set()
        sys_, dev = self.dir / "class", self.dir / "dev"
        sys_.mkdir()
        (dev / "v4l/by-id").mkdir(parents=True)
        (dev / "v4l/by-path").mkdir()
        for n, c in cams.items():
            usb = c.get("usb")
            real = (
                self.dir
                / (
                    "devices/virtual"
                    if c.get("virtual")
                    else f"devices/{usb or 'pci'}/{usb}:1.{c.get('part', 0)}"
                )
                / f"video{n}"
            )
            real.mkdir(parents=True)
            if usb:
                (self.dir / "devices" / usb / "idVendor").write_text("1234")
                (self.dir / "devices" / usb / "removable").write_text(
                    c.get("removable", "removable")
                )
                (real / "device").symlink_to(real.parent)
            (real / "name").write_text(c["name"][:31])
            (real / "index").write_text(str(c.get("index", 0)))
            (sys_ / f"video{n}").symlink_to(real)
            (dev / f"video{n}").write_text("")
            for kind, link in (
                ("by-id", c.get("id")),
                (
                    "by-path",
                    usb and f"pci-usb-{usb}-1.{c.get('part', 0)}-video-index{c.get('index', 0)}",
                ),
            ):
                if link:
                    l = dev / "v4l" / kind / link
                    l.unlink(missing_ok=True)
                    l.symlink_to(dev / f"video{n}")  # the last one wins, as with udev
        for k, v in (("SYS", sys_), ("DEV", dev), ("shared", lambda: []), ("FAILED", {})):
            p = mock.patch.object(lens, k, v)
            p.start()
            test.addCleanup(p.stop)
        p = mock.patch.object(lens.fcntl, "ioctl", self.ioctl)
        p.start()
        test.addCleanup(p.stop)
        self.dev = dev

    def path(self, n):
        return str(self.dev / f"video{n}")

    def ioctl(self, fd, call, arg):
        c = self.cams[int(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))[5:])]
        no = OSError(errno.EINVAL, "no more")
        modes = c.get("modes", {})
        codes = list(dict.fromkeys(m[0] for m in modes))
        i = struct.unpack_from("I", arg)[0]
        if call == lens.QUERYCAP:
            return struct.pack(
                "16s32s32s4I",
                c.get("driver", "uvcvideo").encode(),
                c["name"].encode(),
                b"usb",
                0,
                0x84A00001,
                c.get("can", CAN),
                0,
            ) + bytes(8)
        if call == lens.ENUM_FMT:
            if i >= len(codes):
                raise no
            return arg[:44] + codes[i].encode() + bytes(16)
        code = arg[4:8].decode()
        sizes = [m[1:] for m in modes if m[0] == code]
        if call == lens.SIZES:
            if c.get("steps"):
                return arg[:8] + struct.pack("7I", 3, *c["steps"]) + bytes(8)
            if i >= len(sizes):
                raise no
            return arg[:8] + struct.pack("3I", 1, *sizes[i]) + bytes(24)
        if call == lens.SPEEDS:
            w, h = struct.unpack_from("2I", arg, 8)
            fast = modes.get((code, w, h)) or c.get("speeds", ())
            if i >= len(fast):
                raise no
            return arg[:16] + struct.pack("3I", 1, 100, int(fast[i] * 100)) + bytes(24)
        if call == lens.S_FMT and os.path.basename(os.readlink(f"/proc/self/fd/{fd}")) in self.held:
            raise OSError(errno.EBUSY, "busy")
        return arg


LAPTOP = dict(
    name="Integrated Camera: Integrated C",
    usb="1-8",
    removable="fixed",
    id="usb-Integrated-video-index0",
    modes=WEB,
)
META = dict(
    name="Integrated Camera: Integrated C",
    usb="1-8",
    removable="fixed",
    index=1,
    can=0x04A00000,
    id="usb-Integrated-video-index1",
)
FACE = dict(
    name="Integrated Camera: Integrated I",
    usb="1-8",
    part=2,
    removable="fixed",
    id="usb-Integrated-video-index0",
    modes={("GREY", 640, 360): (15,)},
)
STICK = dict(name="C270 HD WEBCAM", usb="1-2", id="usb-046d_C270-video-index0", modes=WEB)


def setting(value, **more):
    return mock.patch.multiple(own, CAMERA=value, **more)


class Which(unittest.TestCase):
    def test_infrared_and_entries_without_pictures_are_left_out(self):
        d = Desk(self, {0: FACE, 1: {**META, "part": 2}, 2: LAPTOP, 3: META})
        self.assertEqual([c.path for c in lens.cameras()], [d.path(2)])
        self.assertEqual(
            {c.path[-1]: c.kind for c in lens.everything()},
            {"0": "infrared", "1": "", "2": "camera", "3": ""},
        )
        for kind in (
            {"name": "USB IR Camera", "modes": WEB},
            {"name": "Intel RealSense Depth", "modes": {("Z16 ", 640, 480): (30,)}},
            {"name": "Front", "modes": {("GREY", 340, 340): (30,), ("Y10 ", 340, 340): (30,)}},
        ):
            Desk(self, {0: kind})
            self.assertEqual((lens.everything()[0].kind, lens.cameras()), ("infrared", []))
        # "ir" inside a word says nothing
        self.assertEqual(
            lens._kind("uvcvideo", "Mirror Cam", CAN, (("MJPG", 640, 480, 30),), False), "camera"
        )

    def test_other_entries(self):
        kind = lambda **c: (
            Desk(self, {0: {"name": "x", "modes": WEB, **c}}),
            lens.everything()[0].kind,
        )[1]
        self.assertEqual(kind(name="USB Video: USB Video"), "capture")
        self.assertEqual(kind(name="Cam Link 4K"), "capture")
        self.assertEqual(kind(name="Tuner", can=CAN | 0x10000), "capture")
        self.assertEqual(
            kind(name="OBS Virtual Camera", driver="v4l2 loopback", virtual=True), "virtual"
        )
        self.assertEqual(kind(name="bcm2835-codec", can=0x8000), "")
        self.assertEqual(kind(name="Intel IPU6 ISYS Capture 0", can=CAN | 0x20000000), "raw")
        self.assertEqual(kind(name="sensor", modes={("BG10", 1928, 1088): (30,)}), "raw")
        self.assertEqual(kind(name="old loopback", virtual=True, can=2), "")

    def test_auto_takes_the_real_one(self):
        d = Desk(
            self,
            {
                0: dict(name="OBS Virtual Camera", virtual=True, driver="v4l2 loopback", modes=WEB),
                1: dict(name="USB3.0 HDMI Capture", usb="1-5", modes=WEB),
                4: STICK,
                6: LAPTOP,
            },
        )
        with setting("auto"):
            self.assertEqual(lens.choose().path, d.path(6))
            self.assertTrue(lens.there())
            self.assertEqual(lens.path(), d.path(6))
            with (
                mock.patch.object(
                    lens,
                    "_text",
                    lambda f, real=lens._text: (
                        "state:      closed" if "/lid/" in str(f) else real(f)
                    ),
                ),
                mock.patch.object(
                    lens.Path,
                    "glob",
                    lambda p, g, real=Path.glob: (
                        iter([Path("/x/lid/state")]) if str(p).endswith("/lid") else real(p, g)
                    ),
                ),
            ):
                self.assertEqual(lens.choose().path, d.path(4))  # a closed laptop on a desk
        for left, want in (({0, 1}, 1), ({0}, 0)):
            d = Desk(self, {n: c for n, c in d.cams.items() if n in left})
            self.assertEqual(lens.choose("auto").path, d.path(want))
        Desk(self, {0: dict(name="Athena", virtual=True, driver="v4l2 loopback", modes=WEB)})
        self.assertIsNone(lens.choose("auto"))  # that is the phone's own picture

    def test_the_number_changed(self):
        d = Desk(self, {0: LAPTOP, 2: STICK})
        keep = {c.name: c.keep for c in lens.cameras()}["C270 HD WEBCAM"]
        self.assertTrue(keep.endswith("by-id/usb-046d_C270-video-index0"))
        name = keep.split("/dev/")[1]
        e = Desk(self, {0: LAPTOP, 5: STICK})
        self.assertEqual(lens.choose(str(e.dev / name)).path, e.path(5))
        f = Desk(self, {0: LAPTOP})
        with setting(str(f.dev / name)):
            self.assertFalse(lens.there())
            # another camera is never taken for one that was chosen
            self.assertIn("isn't plugged in", lens.trouble())

    def test_two_that_share_a_name_are_kept_by_their_place(self):
        d = Desk(self, {0: FACE, 2: LAPTOP})
        self.assertIn("/by-path/", lens.cameras()[0].keep)
        self.assertEqual(os.path.realpath(lens.cameras()[0].keep), d.path(2))
        d = Desk(self, {0: STICK, 2: {**STICK, "usb": "1-3"}})
        a, b = lens.listed()
        self.assertNotEqual(a["keep"], b["keep"])
        self.assertEqual(
            {a["name"], b["name"]}, {"C270 HD WEBCAM (video0)", "C270 HD WEBCAM (video2)"}
        )

    def test_an_old_setting_with_a_number(self):
        """The installer used to write /dev/video0, whatever that was. The folder of this test
        stands in for /dev, so the number is asked for by its digits."""
        d = Desk(self, {0: FACE, 2: STICK, 4: LAPTOP})
        real = os.path.realpath
        with mock.patch.object(
            lens.os.path,
            "realpath",
            lambda p: d.path(p[10:]) if str(p).startswith("/dev/video") else real(p),
        ):
            self.assertEqual(lens.choose("/dev/video0").path, d.path(4))
            # its own colour eye, not another camera
            self.assertEqual(lens.choose("0").path, d.path(4))
            self.assertEqual(lens.choose("/dev/video2").path, d.path(2))
            self.assertEqual(lens.choose("/dev/video9").path, d.path(4))
            d = Desk(self, {0: FACE})
            self.assertEqual(lens.choose("/dev/video0").path, d.path(0))
            # better than nothing, but only when it was asked for
            self.assertIsNone(lens.choose("auto"))

    def test_a_camera_behind_pipewire(self):
        """What pw-dump says, made after WirePlumber's scripts; no such laptop was here."""
        node = lambda name, **p: {
            "info": {"props": {"media.class": "Video/Source", "node.name": name, **p}}
        }
        dump = [
            None,
            {"info": None},
            node("v4l2_input.pci"),
            node("Athena"),
            node(
                "libcamera_input.back",
                **{"api.libcamera.location": "back", "node.description": "Rear"},
            ),
            node(
                "libcamera_input.front",
                **{"api.libcamera.location": "front", "node.description": "Built-in Front Camera"},
            ),
        ]
        real = lens.shared
        raw = {n: dict(name=f"Intel IPU6 ISYS Capture {n}", can=CAN | 0x20000000) for n in range(3)}
        Desk(self, raw)
        with (
            mock.patch.object(lens, "shared", real),
            mock.patch.object(
                lens.subprocess, "run", lambda *a, **k: mock.Mock(stdout=json.dumps(dump))
            ),
            setting("auto"),
        ):
            self.assertEqual([c.name for c in lens.cameras()], ["Built-in Front Camera", "Rear"])
            self.assertEqual(lens.choose().path, "pipewire:libcamera_input.front")
            self.assertEqual(lens.path(), "")
            with mock.patch.object(lens.shutil, "which", lambda p: None):
                self.assertIn("GStreamer", lens.trouble())
        with (
            mock.patch.object(lens, "shared", real),
            mock.patch.object(lens.subprocess, "run", side_effect=FileNotFoundError),
            setting("auto"),
        ):
            self.assertIsNone(lens.choose())
            self.assertIn("libcamera", lens.trouble())


class Mode(unittest.TestCase):
    def of(self, modes, zoom=1, **more):
        Desk(self, {0: dict(name="x", modes=modes, **more)})
        return lens.best(lens.everything()[0].modes, zoom)[0]

    def test_size_and_speed(self):
        self.assertEqual(self.of(WEB), ("MJPG", 640, 480, 30))
        self.assertEqual(
            self.of({m: f for m, f in WEB.items() if m[0] == "YUYV"}), ("YUYV", 640, 480, 30)
        )
        # only 16:9
        self.assertEqual(
            self.of(
                {
                    ("MJPG", 640, 360): (30,),
                    ("MJPG", 1280, 720): (30, 60),
                    ("MJPG", 1920, 1080): (60,),
                }
            ),
            ("MJPG", 640, 360, 30),
        )
        # speed before size
        self.assertEqual(
            self.of({("YUYV", 640, 480): (15,), ("YUYV", 320, 240): (30,)}), ("YUYV", 320, 240, 30)
        )
        self.assertEqual(self.of({("MJPG", 1920, 1080): (60,)}), ("MJPG", 1920, 1080, 60))
        self.assertEqual(
            self.of({("MJPG", 1080, 1080): (30,), ("MJPG", 480, 480): (30,)})[1:3], (480, 480)
        )
        self.assertEqual(
            self.of({("NV12", 480, 640): (30,), ("NV12", 1080, 1920): (30,)})[1:3], (480, 640)
        )
        self.assertEqual(self.of({("H264", 640, 480): (30,), ("YUYV", 640, 480): (30,)})[0], "YUYV")
        # zoomed in, the middle still has enough
        self.assertEqual(self.of(WEB, 2)[1:3], (1280, 720))

    def test_any_size(self):
        self.assertEqual(
            self.of({("YUYV", 0, 0): ()}, steps=(16, 1920, 2, 16, 1080, 2), speeds=(30,)),
            ("YUYV", 640, 480, 30),
        )

    def test_the_next_one_when_it_gives_nothing(self):
        d = Desk(self, {0: STICK})
        asked = []

        class Cap:
            def __init__(s, *a):
                s.set_ = {}
                asked.append(s)

            def set(s, k, v):
                s.set_[k] = v

            def isOpened(s):
                return True

            def read(s):
                return len(asked) > 2, np.full((720, 1280, 3), 90, np.uint8)

            def release(s):
                pass

        with setting("auto"), mock.patch.object(cv2, "VideoCapture", Cap):
            for good in (False, False, True):
                cap = throw.open_camera(cv2)
                self.assertEqual(cap.read()[0], good)
                cap.release()
            self.assertEqual([a.set_[cv2.CAP_PROP_FRAME_WIDTH] for a in asked], [640, 640, 1280])
            self.assertEqual(asked[0].set_[cv2.CAP_PROP_FOURCC], cv2.VideoWriter_fourcc(*"MJPG"))
            self.assertEqual(asked[1].set_[cv2.CAP_PROP_FOURCC], cv2.VideoWriter_fourcc(*"YUYV"))
            self.assertEqual(lens.FAILED, {})


class Fake:
    def __init__(self, *frames):
        self.frames, self.gone = list(frames), False

    def isOpened(self):
        return True

    def read(self):
        return (True, self.frames.pop(0)) if self.frames else (False, None)

    def release(self):
        self.gone = True


class Picture(unittest.TestCase):
    def one(self, f, **more):
        with setting("auto", **more):
            ok, out = lens.Straight(Fake(f)).read()
        self.assertTrue(ok)
        self.assertEqual((out.shape, out.dtype), ((480, 640, 3), np.uint8))
        return out

    def test_shapes(self):
        """A round thing stays round, whatever the camera's shape."""
        for w, h in (
            (640, 480),
            (1280, 720),
            (1920, 1080),
            (480, 640),
            (720, 720),
            (320, 240),
            (2592, 1944),
            (641, 479),
        ):
            f = np.zeros((h, w, 3), np.uint8)
            cv2.circle(f, (w // 2, h // 2), min(w, h) // 3, (255,) * 3, -1)
            ys, xs = np.nonzero(self.one(f)[:, :, 1] > 200)
            a, b = np.ptp(xs) + 1, np.ptp(ys) + 1
            with self.subTest((w, h)):
                self.assertLess(abs(a / b - 1), 0.03)
                self.assertLess(abs(xs.mean() - 320), 3)
                self.assertLess(abs(ys.mean() - 240), 3)
        f = np.zeros((480, 640, 3), np.uint8)
        self.assertIs(self.one(f), f)  # nothing is copied when it is right already

    def test_the_edge_hides_no_dark_room(self):
        for v, dark in ((20, True), (170, False)):
            self.assertEqual(
                eyes.lighter(self.one(np.full((720, 1280, 3), v, np.uint8))) < eyes.LIT, dark
            )

    def test_grey_and_deep(self):
        for f in (
            np.full((480, 640), 90, np.uint8),
            np.full((480, 640, 1), 90, np.uint8),
            np.full((480, 640, 4), 90, np.uint8),
        ):
            self.assertEqual(self.one(f)[9, 9].tolist(), [90] * 3)
        deep = np.zeros((480, 640), np.uint16)
        deep[:, 320:] = 1000
        out = self.one(deep)
        self.assertEqual((out[9, 9, 0], out[9, 600, 0]), (0, 255))

    def test_turned(self):
        f = np.zeros((480, 640, 3), np.uint8)
        f[:60, :60] = 255
        corner = lambda p: [int(p[y, x, 0]) for y, x in ((5, 5), (5, 634), (474, 634), (474, 5))]
        self.assertEqual(corner(self.one(f)), [255, 0, 0, 0])
        self.assertEqual(corner(self.one(f, TURN=180)), [0, 0, 255, 0])
        self.assertEqual(corner(self.one(f, MIRROR=True)), [0, 255, 0, 0])
        side = np.zeros((480, 640, 3), np.uint8)
        side[:, :100] = 255  # its left becomes the top
        self.assertGreater(self.one(side, TURN=90)[10, 320, 0], 250)
        self.assertLess(self.one(side, TURN=270)[10, 320, 0], 5)
        f = np.zeros((960, 1280, 3), np.uint8)
        f[240:720, 320:960] = 255
        self.assertEqual(self.one(f, ZOOM=2.0).min(), 255)

    def test_nothing_and_half(self):
        c = lens.Straight(Fake(np.zeros((0, 0, 3), np.uint8), np.zeros((4, 4, 7), np.uint8)))
        self.assertEqual([c.read()[0] for _ in range(3)], [False] * 3)
        self.assertFalse(lens.Nothing().isOpened())

    def test_covered(self):
        black, room = np.full((480, 640, 3), 4, np.uint8), np.full((480, 640, 3), 60, np.uint8)
        for frames, said in (
            ([black] * 25, True),
            ([black] * 5, False),
            ([black] * 25 + [room], False),
            ([room] + [black] * 40, False),
        ):
            c = lens.Straight(Fake(*frames))
            [c.read() for _ in frames]
            self.assertEqual(c.covered(), said)
            hands = control.Camera()
            hands.cap = mock.Mock(cap=c)
            with setting("auto"):
                self.assertEqual(hands.covered(), said)
            with setting(""):
                self.assertFalse(hands.covered())


class Wrong(unittest.TestCase):
    def test_each_kind(self):
        d = Desk(self, {0: LAPTOP})
        with setting("auto"):
            self.assertIsNone(lens.trouble())
            self.assertIn("switch or key", lens.why())
            self.assertEqual(heal.camera(), (heal.OK, "The camera is there"))
            self.assertTrue(ready.camera_ok())
            d.held.add("video0")
            self.assertEqual(
                lens.why(), "The camera is in use by another program. End it there and try again."
            )
            with mock.patch.object(lens, "users", lambda p: ["zoom"]):
                self.assertIn("“zoom”", lens.why())
                self.assertEqual(heal.camera()[0], heal.YOU)
            d.held.clear()
            with mock.patch.object(lens.os, "access", lambda *a: False):
                self.assertIn("“video”", lens.why())
        for cams, word in (
            ({}, "no camera here"),
            ({0: FACE}, "infrared"),
            ({0: dict(name="IPU6", can=CAN | 0x20000000)}, "PipeWire"),
        ):
            Desk(self, cams)
            with setting("auto"):
                self.assertIn(word, lens.why())
                self.assertIn(word, control.Camera().start(cv2))
                self.assertFalse(throw.open_camera(cv2).isOpened())
                self.assertFalse(ready.camera_ok())

    def test_who_has_it(self):
        with tempfile.NamedTemporaryFile() as f:
            p = subprocess.Popen(["sleep", "20"], stdin=f)
            try:
                self.assertEqual(lens.users(os.path.realpath(f.name)), ["sleep"])
            finally:
                p.kill()
                p.wait()

    def test_an_address_is_never_said(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]  # nobody listens there any more
        for url in (
            f"rtsp://me:hush@127.0.0.1:{port}/live?key=hush",
            f"http://me:hush@127.0.0.1:{port}/video",
            "rtsp://me:hush@127.0.0.1:port/x",
            "rtsp://",
        ):
            code = f"import cv2; from athena import heal, lens, own; own.CAMERA = {url!r}\nlens.SYS = lens.Path('/nowhere')\nprint(lens.open(cv2).read()[0], lens.why(), heal.camera(), lens.main([]), lens.shown(own.CAMERA))"
            r = (
                subprocess.run(
                    [os.sys.executable, "-c", code],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    cwd=Path(__file__).parents[1],
                    env={**os.environ, "ATHENA_CONFIG": "/nowhere"},
                )
                if "hush" in url
                else None
            )
            Desk(self, {})
            with setting(url):
                said = lens.why() + str(r and r.stdout + r.stderr)
            with self.subTest(url):
                self.assertNotIn("hush", said)
                self.assertNotIn("127.0.0.1", said)
                self.assertRegex(said, "doesn't answer|mistake")
                self.assertTrue(r is None or r.returncode == 0, said)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Film(unittest.TestCase):
    def test_through_opencv(self):
        with tempfile.TemporaryDirectory() as d:
            for size, fps in (("1280x720", 30), ("480x640", 15), ("720x720", 60)):
                f = f"{d}/{size}.avi"
                subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "lavfi",
                        "-i",
                        f"testsrc=size={size}:rate={fps}",
                        "-frames:v",
                        "12",
                        "-c:v",
                        "mjpeg",
                        f,
                    ],
                    check=True,
                    timeout=30,
                )
                with setting(f):
                    cap = eyes.Newest(throw.open_camera(cv2))
                    ok, p = cap.read()
                    cap.release()
                    self.assertTrue(ok)
                    self.assertEqual(p.shape, (480, 640, 3))
                    self.assertTrue(throw.camera_there())

    def test_a_network_camera_that_is_faster_than_we_look(self):
        """Pictures come 30 a second and are looked at 8 times a second. The one we get is always
        one of the last."""
        now = [0]

        class Web(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=b")
                self.end_headers()
                try:
                    for n in range(1, 200):
                        f = np.zeros((480, 640, 3), np.uint8)
                        f[:, : n * 3] = 255
                        j = cv2.imencode(".jpg", f)[1].tobytes()
                        now[0] = n
                        self.wfile.write(
                            b"--b\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n"
                            % (len(j), j)
                        )
                        time.sleep(1 / 30)
                except OSError:
                    pass

        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with setting(f"http://me:hush@127.0.0.1:{s.server_port}/video"):
            self.assertIsNone(lens.trouble())
            cap = throw.open_camera(cv2)
            self.assertTrue(cap.isOpened())
            cap = eyes.Newest(cap)
            late = []
            for _ in range(14):
                time.sleep(0.12)
                ok, p = cap.read()
                self.assertTrue(ok)
                late.append(now[0] - (p[240, :, 1] > 128).sum() / 3)
            cap.release()
            self.assertLess(np.median(late[4:]), 8, late)


@unittest.skipUnless(shutil.which("gst-launch-1.0"), "needs GStreamer")
class Piped(unittest.TestCase):
    def test_a_test_picture_in_the_place_of_pipewire(self):
        cap = lens.Straight(
            lens.Pipe(
                [
                    "videotestsrc",
                    "is-live=true",
                    "pattern=red",
                    "!",
                    "video/x-raw,width=1280,height=720,framerate=30/1",
                ]
            )
        )
        self.assertTrue(cap.isOpened())
        ok, p = cap.read()
        self.assertTrue(ok)
        self.assertEqual(p.shape, (480, 640, 3))
        self.assertGreater(p[240, 320, 2], 200)
        self.assertLess(p[240, 320, 0], 60)
        cap.release()
        self.assertIsNotNone(cap.cap.p.returncode)
        self.assertFalse(cap.isOpened())

    def test_one_that_is_not_there(self):
        cap = lens.Pipe(["filesrc", "location=/nowhere"])
        self.assertEqual(cap.read(), (False, None))
        cap.release()


class Settings(unittest.TestCase):
    def test_use(self):
        Desk(self, {0: LAPTOP, 2: STICK})
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.dict(os.environ, ATHENA_CONFIG=f"{d}/a/config.json"),
        ):
            self.assertIn("C270", lens.use("2"))
            c = json.loads(own.file().read_text())
            self.assertTrue(c["camera"].endswith("usb-046d_C270-video-index0"))
            self.assertEqual(own.file().stat().st_mode & 0o777, 0o600)
            own.file().write_text('{"camera": "x", "sounds": false}')
            lens.use("off")
            self.assertEqual(json.loads(own.file().read_text()), {"sounds": False})
            self.assertIn("no number 7", lens.use("7"))
            self.assertNotIn("hush", lens.use("rtsp://a:hush@h/1"))
            own.file().write_text("{oops")
            self.assertIn("mistake", lens.use("auto"))
            self.assertEqual(own.file().read_text(), "{oops")

    def test_listed_by_hand(self):
        Desk(self, {0: FACE, 2: LAPTOP, 4: STICK})
        out = io.StringIO()
        with setting("auto"), contextlib.redirect_stdout(out):
            lens.main([])
        self.assertIn("> 1  Integrated Camera", out.getvalue())
        self.assertIn("infrared or depth, not used", out.getvalue())


if __name__ == "__main__":
    unittest.main()
