"""What only the Mac needs changed in the shared parts. laptop/fit.py asks for it."""

import functools
import os
import re
import subprocess
from pathlib import Path

# the first page asks for the camera; OpenCV could only ask on the main thread
os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")

SUPPORT = Path.home() / "Library/Application Support"
# never something of the system
OUTSIDE = tuple(
    f"/{d}/"
    for d in "System Library Applications usr bin sbin opt cores dev etc private/etc private/var".split()
)


def first():
    pass


def bonjour():
    """The Mac's name on the Wi-Fi. It can be another one than its name on the internet."""
    try:
        said = subprocess.run(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            capture_output=True,
            text=True,
            timeout=3,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        said = ""
    import socket

    return said if re.fullmatch(r"[\w-]{1,63}", said) else socket.gethostname().split(".")[0]


def last():
    from athena import door
    from athena import parcel
    from athena import pick

    if ".key" not in parcel.READ:
        parcel.READ += (".key",)  # Keynote
    pick.SYSTEM = OUTSIDE
    pick.BROWSERS = re.compile(pick.BROWSERS.pattern + "|^safari$|^arc$")
    pick.code_file = functools.partial(pick.code_file, home=SUPPORT)
    pick.code_file.__name__ = "code_file"  # it is named in the log
    pick.from_history = history(pick.from_history)
    linux_known = door.known

    def known():
        d = linux_known()
        if d:
            d["door"]["name"] = bonjour() + ".local"
        return d

    door.known = known


PLACES = {
    "google-chrome": "Google/Chrome",
    "chromium": "Chromium",
    "brave": "BraveSoftware/Brave-Browser",
    "edge": "Microsoft Edge",
    "vivaldi": "Vivaldi",
    "opera": "com.operasoftware.Opera",
}


def history(linux):
    """The same search, in the folders of the Mac: they are shown to it as if they were in
    ~/.config."""

    class Home:
        def __init__(self, root):
            self.root = root

        def glob(self, what):
            top, _, rest = what.partition("/")
            if top != ".config":
                return []
            name = next(
                (n for k, n in PLACES.items() if k in rest or n == rest.split("/")[0]), None
            )
            return (SUPPORT / name).glob("*/History") if name else []

        def __truediv__(self, other):
            return (
                SUPPORT / "Firefox/Profiles"
                if "firefox" in str(other) and not str(other).startswith(("snap", ".var"))
                else Path("/nonexistent")
            )

    def from_history(title, home=None, cls=""):
        if cls in ("safari", "arc", "zen"):
            # they keep theirs to themselves, and what another browser showed is another page
            return None
        return linux(title, home=Home(home or Path.home()), cls=cls)

    return from_history
