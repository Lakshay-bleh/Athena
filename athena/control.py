"""Hand mode: point to turn slides, change the volume, scroll, play and take a screenshot. It has
its own shortcut and throws nothing.
The camera runs only while the small card says so: until the shortcut is pressed again, until no
hand was there for a while, or four minutes at most."""

import json, os, signal, socket, subprocess, sys, threading, time
from pathlib import Path
from athena import carry, eyes, lens, mine, own, pick, redmi, signs, throw
from athena.diary import note

# seconds without a hand; in all. The camera phone stops by itself after HARD_LIMIT
IDLE, LONGEST = (
    45,
    throw.HARD_LIMIT - 20,
)
WORDS = {
    "next": "Next",
    "previous": "Back",
    "louder": "Louder",
    "quieter": "Quieter",
    "scroll up": "Up",
    "scroll down": "Down",
    "screenshot": "Screenshot",
    "play": "Play or pause",
    "mirror": "The phone's screen",
}
REST = "Hand control"


class Desk:
    """The laptop's side: the add-on presses the keys and shows the card."""

    def __init__(self):
        self.shown, self.until = None, 0

    def show(self, text):
        if text != self.shown:
            self.shown = text
            return carry.sign(text)
        return True

    def do(self, what, t):
        """False when the laptop did not do it: it is locked, or a menu is open."""
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(1.5)
                s.connect(str(carry.CARD_SOCK))
                s.sendall((json.dumps({"do": "hand", "act": what}) + "\n").encode())
                ok = bool(json.loads(s.makefile("r").readline() or "{}").get("ok"))
        except (OSError, ValueError):
            ok = False
        if ok:
            self.show(WORDS[what])
            self.until = t + 1.2
        return ok

    def rest(self, t):
        if t > self.until:
            self.show(REST)


def follow(look, read, desk, clock=time.time, hands=None, every=lambda: ()):
    """Watches until it is time to stop and returns why. read: the next picture or None; look: finds
    the hand in it; every: all the hands it saw there."""
    hands = hands or mine.Own()
    judge, began = signs.Signs(hands.does), clock()
    hand, bad, did, two = began, 0, {}, 0
    while True:
        t = clock()
        if t - began > LONGEST:
            return "long enough", did
        if t - hand > IDLE:
            return "no hand", did
        frame = read()
        if frame is None:
            bad += 1
            if bad > 20:
                return "no picture", did
            time.sleep(0.02)
            continue
        bad, t = 0, clock()
        seen = look(frame, int((t - began) * 1000))
        if seen:
            hand = t
        size = frame.shape[1], frame.shape[0]
        both = signs.pair(every(), *size)
        if both is not None:
            two = t
        elif judge.now == "mirror" and t - two <= 0.8:
            both = (
                "frame"  # one hand was lost for a moment; the window must not close again for that
            )
        # half a frame would say something of its own
        what = judge.feed(both or (hands.read(*seen, *size) if seen and t - two > 0.8 else ""), t)
        if what and desk.do(what, t):
            did[what] = did.get(what, 0) + 1
        desk.rest(t)


