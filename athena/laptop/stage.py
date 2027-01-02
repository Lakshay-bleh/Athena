"""A stage: the Windows or Mac version (ATHENA_SYSTEM) with everything real except that system. Its
windows are only numbers and pictures, but the hand is looked for in a
real film, throw.py runs as its own program, and the phone gets the real messages. So most of it can
be tried on any computer.
python -m athena.laptop.stage <folder with the hand photos> <folder for pictures>"""

import json
import os
import subprocess
import sys
import threading
import time
import types
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np

SIZE = (0, 0, 1280, 800)
SYSTEM = os.environ.setdefault("ATHENA_SYSTEM", "windows")
MAC = SYSTEM == "mac"
BROWSER, EDITOR = ("google-chrome", "textedit") if MAC else ("msedge", "notepad")
PAGE, NOTE = ("A page", "{}") if MAC else ("A page - Microsoft\u200b Edge", "{} - Notepad")


class Win(types.ModuleType):
    """What win.py offers, with windows that exist only here."""

    LAYERED = CLICK_THROUGH = TOOL = TOPMOST = NO_ACTIVATE = APP = 0
    LRESULT, PTR = __import__("ctypes").c_ssize_t, __import__("ctypes").c_void_p

    def __init__(self):
        super().__init__(f"athena.{SYSTEM}.win")
        self.user, self.kernel, self.shell, self.dwm, self.gdi = (
            mock.MagicMock() for _ in range(5)
        )
        self.user.PeekMessageW.return_value = 0
        self.dwm.DwmFlush = lambda: time.sleep(1 / 90)
        self.all, self.layers, self.top, self.seen = {}, {}, None, {}
        self.sharp = lambda: None
        self.set_front = self.get_long = lambda *a: 0

    def ask(self, dll, name, back, *args):
        if name == "CreateWindowExW":
            return lambda *a: (
                len(self.layers) + 9000
                if not self.layers.update({len(self.layers) + 9000: None})
                else 0
            )
        if name == "UpdateLayeredWindow":
            return self.update
        return lambda *a: 1

    def update(self, h, _, at, size, dc, *more):
        if at is not None:
            self.layers[h] = (at.x, at.y, dc[: size.cy, : size.cx].copy(), more[2].alpha)
        elif self.layers.get(h):
            self.layers[h] = (*self.layers[h][:3], more[2].alpha)

    class Bitmap:
        def __init__(self, wide, high):
            self.pixels = self.dc = np.zeros((high, wide, 4), np.uint8)

        def close(self):
            pass

    def add(self, title, exe, box, color):
        h = len(self.all) + 100
        im = np.full((box[3], box[2], 3), color, np.uint8)
        im[:34] = 40
        im[60::40, 30:-30] = 90
        self.all[h] = dict(title=title, exe=exe, box=box, im=im)
        self.top = h
        return h

    def title(self, h):
        return self.all[h]["title"] if h in self.all else ""

    def kind(self, h):
        return "Stage"

    def rect(self, h):
        return self.all[h]["box"]

    def windows(self):
        return sorted(self.all, key=lambda h: h != self.top)

    def front(self):
        return self.top

    get_front = front

    def exists(self, h):
        return h in self.all

    visible = exists

    def screen(self, h=None):
        return SIZE, SIZE

    def picture(self, h):
        return self.all[h]["im"].copy()

    def vanish(self, h):
        self.seen[h] = False
        return {"window": h, "layered": False, "alpha": 255}

    def appear(self, was):
        self.seen[was["window"]] = True

    def close(self, h):
        self.all.pop(h, None)
        return True

    def close_tab(self, h, name, bare):
        self.tab = (h, name)
        return True

    def activate(self, h):
        self.top = h
        return True

    def copied(self, folder, stamp):
        return {}

    def parents(self, pid, most=4):
        return []

    def post(self, *a):
        return 1

    def first(self, process):
        pass

    def start(self, args):
        return subprocess.Popen(args, stdin=subprocess.DEVNULL)

    OURS, CHEAP_TO_READ, n = "Athena", False, 1

    def copies(self):
        return self.n

    def copy(self, text):
        self.n += 1
        self.clip = text
        return True

    def screens(self):
        return [SIZE]

    def look(self):
        """The whole screen as a person would see it."""
        out = np.full((SIZE[3], SIZE[2], 3), (120, 90, 60), np.uint8)
        for h in reversed(self.windows()):
            if self.seen.get(h, True):
                x, y, w, k = self.all[h]["box"]
                out[y : y + k, x : x + w] = self.all[h]["im"]
        with one:
            for o in overs:
                out = o.over(out)
        for x, y, im, alpha in [l for l in self.layers.values() if l]:
            h, w = im.shape[:2]
            a = im[:, :, 3:].astype(np.uint16) * alpha // 255
            out[y : y + h, x : x + w] = (
                im[:, :, :3].astype(np.uint16) * alpha // 255
                + out[y : y + h, x : x + w] * (255 - a) // 255
            ).clip(0, 255)
        return out


