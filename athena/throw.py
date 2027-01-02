"""Grab and throw to the S26. No window: a rising sound means the camera is on, a falling one means
it is off. No video is saved."""

import collections, fcntl, json, math, os, signal, subprocess, sys, threading, time
from pathlib import Path
from athena import (
    HERE,
    data,
    eyes,
    hand,
    lens,
    mates,
    old_way,
    phone,
    pick,
    post,
    recent,
    redmi,
    own,
    undo,
    whose,
)

try:
    from athena import carry
except ImportError:
    carry = None  # then it throws the old way, without the floating window

REDMI, S26 = redmi.REDMI, own.PHONE
SCRCPY = own.SCRCPY
# a frozen Redmi camera needs about 30 seconds to restart itself
WAIT, HARD_LIMIT, PATIENCE = (
    10,
    260,
    45,
)
T0 = time.time()


class Shape:
    """For the floating window: two of the last three pictures must agree."""

    def __init__(self):
        self.recent = collections.deque(maxlen=3)
        self.gone = 0
        self.now = "none"

    def feed(self, s):
        self.recent.append(s)
        self.gone = self.gone + 1 if s == "none" else 0
        top, k = collections.Counter(self.recent).most_common(1)[0]
        if k >= 2:
            self.now = top
        return self.now


def palm(p):
    """Middle of the palm, 0..1. The Redmi faces the person, so left and right are swapped."""
    p = [p[i] for i in (0, 5, 9, 13, 17)]
    return 1 - sum(q[0] for q in p) / 5, sum(q[1] for q in p) / 5


class Gesture:
    """open -> fist = grab. Throw = the fist leaves the picture (carried to the phone), or opens in
    view.
    Two of the last three frames must agree; GONE frames without a hand mean it really left.
    A fist is counted from the last open hand on: fingers that are half out flicker between the two,
    and that is no grab. Only the hand that was open can take it, not the one beside it."""

    GONE = 5
    # picture widths a hand may be from where the open one was last seen, when its track broke off
    REACH = 0.2

    def __init__(self, of=3):
        self.recent = collections.deque(maxlen=of)
        self.stage = "show"
        self.gone = 0  # of: 1 for the phone, which has compared three pictures already
        self.hand = None  # the one that was shown open

    def other(self, hand):
        """Surely not the hand that was shown open, and never open itself. Two that were there at
        the same time are two hands."""
        mine = self.hand
        if not hand or not mine or hand is mine or hand.shut:
            return False
        return hand.born <= mine.t or math.hypot(hand.x - mine.x, hand.y - mine.y) > self.REACH

    def feed(self, s, hand=None):
        """hand: its track in whose.py, when that is known."""
        if self.stage == "ready" and s != "open" and self.other(hand):
            return self.stage
        if self.stage == "show" and s == "fist" and hand and hand.shut:
            self.stage, self.hand = "ready", hand  # it was open while the eyes were on another one
        if self.stage == "ready" and s == "open":
            self.recent.clear()
        self.recent.append(s)
        self.gone = self.gone + 1 if s == "none" else 0
        top, k = collections.Counter(self.recent).most_common(1)[0]
        if self.stage == "grabbed" and self.gone >= self.GONE:
            self.stage = "thrown"
        elif k >= min(2, self.recent.maxlen):
            if self.stage == "show" and top == "open":
                self.stage, self.hand = "ready", hand
                self.recent.clear()
            elif self.stage == "ready" and top == "fist":
                self.stage = "grabbed"
            elif self.stage == "grabbed" and top == "open":
                self.stage = "thrown"
        return self.stage


def fingers(pts):
    """For each finger how much further from the wrist its tip is than its middle joint: well above
    1 when it is out, below 1 when it is folded."""
    d = lambda a: sum((x - y) ** 2 for x, y in zip(pts[0], pts[a])) ** 0.5
    return [d(tip) / (d(joint) or 1) for tip, joint in ((8, 6), (12, 10), (16, 14), (20, 18))]


def classify(pts, pinch=own.PINCH, up=own.UP, down=own.DOWN):
    d = lambda a, b: sum((x - y) ** 2 for x, y in zip(pts[a], pts[b])) ** 0.5
    if pinch:
        gap = d(4, 8) / (d(0, 9) or 1)
        # thumb tip to finger tip, against the length of the palm
        return "fist" if gap < 0.28 else "open" if gap > 0.42 else "between"
    return shape(fingers(pts), up, down)


def shape(f, up=1.15, down=1.15):
    return "open" if sum(v > up for v in f) >= 3 else "fist" if max(f) <= down else "between"


