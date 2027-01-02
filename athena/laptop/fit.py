"""What is put in the place of what, because this is no Linux. Import this before any other part of
Athena; the shared files then run as they are.
What only Windows or only the Mac needs is in their fix.py."""

import os
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

BASE = Path(os.environ.get("ATHENA_HOME") or Path.home())
SETTINGS = BASE / ".config/grab-throw"
os.environ.setdefault("ATHENA_CONFIG", str(SETTINGS / "config.json"))
os.environ.setdefault("ATHENA_DOOR", str(SETTINGS / "door.json"))
os.environ.setdefault("ATHENA_APPS", str(SETTINGS / "apps.json"))
os.environ.setdefault("XDG_RUNTIME_DIR", str(BASE / ".cache/athena-run"))
RUN = Path(os.environ["XDG_RUNTIME_DIR"]) / "grab-throw"
RUN.mkdir(parents=True, exist_ok=True)
(Path.home() / ".cache/grab-throw").mkdir(parents=True, exist_ok=True)

from athena.laptop import fix

fix.first()

from athena import own
from athena.laptop import commands, desk, front, names, win

# a number, or a film for the tests
own.CAMERA = str(own._all.get("camera", "") or "0").replace("auto", "0")
own.MIRRORED = False  # camera.py turns such a picture back
own.NAMES["camera"] = own._all.get("camera_name") or "the webcam"

from athena import bring, chat, door, later, mates, others, page, parcel, phone, pick, post
from athena.laptop import phones

for part in (bring, chat, door, later, mates, others, page, parcel, phone, pick, post):
    part.subprocess = commands
others.first = phones.First()


def named():
    """The phone that is thrown to, by its name. Another one may have been chosen."""
    own.NAMES["phone"] = (others.main() or {}).get("name") or "your phone"


named()
door.ring, door.health = phones.ring, phones.health
phone.address, post.port = phones.address, lambda: int(phones.load().get("line") or 0)

# Other computers: the door is always open here, and the question is a window of our own
mates.opened = lambda: phones.door_note()["port"]
mates.phone_there = lambda: bool(phones.load())
mates.question = lambda text: {10: "yes", 11: "always"}.get(
    commands.run(commands.athena("ask", text), timeout=mates.PATIENCE + 5).returncode, "no"
)

# What is in front
pick.inside, pick.selected_item, pick.players, pick.pause_music, pick.parents = (
    front.inside,
    front.selected,
    front.players,
    front.quiet,
    win.parents,
)
linux_document = pick.open_document
pick.open_document = lambda ctx, sure=False: front.document(ctx, sure, linux_document)

# What comes in
bring.laptop_app, bring.window = desk.app, desk.window
bring.ask_later = lambda found, w, shot: (o := bring.offer(found, w, shot)) and desk.notify(o[0])
parcel.BOX = desk.downloads() / "Athena"
page.tell = lambda text, *more: desk.notify(text)
fix.last()

# Calls need a cable to the phone that only the Linux version has; closing the app there needs it
# too.
sys.modules["athena.call"] = types.SimpleNamespace(
    move=lambda w, front: (
        False,
        own.words("Calls can't move to " + names.THIS + " yet, so it stays on {phone}."),
    )
)
sys.modules["athena.direct"] = types.SimpleNamespace(close=lambda app: None)

from athena import carry

carry.subprocess = commands


def throwing():
    """The gesture part. Only the program that throws needs it, because it is large."""
    from athena import throw
    from athena.laptop import camera

    throw.subprocess, throw.open_camera, throw.camera_there, throw.heal = (
        commands,
        camera.open,
        camera.there,
        lambda: None,
    )
    return throw


def booklets():
    """Notebooks open in a window of our own instead of the one drawn for GNOME."""
    from athena import book, booklet

    book.subprocess, booklet.__file__ = commands, str(HERE / "booklet.py")
    book.spread = lambda f: None

    def show_page(folder, n, wait=8):
        a = booklet.say(do="page", folder=str(folder), page=n)
        if not a:
            commands.Popen(commands.athena("notes", str(folder), str(n)))
        return a and a.get("window")

    book.show_page = show_page
    return book
