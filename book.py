"""Pages sent one after the other from the phone become one booklet: a folder with the pictures and a PDF to flip through.
The text of its pages is read afterwards, one page at a time, into one document."""
import collections, fcntl, json, os, re, struct, subprocess, sys, threading, time
from pathlib import Path
import booklet, page

BOOKS = Path.home() / ".cache/grab-throw/books"
QUIET = 60   # seconds without a new page: the booklet is finished for now
TRIES = 2
def about(book): return BOOKS / book / "about.json"
def load(book):
    try: return json.loads(about(book).read_text())
    except (OSError, ValueError): return None
def store(f, what): new = f.with_suffix(".new"); new.write_text(json.dumps(what)); new.replace(f)

def size(jpeg):
    """Width and height of a JPEG, from its own header."""
    i = 2
    while i + 9 < len(jpeg):
        kind, n = jpeg[i + 1], struct.unpack(">H", jpeg[i + 2:i + 4])[0]
        if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC): h, w = struct.unpack(">HH", jpeg[i + 5:i + 9]); return w, h, jpeg[i + 9]
        i += 2 + n
    raise ValueError("no picture")

def pdf(pictures, to):
    """One picture on each page, as wide as A4. Replaced in one go, so a reader that has it open shows the new page and nothing half written."""
    out, at = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    def put(body): at.append(len(out)); out.extend(b"%d 0 obj\n" % len(at) + body + b"\nendobj\n")
    n = len(pictures); put(b"<</Type/Catalog/Pages 2 0 R/PageLayout/SinglePage>>"); put(b"<</Type/Pages/Count %d/Kids[%s]>>" % (n, b" ".join(b"%d 0 R" % (3 + 3 * i) for i in range(n))))
    for i, f in enumerate(pictures):
        jpeg = Path(f).read_bytes(); w, h, c = size(jpeg); high = 595 * h / w; k = 3 + 3 * i; draw = b"q 595 0 0 %.2f 0 0 cm /P Do Q" % high
        put(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 %.2f]/Resources<</XObject<</P %d 0 R>>>>/Contents %d 0 R>>" % (high, k + 2, k + 1)); put(b"<</Length %d>>stream\n%s\nendstream" % (len(draw), draw))
        put(b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/%s/BitsPerComponent 8/Filter/DCTDecode/Length %d>>stream\n" % (w, h, b"DeviceGray" if c == 1 else b"DeviceRGB", len(jpeg)) + jpeg + b"\nendstream")
    x = len(out); out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, x)
    new = Path(to).with_name("." + Path(to).name + ".new"); new.write_bytes(out); new.replace(to)

def spread(f):
    """GNOME's reader remembers how each file was looked at. A booklet starts large, one whole page at a time, so that an arrow key is a page. Other readers don't mind."""
    try:
        for k, v in (("continuous", "0"), ("dual-page", "0"), ("sizing_mode", "fit-page"), ("window_maximized", "1"), ("sidebar_visibility", "0")): subprocess.run(["gio", "set", str(f), "metadata::evince::" + k, v], capture_output=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired): pass

