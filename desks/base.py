"""What every desktop has to be able to do. A window is known here by its key: a number or a word
that this desktop gave it."""

import json
import shutil
import subprocess
from pathlib import Path


def run(*order, wait=3, **more):
    """(it worked, what it said)"""
    try:
        r = subprocess.run(order, capture_output=True, text=True, timeout=wait, **more)
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    return r.returncode == 0, r.stdout


def said(*order):
    try:
        return json.loads(run(*order)[1])
    except ValueError:
        return None


class Desk:
    """win: {"key", "title", "cls", "id", "pid", "rect": (x, y, wide, high)}"""

    name = ""
    layered = True  # Wayland: the card is a layer of its own above all windows

    def __init__(self):
        self.changed = lambda key: None  # another window is in front now

    def missing(self):
        return []  # programs that aren't there, by name

    def front(self):
        return None

    def windows(self):
        return []  # that can be seen, the front one first

    def picture(self, win, path):
        return False

    def see_through(self, win, on):
        return False  # the real window is out of sight while the card is carried

    def close(self, win):
        return False

    def activate(self, win):
        return False

    def bind(self, keys, call):
        return False  # {"throw": "<Super>g"}; call(which)

    def close_tab(self, win):
        return False  # presses Ctrl+W there

    def stop(self):
        pass

    def find(self, key):
        return next((w for w in self.windows() if w["key"] == key), None)


class Guard:
    """Does this if our program ends in any way before let_go(), even when it is killed. So a window
    can't stay out of sight."""

    def __init__(self, *order):
        self.p = subprocess.Popen(
            ["sh", "-c", 'read x || exec "$@"', "sh", *order],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
        )

    def let_go(self):
        try:
            self.p.communicate("done\n", timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass


class Clipboard:
    """For Wayland, where only the window in front may look at it, except through this tool."""

    def __init__(self, noted):
        self.p = None
        if shutil.which("wl-paste"):
            import threading

            # only that something was copied, never what
            self.p = subprocess.Popen(
                ["wl-paste", "--watch", "echo", "copied"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )

            def listen():
                first = True  # it always says once what was there already
                for _ in self.p.stdout:
                    if not first:
                        noted()
                    first = False

            threading.Thread(target=listen, daemon=True).start()

    def stop(self):
        self.p and self.p.terminate()

    def types(self):
        return run("wl-paste", "--list-types", wait=1)[1].split("\n")

    def get(self, kind):
        try:
            return subprocess.run(
                ["wl-paste", "--no-newline", "--type", kind], capture_output=True, timeout=1
            ).stdout
        except (OSError, subprocess.TimeoutExpired):
            return b""

    def text(self):
        ok, t = run("wl-paste", "--no-newline", wait=1)
        return t if ok else None

    def put(self, text):
        try:
            return (
                subprocess.run(
                    ["wl-copy"],
                    input=text,
                    text=True,
                    timeout=2,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ).returncode
                == 0
            )
        except (OSError, subprocess.TimeoutExpired):
            return False


def grim(win, path):
    """A picture of the part of the screen where the window is."""
    x, y, wide, high = (int(v) for v in win["rect"])
    ok = (
        wide > 0
        and high > 0
        and run("grim", "-l", "1", "-g", f"{x},{y} {wide}x{high}", str(path))[0]
    )
    if ok:
        Path(path).chmod(0o600)
    return ok
