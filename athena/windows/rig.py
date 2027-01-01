"""What proof.py needs from a real Windows desktop."""

import ctypes
import subprocess

import cv2
import numpy as np

from athena.windows import desk, win

SEND, FETCH, THROW, FILES = (
    ("Ctrl+Alt+S", 0x11, 0x12, 0x53),
    ("Ctrl+Alt+F", 0x11, 0x12, 0x46),
    (0x11, 0x12, 0x47),
    "explorer",
)


def screen(to):
    from PIL import ImageGrab

    im = ImageGrab.grab()
    im.save(to)
    return cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR)


def seen(h):
    a, how = ctypes.c_ubyte(255), ctypes.c_ulong()
    return (
        not (win.get_alpha(h, None, ctypes.byref(a), ctypes.byref(how)) and how.value & 2)
        or a.value > 0
    )


def edit(f):
    subprocess.Popen(["notepad.exe", str(f)])


def browse(url):
    subprocess.Popen(
        [
            desk.program("msedge.exe"),
            "--no-first-run",
            "--no-default-browser-check",
            "--new-window",
            url,
        ]
    )


def end(pid):
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], check=True, stdout=subprocess.DEVNULL)
