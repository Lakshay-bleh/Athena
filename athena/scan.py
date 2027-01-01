"""Pages scanned on the phone for the window in front ("To the laptop"). They are kept in
Downloads/Athena first, then go in there like something you paste, or open as a file.
Nothing is overwritten, nothing is sent off: no Enter is ever pressed, and what was on the clipboard
comes back."""

import json, os, re, secrets, subprocess, tempfile, threading, time
from pathlib import Path
from athena import box, own, parcel, pick

MOST, EACH = 30, 10  # pages in one go; so many are pasted as pictures, more open as a document
TAKES = r"libreoffice-?(writer|impress|calc|draw)|soffice|gimp|inkscape|krita|onlyoffice|desktopeditors|telegram|discord|slack|element|fractal|signal|obsidian|thunderbird|evolution|geary"
FILES = r"nautilus|nemo|caja|dolphin|thunar|pcmanfm"


def way(front, typing):
    """What the window in front takes: "pictures", "files", or None: then the scan opens by itself.
    typing(): the text box somebody is in there, see box.asked."""
    cls = (front.get("wm_class") or "").lower()
    if not front.get("ok") or not cls or re.search(pick.SECRETS, cls):
        return None
    if re.search(FILES, cls):
        return None if typing() else "files"  # in its search box, a paste is no file
    if re.search(TAKES, cls):
        return "pictures"
    if pick.is_browser(cls):
        b = typing()
        # a mail or a document being written; not the address bar, not a form
        return "pictures" if b and b.get("many") else None
    return None


def receive(w, hear):
    """All pages, each on the disk as it comes. Returns the folder they are in."""
    n = w.get("pages")
    if not isinstance(n, int) or not 1 <= n <= MOST:
        raise ValueError("not a scan")
    parcel.BOX.mkdir(parents=True, exist_ok=True)
    d = tempfile.TemporaryDirectory(dir=parcel.BOX, prefix=".on-its-way-")
    try:
        for i in range(n):
            p = hear()
            if p[0] != 1 or p[1:3] != b"\xff\xd8":
                raise ValueError("no picture")
            Path(d.name, f"{i:02}.photo").write_bytes(p[1:])
    except BaseException:
        d.cleanup()
        raise
    return d


def keep(d):
    """The pages made straight, under a name nobody has yet: one picture, or one PDF. Returns (that
    file, the pages)."""
    from athena import book, page

    photos = sorted(Path(d.name).glob("*.photo"))
    pages = [f.with_suffix(".jpg") for f in photos]
    for f, to in zip(photos, pages):
        page.save(f, to)
        f.unlink()
    whole = pages[0]
    if len(pages) > 1:
        whole = Path(d.name) / "all.pdf"
        book.pdf(pages, whole)
    p = parcel.Parcel(parcel.BOX)
    p.add(whole.read_bytes())
    p.end()
    if not p.file:
        raise OSError(28, p.why)
    return p.keep(time.strftime("Scan %d %b %H.%M.%S") + whole.suffix), pages


def put(id_, kind, data):
    """Onto the clipboard and into that very window. False when it isn't in front any more."""
    from athena import door

    f = pick.RUN / f"scan-{secrets.token_hex(6)}"
    pick.RUN.mkdir(mode=0o700, exist_ok=True)
    try:
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as o:
            o.write(data)
        line, a = door.tell("card.sock", 4, do="put", id=id_, type=kind, file=str(f))
        line and line.close()
        return bool(a.get("ok"))
    finally:
        f.unlink(missing_ok=True)


def png(f, most=2400):
    import cv2

    im = cv2.imread(str(f))
    k = most / max(im.shape[:2])
    return cv2.imencode(
        ".png", cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im
    )[1].tobytes()


def paste(front, how, file, pages, typing, wait=time.sleep):
    """True when it went in. An app fetches from the clipboard when it likes, so each one gets a
    moment."""
    from athena import door

    if how == "files":
        if (front.get("title") or "").startswith(parcel.BOX.name):
            return False  # this folder has it already
        todo = [("x-special/gnome-copied-files", b"copy\n" + Path(file).as_uri().encode())]
    else:
        todo = [("image/png", png(p)) for p in (pages if len(pages) <= EACH else [])]
    if not todo:
        return False
    was, n = typing() if how == "pictures" else None, 0
    try:
        for kind, data in todo:
            if not put(front["id"], kind, data):
                break
            n += 1
            wait(1.2)
        if n:
            wait(1.3)
    finally:
        line, _ = door.tell("card.sock", 4, do="putback")
        line and line.close()
    if was and was.get("plain") and n:  # some boxes only take text, and say nothing about it
        now = typing()
        if now and now["count"] == was["count"]:
            return False
    return n == len(todo)


def told(text, file):
    """A line with "Open" on it. It waits in a thread of its own."""

    def run():
        try:
            r = subprocess.run(
                [
                    "notify-send",
                    "-e",
                    "-a",
                    "Athena",
                    "-t",
                    "12000",
                    "--action=open=Open",
                    "Athena",
                    text,
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if r.stdout.strip() == "open":
                show(file)
        except (OSError, subprocess.SubprocessError):
            pass

    threading.Thread(target=run, daemon=True).start()


def show(file):
    subprocess.Popen(
        parcel.order(file),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def app(front):
    """A name for the window, for a person."""
    cls = (front.get("wm_class") or "").split(".")[-1]
    return {"nautilus": "Files", "chrome": "Chrome"}.get(
        cls.lower(),
        re.sub(r"[-_]+", " ", cls).strip().title().replace("Libreoffice", "LibreOffice")
        or "the window",
    )


def arrive(w, hear, say):
    """w: {"t": "scan", "id", "pages": n}, then the pictures. The phone hears "kept" when they are
    safe, and at the end where they went."""
    from athena import door, later

    name = str(w.get("id") or "")[:64]
    line, front = door.tell("card.sock", 1, do="front")
    line and line.close()  # what is in front now, before a page takes its seconds
    try:
        d = receive(w, hear)
    except ValueError:
        return say({"t": "begun", "ok": False, "why": "The laptop could not read these pages."})
    with d:
        if name and later.landed(name):
            return say({"t": "begun", "ok": True, "how": "On the laptop already"})
        try:
            file, pages = keep(d)
        except OSError as e:
            return say(
                {
                    "t": "begun",
                    "ok": False,
                    "why": "The laptop's disk is full."
                    if e.errno in (28, 122)
                    else "The laptop could not keep these pages.",
                }
            )
        name and later.landed(name, True)
        say({"t": "kept"})
        line, a = door.tell("card.sock", 1, do="awake")
        line and line.close()
        if line and not a.get("ok"):
            return say(
                {
                    "t": "begun",
                    "ok": True,
                    "how": "The laptop is locked. The scan is in Downloads, Athena",
                }
            )
        typing = lambda: box.asked(front, True)
        try:
            how = way(front, typing)
            went = bool(how) and paste(front, how, file, pages, typing)
        except Exception as e:
            print("not pasted", repr(e), flush=True)
            went = False
    if went:
        told(f"The scan is in {app(front)}, and in Downloads, Athena", file)
        return say({"t": "begun", "ok": True, "how": f"The scan is in {app(front)} on the laptop"})
    show(file)
    say({"t": "begun", "ok": True, "how": "The scan is open on the laptop"})
