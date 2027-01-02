"""Checks the laptop, the camera phone and the other phone, and repairs what it can. It starts by
itself after a throw that went wrong, and from "Check & fix" in the phone app or in Athena's
window.
Never touches files, windows or Chrome itself. A throw always comes first: it stops a check that is
running.
heal.py: a quiet look, it only speaks when it repaired something or needs you. --show, which is
athena check: says everything. --lines: one JSON line for each thing, for the phone."""

import fcntl, json, os, re, signal, socket, subprocess, sys, threading, time
from pathlib import Path
from athena import HERE, data, door, own, phone, python, ready, redmi

RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "grab-throw"
# what you were asked to do last, so that you are asked once
SAID = Path.home() / ".cache/grab-throw/told"
OK, FIXED, YOU, TIP = "ok", "fixed", "you", "tip"
run = ready.run


def unit(name):
    return run("systemctl", "--user", "-q", "is-active", name).returncode == 0


def there(name):
    return run("systemctl", "--user", "cat", name).returncode == 0


def alive(sock):
    """Whether somebody still listens there. What a crash left behind is cleared away."""
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(2)
            c.connect(str(sock))
            return True
    except ConnectionRefusedError:
        sock.unlink(missing_ok=True)
    except OSError:
        pass
    return False


# The laptop
def stuck():
    """A throw ends by itself after four and a half minutes. One that is older hangs, and would
    swallow every press of the shortcut."""
    lock = RUN / "lock"
    try:
        pid = int(lock.read_text())
        old = time.time() - lock.stat().st_mtime
        mine = b"throw.py" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return OK, "No throw is stuck"
    if not mine or old < 320:
        return OK, "No throw is stuck"
    for sig in (signal.SIGUSR1, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            break
        time.sleep(2)
    return FIXED, "Ended a throw that was stuck"


def other():
    """Desktops other than GNOME have a program of ours instead of an add-on, see desks."""
    if alive(RUN / "card.sock"):
        return OK, "Windows can be grabbed"
    subprocess.Popen(
        ["/usr/bin/python3", str(HERE), "desks/__main__.py"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    end = time.time() + 5
    while time.time() < end:
        if alive(RUN / "card.sock"):
            return FIXED, "Started the window helper again"
        time.sleep(0.3)
    return YOU, "Run install.sh on the laptop once more: its window helper doesn't start"


def windows():
    if not re.search(r"gnome", os.environ.get("XDG_CURRENT_DESKTOP", "gnome"), re.I):
        return other()
    good = lambda: (
        "State: ACTIVE" in run("gnome-extensions", "info", "grab-throw@local").stdout
        and alive(RUN / "card.sock")
    )
    if good():
        return OK, "Windows can be grabbed"
    run("gnome-extensions", "disable", "grab-throw@local")
    run("gnome-extensions", "enable", "grab-throw@local")
    end = time.time() + 5
    while time.time() < end:
        if good():
            return FIXED, "Started the window helper again"
        time.sleep(0.3)
    return YOU, "Log out of the laptop and back in once: its window helper doesn't start"


def services():
    did = False
    if there("athena-door.socket") and not unit("athena-door.socket"):
        for c in door.afresh("athena-door"):
            run("systemctl", "--user", *c)
        did = True
    if there("athena-iphone.socket") and not unit("athena-iphone.socket"):
        for c in door.afresh("athena-iphone"):
            run("systemctl", "--user", *c)
        did = True
    if there("phones-ready.service") and not unit("phones-ready"):
        run("systemctl", "--user", "restart", "phones-ready")
        did = True
    if did:
        return (
            (FIXED, "Started Athena's helpers again")
            if unit("athena-door.socket")
            else (YOU, "Run install.sh on the laptop once more: a helper doesn't start")
        )
    return OK, "Athena's helpers are running"


def sound():
    if not own.SOUNDS:
        return
    did = False
    for s in ("pipewire", "wireplumber"):
        if there(s) and not unit(s):
            run("systemctl", "--user", "restart", s)
            did = True
    loud = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@").stdout
    level = re.search(r"[\d.]+", loud)
    if "MUTED" in loud or level and float(level[0]) < 0.05:
        return TIP, "The laptop's sound is off, so you won't hear the beep"
    return (
        (FIXED, "Switched the laptop's sound service back on")
        if did
        else (OK, "The beep can be heard")
    )


def webcam():
    """Only looks: whether the phone can be the webcam here."""
    from athena import webcam as w

    return w.check()


def chrome():
    """Chrome itself is never closed: it looks for its link again twice a minute."""
    if run("pgrep", "-x", "chrome|chromium").returncode:
        return
    good = lambda: any([alive(s) for s in RUN.glob("chrome-*.sock")])
    end = time.time() + 35
    if good():
        return OK, "Chrome is connected"
    while time.time() < end:
        time.sleep(1)
        if good():
            return FIXED, "Chrome is connected again"
    return YOU, "Open chrome://extensions on the laptop and switch Athena's add-on on"


# The camera
def picture():
    """Whether the webcam gives pictures now."""
    return (
        run(
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "v4l2",
            "-i",
            "/dev/video10",
            "-frames:v",
            "3",
            "-f",
            "null",
            "-",
            t=5,
        ).returncode
        == 0
    )


def frozen():
    """The camera phone can be left on as a webcam. When its picture stands still, it is started
    afresh and stays on."""
    if own.CAMERA or not unit("redmi-cam") or picture() or picture():
        return None
    run("systemctl", "--user", "stop", "redmi-cam", t=15)
    redmi.unstick()
    ready.link_redmi() and redmi.wake()
    run("sh", str(data("redmi-cam.sh")), t=40)
    good = unit("redmi-cam") and picture()
    if not good:
        # a frozen one would only be in the way
        run("systemctl", "--user", "stop", "redmi-cam", t=15)
    return good


def camera():
    if own.CAMERA:
        from athena import lens

        said = lens.trouble()
        return (YOU, said) if said else (OK, "The camera is there")
    if not own.CAMERA_IP:
        return YOU, "Choose a camera in Athena's settings"
    if not os.path.exists("/dev/video10"):
        return (
            YOU,
            "The laptop's webcam driver isn't loaded. It needs your password, see the README",
        )
    linked = ready.redmi_ok()
    if not linked and not ready.link_redmi():
        return YOU, own.words(
            "Can't reach {camera}. See that it is on and on the Wi-Fi, then turn on its Wireless debugging"
        )
    was = frozen()
    if was:
        return FIXED, own.words("The camera of {camera} was frozen and runs again")
    if was is None and unit("redmi-cam"):
        return OK, own.words("{camera} sees")
    if ready.camera_ok():
        return (
            (OK, own.words("{camera} sees"))
            if linked and was is None
            else (FIXED, own.words("{camera} is connected and sees again"))
        )
    return YOU, own.words("The camera of {camera} gives no picture. Restart {camera}")


# The other phone
def link():
    from athena import door, where

    if not where.line() or not door.note():
        return YOU, "Open Athena > Connect a device on the laptop and scan its code with the phone"
    if ready.s26_ok():
        return OK, own.words("{phone} is connected")
    if ready.link_s26(True):
        return FIXED, own.words("{phone} is connected again")
    return YOU, own.words(
        "Can't reach {phone}. See that it is on and on the same Wi-Fi or hotspot, and open Athena there once"
    )


def sending():
    """A connection says little: a few bytes really go there and back."""
    from athena import post

    r = post.trial()
    if r:
        return (OK if r[0] else YOU), r[1]


def health():
    """The Athena app looks after itself when it is asked, and says what it found."""
    from athena import door

    try:
        ip = phone.address()
    except Exception:
        ip = None
    if ip:
        yield from (
            door.health(ip)
            or door.find(ip)
            or [(TIP, own.words("Athena on {phone} didn't answer. Open it there once"))]
        )


def calls():
    """Only looks; nothing is connected for it."""
    from athena import headset

    s = headset.state()
    if s == "ready":
        return OK, "Calls can move to the laptop"
    if s == "no radio":
        return TIP, "This laptop has no Bluetooth, which calls need to move here"
    return TIP, own.words(
        "Tap “Calls on the laptop” in Athena on {phone} once, so that calls can move here"
        if s == "once"
        else "Calls need setting up once more: tap “Calls on the laptop” in Athena on {phone}"
    )


DEVICES = (
    ("laptop", (stuck, windows, services, sound, chrome, webcam)),
    ("camera", (camera,)),
    ("phone", (link, sending, health, calls)),
)


def check(tell=lambda *a: None):
    """All devices at the same time. Returns every (device, state, words)."""
    found, one = [], threading.Lock()

    def add(where, r):
        if r:
            with one:
                found.append((where, *r))
                tell(where, *r)

    def look(where, steps):
        for s in steps:
            try:
                r = s()
                if r is None or isinstance(r, tuple):
                    add(where, r)
                else:
                    for x in r:
                        add(where, x)
            except Exception as e:
                print("check", s.__name__, repr(e), file=sys.stderr, flush=True)
                add(where, (TIP, f"Couldn't check everything on the {where}"))

    all = [threading.Thread(target=look, args=d) for d in DEVICES]
    for t in all:
        t.start()
    for t in all:
        t.join()
    return found


def quick():
    """What ready.py looks at all the time. Returns what it repaired."""
    did = [w for s, w in (stuck(), services()) if s == FIXED]
    if frozen():
        did.append(own.words("The camera of {camera} was frozen and runs again"))
    return did


def begin(*a):
    """Starts a check that outlives whoever starts it."""
    subprocess.Popen(
        [python(), str(HERE), "heal.py", *a],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def stop():
    """A throw begins: the camera is needed there."""
    try:
        pid = int((RUN / "heal").read_text())
        mine = b"heal.py" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return
    try:
        mine and os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    end = time.time() + 1
    while (
        mine
        and time.time() < end
        and os.path.exists(f"/proc/{pid}/cmdline")
        and (RUN / "heal").exists()
    ):
        time.sleep(0.02)


def note(text):
    run("notify-send", "-e", "-a", "Athena", "Athena", text)


def main():
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = open(RUN / "heal.lock", "a+")
    show, lines = "--show" in sys.argv, "--lines" in sys.argv
    out = lambda **m: lines and print(json.dumps(m), flush=True)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        out(t="step", device="laptop", state=TIP, text="A check is already running")
        show and note("A check is already running.")
        return
    me = RUN / "heal"
    me.write_text(str(os.getpid()))

    def end(*_):
        subprocess.run(["pkill", "-TERM", "-P", str(os.getpid())])
        me.unlink(missing_ok=True)
        os._exit(3)

    signal.signal(signal.SIGTERM, end)
    try:
        throwing = lambda: run("pgrep", "-f", ready.part("throw")).returncode == 0
        for _ in range(20):  # the throw that asked for this is still closing
            if not throwing():
                break
            time.sleep(0.15)
        if throwing() and stuck()[0] == OK:
            out(
                t="step",
                device="laptop",
                state=TIP,
                text="A throw is running, so nothing was touched",
            )
            return
        show and note("Checking the laptop and both phones…")
        began = time.time()
        found = check(lambda d, s, w: out(t="step", device=d, state=s, text=w))
        fixed, you, tips = ([w for _, s, w in found if s == k] for k in (FIXED, YOU, TIP))
        with open(Path.home() / ".cache/grab-throw/diary.log", "a") as f:
            f.write(
                time.strftime("%d %b %H:%M:%S check ")
                + json.dumps(
                    {
                        "took": round(time.time() - began, 1),
                        "fixed": fixed,
                        "you": you,
                        "tips": tips,
                    }
                )
                + "\n"
            )
        if show:
            note(
                "\n".join(["Fixed: " + w for w in fixed] + ["For you: " + w for w in you] + tips)
                or "Everything works."
            )
        elif not lines:
            try:
                old = (
                    SAID.read_text().split("\n")
                    if time.time() - SAID.stat().st_mtime < 6 * 3600
                    else []
                )
            except OSError:
                old = []
            new = [w for w in you if w not in old]
            if fixed or new:
                note(
                    "\n".join(["Fixed: " + w for w in fixed] + new)
                    + ("" if you else "\nThrow again.")
                )
            SAID.write_text("\n".join(you)) if you else SAID.unlink(missing_ok=True)
    finally:
        me.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
