"""Pages sent one after the other from the phone become one booklet: a folder with the pictures and
a PDF to flip through.
The text of its pages is read afterwards, one page at a time, into one document."""

import collections, fcntl, json, os, re, struct, subprocess, sys, threading, time
from pathlib import Path
from athena import HERE, booklet, page, shelf

BOOKS = Path.home() / ".cache/grab-throw/books"
QUIET = 60  # seconds without a new page: the booklet is finished for now
TRIES = 2


def about(book):
    return BOOKS / book / "about.json"


def load(book):
    try:
        return json.loads(about(book).read_text())
    except (OSError, ValueError):
        return None


def store(f, what):
    new = f.with_suffix(".new")
    new.write_text(json.dumps(what))
    new.replace(f)


def size(jpeg):
    """Width and height of a JPEG, from its own header."""
    i = 2
    while i + 9 < len(jpeg):
        kind, n = jpeg[i + 1], struct.unpack(">H", jpeg[i + 2 : i + 4])[0]
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
            h, w = struct.unpack(">HH", jpeg[i + 5 : i + 9])
            return w, h, jpeg[i + 9]
        i += 2 + n
    raise ValueError("no picture")


def pdf(pictures, to):
    """One picture on each page, as wide as A4. Replaced in one go, so a reader that has it open
    shows the new page and nothing half written."""
    out, at = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []

    def put(body):
        at.append(len(out))
        out.extend(b"%d 0 obj\n" % len(at) + body + b"\nendobj\n")

    n = len(pictures)
    put(b"<</Type/Catalog/Pages 2 0 R/PageLayout/SinglePage>>")
    put(
        b"<</Type/Pages/Count %d/Kids[%s]>>"
        % (n, b" ".join(b"%d 0 R" % (3 + 3 * i) for i in range(n)))
    )
    for i, f in enumerate(pictures):
        jpeg = Path(f).read_bytes()
        w, h, c = size(jpeg)
        high = 595 * h / w
        k = 3 + 3 * i
        draw = b"q 595 0 0 %.2f 0 0 cm /P Do Q" % high
        put(
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 %.2f]/Resources<</XObject<</P %d 0 R>>>>/Contents %d 0 R>>"
            % (high, k + 2, k + 1)
        )
        put(b"<</Length %d>>stream\n%s\nendstream" % (len(draw), draw))
        put(
            b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/%s/BitsPerComponent 8/Filter/DCTDecode/Length %d>>stream\n"
            % (w, h, b"DeviceGray" if c == 1 else b"DeviceRGB", len(jpeg))
            + jpeg
            + b"\nendstream"
        )
    x = len(out)
    out += (
        b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1)
        + b"".join(b"%010d 00000 n \n" % a for a in at)
        + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, x)
    )
    new = Path(to).with_name("." + Path(to).name + ".new")
    new.write_bytes(out)
    new.replace(to)


def spread(f):
    """GNOME's reader remembers how each file was looked at. A booklet starts large, one whole page
    at a time, so that an arrow key is a page. Other readers don't mind."""
    try:
        for k, v in (
            ("continuous", "0"),
            ("dual-page", "0"),
            ("sizing_mode", "fit-page"),
            ("window_maximized", "1"),
            ("sidebar_visibility", "0"),
        ):
            subprocess.run(
                ["gio", "set", str(f), "metadata::evince::" + k, v], capture_output=True, timeout=3
            )
    except (OSError, subprocess.TimeoutExpired):
        pass


