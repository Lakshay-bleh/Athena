"""What Windows puts in the place of what. Import this before any other part of Athena; the shared files then run as they are."""
import os
import re
import signal
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path: sys.path.insert(0, str(HERE))

BASE = Path(os.environ.get("ATHENA_HOME") or Path.home())
SETTINGS = BASE / ".config/grab-throw"
os.environ.setdefault("ATHENA_CONFIG", str(SETTINGS / "config.json"))
os.environ.setdefault("ATHENA_DOOR", str(SETTINGS / "door.json"))
os.environ.setdefault("ATHENA_APPS", str(SETTINGS / "apps.json"))
os.environ.setdefault("XDG_RUNTIME_DIR", str(BASE / ".cache/athena-run"))
RUN = Path(os.environ["XDG_RUNTIME_DIR"]) / "grab-throw"
RUN.mkdir(parents=True, exist_ok=True)
(Path.home() / ".cache/grab-throw").mkdir(parents=True, exist_ok=True)

from windows import local, lock
local.put_in()
sys.modules.setdefault("fcntl", lock)
if not hasattr(signal, "SIGUSR1"): signal.SIGUSR1, signal.SIGKILL = signal.SIGINT, signal.SIGTERM

import own
from windows import commands, desk, front, win

own.CAMERA = str(own._all.get("camera", "") or "0")   # a number, or a film for the tests
own.NAMES["camera"] = own._all.get("camera_name") or "the webcam"

import bring, chat, door, page, parcel, phone, pick
from windows import phones

for part in (bring, chat, door, page, parcel, phone, pick): part.subprocess = commands
own.NAMES["phone"] = own._all.get("phone_name") or phones.load().get("name") or "your phone"

door.ring, door.health = phones.ring, phones.health
phone.address, phone.send = phones.address, lambda *a, **k: False

# What is in front
linux_files, linux_document = pick.file_item, pick.open_document
pick.file_item = lambda kind, files: linux_files(kind, [front.real(f) for f in files])
pick.open_document = lambda ctx, sure=False: front.document(ctx, sure, linux_document)
pick.inside, pick.selected_item, pick.players, pick.pause_music, pick.parents = front.inside, front.selected, front.players, front.quiet, win.parents
pick.SYSTEM = tuple(os.environ[k] + "\\" for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)") if os.environ.get(k))

# What comes in
bring.laptop_app, bring.window = desk.app, desk.window
bring.ask_later = lambda found, w, shot: (o := bring.offer(found, w, shot)) and desk.notify(o[0])
parcel.BOX = desk.downloads() / "Athena"
linux_safe = parcel.safe


def safe(name):
    """Names that Windows can't have: "a:b", "con.txt", "end."."""
    name = re.sub(r'[<>:"|?*]', "_", linux_safe(name)).rstrip(". ") or "From the phone"
    return "_" + name if re.match(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name, re.I) else name


parcel.safe = safe
page.tell = lambda text, *more: desk.notify(text)

# Calls need a cable to the phone that Windows doesn't have; closing the app there needs it too.
sys.modules["call"] = types.SimpleNamespace(move=lambda w, front: (False, own.words("Calls can't move to a Windows laptop yet, so it stays on {phone}.")))
sys.modules["direct"] = types.SimpleNamespace(close=lambda app: None)

import carry
carry.subprocess = commands


def throwing():
    """The gesture part. Only the program that throws needs it, because it is large."""
    import throw
    from windows import camera
    throw.subprocess, throw.open_camera, throw.camera_there, throw.heal = commands, camera.open, camera.there, lambda: None
    return throw


def booklets():
    """Notebooks open in a window of our own instead of the one drawn for GNOME."""
    import book, booklet
    book.subprocess, booklet.__file__ = commands, str(HERE / "booklet.py")
    book.spread = lambda f: None

    def show_page(folder, n, wait=8):
        a = booklet.say(do="page", folder=str(folder), page=n)
        if not a: commands.Popen(commands.athena("notes", str(folder), str(n)))
        return a and a.get("window")
    book.show_page = show_page
    return book
