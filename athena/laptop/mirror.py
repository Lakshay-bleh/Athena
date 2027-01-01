"""The phone's screen in a window here, with scrcpy (github.com/Genymobile/scrcpy), which there is
for Windows and the Mac too. The programs scrcpy and adb have to be installed, and Wireless
debugging
allowed once with "adb pair", as Android describes it
(developer.android.com/tools/adb#wireless-android11-command-line). Athena switches nothing on, there
or here.
It runs as long as the window is open, and ends when this computer is locked."""

import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from athena.laptop import fit
from athena import locked
from athena.laptop import commands, phones

# Homebrew's; a program that the Mac starts by itself doesn't hear of them
PLACES = (
    "/opt/homebrew/bin",
    "/usr/local/bin",
)
QUICK = 4  # seconds; a window that is gone sooner than this never opened


def program(name):
    found = shutil.which(name) or next(
        (f"{p}/{name}" for p in PLACES if Path(p, name).exists()), None
    )
    if found or name != "adb":
        return found
    beside = program("scrcpy")  # scrcpy for Windows brings its own
    return (
        next(
            (
                str(f)
                for f in (Path(beside).with_name("adb.exe"), Path(beside).with_name("adb"))
                if f.exists()
            ),
            None,
        )
        if beside
        else None
    )


def missing():
    """What a person has to do first, or None."""
    if not program("scrcpy"):
        return "Showing the phone here needs scrcpy. Install it once."
    if not program("adb"):
        return "Showing the phone here needs adb. Install Android's platform tools once."


def adb(*a, wait=6):
    try:
        return subprocess.run(
            [program("adb"), *a],
            capture_output=True,
            text=True,
            timeout=wait,
            creationflags=commands.NO_WINDOW,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def serial(host):
    """The paired phone as adb calls it, never another device: only what is at the phone's own
    address counts."""
    here = lambda: next(
        (
            m[1]
            for l in adb("devices").splitlines()
            if (m := re.match(r"(\S+)\s+device$", l)) and m[1].startswith(host + ":")
        ),
        None,
    )
    s = here()
    if s:
        return s
    for a in re.findall(r"_adb-tls-connect\._tcp\.?\s+(\S+:\d+)", adb("mdns", "services")):
        if a.startswith(host + ":"):
            adb("connect", a)
            return here()


def order(s):
    return [
        program("scrcpy"),
        "-s",
        s,
        "--no-audio",
        "--no-power-on",
        "--no-clipboard-autosync",
        "--window-title=Your phone",
        "--window-height=820",
    ]


class Mirror:
    """One window at most. The shortcut switches it on and off."""

    def __init__(self, tell):
        self.tell, self.p, self.lock, self.ended = tell, None, threading.Lock(), False

    def end(self):
        p, self.ended = self.p, True
        if p and p.poll() is None:
            p.terminate()

    def toggle(self):
        if not self.lock.acquire(blocking=False):
            return self.end()
        self.ended = False
        try:
            self.show()
        finally:
            self.p = None
            self.lock.release()

    def show(self):
        host = phones.address()
        if not host:
            return self.tell("Pair your phone first.")
        if why := missing():
            return self.tell(why)
        if locked.now():
            return
        s = serial(host)
        if not s:
            return self.tell(
                "Switch Wireless debugging on, on the phone, and allow this computer there once. Then its screen can be shown here."
            )
        began = time.time()
        try:
            p = self.p = subprocess.Popen(
                order(s),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=commands.NO_WINDOW,
            )
        except OSError:
            return self.tell("The phone's screen could not be shown.")
        locked.watch(self.end, over=lambda: p.poll() is not None)
        if p.wait() and not self.ended and time.time() - began < QUICK:
            self.tell("The phone's screen could not be shown.")
