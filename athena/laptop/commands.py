"""The Linux parts of Athena ask small programs of the desktop: notify-send, pw-play, xdg-open. Here
the same words do it the way of this system.
Everything else goes on to the real subprocess."""

import os
import subprocess
import sys
from pathlib import Path

from athena import laptop

HERE = Path(__file__).resolve().parent.parent
# what may be started by itself
OWN = (
    "book.py",
    "bring.py",
    "chat.py",
    "later.py",
    "page.py",
    "post.py",
    "throw.py",
)
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
FROZEN = getattr(sys, "frozen", False)


def __getattr__(name):
    return getattr(subprocess, name)


def athena(*args):
    """This very program again, for another task."""
    return (
        [sys.executable, *args]
        if FROZEN
        else [sys.executable, "-X", "utf8", str(HERE / laptop.SYSTEM), *args]
    )


class Done:
    """A small program that has ended already."""

    pid, stdin, stdout, stderr = 0, None, "", ""

    def __init__(self, code=0):
        self.returncode = code

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode

    def communicate(self, *a, **k):
        return "", ""

    def terminate(self):
        pass

    kill = terminate


def said(args):
    """The words of notify-send without its options."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in ("-a", "-t", "-i", "-u", "-h"):
            skip = True
        elif not a.startswith("-"):
            out.append(a)
    return out


def plan(args):
    """What a command means here: (what, with what). "run" is a program of its own, "" is something
    that the system does by itself."""
    first, rest = os.path.basename(str(args[0])).lower(), [str(a) for a in args[1:]]
    if rest[:1] == [str(HERE)]:
        del rest[0]  # python3 athena post.py: the part is what counts
    if first == "notify-send":
        return "notify", said(rest)
    if first == "pw-play":
        return "play", rest[:1]
    if first == "xdg-open":
        return "open", rest[:1]
    if first == "gio" and rest[:1] == ["launch"]:
        return "launch", rest[1:2]
    if first == "gio" and rest[:1] == ["trash"]:
        return "trash", rest[1:2]
    if first == "systemd-run":
        while rest and rest[0].startswith("-"):
            rest.pop(0)
        return plan(rest) if rest else ("", [])
    if first == "systemctl":
        return "no" if "is-active" in rest else "", []
    if first in ("gio", "sh", "gnome-extensions"):
        return "", []
    if first in ("gdbus", "xdg-mime", "pkill", "snap", "flatpak", "wpctl"):
        return "no", []
    if rest and os.path.basename(rest[0]) == "heal.py":
        return "self", ["check", *rest[1:]]
    if (
        rest
        and os.path.basename(rest[0]) in OWN
        and (first.startswith("python") or str(args[0]) == sys.executable)
    ):
        return "self", [os.path.basename(rest[0]), *rest[1:]]
    return "run", list(args)


def do(args):
    """None when it is a real program."""
    what, more = plan(args)
    if what in ("run", "self"):
        return None
    if what in ("", "no"):
        return Done(what == "no")
    from athena.laptop import desk

    return Done(0 if getattr(desk, what)(*more) else 1)


def ready(args, more):
    what, own = plan(args)
    if NO_WINDOW:
        more = {**more, "creationflags": more.get("creationflags", 0) | NO_WINDOW}
    if what == "self":
        args = athena(*own)
    return args, more


def Popen(args, **more):
    done = do(args)
    if done:
        return done
    args, more = ready(args, more)
    return subprocess.Popen(args, **more)


def run(args, **more):
    done = do(args)
    if done:
        return done
    args, more = ready(args, more)
    return subprocess.run(args, **more)