def show(f):
    subprocess.Popen(
        ["xdg-open", str(f)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


ONE = threading.Lock()  # two pages at once open one book


def show_page(folder, n, wait=8):
    """Opens the booklet at page n. If it is open already it turns there by itself. Returns the
    title of its window, or None when only the PDF could be opened."""
    folder = Path(folder)
    with ONE:
        return _show_page(folder, n, wait)


def _show_page(folder, n, wait):
    a = booklet.say(do="page", folder=str(folder), page=n)
    if not a:
        run = subprocess.Popen(
            ["/usr/bin/python3", str(HERE), "booklet.py", str(folder), str(n)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        end = time.time() + wait
        while time.time() < end and not (a := booklet.say(do="where", folder=str(folder))):
            if run.poll():
                break  # it can't run here
            time.sleep(0.1)
    if a and a.get("ok"):
        return a.get("window")
    for doc in folder.glob("*.pdf"):
        spread(doc)
        show(doc)
        break


def later(book):
    subprocess.Popen(
        [
            "systemd-run",
            "--user",
            "-q",
            "--collect",
            "--nice=10",
            sys.executable,
            str(HERE),
            "book.py",
            "read",
            book,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def add(book, n, w, jpeg, turn=True):
    """Page n of a booklet has arrived. The same number again replaces that page. Returns how many
    pages it has. turn=False: the caller shows the page itself, with show_page."""
    if not re.fullmatch(r"[0-9a-f]{16}", str(book)) or not isinstance(n, int) or not 1 <= n <= 999:
        raise ValueError("not a page")
    size(jpeg)
    box = BOOKS / book
    box.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(box / "lock", "w") as l:
        fcntl.flock(l, fcntl.LOCK_EX)
        b = load(book)
        if not b or not Path(b["folder"]).is_dir():
            name = time.strftime("Notes %d %b %H.%M.%S")
            folder = shelf.HOME / name
            folder.mkdir(parents=True, exist_ok=True)
            b = b or {"pages": {}}
            b.update(folder=str(folder), name=name)
        f = Path(b["folder"]) / f"{n:02}.jpg"
        if str(n) not in b["pages"] and f.exists():
            make_room(b["folder"], n)
        raw = box / "photo.jpg"
        raw.write_bytes(jpeg)
        way = page.save(raw, f)
        text = str(w.get("text") or "").strip()
        [
            (old).unlink(missing_ok=True)
            for old in (
                box / f"{n}.json",
                box / f"{n}.rows.json",
                *(Path(b["folder"]) / k / f.name for k in ("Clean", "Cute")),
            )
        ]
        read = "no"
        if w.get("paper") == "text" and way is not None:
            read = "yes"
            if text and float(w.get("sure") or 1) >= page.SURE:
                store(
                    box / f"{n}.json",
                    page.printed(text, w.get("boxes") or [], w.get("texts") or [], f, raw, way)[0],
                )
        raw.unlink(missing_ok=True)
        b["pages"][str(n)] = read
        b["last"] = time.time()
        store(about(book), b)
        there = shelf.pages(b["folder"])
        pages = [there[k] for k in sorted(there)]
        doc = Path(b["folder"]) / (b["name"] + ".pdf")
        pdf(pages, doc)
    if turn:
        threading.Thread(
            target=show_page, args=(b["folder"], n)
        ).start()  # the phone doesn't wait for the window
    if read == "yes":
        later(book)
    return len(pages)


def put(folder, kind, n, picture):
    """A neat version of page n, next to the photo. The open booklet shows it at once."""
    import cv2

    to = Path(folder) / kind / f"{n:02}.jpg"
    to.parent.mkdir(exist_ok=True)
    new = to.with_name(f".{to.name}")
    new.write_bytes(cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
    new.replace(to)
    booklet.say(1, do="look", folder=str(folder))


def bind(b):
    """The neat pages as PDFs of their own, to print or to send."""
    for kind in ("Clean", "Cute"):
        if any((Path(b["folder"]) / kind).glob("*.jpg")):
            pages = shelf.pages(b["folder"], kind)
            pdf(
                [pages[n] for n in sorted(pages)],
                Path(b["folder"]) / f"{b['name']} ({kind.lower()}).pdf",
            )


def read(book):
    """Makes the neat versions: clean at once, cute when the handwriting has been read. All the text
    also goes into a document. Runs once for each booklet, until no more pages come."""
    import cv2
    from athena import neat

    box = BOOKS / book
    with open(box / "reading", "w") as l:
        try:
            fcntl.flock(l, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # the one that runs sees the new page too
        model, told, byhand, asked, failed = None, False, False, False, collections.Counter()
        while True:
            b = load(book)
            folder = Path(b["folder"])
            photo = lambda n: folder / f"{int(n):02}.jpg"
            # then also those the phone took for a picture: a page between written ones has notes on
            # it
            byhand = byhand or any(b["pages"][n] == "yes" for n in b["pages"])
            mine = [
                n
                for n in sorted(b["pages"], key=int)
                if byhand and photo(n).exists() and failed[n, b["last"]] < TRIES
            ]
            grey = [n for n in mine if not (folder / "Clean" / photo(n).name).exists()]
            todo = [n for n in mine if not (box / f"{n}.json").exists()]
            if grey:
                n = grey[0]
                was = photo(n).stat().st_mtime
                try:
                    neatly = neat.clean(cv2.imread(str(photo(n))))
                    if photo(n).stat().st_mtime == was:
                        put(folder, "Clean", int(n), neatly)
                except Exception as e:
                    print("page", n, "not cleaned", repr(e), flush=True)
                    failed[n, b["last"]] = TRIES
                if len(grey) == 1:
                    bind(b)
                continue
            if not todo:
                if time.time() - b["last"] > QUIET:
                    break
                time.sleep(2)
                continue
            if not asked:
                asked, model = True, page.reader()
            if not model:
                booklet.say(
                    1,
                    do="look",
                    folder=str(folder),
                    note="This laptop can't read handwriting yet, see the README",
                )
                page.tell(
                    "To write your notes again, this laptop must learn to read handwriting. The README says how."
                )
                break
            if not told:
                told = True
                page.tell(
                    f"Writing your notes again, {page.long()} a page. Click Cute notes in the booklet to watch.",
                    "-e",
                )
            n = min(todo, key=lambda n: (failed[n, b["last"]], int(n)))
            im = cv2.imread(str(photo(n)))
            was = photo(n).stat().st_mtime
            t = time.time()
            try:
                rows = neat.read(
                    im, lambda picture, words: page.ask(model, picture, 1500, words, 900)
                )
                cute, much = neat.cute(im, rows)
                if photo(n).stat().st_mtime != was:
                    continue  # it was taken again meanwhile
                put(folder, "Cute", int(n), cute)
                store(box / f"{n}.rows.json", rows)
                store(box / f"{n}.json", [rows[k] for k in sorted(rows)])
            except Exception as e:
                print("page", n, "not read", repr(e), flush=True)
                failed[n, b["last"]] += 1
            else:
                page.took(time.time() - t)
                bind(b)
        finish(book, told)


def cute(folder):
    """The button in the booklet: its pages are written again, also those the phone took for a
    picture, and booklets from long ago."""
    folder = Path(folder).resolve()
    BOOKS.mkdir(parents=True, exist_ok=True)
    book = (
        next(
            (
                d.name
                for d in BOOKS.iterdir()
                if (b := load(d.name)) and Path(b["folder"]).resolve() == folder
            ),
            None,
        )
        or os.urandom(8).hex()
    )
    box = BOOKS / book
    box.mkdir(exist_ok=True, mode=0o700)
    with open(box / "lock", "w") as l:
        fcntl.flock(l, fcntl.LOCK_EX)
        b = load(book) or {"folder": str(folder), "name": folder.name}
        numbers = sorted(shelf.pages(folder))
        b.update(pages={str(n): "yes" for n in numbers}, last=time.time())
        store(about(book), b)
        for n in numbers:
            if not (folder / "Cute" / f"{n:02}.jpg").exists():
                (box / f"{n}.json").unlink(missing_ok=True)
    later(book)


def finish(book, told):
    """The text of all pages in one ordinary document, and the name of the booklet."""
    import cv2

    b = load(book)
    pages, missing, first = [], 0, ""
    for n in sorted(b["pages"], key=int):
        f = Path(b["folder"]) / f"{int(n):02}.jpg"
        im = cv2.imread(str(f)) if f.exists() else None
        if im is None:
            continue
        try:
            parts = [
                tuple(p) if isinstance(p, list) else p
                for p in json.loads((BOOKS / book / f"{n}.json").read_text())
            ]
        except (OSError, ValueError):
            parts = []
        text = [p for p in parts if isinstance(p, str) and p.strip()]
        first = first or next(
            (
                t
                for t in (re.sub(r"^[^A-Za-z]+", "", t).strip(" :.,") for t in text[:3])
                if 3 < len(t) < 45
            ),
            "",
        )
        if not text:
            parts = [(0, 0, im.shape[1], im.shape[0])]
            missing += 1  # the page itself, never an empty sheet
        pages.append((parts, im))
    if first:
        (Path(b["folder"]) / ".about").write_text(first)
    if missing == len(pages):
        return
    doc = Path(b["folder"]) / (b["name"] + ".odt")
    k = 2
    while doc.exists() and doc.stat().st_mtime != b.get("wrote"):
        doc = Path(b["folder"]) / f"{b['name']} ({k}).odt"
        k += 1  # you may have worked in it
    page.document(pages, doc, page.HAND if told else page.PRINT)
    with open(BOOKS / book / "lock", "w") as k:
        fcntl.flock(k, fcntl.LOCK_EX)
        b = load(book)
        b["wrote"] = doc.stat().st_mtime
        store(about(book), b)
    if told:
        page.tell("Your cute notes are ready: click Cute notes in the booklet.")
    else:
        show(doc)


# What you do with a notebook, here or on the phone
def find(name):
    """Only a notebook that is on the shelf."""
    return next((f for f in shelf.booklets() if f.name == name), None)


def bound(folder):
    """The PDFs again, after a page has changed."""
    folder = Path(folder)
    pages = shelf.pages(folder)
    pdf([pages[n] for n in sorted(pages)], folder / (folder.name + ".pdf"))
    bind({"folder": str(folder), "name": folder.name})
    booklet.say(1, do="look", folder=str(folder))


def trash(folder):
    """Into the trash, never gone at once. Returns what went wrong, or None."""
    r = subprocess.run(["gio", "trash", str(folder)], capture_output=True, text=True, timeout=20)
    if Path(folder).exists():
        return "The laptop couldn't move it to the trash."
    booklet.say(1, do="gone", folder=str(folder))


def rename(folder, name):
    """The folder keeps its name, so the phone still knows which one it is."""
    f = Path(folder) / ".name"
    name = " ".join(str(name).split())[:60]
    if name:
        f.write_text(name)
    else:
        f.unlink(missing_ok=True)
    booklet.say(1, do="look", folder=str(folder))


def free(folder):
    return max(shelf.pages(folder), default=0) + 1


def write_on(folder, n, jpeg, kind="Photo", new=False):
    """A page with your drawing on it: over the old one, whose first version is kept in .before, or
    as a new page at the end. Returns (its number, its file)."""
    size(jpeg)
    folder = Path(folder)
    if kind not in shelf.KINDS or not isinstance(n, int) or not 1 <= n <= 999:
        raise ValueError("not a page")
    if new or not (folder / f"{n:02}.jpg").exists():
        kind, n = "Photo", free(folder) if (folder / f"{n:02}.jpg").exists() else n
    f = (folder if kind == "Photo" else folder / kind) / f"{n:02}.jpg"
    f.parent.mkdir(exist_ok=True)
    first = folder / ".before" / f"{kind}-{f.name}"
    if f.exists() and not first.exists():
        first.parent.mkdir(exist_ok=True)
        first.write_bytes(f.read_bytes())
    part = f.with_name("." + f.name)
    part.write_bytes(jpeg)
    part.replace(f)
    bound(folder)
    return n, f


def begin(jpeg, name=None, title=""):
    """A new notebook with one page. name: as the phone already calls it."""
    size(jpeg)
    name = name or time.strftime("Notes %d %b %H.%M.%S")
    if not re.fullmatch(shelf.MADE, name):
        raise ValueError("not a name")
    folder = shelf.HOME / name
    folder.mkdir(parents=True, exist_ok=True)
    if title:
        rename(folder, title)
    write_on(folder, 1, jpeg)
    return folder


def make_room(folder, n):
    """The phone snaps page n, but a page you drew has this number: that one goes to the end."""
    to = free(folder)
    for k in shelf.KINDS:
        f = (Path(folder) if k == "Photo" else Path(folder) / k) / f"{n:02}.jpg"
        if f.exists():
            f.rename(f.with_name(f"{to:02}.jpg"))


def clean():
    """What was noted about booklets older than a week goes. The booklets themselves stay."""
    import shutil

    for d in BOOKS.glob("*"):
        if re.fullmatch(r"[0-9a-f]{16}", d.name) and time.time() - d.stat().st_mtime > 7 * 86400:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    {"read": read, "cute": cute}[sys.argv[1]](sys.argv[2])
