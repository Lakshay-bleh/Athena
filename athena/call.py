"""The running call goes on here: the same call, not a new one. Android itself can hand a call's
sound to another device, whatever app it belongs to; the app doesn't notice and nobody has to answer
again.
First over Bluetooth, see headset.py, which needs nothing switched on. What is here is the other
way, over Wireless debugging, taken only when that line is open already.
The other person comes out of this laptop's loudspeaker, its microphone is what they hear, and the
call's own screen moves into a window here. Closing that window gives the call back to the phone.
See Bridge.java for the phone's side.
call.py <line> <app> <name>: keeps one call here until it ends."""

import json, os, re, subprocess, sys, threading, time
from collections import deque
from pathlib import Path
from athena import direct, own

RATE, PART = 48000, 960  # 10 ms of sound, 16 bit
HERE = Path(__file__).resolve().parent


def move(w, front=lambda: None, early=None):
    """w: what the phone said. front(): the phone brings the call's screen back when it has shrunk.
    early: its Bluetooth line, begun while the hand was on its way. Returns (it is here, what to
    say). Nothing is ever set up from here: a call must not be kept waiting."""
    if w.get("sim"):
        early and early.cancel()
        return False, own.words("Ordinary phone calls stay on {phone}; calls in apps can move.")
    from athena import headset

    way = headset.move(w, early, front)
    if way and way[0]:
        return way
    s = direct.serial()  # only when Wireless debugging happens to be open
    if s:
        return over_wifi(s, w, front)
    return way or (False, own.words(headset.ONCE))