def every_hand(all, main, W, H):
    """All hands of this picture as whose.py takes them, the followed one first."""
    out, long = [], max(W, H)
    for f in ([main] if main else []) + [f for f in all if f is not main]:
        p, w = f
        x, y = palm(p)
        size = math.hypot((p[0][0] - p[9][0]) * W, (p[0][1] - p[9][1]) * H) / long
        x, y, raw = x * W / long, y * H / long, x
        if any(math.hypot(o["x"] - x, o["y"] - y) < 0.5 * max(size, o["size"]) for o in out):
            continue  # the same hand, found twice
        shape, spot = classify(w), getattr(f, "spot", None)
        out.append(
            dict(
                shape=shape,
                x=x,
                y=y,
                raw=raw,
                size=size,
                side=getattr(f, "side", 0) * (-1 if own.MIRRORED else 1),
                sure=getattr(f, "sure", None),
                knuckles=[((1 - p[i][0]) * W / long, p[i][1] * H / long) for i in (5, 9, 13, 17)],
                still=bool(spot and (spot["rest"] or spot["parked"])),
            )
        )
    return out


SIGNS = {
    "wait": "Starting the camera",
    "on": "Show your open hand",
    "seen": "I see your hand",
    "off": "",
}


def sound(name):
    """The camera is never on without a beep or a sign: when the sign can't be shown, it beeps after
    all."""
    if (
        not own.SOUNDS
        and (name == "problem" or carry and carry.sign(SIGNS[name]))
        or name == "wait"
    ):
        return
    try:
        subprocess.Popen(
            ["pw-play", str(data(f"sounds/{name}.wav"))],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def heal():
    """Lets heal.py look at all devices once this has ended."""
    try:
        from athena import heal as h

        h.begin()
    except Exception as e:
        note("no check", why=repr(e))


EARLY = Path.home() / ".cache/grab-throw/early"  # when a throw was last given up before the beep


def gave_up(waited):
    """Stopped before the beep: after a long wait, or twice within a minute, the camera is probably
    not coming."""
    try:
        again = time.time() - EARLY.stat().st_mtime < 60
    except OSError:
        again = False
    EARLY.touch()
    return waited > 6 or again


broken = []


def problem(text, check=True):
    """check=False: nothing is broken, there was just nothing to do."""
    if check:
        broken.append(1)
    sound("problem")
    subprocess.run(["notify-send", "-a", "Athena", "Athena", text])
    return text


def or_later(text, item, ctx, away=True):
    """The phone is asleep or away: the throw waits for it. What can't wait stays, and this says
    why."""
    try:
        from athena import later

        if not away or not later.put(item, ctx):
            return problem(text)
    except Exception as e:
        note("not kept for later", why=repr(e))
        return problem(text)
    used(item, ctx)
    note("waits", kind=item["kind"])
    subprocess.run(
        ["notify-send", "-e", "-a", "Athena", "Athena", own.words("Waiting for {phone}")]
    )
    return "waits"


def camera_there():
    return lens.there() if own.CAMERA else os.path.exists("/dev/video10")


def open_camera(cv2):
    """The webcam from config.json, see lens.py, or the camera phone's picture on /dev/video10."""
    return lens.open(cv2) if own.CAMERA else cv2.VideoCapture(10, cv2.CAP_V4L2)


# its time says when the room was last dark, or, with a word in it, when the light last failed
NIGHT = Path.home() / ".cache/grab-throw/night"


def lately():
    """ "dark", "no light" or "": what was found in the last 20 minutes. After that it is looked at
    again."""
    try:
        return (
            (NIGHT.read_text() or "dark") if 0 <= time.time() - NIGHT.stat().st_mtime < 1200 else ""
        )
    except (OSError, ValueError):
        return ""


def night():
    """The room was dark a moment ago, so the next throw starts with the light on."""
    return own.LIGHT and lately() == "dark"


def found(what):
    """A full disk must not stop a throw."""
    try:
        NIGHT.parent.mkdir(parents=True, exist_ok=True)
        NIGHT.write_text(what)
    except OSError:
        pass


def start_camera():
    torch = ["--camera-torch"] if night() else []
    cmd = [
        str(SCRCPY),
        "-s",
        REDMI,
        "--video-source=camera",
        "--camera-id=0",
        "--camera-size=640x480",
        "--camera-fps=30",
        "--video-bit-rate=2M",
        "--no-audio",
        "--no-window",
        "--v4l2-sink=/dev/video10",
        f"--time-limit={HARD_LIMIT}",
        *torch,
    ]
    first = [
        "sh",
        "-c",
        'timeout 5 adb -s "$1" shell "$2" >/dev/null 2>&1; shift 2; exec "$@"',
        "_",
        REDMI,
        redmi.SCREEN_ON % 15,
    ]
    return subprocess.Popen(
        first + cmd,
        env={**os.environ, "ADB": "/usr/bin/adb"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def first_in_line(on):
    """While something is in the hand, the desktop's drawing goes before background jobs. Athena
    itself runs in athena.slice, see start.js."""
    try:
        subprocess.Popen(
            [
                "systemctl",
                "--user",
                "set-property",
                "--runtime",
                "session.slice",
                f"CPUWeight={2000 if on else 100}",
            ],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def deliver(item):
    """Without the floating window: straight to the phone, which keeps files and opens links.
    post.py says it when a file doesn't get there after all."""
    how, what = item["send"], item["value"]
    if how in ("app", "tabs"):
        return False
    _, can = post.there()
    if not can:
        if how == "files":
            item["value"] = what = [pick.zipped(f) if os.path.isdir(f) else f for f in what]
        return old_way.deliver(how, what)
    if how != "files":
        return post.go({how: what}, patience=8) is None
    subprocess.Popen(
        [sys.executable, str(HERE), "post.py", *map(os.path.abspath, what)],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def used(item, ctx):
    """A copy is thrown once; the next throw takes what is in front again."""
    try:
        item["kind"].startswith("copied") and (pick.RUN / "thrown-copy").write_text(
            str(ctx.get("copy_id"))
        )
    except OSError:
        pass


def remember(item, ctx):
    used(item, ctx)
    recent.sent(item, ctx)


def landed(item):
    """The same thing may still wait from an earlier try."""
    try:
        from athena import later

        later.done(item)
    except Exception as e:
        note("still waits", why=repr(e))


def tell(item, going):
    """What the person should know after a throw that worked."""
    landed(item)
    undo.left(item, going)
    if item.get("all"):
        mates.everyone(item)
    if item.get("say"):
        text = "Not all of it moved", own.words(item["say"])
    elif going.item["kind"] == "screenshot" and not getattr(going, "missing", False):
        text = "Sent as a picture", own.words("{phone} has no app for this window.")
    else:
        return
    subprocess.Popen(["notify-send", "-e", "-a", "Athena", *text])


def wait_for(going):
    """The hand has opened over the S26. The camera is off; a big file may still be on its way."""
    while (how := going.hand("none", 0, 0.5, 0.5)) is None:
        time.sleep(0.02)
    return how


def page_open():
    """Whether Athena's page is open on an iPhone. Only Linux has the page."""
    if sys.platform != "linux":
        return False
    from athena import iphone

    return iphone.here()


def line_to(**more):
    """The line to the phone. When none is linked but Athena's page is open on an iPhone, the line
    to that. None when only other computers were paired."""
    ip = phone.address()
    if not ip and page_open():
        from athena import iphone

        return iphone.Line()
    if not ip and mates.all_() and not mates.phone_there():
        return None
    return carry.Phone(S26, ip, **more)


def by_key(way, ctx, items, note):
    """Without a hand and without a camera: "send" throws what is in front to the phone, "fetch"
    brings what the phone shows."""
    if not carry or not carry.CARD_SOCK.exists():
        return problem("Log out of the laptop and back in once, then this works."), None
    held = {"kind": "from the phone", "send": "none", "value": []}
    if way == "send":
        found = items()
        if not found:
            return problem("Nothing to throw", False), None
        held = found[0]
        if held["send"] == "none":
            return problem(held["why"], False), None
        if held["send"] == "app":
            held["shot"] = ctx.get("shot")
    m = mates.button() if way == "send" else None
    if m and not mates.aim() and page_open():
        m = None  # nothing was chosen yet, and the page is open right now
    if m:
        own.NAMES["phone"] = m["name"]
    try:
        line = mates.Far(m) if m else line_to(keys=True)
    except OSError:
        return or_later(
            own.words(
                "The laptop has no connection to {phone}. Check that both are on the same Wi-Fi."
            ),
            held,
            ctx,
            way == "send",
        ), None
    if not line:
        return problem(
            "What is open on another computer is thrown from there. Fetching needs a phone.", False
        ), None
    line.start()
    judge = carry.Judge()
    try:
        going = (
            carry.Carry(held, ctx, 0.5, 0.45, line, judge)
            if way == "send"
            else carry.Bring(line, judge)
        )
    except OSError:
        line.stop(cancel=True)
        return problem("The window could not be lifted, so it stays here. Try again."), None
    how = going.by_itself()
    note(
        "by key",
        way=way,
        kind=going.item["kind"],
        look=going.look,
        end=how if how in ("back", "opened") else "problem",
    )
    if how in ("opened", "back") and way == "send":
        remember(held, ctx)
    if how == "opened" and way == "send":
        tell(held, going)
    return (
        how if how in ("back", "opened") else or_later(how, held, ctx, way == "send" and going.away)
    ), held


def clean(ctx, sent):
    """Temporary pictures live in memory only; a sent one stays 3 minutes so it can be sent again if
    the Wi-Fi drops."""
    for p in [*pick.RUN.glob("grab-*.png*"), *pick.RUN.glob("from-phone.*")]:
        p.unlink(missing_ok=True)
    for f in {ctx.get("shot"), ctx.get("clip_image")} - {None}:
        p = Path(f)
        if p.parent != pick.RUN:
            continue
        if sent and f in sent["value"]:
            subprocess.Popen(
                ["sh", "-c", 'sleep 180; rm -f -- "$1"', "_", f], start_new_session=True
            )
        else:
            p.unlink(missing_ok=True)


from athena import diary
from athena.diary import chat_facts, note


class Cancelled(BaseException):
    """The shortcut was pressed again. Not an Exception, so nothing on the way swallows it."""


def cancel_other(lock):
    """A second press of the shortcut stops the first, whatever it is doing. If it hangs, it is
    ended; the desktop then puts the window back by itself.
    True when that was only hand mode: the throw goes on in its place."""
    lock.seek(0)
    pid, *hands = lock.read().split() or [""]  # hand mode says so, see control.py
    if not pid:
        return
    for sig, wait in ((signal.SIGUSR1, 1), (signal.SIGKILL, 1)):
        try:
            os.kill(int(pid), sig)
        except ProcessLookupError:
            return
        end = time.time() + wait
        while time.time() < end:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.02)
            if (
                sig == signal.SIGUSR1
                and os.fstat(lock.fileno()).st_size == 0
                and end - time.time() < 0.5
                and wait < 9
            ):
                end += 6
                wait = 9  # it heard, and is putting things away
        else:
            continue
        if sig == signal.SIGKILL:
            broken.append(1)
            # it could not switch its camera off itself
            subprocess.run(["pkill", "-f", f"v4l2-sink=/dev/video10 --time-limit={HARD_LIMIT}"])
        return bool(hands)


def main():
    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    lock = open(pick.RUN / "lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # already watching: a second press cancels
        if not cancel_other(lock):
            try:
                clean({k: v for part in sys.stdin for k, v in json.loads(part).items()}, None)
            except ValueError:
                pass
            return "cancelled by the shortcut"
    busy = [True]  # off once it is finishing, so a cancel cannot disturb the clean-up

    def cancelled(*_):
        if busy[0]:
            busy[0] = False
            lock.truncate(0)
            raise Cancelled

    signal.signal(signal.SIGUSR1, cancelled)
    for p in pick.RUN.glob("*.txt"):
        p.unlink(missing_ok=True)  # text thrown earlier
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    if (pick.RUN / "heal").exists():
        from athena import heal as h

        h.stop()  # a check may be using the camera
    ctx, box, cam, cap, rec, close, sent, going, line, going_was, held = (
        {},
        {},
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
    )
    who = None
    some, lamp = [], False  # the last pictures before the beep; the light was tried
    webcam_on = (
        subprocess.run(["systemctl", "--user", "-q", "is-active", "redmi-cam"]).returncode == 0
    )
    # the "off" sound plays only after an "on" sound, once the camera has really stopped
    beeped = []

    def stop():
        if cam and cam.poll() is None:
            cam.terminate()
            try:
                cam.wait(3)
            except subprocess.TimeoutExpired:
                cam.kill()
                cam.wait()
        if own.CAMERA and cap:
            cap.release()
        if (cam or own.CAMERA) and beeped:
            beeped.clear()
            sound("off")

    def lit(why):
        """Starts the camera again with its light on, only before the beep. A light that doesn't
        work must not stop the throw, so then it starts without. False: the camera is stuck."""
        nonlocal cam, cap, lamp
        lamp = True
        found("dark")
        note("dark", light=True, told=why, room=eyes.room(some))
        cap.release()
        for light in (True, False):
            if not light:
                found("no light")
                note("no light")
            stop()
            cam = start_camera()
            began = time.time()
            while time.time() - began < 6 and not (light and cam.poll() is not None):
                cap = open_camera(cv2)
                if cap.isOpened() and cap.read()[0]:
                    cap = eyes.Newest(cap, come_back)
                    some.clear()
                    return True
                cap.release()
                time.sleep(0.03)
        return False

    def come_back(stopped):
        """The camera gives no picture any more in the middle of a throw, as when the Wi-Fi is weak
        for a moment. What is in the hand stays there meanwhile."""
        nonlocal cam
        began = time.time()
        note("camera came loose", at=round(began - T0, 1))
        going and carry.sign(own.words("{camera} lost its connection. Getting it back"))
        try:
            while time.time() - began < 20 and not stopped():
                if cam:
                    if cam.poll() is None:
                        cam.kill()
                        cam.wait()
                    if (
                        not redmi.adb("-s", REDMI, "shell", "true", t=3)[0]
                        and not redmi.relink()
                        or stopped()
                    ):
                        time.sleep(0.3)
                        continue
                    redmi.wake()
                    fresh = start_camera()
                    if stopped():
                        fresh.kill()
                        return None
                    cam = fresh
                tried = time.time()
                while time.time() - tried < 6 and not stopped():
                    new = open_camera(cv2)
                    if new.isOpened() and new.read()[0]:
                        note("camera is back", after=round(time.time() - began, 1))
                        return new
                    new.release()
                    time.sleep(0.05)
        finally:
            going and carry.sign("")

    def dark_there():
        return bool(line and line.dark)  # the phone's own word; an old app never says it

    def may_light():
        # an ordinary webcam has no light, and one that failed or is on already is left alone
        return own.LIGHT and not own.CAMERA and cam and not lamp and not lately()

    def too_long():
        stop()
        os._exit(3)

    dog = threading.Timer(HARD_LIMIT, too_long)
    dog.daemon = True
    dog.start()
    try:
        heard = threading.Event()

        def hear():  # the desktop may be slow to answer, and Chrome can still say what is in front
            try:
                for part in sys.stdin:
                    ctx.update(json.loads(part))
                    if ctx.get("told"):
                        heard.set()  # the picture may still be on its way
            except ValueError as e:
                box["error"] = repr(e)
            heard.set()

        threading.Thread(target=hear, daemon=True).start()

        def items():
            heard.wait(1.6)
            used = pick.RUN / "thrown-copy"
            return pick.choices(
                ctx, pick.chrome_tabs(), pick.players(), used.read_text() if used.exists() else None
            )

        way = next((a for a in sys.argv[1:] if a in ("send", "fetch")), None)
        if way:
            first_in_line(True)
            how, sent = by_key(way, ctx, items, note)
            return how
        if not camera_there() and mates.all_():
            first_in_line(True)
            how, sent = by_key("send", ctx, items, note)
            return how  # a computer without a camera can still throw
        if not camera_there():
            return problem(lens.why() if own.CAMERA else "Webcam driver is not loaded")
        if not webcam_on and not own.CAMERA:
            cam = start_camera()  # first, so it wakes while everything else loads
        first_in_line(True)
        link = {}
        sound("wait")
        if not own.CAMERA:
            threading.Thread(target=lambda: link.update(ok=redmi.wake()), daemon=True).start()

        def call():  # the S26 opens its eyes too, so the hand can also start there
            p = line_to()
            p and p.start()
            return p

        if carry and carry.CARD_SOCK.exists():
            try:
                line = call()
            except OSError as e:
                note("no line", why=repr(e))

        def think():
            try:
                box["items"] = items()
            except Exception as e:
                box["items"] = []
                box["error"] = repr(e)

        brain = threading.Thread(target=think, daemon=True)
        brain.start()
        os.environ["OPENCV_LOG_LEVEL"] = "OFF"
        os.environ["OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT"] = (
            "3"  # a camera without a picture is noticed after 3 seconds, not 10
        )
        import cv2

        mp, BaseOptions, vision = eyes.finder()
        options = lambda mode, sure=0.3, hands=2: vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(data("hand_landmarker.task"))),
            running_mode=mode,
            num_hands=hands,
            min_hand_detection_confidence=sure,
            min_hand_presence_confidence=sure,
            min_tracking_confidence=sure,
        )
        V, I = vision.RunningMode.VIDEO, vision.RunningMode.IMAGE
        hands_in = lambda *a: lambda: vision.HandLandmarker.create_from_options(options(*a))
        face = lambda: vision.FaceDetector.create_from_options(
            vision.FaceDetectorOptions(
                base_options=BaseOptions(model_asset_path=str(data("face.tflite"))), running_mode=V
            )
        )
        rec, one, strict, look, *close = eyes.together(
            hands_in(V), hands_in(V, 0.3, 1), hands_in(I, 0.5, 1), face, *[hands_in(I, 0.12)] * 4
        )
        rgb = lambda f: mp.Image(
            image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
        )
        sight = eyes.Eyes(
            lambda f, ms: rec.detect_for_video(rgb(f), ms),
            [lambda f, c=c: c.detect(rgb(f)) for c in close],
            lambda f, ms: one.detect_for_video(rgb(f), ms),
            lambda f: strict.detect(rgb(f)),
        )
        ok = False
        retried = False
        unstuck = False
        began = time.time()
        told = False
        while not ok and time.time() - T0 < (8 if own.CAMERA else PATIENCE):
            if cam and not retried and (cam.poll() is not None or link.get("ok") is False):
                retried = True
                stop()
                if not redmi.relink():
                    return problem(
                        own.words("Can't reach {camera}. Turn on its Wireless debugging once.")
                    )
                redmi.wake()
                cam = start_camera()
                began = time.time()
            # connected, but the camera gives no picture
            elif cam and not unstuck and time.time() - began > 6:
                unstuck = True
                stop()
                redmi.unstick()
                redmi.wake()
                cam = start_camera()
            # still nothing: the Redmi's camera itself is restarting
            elif cam and (cam.poll() is not None or time.time() - began > 11):
                if not told:
                    told = True
                    subprocess.Popen(
                        [
                            "notify-send",
                            "-e",
                            "-a",
                            "Athena",
                            "Athena",
                            own.words("The camera of {camera} is restarting. Wait for the beep."),
                        ]
                    )
                if night():
                    found("no light")  # perhaps it is the light that keeps it from starting
                stop()
                time.sleep(1.5)
                cam = start_camera()
                began = time.time()
            # it was left on as a webcam and has frozen: that helps nobody, so it is started afresh
            elif webcam_on and not cam and not own.CAMERA and time.time() - began > 2:
                webcam_on = False
                subprocess.run(["systemctl", "--user", "stop", "redmi-cam"], timeout=15)
                note("webcam was frozen")
                redmi.unstick()
                redmi.wake()
                cam = start_camera()
                began = time.time()
            cap = open_camera(cv2)
            ok = cap.isOpened() and cap.read()[0]
            if not ok:
                cap.release()
                time.sleep(0.03)
            else:
                cap = eyes.Newest(cap, come_back)
        if not ok:
            return problem(
                lens.why()
                if own.CAMERA
                else own.words(
                    "The camera of {camera} is stuck. Restart {camera}, then turn on its Wireless debugging."
                )
            )
        stuck = lambda: problem(
            own.words(
                "The camera of {camera} is stuck. Restart {camera}, then turn on its Wireless debugging."
            )
        )
        if may_light():
            time.sleep(0.25)
        some = [p for good, p in (cap.read() for _ in range(6 if may_light() else 2)) if good]
        if (
            may_light()
            and (eyes.too_dark(some) or dark_there() and eyes.too_dark(some, True))
            and not lit("phone" if dark_there() else "camera")
        ):
            return stuck()
        # The beep means "now": both cameras see. The phone's may need a moment more than this one,
        # or never come (locked, away).
        mine, end = time.time(), time.time() + 2.5
        while (
            line
            and not line.eyes
            and not line.blind
            and time.time() < end
            and (
                line.tells and line.state == "ready" or not line.state and time.time() - mine < 1.2
            )
        ):
            good, f = cap.read()
            some = [*some, f][-6:] if good else some
            if dark_there() and may_light() and eyes.too_dark(some, True) and not lit("phone"):
                return stuck()  # its word came while waiting for it
        sound("on")
        beeped.append(1)
        note(
            "ready",
            laptop=round(mine - T0, 2),
            phone=round(line.eyes - T0, 2) if line and line.eyes else None,
            beep=round(time.time() - T0, 2),
            call=getattr(line, "steps", None),
            blind=bool(line and line.blind),
            room=eyes.room(some),
            light=night() and bool(cam),
        )
        if line and line.blind:
            carry.sign(
                getattr(line, "hint", None)
                or own.words(
                    "{phone}'s camera is busy. Carry it out of this picture to send, or bring your fist here to fetch."
                )
            )
        print(f"watching after {time.time() - T0:.2f}s", flush=True)
        g = Gesture()
        shape = Shape()
        going = None
        at = (0.5, 0.5)
        held = None
        end = time.time() + WAIT
        judge = carry.Judge(usual=carry.usual()) if carry else None
        there = Gesture(1)
        state = ""
        count = collections.Counter()
        prev = "show"
        marks = {}
        sx, sy = hand.Smooth(), hand.Smooth()
        fx, fy, true = hand.Follow(0.5), hand.Follow(0.42), hand.Real()
        raw = 0.5
        you = 0
        n = 0
        closed = card = None
        both = []
        looks = [0, 0, 1]
        who = whose.Whose(own.PINCH) if judge and own.WHOSE else None
        sight.pairs = bool(who) and not own.PINCH

        def mine_now(it, camera):
            """The hand that grabbed has it from now on."""
            if who:
                who.begin(camera, time.time())
                it.whose, it.given, it.show = who, follow, bumped
            return it

        def follow(camera, x, y):
            if camera == "laptop":
                sight.give(1 - x * max(W, H) / W, y * max(W, H) / H)

        def bumped(text, loud):
            carry.sign(text) and threading.Timer(2.5, lambda: carry.sign("")).start()
            loud and own.SOUNDS and sound("seen")

        came = None  # since when there is a fist that was never an open hand here
        while going or time.time() < end:
            ok, f = cap.read()
            for _ in range(20):  # one lost picture is no reason to stop
                if ok:
                    break
                time.sleep(0.02)
                ok, f = cap.read()
            if not ok:
                return problem(own.words("{camera} stopped. Press Win+G again."))
            ms = int((time.time() - T0) * 1000)
            sight.moving.elsewhere = bool(going and going.at == "phone")
            seen = sight.look(f, ms)
            if seen and not true(*palm(seen[0]), time.time()):
                seen = None
            if (
                seen
                and going
                and (sight.moving.thing() or going.at == "phone" and sight.moving.resting())
            ):
                seen = None  # some object, or the other hand lying on the desk
            n += 1
            H, W = f.shape[:2]
            if going and n % 4 == 0:  # a face turns slowly, so now and then is enough
                d = look.detect_for_video(rgb(f), ms).detections
                k = (
                    [
                        (q.x * W, q.y * H)
                        for q in max(d, key=lambda q: q.bounding_box.width).keypoints[:3]
                    ]
                    if d
                    else None
                )
                you += ((hand.face(*k) if k else 0) - you) * 0.5
            seen_now = classify(seen[1]) if seen else "none"
            count[seen_now] += 1
            if not going and seen:
                # when this fist was first seen, to time the card
                closed = (
                    closed or time.time()
                    if seen_now == "fist"
                    else None
                    if seen_now == "open"
                    else closed
                )
            if going:
                looks = [looks[0] + 1, looks[1] or time.time(), time.time()]
            points = 0
            if seen:
                p, w = seen
                at = palm(p)
                points = hand.score(
                    math.hypot((p[0][0] - p[9][0]) * W, (p[0][1] - p[9][1]) * H) / max(W, H),
                    *at,
                    hand.facing(w),
                    you,
                )
                raw = at[0]
                diary.finger(time.time(), seen_now, at, points, w)
                if not going and seen_now != "fist":
                    fx.low = fy.low = None  # the range starts where the hand closes
                at = fx(sx(at[0], time.time(), 0.06)), fy(sy(at[1], time.time(), 0.06))
            steady = shape.feed(seen_now)
            if who:
                hands = every_hand(sight.all, seen, W, H)
                if who and sight.pairs:
                    who.felt("laptop", sight.brushed, time.time())
                if going:
                    going.saw(hands, time.time(), bool(seen))
                else:
                    who.feed("laptop", hands, time.time(), first=bool(seen))
            if going:
                if seen and steady == "none":
                    # a single find is better than none
                    steady = "fist" if seen_now == "fist" else "between"
                how = going.hand(steady, shape.gone, *at, points, raw)
                if how is None:
                    if going.opening and (cam or own.CAMERA):
                        cap.release()
                        stop()
                        cam = None
                        dog.cancel()
                        how = wait_for(going)
                    else:
                        continue
                diary.fingers(how)
                note(
                    "carried",
                    second=who and dict(who.seen),
                    fault=getattr(going, "fault", None),
                    refused=going.refused,
                    both=[(round(a - going.start, 1), *b) for a, *b in going.trace],
                    motion=getattr(going.card, "stats", None),
                    pictures=dict(count),
                    told=dict(going.told),
                    at=going.at,
                    kind=held["kind"],
                    closing=getattr(going, "closing", None),
                    look=going.look,
                    cost=round(sight.cost * 1000),
                    saw=both,
                    speed={
                        "laptop": {
                            "looks": round((looks[0] - 1) / max(0.1, looks[2] - looks[1])),
                            "card": card,
                        },
                        "phone": getattr(line, "pace", None) or None,
                    },
                    front=ctx.get("wm_class"),
                    shot=bool(ctx.get("shot")),
                    bad=ctx.get("bad"),
                    tab=sorted(k for k in held.get("tab") or {} if k in ("id", "alone")),
                    marks=marks,
                    chat=chat_facts(held.get("chat")),
                    chrome=ctx.get("chrome"),
                )
                going_was, going = going, None
                if how == "back":
                    # put back: the window was meant, so the next throw takes that
                    remember(held, ctx)
                if how == "opened":
                    sent = dict(held, value=[held.get("shot")]) if held["send"] == "app" else held
                    remember(held, ctx)
                    tell(held, going_was)
                print(marks, how, "%.2f" % (time.time() - T0), held["kind"])
                return (
                    how
                    if how in ("back", "opened")
                    else or_later(how, held, ctx, going_was.sends and going_was.away)
                )
            else:
                loose = seen_now == "fist" and not own.PINCH and not hand.tucked(seen[1])
                now = g.feed(
                    "between" if loose else seen_now,
                    who.main.get("laptop") if who and seen else None,
                )
                t = time.time()
                if judge and seen and not (sight.moving.resting() and g.stage == "show"):
                    judge.feed("laptop", steady, points, t, raw)
                while line and (e := line.event()):
                    state = (
                        e["t"]
                        if e.get("t") in ("ready", "locked", "nocamera", "gone", "left")
                        else state
                    )
                    if e.get("t") != "see":
                        continue
                    if who and "near" in e:
                        who.felt("phone", e["near"] is True, t)
                    if who:
                        who.feed("phone", carry.hands_of(e), t, old="look" not in e)
                    judge.feed("phone", e["shape"], e["score"], t, e.get("x"))
                    was = there.stage
                    if there.feed(e["shape"]) != was:
                        end = t + WAIT
                        was == "show" and sound("seen")
                if steady == "open" or g.stage != "show" or not seen and came and t - came > 1.5:
                    came = None
                elif steady == "fist" and seen and not sight.moving.resting():
                    came = came or t
                took = (
                    True
                    if line
                    and line.blind
                    and line.state == "ready"
                    and not line.over
                    and came
                    and t - came > 0.35
                    else judge.grab("phone", t)
                    if line and there.stage == "grabbed"
                    else None
                )
                if took is False:
                    there = Gesture(1)  # the hand is at the laptop
                if took:
                    both = judge.clear(t)
                    if not carry.Card().new:
                        # the desktop still runs an older version
                        return problem("Log out of the laptop and back in once, then this works.")
                    judge.now = "phone"
                    held = {"kind": "from the phone", "send": "none", "value": []}
                    judge.s.get("phone") and carry.learn("phone", judge)
                    going = mine_now(carry.Bring(line, judge), "phone")
                    sight.holding = True
                    marks["phone"] = round(t - T0, 2)
                    continue
                if judge and (
                    there.stage == "thrown"
                    or there.stage == "grabbed"
                    and judge.shape("phone", t) == "none"
                ):
                    there = Gesture(1)
                if judge and not held and now in ("grabbed", "thrown"):
                    took = (
                        judge.grab(
                            "laptop",
                            t,
                            bool(
                                line and line.state == "ready" and not line.over and not line.blind
                            ),
                        )
                        if now == "grabbed"
                        else False
                    )
                    if took is False:
                        g = Gesture()
                        now = "show"  # the hand is at the S26, or opened before it was sure
                    elif not took:
                        now = "ready"
                    else:
                        both = judge.clear(t)
            if now != prev:
                end = time.time() + WAIT
                marks[now] = round(time.time() - T0, 2)
                prev = now
                now == "ready" and sound("seen")
            if now in ("grabbed", "thrown") and not held:
                brain.join(5)
                # an app that doesn't answer in time: its picture
                items = box.get("items") or [
                    i for i in [brain.is_alive() and pick.unasked(ctx)] if i
                ]
                if not items:
                    note(
                        "nothing to throw",
                        why=box.get("error"),
                        heard=heard.is_set(),
                        front=ctx.get("wm_class"),
                        shot=bool(ctx.get("shot")),
                        chrome=len(pick.chrome_tabs()),
                    )
                    return problem("Nothing to throw", False)
                held = (
                    dict(items[0], all=True)
                    if "all" in sys.argv[1:] and items[0]["kind"] != "call"
                    else items[0]
                )
                if (
                    now == "grabbed"
                    and carry
                    and carry.CARD_SOCK.exists()
                    and held["send"] != "none"
                ):
                    if held["send"] == "app":
                        held["shot"] = ctx.get("shot")
                    try:
                        if not line or line.over or state in ("locked", "nocamera", "gone", "left"):
                            line = call() or mates.Nobody()  # it was locked or away a moment ago
                        judge.now = "laptop"
                        judge.s.get("laptop") and carry.learn("laptop", judge)
                        going = mine_now(carry.Carry(held, ctx, *at, line, judge), "laptop")
                        sight.holding = True
                        card = closed and round((time.time() - closed) * 1000)
                        sight.moving.grabbed()
                        dog.cancel()
                        dog = threading.Timer(HARD_LIMIT, too_long)
                        dog.daemon = True
                        dog.start()
                        continue
                    except OSError as e:
                        note("no floating window", why=repr(e))
            if now == "thrown":
                if held["send"] == "none":
                    return problem(held["why"], False)
                cap.release()
                stop()
                dog.cancel()  # the camera is off before anything slow starts
                try:
                    good = deliver(held)
                except subprocess.TimeoutExpired:
                    good = False
                except (OSError, ValueError) as e:
                    return problem(str(e), False)
                if not good:
                    return or_later(
                        own.words(
                            "{phone} didn't take it. Check it is unlocked and on the same Wi-Fi."
                        ),
                        held,
                        ctx,
                    )
                landed(held)
                sent = held
                print(marks, "sent by %.2f" % (time.time() - T0), held["kind"])
                remember(held, ctx)
                if held["kind"] == "song":
                    pick.pause_music()
                return "thrown"
        note(
            "no throw",
            stage=g.stage,
            pictures=dict(count),
            marks=marks,
            light=round(float(f.mean())),
        )
        if own.CAMERA and hasattr(cap.cap, "covered") and cap.cap.covered():
            return problem(lens.COVERED, False)
        return problem(
            own.words(
                "I couldn't see your hand. Hold it up in front of {camera} or {phone}, about an arm's length away."
            )
            if n - count["none"] < 6
            else "I saw your hand, but not open. Show an open palm first, then make a fist."
            if g.stage == "show"
            else "I saw your open hand, but no fist after it. Close your hand fully.",
            False,
        )
    except Cancelled:
        if not beeped and gave_up(time.time() - T0):
            broken.append(1)
        if held and going:
            remember(held, ctx)  # it was in the hand and not wanted
        beeped.clear()
        sound("off")
        # heard at once, before anything is put away
        note("cancelled", held=held and held["kind"], at=going.at if going else None)
        return "cancelled"
    finally:
        busy[0] = False
        first_in_line(False)
        if (
            own.LIGHT
            and not own.CAMERA
            and not webcam_on
            and not lamp
            and dark_there()
            and not lately()
            and eyes.too_dark(some, True)
        ):
            # its word came too late for this throw, so the next one starts with the light
            found("dark")
        if going_was:
            going_was.keep_side()
        if who:
            who.wipe()
        if going:
            going.back()  # something failed on the way: the window goes home
        elif line and not line.over:
            line.stop(cancel=True)
        stop()
        dog.cancel()
        clean(ctx, sent)
        if cap:
            cap.release()


if __name__ == "__main__":
    os.chdir(HERE)
    try:
        end = main()
    except Exception as e:
        note("crash", why=repr(e))
        problem("Something went wrong, so it stays here. Try again.")
        heal()
        raise
    note("end", how=end)
    print(end, flush=True)
    if broken:
        heal()
    os._exit(0)  # at once, without waiting for the hand finders to close