overs, one = [], threading.RLock()


class Sheet:
    def __init__(self):
        self.im, self.numbers, self.seen = None, None, 0

    def picture(self, im, size):
        self.im, self.size = im.copy(), size

    def place(self, numbers, seen):
        self.numbers, self.seen = numbers, seen

    def hide(self):
        self.seen = 0


class Over:
    """What sheets.py offers, with the arithmetic the graphics chip of a Mac does, so a sheet that
    is bent wrongly looks wrong here too."""

    def __init__(self, name):
        self.sheets, self.on, self.dark, self.area, self.single = [], False, 0, SIZE, None
        overs.append(self)

    def sheet(self):
        self.sheets.append(Sheet())
        return self.sheets[-1]

    def cover(self, area):
        self.area = area

    def show(self):
        self.on = True

    def dim(self, much):
        self.dark = much

    def hide(self):
        self.on, self.dark = False, 0
        for s in self.sheets:
            s.hide()

    def at_once(self):
        return one  # the Mac shows such changes together, so nobody looks in between

    def show_picture(self, im, area):
        self.cover(area)
        self.single = self.single or self.sheet()
        self.single.picture(im, area[2:])
        self.single.place((1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1), 1)
        self.show()

    def over(self, out):
        import cv2

        if not self.on:
            return out
        out = (out * (1 - self.dark)).astype(np.uint8)
        for s in [s for s in self.sheets if s.seen >= 0.02 and s.im is not None]:
            m, (h, w) = np.array(s.numbers, float).reshape(4, 4), s.im.shape[:2]
            # from the picture to the sheet, whose up is up
            flat = np.array([[s.size[0] / w, 0, 0], [0, -s.size[1] / h, s.size[1]], [0, 0, 1]])
            bent = np.array(
                [
                    [m[0][0], m[1][0], m[3][0]],
                    [m[0][1], m[1][1], m[3][1]],
                    [m[0][3], m[1][3], m[3][3]],
                ]
            )
            place = np.array(
                [[1, 0, self.area[0]], [0, -1, self.area[1] + self.area[3]], [0, 0, 1]]
            )
            got = (
                cv2.warpPerspective(
                    s.im, place @ bent @ flat, (SIZE[2], SIZE[3]), flags=cv2.INTER_AREA
                ).astype(np.float32)
                * s.seen
            )
            out = (got[:, :, :3] + out * (1 - got[:, :, 3:] / 255)).clip(0, 255).astype(np.uint8)
        return out


def like_windows():
    """Everything of Windows that is asked for is there, and does nothing."""
    import ctypes
    import socket

    if hasattr(socket, "AF_UNIX"):
        del socket.AF_UNIX
    ctypes.WinDLL = ctypes.windll = mock.MagicMock()
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE
    subprocess.BELOW_NORMAL_PRIORITY_CLASS = 0
    os.startfile = lambda what: opened(what)
    for name in ("winreg", "msvcrt", "winsound"):
        sys.modules[name] = mock.MagicMock()
    sys.modules["msvcrt"].locking.return_value = None


def like_mac():
    for name in (
        "objc",
        "AppKit",
        "Foundation",
        "Quartz",
        "ApplicationServices",
        "AVFoundation",
        "PyObjCTools",
    ):
        sys.modules[name] = mock.MagicMock()
    sys.modules["Foundation"].NSObject = object
    sheets, mainly = types.ModuleType("athena.mac.sheets"), types.ModuleType("athena.mac.mainly")
    sheets.Over, mainly.now = Over, lambda f, wait=True: f()
    from athena import mac

    for m in (sheets, mainly):
        sys.modules[m.__name__] = m
        setattr(mac, m.__name__.split(".")[-1], m)
    from athena.mac import browser, desk

    desk.run = lambda *a: opened(a[-1]) or True
    browser.window = lambda url, app=False, which=None: ["xdg-open", url]


def put_up():
    import importlib

    (like_mac if MAC else like_windows)()
    win, package = Win(), importlib.import_module("athena." + SYSTEM)
    sys.modules[f"athena.{SYSTEM}.win"] = package.win = win
    from athena.laptop import commands

    commands.NO_WINDOW = 0
    commands.athena = lambda *a: [sys.executable, str(Path(__file__).resolve()), *a]
    from athena.laptop import desk, front

    desk.downloads = lambda: Path.home() / "Downloads"
    desk.apps = lambda: {}
    desk.standard = lambda: None
    front.about = lambda h: {
        "wm_class": win.all[h]["exe"],
        "title": win.title(h),
        "pid": 0,
        "app": win.all[h]["exe"].capitalize(),
        "app_id": "",
        "window": h,
    }
    front.inside = lambda ctx, how="": (
        {"url": "https://example.com/a-page", "name": ctx.get("title")}
        if ctx.get("wm_class") == BROWSER
        else {}
    )
    front.selected = lambda ctx: None
    front.command_line = lambda pid: []
    front.recent = lambda *names: []
    front.players = lambda: []
    front.quiet = lambda: None
    return win


