"""What the desktop does when a part of Athena asks for it: open a page, a file or an app, or put
something in the Trash."""

import os
import re
import subprocess
from pathlib import Path

from athena.laptop.talk import ask, match, notify, play, web  # noqa: the same everywhere
from athena.mac import browser


def run(*args):
    return (
        subprocess.run(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        ).returncode
        == 0
    )


def open(what):
    """A page, a file or a folder. An address of an app, such as spotify:, only when pick or bring
    made it. Never a program that lies among the files."""
    if web(what) or re.match(r"(spotify|mailto):", what):
        return run("/usr/bin/open", what)
    if not os.path.exists(what):
        return False
    if re.search(r"\.(app|command|tool|terminal|pkg|scpt|workflow)/?$", what, re.I):
        return run("/usr/bin/open", "-R", what)  # only shown in the Finder
    return run("/usr/bin/open", os.path.abspath(what))


def launch(app):
    return run("/usr/bin/open", "-a", app)


def trash(path):
    from Foundation import NSFileManager, NSURL

    return bool(
        NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
            NSURL.fileURLWithPath_(os.path.abspath(path)), None, None
        )[0]
    )


PLACES = (
    "/Applications",
    "/Applications/Utilities",
    "/System/Applications",
    "/System/Applications/Utilities",
    str(Path.home() / "Applications"),
    str(Path.home() / "Applications/Chrome Apps.localized"),
)


def apps():
    """{name: where it is} of every app in the usual places. Your own copy goes before the one of
    the system."""
    out = {}
    for d in PLACES:
        for f in sorted(Path(d).glob("*.app")) if os.path.isdir(d) else ():
            out.setdefault(f.stem, str(f))
    return out


def app(name, known=None):
    """The app with this name here, for something that was thrown from the phone."""
    return match(apps(), name, known)


def window(url, app=False):
    return browser.window(url, app)


def standard():
    return browser.standard()


def downloads():
    return Path.home() / "Downloads"


def extensions():
    b = browser.standard()
    if b in browser.CHROMIUM:
        run("/usr/bin/open", "-b", b, "chrome://extensions")
