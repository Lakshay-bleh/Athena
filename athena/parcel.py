"""A file on its way from the phone to the laptop."""

import filecmp, os, re, shutil, subprocess, tempfile, threading, time
from pathlib import Path

from athena import boxed, pick

BOX = Path.home() / "Downloads/Athena"
STALLED = 15  # seconds without a single byte


class Parcel:
    def __init__(self, box=None):
        self.box = Path(box or BOX)
        self.file, self.size, self.moved, self.why = None, 0, time.time(), ""
        self.done = threading.Event()

    def add(self, part):
        if self.done.is_set():
            return
        try:
            if not self.file:
                self.box.mkdir(parents=True, exist_ok=True)
                self.file = tempfile.NamedTemporaryFile(
                    dir=self.box, prefix=".on-its-way-", delete=False
                )
            self.file.write(part)
        except OSError as e:
            from athena import carry

            self.lose(carry.trouble(e))
            return
        self.size += len(part)
        self.moved = time.time()

    def end(self):
        self.done.set()

    def lose(self, why=""):
        """Nothing half stays behind."""
        f, self.file, self.why = self.file, None, why
        self.done.set()
        if f:
            f.close()
            Path(f.name).unlink(missing_ok=True)

    def wait(self, size, tell=lambda share: None):
        """True when all of it is here."""
        self.moved = time.time()
        while not self.done.wait(0.2):
            if time.time() - self.moved > STALLED:
                self.lose("It stopped halfway")
                return False
            tell(self.size / size if size else 0)
        if self.file and self.size == size:
            return True
        self.lose(self.why)
        return False

    def keep(self, name):
        """Gives it its real name. The same file twice stays one file; another one with that name is
        left alone."""
        self.file.close()
        name = safe(name)
        for n in range(1, 1000):
            to = self.box / (name if n == 1 else f"{Path(name).stem} ({n}){Path(name).suffix}")
            if (
                to.is_file()
                and to.stat().st_size == self.size
                and filecmp.cmp(to, self.file.name, shallow=False)
            ):
                Path(self.file.name).unlink()
                break
            try:
                os.link(self.file.name, to)  # unlike a rename, this never replaces anything
            except FileExistsError:
                continue
            Path(self.file.name).unlink()
            break
        to.chmod(0o600)
        self.file = None
        return str(to)


def safe(name):
    """Only a name: no folder in it, not hidden, and not too long for the disk."""
    name = re.sub(r"[/\\\x00-\x1f\x7f]", "_", str(name)).strip().lstrip(".") or "From the phone"
    stem, dot, end = name.rpartition(".")
    if len(name.encode()) > 200:
        name = (stem or name).encode()[:180].decode("utf-8", "ignore") + (
            dot + end if dot and len(end) < 9 else ""
        )
    return name


# only read by the program that opens them. No code: some systems would run it
READ = tuple(
    ".txt .md .tex .log .ics .eml .vcf .xcf .kra .ora .psd .odg .vsdx .one .pages .numbers".split()
)


def opener(kind):
    """The program that opens this kind of file here."""
    try:
        return subprocess.run(
            ["xdg-mime", "query", "default", kind], capture_output=True, text=True, timeout=2
        ).stdout.lower()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def order(path, page=0, at=0):
    """How to open it. What isn't a document, a picture or a film is only shown in its folder, never
    run."""
    if os.path.isdir(path):
        return ["xdg-open", path]
    if not path.lower().endswith(pick.SHOWN + READ):
        return ["xdg-open", os.path.dirname(path)]
    if page > 1 and path.lower().endswith(".pdf"):
        app = opener("application/pdf")
        for name in ("evince", "papers", "atril", "xreader"):
            if name in app and shutil.which(name):
                return [name, f"--page-index={page}", path]
        if "okular" in app and shutil.which("okular"):
            return ["okular", "-p", str(page), path]
        # browsers know the page from the address. A Flatpak may only read the file when the desktop
        # hands it over, so there it opens at its beginning
        for name in (
            "google-chrome",
            "firefox",
            "microsoft-edge",
            "brave",
            "chromium",
            "vivaldi",
        ):
            if name in app and not boxed.flatpak(app) and (
                command := shutil.which("brave-browser" if name == "brave" else name)
            ):
                return [command, "--new-window", f"{Path(path).absolute().as_uri()}#page={page}"]
    # others are led there once they play, see spot.follow
    if at > 5 and path.lower().endswith(pick.PLAYS):
        app = opener(
            subprocess.run(
                ["xdg-mime", "query", "filetype", path], capture_output=True, text=True
            ).stdout.strip()
        )
        for name, how in (("mpv", "--start="), ("vlc", "--start-time=")):
            if name in app and shutil.which(name):
                return [
                    name,
                    f"{how}{int(at)}",
                    *(["--force-window"] if name == "mpv" else []),
                    path,
                ]
    return ["xdg-open", path]
