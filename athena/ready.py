#!/usr/bin/env python3
"""Runs from login. Connects the Redmi and the S26, checks the Redmi's camera once, then keeps both
connected:
after sleep, a Wi-Fi drop or a long break it reconnects by itself. The camera is not left on."""

import os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from athena import ROOT, own, phone, redmi, where

EVERY = 45
SCRCPY = own.SCRCPY


def say(text):
    print(text, flush=True)
    subprocess.run(["notify-send", "-e", "-a", "Phones", "Phones", text], capture_output=True)


def run(*a, t=6):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=t)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(a, 124, "", "")


def home():
    return (
        bool(own.HOME)
        and own.HOME in run("ip", "-4", "-o", "addr", "show", "scope", "global").stdout
    )


def pings(ip):
    return run("ping", "-c2", "-i0.3", "-W1", ip).returncode == 0


def part(name):
    """How a part of this Athena looks in the list of programs: python3 .../athena throw.py, or
    .../throw.py when an installation from before the package started it."""
    return rf"{re.escape(str(ROOT))}/(athena )?{name}\.py"


def busy():
    return run("pgrep", "-f", part("throw") + "|video-source=camera").returncode == 0


def busy_now():
    return run("pgrep", "-f", part("(throw|heal)")).returncode == 0


def find_redmi():
    """The Redmi's address can change after a long break; look for its Wi-Fi number and remember
    where it is."""
    if pings(redmi.IP):
        return True
    with ThreadPoolExecutor(64) as x:
        list(x.map(lambda n: run("ping", "-c1", "-W1", f"{own.HOME}{n}"), range(2, 255)))
    m = re.search(
        rf"({re.escape(own.HOME)}\d+) .*lladdr {re.escape(redmi.MAC)}", run("ip", "neigh").stdout
    )
    if m and m[1] != redmi.IP:
        redmi.SEEN.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        redmi.SEEN.write_text(m[1])
        redmi.IP, redmi.REDMI = m[1], f"{m[1]}:5555"
        print("Redmi moved to", m[1], flush=True)
    return bool(m)


def redmi_ok():
    return redmi.adb("-s", redmi.REDMI, "shell", "true", t=4)[0]


def link_redmi():
    return redmi_ok() or (find_redmi() and redmi.relink())


def finish_setup():
    """Xiaomi allows this only once "USB debugging (Security settings)" is on; then the Redmi can
    reopen wireless debugging itself."""
    sh = lambda c: redmi.adb("-s", redmi.REDMI, "shell", c, t=6)[1]
    sh("for op in 10008 10020; do appops set in.grabthrow.wake $op allow; done")
    look = "dumpsys package in.grabthrow.wake | grep -c 'WRITE_SECURE_SETTINGS: granted=true'"
    if sh(look).strip() == "1":
        return True
    sh("pm grant in.grabthrow.wake android.permission.WRITE_SECURE_SETTINGS")
    if sh(look).strip() != "1":
        return False
    redmi.wake(1)
    say(own.words("{camera} can now switch wireless debugging back on by itself."))
    return True


def s26_ok():
    return phone.here()


def link_s26(hard):
    """hard: it has been away for a while, so every likely place is asked for longer."""
    return s26_ok() or where.find(6 if hard else 2.5) is not None


def camera_ok():
    """Takes a short look through the camera, so a jam is found now and not in a meeting."""
    if own.CAMERA:
        from athena import lens

        return lens.there()
    if not os.path.exists("/dev/video10"):
        return False
    if busy():
        return True
    for _ in range(3):
        if not redmi.wake(12):
            return False
        p = subprocess.Popen(
            [
                str(SCRCPY),
                "-s",
                redmi.REDMI,
                "--video-source=camera",
                "--camera-id=0",
                "--camera-size=640x480",
                "--no-audio",
                "--no-window",
                "--v4l2-sink=/dev/video10",
                "--time-limit=12",
            ],
            env={**os.environ, "ADB": "/usr/bin/adb"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        time.sleep(3)
        ok = False
        if p.poll() is None:
            ok = (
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
                    t=6,
                ).returncode
                == 0
            )
        p.terminate()
        try:
            p.wait(4)
        except subprocess.TimeoutExpired:
            p.kill()
        if ok:
            return True
        redmi.unstick()
        time.sleep(12)
    return False


def main():
    start, told, bad, cam, whole = time.time(), False, {"r": 0, "s": 0}, None, False
    # grows only while the laptop sleeps
    clock = lambda: time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
    slept, s = clock(), False
    while True:
        there = home()
        if not there:
            # on another Wi-Fi or a hotspot only the phone is there, not the camera
            s = link_s26(False)
        if there:
            # when it is away, look less often
            r = (
                True
                if own.CAMERA
                else link_redmi()
                if bad["r"] < 4 or bad["r"] % 4 == 0
                else redmi_ok()
            )
            s = link_s26(bad["s"] in (2, 8))
            if r != (bad["r"] == 0) or s != (bad["s"] == 0):
                print("Redmi", r, "S26", s, flush=True)
            bad["r"], bad["s"] = (0 if r else bad["r"] + 1), (0 if s else bad["s"] + 1)
            if r and not whole and not own.CAMERA:
                whole = finish_setup()
            if r and cam is None and not told:
                cam = camera_ok()
                print("camera", cam, flush=True)
            if not told and ((r and s) or time.time() - start > 100):
                told = True
                no = [
                    n
                    for n, ok in (
                        (own.NAMES["camera"], r),
                        ("the camera", cam or not r),
                        (own.NAMES["phone"], s),
                    )
                    if not ok
                ]
                say(
                    f"Not connected yet: {', '.join(no)}. I'll keep trying."
                    if no
                    else own.words("{camera} and {phone} are ready.")
                )
        if told and not busy_now():
            from athena import heal

            for w in heal.quick():
                print(w, flush=True)
                heal.note(w + ".")
        # The straight way is not looked for here: every try switches Wireless debugging on at the
        # phone and knocks on its ports, which can disturb what plays there
        wait = (
            60
            if not there
            else EVERY
            if told and not bad["r"] and not bad["s"]
            else 5
            if not told
            else 60
        )
        for _ in range(wait):
            time.sleep(1)
            if clock() - slept > 5:
                slept = clock()
                bad = {"r": 0, "s": 0}
                time.sleep(4)
                break  # just woke up: check now


if __name__ == "__main__":
    main()
