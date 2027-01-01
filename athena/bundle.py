"""Several files, or a whole folder, in one throw. They keep their places and arrive in one folder,
never on top of something that is there already."""

import os, shutil, tempfile, threading, time
from pathlib import Path

from athena import parcel

MOST = 300  # a folder with more in it goes as one zip: that is quicker than so many little files


def spread(files, now=None):
    """What goes over the line for these files and folders: (name of the folder there, [(path, place
    in it)]). None when they had better be zipped."""
    out = []
    for f in map(os.path.abspath, files):
        if not os.path.isdir(f):
            out.append((f, ""))
            continue
        base, had = os.path.basename(f), len(out)
        for at, dirs, names in os.walk(f):
            if any(n.startswith(".") for n in dirs + names) or any(
                os.path.islink(os.path.join(at, n)) for n in dirs + names
            ):
                return None
            if not dirs and not names:
                return None  # an empty folder would be lost
            rest = os.path.relpath(at, f)
            inside = "" if rest == "." else rest
            place = inside if len(files) == 1 else os.path.join(base, inside).rstrip("/")
            out += [(os.path.join(at, n), place) for n in sorted(names)]
            if len(out) > MOST:
                return None
        if len(out) == had:
            return None
    if len(files) == 1:
        return (os.path.basename(os.path.abspath(files[0])) if os.path.isdir(files[0]) else "", out)
    return name(len(files), now), out


def name(n, now=None):
    t = time.localtime(now)
    return f"{n} files {t.tm_mday} {time.strftime('%b %H.%M', t)}"


class Bundle:
    """The other way: many files from the phone, instead of one Parcel. files: [{"name", "size",
    "in"}], in the order they come."""

    def __init__(self, files, folder="", box=None):
        self.box = Path(box or parcel.BOX)
        self.files = [
            (
                parcel.safe(f.get("name")),
                max(0, int(f.get("size") or 0)),
                [parcel.safe(p) for p in str(f.get("in") or "").split("/") if p][:20],
            )
            for f in files
        ]
        self.label = parcel.safe(folder) if folder else name(len(self.files))
        self.total, self.at, self.size, self.moved, self.why = (
            sum(f[1] for f in self.files),
            0,
            0,
            time.time(),
            "",
        )
        self.dir, self.now, self.done = None, parcel.Parcel(), threading.Event()

    def _room(self):
        if not self.dir:
            self.box.mkdir(parents=True, exist_ok=True)
            self.dir = tempfile.mkdtemp(dir=self.box, prefix=".on-its-way-")
        return Path(self.dir)

    def add(self, part):
        if self.done.is_set():
            return
        try:
            self.now.box = self._room()
        except OSError as e:
            return self._trouble(e)
        self.now.add(part)
        self.size += len(part)
        self.moved = time.time()
        if self.now.done.is_set():
            self.lose(self.now.why)

    def end(self):
        """One of them is complete."""
        if self.done.is_set():
            return
        name, size, places = self.files[self.at]
        if self.now.size != size:
            return self.lose()
        try:
            to = self._room().joinpath(*places)
            to.mkdir(parents=True, exist_ok=True)
            self.now.box = to
            if not self.now.file:
                # an empty file
                self.now.file = tempfile.NamedTemporaryFile(
                    dir=to, prefix=".on-its-way-", delete=False
                )
            self.now.keep(name)
        except OSError as e:
            return self._trouble(e)
        self.at += 1
        self.now = parcel.Parcel()
        self.moved = time.time()
        if self.at == len(self.files):
            self.done.set()

    def _trouble(self, e):
        from athena import carry

        self.lose(carry.trouble(e))

    def lose(self, why=""):
        """Nothing half stays behind."""
        d, self.dir, self.why = self.dir, None, why
        self.done.set()
        self.now.lose()
        if d:
            shutil.rmtree(d, ignore_errors=True)

    def wait(self, size=0, tell=lambda share: None):
        """True when all of them are here."""
        self.moved = time.time()
        while not self.done.wait(0.2):
            if time.time() - self.moved > parcel.STALLED:
                self.lose("It stopped halfway")
                return False
            tell(self.size / self.total if self.total else 0)
        if self.dir and self.at == len(self.files):
            return True
        self.lose(self.why)
        return False

    def keep(self, _=None):
        """Gives the folder its real name. A folder that is there already is left alone."""
        for n in range(1, 1000):
            to = self.box / (self.label if n == 1 else f"{self.label} ({n})")
            try:
                to.mkdir()
            except FileExistsError:
                continue
            os.rename(self.dir, to)
            self.dir = None
            to.chmod(0o700)  # onto the empty one it just made
            return str(to)
        raise FileExistsError(self.label)