class Camera:
    """The webcam or the camera phone, for as long as hand mode is on."""

    def __init__(self):
        self.phone = self.cap = None

    def start(self, cv2):
        """Returns what went wrong, or None."""
        if not throw.camera_there():
            return lens.why() if own.CAMERA else "Webcam driver is not loaded"
        shared = (
            not own.CAMERA
            and subprocess.run(["systemctl", "--user", "-q", "is-active", "redmi-cam"]).returncode
            == 0
        )
        if not own.CAMERA and not shared:
            self.phone = throw.start_camera()
        began = tried = time.time()
        again = 0
        while time.time() - began < (8 if own.CAMERA else 30):
            cap = throw.open_camera(cv2)
            if cap.isOpened() and cap.read()[0]:
                self.cap = eyes.Newest(cap)
                return None
            cap.release()
            time.sleep(0.03)
            # the link was lost, or it is connected without a picture
            if (
                self.phone
                and again < 2
                and (self.phone.poll() is not None or time.time() - tried > 7)
            ):
                again += 1
                self.stop_phone()
                if again == 1 and not redmi.wake() and not redmi.relink():
                    return own.words("Can't reach {camera}. Turn on its Wireless debugging once.")
                if again == 2:
                    redmi.unstick()
                redmi.wake()
                self.phone = throw.start_camera()
                tried = time.time()
        return (
            lens.why()
            if own.CAMERA
            else own.words(
                "The camera of {camera} is stuck. Restart {camera}, then turn on its Wireless debugging."
            )
        )

    def read(self):
        ok, frame = self.cap.read()
        return frame if ok else None

    def covered(self):
        return own.CAMERA != "" and self.cap.cap.covered()

    def stop_phone(self):
        if not self.phone or self.phone.poll() is not None:
            return
        self.phone.terminate()
        try:
            self.phone.wait(3)
        except subprocess.TimeoutExpired:
            self.phone.kill()
            self.phone.wait()

    def stop(self):
        cap, self.cap = self.cap, None
        if cap:
            cap.release()
        self.stop_phone()


def finder(cv2):
    mp, BaseOptions, vision = eyes.finder()

    def make(mode, sure):
        return vision.HandLandmarker.create_from_options(
            vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(throw.HERE / "hand_landmarker.task")),
                running_mode=mode,
                num_hands=2,
                min_hand_detection_confidence=sure,
                min_hand_presence_confidence=sure,
                min_tracking_confidence=sure,
            )
        )

    rgb = lambda f: mp.Image(
        image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
    )
    video = make(vision.RunningMode.VIDEO, 0.3)
    return eyes.Eyes(
        lambda f, ms: video.detect_for_video(rgb(f), ms),
        [
            lambda f, c=c: c.detect(rgb(f))
            for c in [make(vision.RunningMode.IMAGE, 0.12) for _ in range(4)]
        ],
    )


def main():
    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    lock = open(pick.RUN / "lock", "a+")
    import fcntl

    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        throw.cancel_other(lock)
        return "switched off by the shortcut"
    busy = [True]

    def off(*_):
        if busy[0]:
            busy[0] = False
            lock.truncate(0)
            raise throw.Cancelled

    signal.signal(signal.SIGUSR1, off)
    lock.truncate(0)
    lock.write(f"{os.getpid()} hands")
    lock.flush()
    if (pick.RUN / "heal").exists():
        from athena import heal

        heal.stop()  # a check may be using the camera
    camera, desk, why, did = Camera(), Desk(), "off", {}

    def too_long():
        camera.stop_phone()
        os._exit(3)

    dog = threading.Timer(throw.HARD_LIMIT, too_long)
    dog.daemon = True
    dog.start()
    try:
        if not desk.show("Starting the camera"):
            why = "no card"
            return throw.problem("Log out of the laptop and back in once, then this works.", False)
        os.environ["OPENCV_LOG_LEVEL"] = "OFF"
        os.environ["OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT"] = "3"
        import cv2

        if wrong := camera.start(cv2):
            why = "no camera"
            return throw.problem(wrong, False)
        sight = finder(cv2)
        sight.both = True
        desk.show(REST)
        why, did = follow(sight.look, camera.read, desk, every=lambda: sight.all)
        if why == "no picture":
            return throw.problem(own.words("{camera} stopped."), False)
        if why == "no hand" and camera.covered():
            why = "covered"
            return throw.problem(lens.COVERED, False)
        return why
    except throw.Cancelled:
        why = "switched off by the shortcut"
        return why
    finally:
        busy[0] = False
        camera.stop()
        desk.show("")
        dog.cancel()
        note("hands", end=why, did=did)


if __name__ == "__main__":
    os.chdir(throw.HERE)
    try:
        print(main(), flush=True)
    except Exception as e:
        note("hands crash", why=repr(e))
        throw.problem("Hand control stopped. Try again.", False)
        raise
    os._exit(0)