def opened(what):
    """A program that throws is another one, so what it opens is written down for the stage."""
    with open(Path(os.environ["ATHENA_HOME"]) / "opened", "a") as f:
        f.write(str(what) + "\n")


def play(photos, shots):
    import tempfile

    home = tempfile.mkdtemp(prefix="athena-stage-")
    os.environ.update(
        HOME=home,
        USERPROFILE=home,
        ATHENA_HOME=home,
        ATHENA_LOG=str(shots),
        XDG_RUNTIME_DIR=home + "/run",
        XDG_CONFIG_HOME=home + "/.config",
    )
    shots.mkdir(parents=True, exist_ok=True)
    win = put_up()
    from athena.laptop import film, fit
    import cv2
    from athena import meet
    from athena.laptop import bar, connect, local, phones, pretend, setup

    films = {n: str(shots / f"{n}.avi") for n in ("go", "stay")}
    for n, f in films.items():
        film.film(photos, f, stay=n == "stay")
    setup.change(camera=films["go"])
    t = bar.Tray()
    t.window = 1
    t.cards.start()
    threading.Thread(
        target=t.cards.serve, args=(local.listen(fit.RUN / "card.sock"),), daemon=True
    ).start()
    threading.Thread(target=t.safely, args=("door", t.door), daemon=True).start()
    t.warm_up()
    phone = pretend.Phone("Test phone")
    phones.addresses = lambda: ["127.0.0.1"]
    codes, real = [], meet.code
    meet.code = lambda *a: codes.append(real(*a)) or codes[-1]
    page = connect.Connect()
    page.begin()
    failed = []

    def until(f, wait=20):
        end = time.time() + wait
        while time.time() < end:
            if got := f():
                return got
            time.sleep(0.01)

    def need(good, *why):
        if not good:
            raise AssertionError(" ".join(map(str, why)))
        return good

    def shot(name):
        cv2.imwrite(str(shots / f"{name}.png"), win.look())

    need(until(lambda: "code" in page.step(), 5), "no code")
    need(phone.scan(codes[-1]) and until(lambda: "done" in page.step(), 3), "not paired")
    page.shut()

    def throw(way=(), plan={}):
        need(until(lambda: t.next and t.next.warm and not t.now, 40), "not ready")
        phone.plan = plan
        n = len(phone.throws)
        t.press(way)
        return need(
            until(lambda: len(phone.throws) > n and phone.throws[n], 10),
            "the phone was not called",
            t.last,
        )

    def idle():
        need(until(lambda: not t.now, 12), "it goes on")

    def film_of(name):
        setup.change(camera=films[name])
        idle()
        until(lambda: t.child and t.next and t.next.warm, 60)
        t.child.kill()  # the one that waits has the old settings
        until(lambda: not t.next, 5)

    def by_key():
        f = Path(home) / "Documents/shopping.txt"
        f.parent.mkdir()
        f.write_text("milk")
        h = win.add(NOTE.format("shopping.txt"), EDITOR, (200, 120, 700, 500), (250, 250, 250))
        p = throw(["send"], {"slow": 0.5})
        need(until(lambda: "all" in p["said"], 10), p)
        need(h in win.all, "closed too early")
        need(until(lambda: h not in win.all, 10), "not closed", t.last, p)
        need(p["files"] == {"shopping.txt": b"milk"} and p["more"] == ["K"], p)
        idle()

    def by_hand():
        h = win.add(PAGE, BROWSER, (150, 80, 900, 620), (90, 160, 240))
        p = throw(plan={"slow": 0.2, "hand": 2.4})
        need(until(lambda: win.seen.get(h) is False, 15), "not lifted", t.last)
        for i in range(8):
            time.sleep(0.2)
            shot(f"carry-{i}")
        need(until(lambda: "opened" in p or "open" in p["said"], 12), p["said"], t.last)
        need(p["item"]["url"] == "https://example.com/a-page", p["item"])
        idle()
        need(until(lambda: getattr(win, "tab", None) == (h, "A page"), 3), "the tab was not closed")
        need(win.seen[h], "the window with the other tabs is gone")
        return t.cards.stats()

    def comes_back():
        film_of("stay")
        h = win.add(NOTE.format("Plan.txt"), EDITOR, (150, 80, 900, 620), (240, 230, 250))
        p = throw()
        need(until(lambda: win.seen.get(h) is False, 15), "not lifted", t.last)
        need(until(lambda: win.seen.get(h), 12), "not back")
        need("open" not in p["said"], p["said"])
        idle()
        film_of("go")

    def cancels():
        h = win.add(NOTE.format("Stop.txt"), EDITOR, (150, 80, 900, 620), (240, 230, 250))
        throw()
        need(until(lambda: win.seen.get(h) is False, 15), "not lifted", t.last)
        began = time.time()
        t.press()
        need(until(lambda: win.seen.get(h), 5), "not back")
        took = time.time() - began
        idle()
        return f"{took:.2f}s"

    def fetches():
        im = np.full((1600, 740, 3), (200, 240, 220), np.uint8)
        cv2.putText(im, "On the phone", (60, 700), 0, 2.4, (40, 30, 200), 6)
        p = throw(
            ["fetch"],
            {
                "picture": cv2.imencode(".jpg", im)[1].tobytes(),
                "what": {
                    "t": "what",
                    "app": "com.android.chrome",
                    "label": "Chrome",
                    "url": "https://example.com/from-the-phone",
                },
            },
        )
        until(lambda: t.cards.mode == "land", 8)
        time.sleep(0.3)
        shot("fetch")
        h = win.add("From the phone", BROWSER, (200, 100, 800, 600), (200, 240, 220))
        need(until(lambda: "landed" in p["said"], 10), p["said"], t.last)
        time.sleep(0.2)
        shot("fetch-becomes")
        need(
            "https://example.com/from-the-phone" in (Path(home) / "opened").read_text(),
            "not opened",
        )
        idle()
        need(until(lambda: t.cards.m is None, 9), "the card stays")

    def a_file_from_the_phone():
        im, body = np.full((1600, 740, 3), 250, np.uint8), os.urandom(300_000)
        p = throw(
            ["fetch"],
            {
                "picture": cv2.imencode(".jpg", im)[1].tobytes(),
                "file": [body[:200_000], body[200_000:]],
                "what": {
                    "t": "what",
                    "app": "com.example.files",
                    "label": "Files",
                    "file": "a: b?.pdf",
                    "size": len(body),
                },
            },
        )
        need(until(lambda: "landed" in p["said"], 15), p["said"], t.last)
        # Windows doesn't allow such a name, the Mac does
        got = next((Path(home) / "Downloads/Athena").glob("a*b*.pdf"))
        need(got.read_bytes() == body and (MAC or got.name == "a_ b_.pdf"), got)
        idle()

    def locked():
        h = win.add(NOTE.format("Locked.txt"), EDITOR, (150, 80, 900, 620), (240, 230, 250))
        throw(["send"], {"first": "locked"})
        idle()
        need("is locked" in t.last, t.last)
        need(until(lambda: win.seen.get(h, True), 2), "the window stays hidden")
        need(h in win.all, "it was closed")
        return t.last

    def door():
        im = np.full((1400, 1000, 3), 220, np.uint8)
        with mock.patch("athena.laptop.commands.Popen") as run:
            said = phone.visit(
                {"t": "sheet", "book": "ab" * 8, "page": 1, "paper": "picture"},
                cv2.imencode(".jpg", im)[1].tobytes(),
            )
            need(said == {"t": "kept", "pages": 1}, said)
            need(until(lambda: run.called, 12), "no notebook opened")
        need(phone.visit({"t": "throw"})["ok"], "not begun")
        need(until(lambda: t.now, 3), "not begun")
        until(lambda: t.now and t.now.line, 60)
        t.press()
        idle()

    only = os.environ.get("ATHENA_ONLY", "").split()
    for f in (by_key, by_hand, comes_back, cancels, fetches, a_file_from_the_phone, locked, door):
        if only and f.__name__ not in only:
            continue
        began = time.time()
        try:
            more = f()
            word = "PASS"
        except Exception as e:
            import traceback

            traceback.print_exc()
            more, word = e, "FAIL"
            failed.append(f.__name__)
            shot(f"failed-{f.__name__}")
            if t.now:
                t.press()
                until(lambda: not t.now, 6)
        print(word, f.__name__, f"{time.time() - began:.1f}s", more or "", flush=True)
    t.going = False
    if t.child:
        t.child.kill()
    os._exit(bool(failed))


if __name__ == "__main__":
    if len(sys.argv) == 3 and os.path.isdir(sys.argv[1]):
        play(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    elif not os.environ.get("ATHENA_HOME"):
        sys.exit(__doc__)  # never with somebody's own settings
    else:
        put_up()
        from athena.laptop import start

        start.main()
