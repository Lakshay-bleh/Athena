"""What proof.py needs from a real Mac."""

import os
import signal
import subprocess

import cv2

from athena.mac import win

HELD = 0x40000 | 0x80000  # Ctrl and Option
SEND, FETCH, THROW, FILES = (
    ("Ctrl+Option+S", 1, HELD),
    ("Ctrl+Option+F", 3, HELD),
    (5, HELD),
    "finder",
)


def screen(to):
    subprocess.run(["/usr/sbin/screencapture", "-x", str(to)], check=True)
    return cv2.imread(str(to))


def seen(h):
    """More of the window than the one point it leaves in the corner."""
    (x, y, wide, high), at = win.box(win.told(h)), win.screens()
    return any(
        min(x + wide, a + w) - max(x, a) > 4 and min(y + high, b + k) - max(y, b) > 4
        for a, b, w, k in at
    )


def edit(f):
    subprocess.run(["/usr/bin/open", "-a", "TextEdit", str(f)], check=True)


def browse(url):
    subprocess.run(
        [
            "/usr/bin/open",
            "-n",
            "-a",
            "Google Chrome",
            "--args",
            "--no-first-run",
            "--no-default-browser-check",
            "--new-window",
            url,
        ],
        check=True,
    )


def end(pid):
    os.kill(pid, signal.SIGKILL)