def show(f): subprocess.Popen(["xdg-open", str(f)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

ONE = threading.Lock()   # two pages at once open one book
def show_page(folder, n, wait=8):
    """Opens the booklet at page n. If it is open already it turns there by itself. Returns the title of its window, or None when only the PDF could be opened."""
    folder = Path(folder)
    with ONE: return _show_page(folder, n, wait)
def _show_page(folder, n, wait):
    a = booklet.say(do="page", folder=str(folder), page=n)
    if not a:
        run = subprocess.Popen(["/usr/bin/python3", booklet.__file__, str(folder), str(n)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); end = time.time() + wait
        while time.time() < end and not (a := booklet.say(do="where", folder=str(folder))):
            if run.poll(): break   # it can't run here
            time.sleep(.1)
    if a and a.get("ok"): return a.get("window")
    for doc in folder.glob("*.pdf"): spread(doc); show(doc); break

def later(book): subprocess.Popen(["systemd-run", "--user", "-q", "--collect", "--nice=10", sys.executable, os.path.abspath(__file__), "read", book], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def add(book, n, w, jpeg, turn=True):
    """Page n of a booklet has arrived. The same number again replaces that page. Returns how many pages it has. turn=False: the caller shows the page itself, with show_page."""
    if not re.fullmatch(r"[0-9a-f]{16}", str(book)) or not isinstance(n, int) or not 1 <= n <= 999: raise ValueError("not a page")
    size(jpeg); box = BOOKS / book; box.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(box / "lock", "w") as l:
        fcntl.flock(l, fcntl.LOCK_EX); b = load(book)
        if not b or not Path(b["folder"]).is_dir():
            name = time.strftime("Notes %d %b %H.%M.%S"); folder = Path.home() / "Pictures/Athena" / name; folder.mkdir(parents=True, exist_ok=True); b = b or {"pages": {}}; b.update(folder=str(folder), name=name)
        f = Path(b["folder"]) / f"{n:02}.jpg"; raw = box / "photo.jpg"; raw.write_bytes(jpeg); way = page.save(raw, f); text = str(w.get("text") or "").strip(); (box / f"{n}.json").unlink(missing_ok=True); read = "no"
        if w.get("paper") == "text" and way is not None:
            read = "yes"
            if text and float(w.get("sure") or 1) >= page.SURE: store(box / f"{n}.json", page.printed(text, w.get("boxes") or [], w.get("texts") or [], f, raw, way)[0])
        raw.unlink(missing_ok=True); b["pages"][str(n)] = read; b["last"] = time.time(); store(about(book), b)
        pages = [p for k in sorted(b["pages"], key=int) if (p := Path(b["folder"]) / f"{int(k):02}.jpg").exists()]; doc = Path(b["folder"]) / (b["name"] + ".pdf"); pdf(pages, doc)
    if turn: threading.Thread(target=show_page, args=(b["folder"], n)).start()   # the phone doesn't wait for the window
    if read == "yes": later(book)
    return len(pages)

def read(book):
    """Reads the pages that wait, until no more come. Then all the text goes into one document. Runs once for each booklet."""
    import cv2
    with open(BOOKS / book / "reading", "w") as l:
        try: fcntl.flock(l, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: return   # the one that runs sees the new page too
        model, told, byhand, failed = None, False, False, collections.Counter()
        while True:
            b = load(book)
            todo = [n for n in sorted(b["pages"], key=int) if not (BOOKS / book / f"{n}.json").exists() and failed[n, b["last"]] < TRIES]
            byhand = byhand or any(b["pages"][n] == "yes" for n in todo)
            if not byhand: todo = []   # else also those the phone took for a picture: a page between handwritten ones has notes on it
            todo.sort(key=lambda n: failed[n, b["last"]])
            if not todo:
                if time.time() - b["last"] > QUIET: break
                time.sleep(2); continue
            model = model or page.reader()
            if not model: page.tell("These pages look like handwriting. The README says how this laptop can learn to read it."); break
            if not told: told = True; page.tell(f"Reading the handwriting on this laptop, {page.long()} a page. The text opens when it is done.", "-e")
            n = todo[0]; f = Path(b["folder"]) / f"{int(n):02}.jpg"; was = f.stat().st_mtime if f.exists() else 0
            t = time.time()
            try: parts = page.read(cv2.imread(str(f)), model)
            except Exception as e: print("page", n, "not read", repr(e), flush=True); failed[n, b["last"]] += 1; parts = None
            else: page.took(time.time() - t)
            if parts is not None and f.exists() and f.stat().st_mtime == was: store(BOOKS / book / f"{n}.json", parts)   # not when it was taken again meanwhile
        b = load(book); pages, missing = [], []
        for n in sorted(b["pages"], key=int):
            f = Path(b["folder"]) / f"{int(n):02}.jpg"; im = cv2.imread(str(f)) if f.exists() else None
            try: parts = [tuple(p) if isinstance(p, list) else p for p in json.loads((BOOKS / book / f"{n}.json").read_text())]
            except (OSError, ValueError): parts = []
            if im is None: continue
            if not any(isinstance(p, str) and p.strip() for p in parts):
                parts = [(0, 0, im.shape[1], im.shape[0])]   # the page itself, never an empty sheet
                if byhand or b["pages"][n] == "yes": missing.append(n)
            pages.append((parts, im))
        if len(missing) == len(pages): return
        doc = Path(b["folder"]) / (b["name"] + ".odt"); k = 2
        while doc.exists() and doc.stat().st_mtime != b.get("wrote"): doc = Path(b["folder"]) / f'{b["name"]} ({k}).odt'; k += 1   # you may have worked in it
        page.document(pages, doc, page.HAND if told else page.PRINT)
        with open(BOOKS / book / "lock", "w") as k: fcntl.flock(k, fcntl.LOCK_EX); b = load(book); b["wrote"] = doc.stat().st_mtime; store(about(book), b)
        if missing: page.tell(f"The text of {len(pages) - len(missing)} of {len(pages)} pages is ready, next to the booklet. The others are in it as pictures.")
        else: show(doc)

def clean():
    """What was noted about booklets older than a week goes. The booklets themselves stay."""
    import shutil
    for d in BOOKS.glob("*"):
        if re.fullmatch(r"[0-9a-f]{16}", d.name) and time.time() - d.stat().st_mtime > 7 * 86400: shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__" and sys.argv[1] == "read": read(sys.argv[2])