def over_wifi(s, w, front):
    front()
    p = subprocess.Popen(
        [sys.executable, str(HERE / "call.py"), s, w.get("app") or "", w.get("label") or "Call"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        start_new_session=True,
    )
    late = threading.Timer(20, p.terminate)
    late.start()
    try:
        said = json.loads(p.stdout.readline() or "{}")
    except ValueError:
        said = {}
    late.cancel()
    return (
        (True, "")
        if said.get("here")
        else (
            False,
            own.words(
                (said.get("why") or "The call could not be moved.") + " It goes on at {phone}."
            ),
        )
    )


def adb(s, *a):
    return ["adb", "-s", s, *a]


class Sound:
    """Both directions. Late sound is thrown away, or the two would talk past each other after every
    hiccup of the Wi-Fi."""

    def __init__(self, s):
        self.over, self.why = threading.Event(), ""
        self.modules = []
        apk = direct.sh(s, f"pm path {direct.APP}").strip().removeprefix("package:").split("\n")[0]
        self.phone = subprocess.Popen(
            adb(s, "shell", "-T", f"CLASSPATH={apk} exec app_process / {direct.APP}.Bridge {RATE}"),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )

    def ready(self):
        """The phone says one line before the sound."""
        line = b""
        watch = threading.Timer(8, self.phone.kill)
        watch.start()
        while not line.endswith(b"\n"):
            b = self.phone.stdout.read(1)
            if not b:
                break
            line += b
        watch.cancel()
        self.why = {
            "no call": "There is no call in an app now.",
            "refused": "This phone doesn't let its calls move.",
        }.get(line.decode(errors="ignore").strip(), "")
        return line == b"here\n"

    def start(self):
        """This laptop's own echo canceller keeps the other person from hearing themselves."""
        env = dict(os.environ)
        mic, out = [], []
        r = subprocess.run(
            [
                "pactl",
                "load-module",
                "module-echo-cancel",
                "aec_method=webrtc",
                "source_name=athena_mic",
                "sink_name=athena_out",
                "source_properties=device.description=Athena",
                "sink_properties=device.description=Athena",
            ],
            capture_output=True,
            text=True,
        )
        if r.returncode == 0 and r.stdout.strip().isdigit():
            self.modules.append(r.stdout.strip())
            mic, out = ["--device=athena_mic"], ["--device=athena_out"]
        form = [
            "--raw",
            "--format=s16le",
            f"--rate={RATE}",
            "--channels=1",
            "--client-name=Athena",
            "--stream-name=Call",
        ]
        self.mic = subprocess.Popen(
            ["parec", *form, "--latency-msec=20", *mic], stdout=subprocess.PIPE, bufsize=0, env=env
        )
        self.out = subprocess.Popen(
            ["pacat", "--playback", *form, "--latency-msec=40", *out],
            stdin=subprocess.PIPE,
            bufsize=0,
            env=env,
        )
        for a, b in ((self.phone.stdout, self.out.stdin), (self.mic.stdout, self.phone.stdin)):
            self._pass(a, b)
        threading.Thread(target=lambda: (self.phone.wait(), self.over.set()), daemon=True).start()

    def _pass(self, a, b):
        import fcntl

        try:
            fcntl.fcntl(b, fcntl.F_SETPIPE_SZ, 4096)
        except OSError:
            pass
        # at most a fifth of a second waits here
        parts, more = (
            deque(maxlen=20),
            threading.Condition(),
        )

        def read():
            rest, least, looks = b"", 99, 0
            try:
                while True:
                    p = a.read(PART)
                    if not p:
                        break
                    rest += p
                    n = len(rest) // 2 * 2
                    with more:
                        parts.append(rest[:n])
                        more.notify()
                        least, looks = min(least, len(parts)), looks + 1
                        # what never got shorter for a third of a second only makes everything late,
                        # as after a hiccup of the Wi-Fi
                        if looks == 30:
                            for _ in range(min(4, least - 1)):
                                parts.popleft()
                            least, looks = 99, 0
                    rest = rest[n:]
            except (OSError, ValueError):
                pass
            self.over.set()
            with more:
                more.notify()

        def write():
            try:
                while True:
                    with more:
                        while not parts:
                            if self.over.is_set():
                                return
                            more.wait(1)
                        p = parts.popleft()
                    v = memoryview(p)
                    while v:
                        v = v[b.write(v) :]
            except (OSError, ValueError):
                self.over.set()

        for f in (read, write):
            threading.Thread(target=f, daemon=True).start()

    def stop(self):
        for p in (self.phone, getattr(self, "mic", None), getattr(self, "out", None)):
            if p and p.poll() is None:
                p.terminate()
        for m in self.modules:
            subprocess.run(["pactl", "unload-module", m], capture_output=True)


class Screen:
    """The call's own screen, moved to a display of its own that is this window. On the phone it is
    gone, and nothing about the app has to be known."""

    def __init__(self, s, app, name):
        self.s, self.app, self.task, self.log = s, app, None, []
        wide, high = map(
            int, (re.findall(r"(\d+)x(\d+)", direct.sh(s, "wm size")) or [(1080, 2340)])[-1]
        )
        thick = (re.findall(r"density: (\d+)", direct.sh(s, "wm density")) or [420])[-1]
        k = min(1, 1080 / wide)
        self.p = subprocess.Popen(
            [
                str(own.SCRCPY),
                "-s",
                s,
                f"--new-display={round(wide * k) // 8 * 8}x{round(high * k) // 8 * 8}/{round(int(thick) * k)}",
                "--no-vd-destroy-content",
                "--no-vd-system-decorations",
                "--no-audio",
                "--no-clipboard-autosync",
                "--keep-active",
                f"--window-title={name}",
                "--window-height=820",
            ],
            env={**os.environ, "ADB": "/usr/bin/adb"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        self.id, self.came = None, threading.Event()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for l in self.p.stdout:
            m = re.search(r"New display:.*\(id=(\d+)\)", l)
            if m:
                self.id = int(m[1])
                self.came.set()
        self.came.set()

    def where(self):
        return next(
            (
                (t[0], t[3])
                for t in direct.tasks(self.s)
                if t[2] == self.app and (self.task is None or t[0] == self.task)
            ),
            (None, None),
        )

    def take(self):
        """True when the call's screen is in the window."""
        if not self.came.wait(8) or self.id is None:
            return False
        self.task, _ = self.where()
        if self.task is None:
            return False
        for _ in range(3):
            direct.sh(self.s, f"am display move-stack {self.task} {self.id}")
            time.sleep(0.25)
            if self.where()[1] == self.id:
                return True
        return False

    def give(self):
        """Back to the phone."""
        if self.task and self.where()[1] == self.id:
            direct.sh(self.s, f"am display move-stack {self.task} 0")
        self.shut()

    def end(self):
        """The call is over, so its app closes too."""
        if self.task:
            # closed for good before its display goes, or Android saves it onto the phone
            direct.end(self.s, self.task)
        self.shut()

    def shut(self):
        if self.p.poll() is None:
            self.p.terminate()


def main(s, app, name):
    say = lambda **m: print(json.dumps(m), flush=True)
    sound = Sound(s)
    screen = None
    try:
        screen = Screen(s, app, name)
        if not sound.ready():
            say(here=False, why=sound.why)
            return screen.shut()
        if not screen.take():
            say(here=False, why="The call's screen could not be moved.")
            return screen.give()
        sound.start()
        say(here=True)
        os.close(1)
        os.open(os.devnull, os.O_WRONLY)
        while not sound.over.wait(0.4) and screen.p.poll() is None:
            pass
        if sound.over.is_set():
            screen.end()
        else:
            screen.give()  # the window was closed: the call lives on, over there
    finally:
        sound.stop()
        screen and screen.shut()


if __name__ == "__main__":
    main(*sys.argv[1:4])
