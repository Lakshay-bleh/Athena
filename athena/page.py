"""A photo of a page on a table: made straight as if seen from above, and turned into a document
with its text and its drawings.
Print is read on the phone. Handwriting is read here, by a model that runs on this laptop (Ollama).
Nothing of a page goes to the internet."""

import base64, http.client, json, os, re, shutil, socket, subprocess, sys, threading, time, urllib.request, zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from athena import own


def corners(im):
    """The four corners of the sheet: top left, top right, bottom right, bottom left. None when no
    sheet stands out."""
    import cv2, numpy as np

    k = 700 / max(im.shape[:2])
    small = cv2.GaussianBlur(
        cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), (5, 5), 0
    )
    area = small.shape[0] * small.shape[1]
    best, most = None, 0.2 * area
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    light = cv2.threshold(grey, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    for mask in (
        cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)),
        cv2.dilate(cv2.Canny(grey, 40, 120), np.ones((5, 5), np.uint8)),
    ):
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            hull = cv2.convexHull(c)
            a = cv2.contourArea(hull)
            if a <= most:
                continue
            four = next(
                (
                    p
                    for e in (0.02, 0.03, 0.05, 0.07)
                    for p in [cv2.approxPolyDP(hull, e * cv2.arcLength(hull, True), True)]
                    if len(p) == 4
                ),
                None,
            )
            if four is None or not cv2.isContourConvex(four) or cv2.contourArea(four) < 0.9 * a:
                continue
            best, most = four.reshape(4, 2).astype(np.float32), a
    if best is None or most > 0.97 * area:
        return None  # the sheet fills the picture: nothing to cut away
    s, d = best.sum(1), best[:, 0] - best[:, 1]
    out = np.float32([best[s.argmin()], best[d.argmax()], best[s.argmax()], best[d.argmin()]]) / k
    return out if len({tuple(p) for p in out.tolist()}) == 4 else None


def flat(im):
    """(the page seen from above, how to get there from the photo)"""
    import cv2, numpy as np

    q = corners(im)
    if q is None:
        return im, np.eye(3)
    far = lambda a, b: float(np.hypot(*(q[a] - q[b])))
    w, h = round(max(far(0, 1), far(3, 2))), round(max(far(0, 3), far(1, 2)))
    if min(w, h) < 200:
        return im, np.eye(3)
    m = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    return cv2.warpPerspective(
        im, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    ), m


def save(photo, to):
    """The page as a picture. One that can't be made straight is kept as it was photographed.
    Returns the way there from the photo, None when it isn't a picture."""
    import cv2

    im = cv2.imread(str(photo))
    if im is not None:
        im, m = flat(im)
    if im is None or not cv2.imwrite(str(to), im, [cv2.IMWRITE_JPEG_QUALITY, 92]):
        shutil.copyfile(photo, to)
        return None
    return m


def ink(im):
    """Where the pen or the print is: clearly darker than the paper around it, so not the pale lines
    of squared paper, and not shadows."""
    import cv2, numpy as np

    g = cv2.min(cv2.min(im[:, :, 0], im[:, :, 1]), im[:, :, 2]) if im.ndim == 3 else im
    n = max(31, im.shape[1] // 40 | 1)
    paper = cv2.medianBlur(cv2.dilate(g, np.ones((9, 9), np.uint8)), min(n, 101))
    gap = cv2.subtract(paper, g)
    return (gap > np.maximum(40, 0.42 * paper)).astype(np.uint8)


def around(im, box, dark=None):
    """A box from the model is only roughly right. It grows and shrinks to the pieces of ink that
    belong to the drawing."""
    import cv2, numpy as np

    H, W = im.shape[:2]
    dark = ink(im) if dark is None else dark
    x1, y1, x2, y2 = box
    r = max(3, W // 130)
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(dark, np.ones((r, r), np.uint8)))
    keep = []
    wide, tall = x2 - x1, y2 - y1
    for x, y, w, h, _ in st[1:n]:
        both = max(0, min(x2, x + w) - max(x1, x)) * max(0, min(y2, y + h) - max(y1, y))
        if w * h < (W * 0.006) ** 2 or not both:
            continue
        # a label that sticks out at the side
        beside = y1 < y + h / 2 < y2 and w < 0.6 * wide and h < 0.6 * tall
        if both >= 0.5 * w * h or both > 0.25 * wide * tall and w * h < 2.5 * wide * tall or beside:
            keep.append((x, y, x + w, y + h))
    end = max([k[2] for k in keep], default=0)
    for x, y, w, h, _ in sorted(st[1:n].tolist()):  # the rest of a label that was cut in two
        if (
            keep
            and end > x2
            and x2 <= x < end + W // 40
            and x + w < x2 + 0.5 * wide
            and y1 < y + h / 2 < y2
            and w * h >= (W * 0.006) ** 2
        ):
            keep.append((x, y, x + w, y + h))
            end = max(end, x + w)
    if not keep:
        return tuple(box)
    k = np.array(keep)
    p = W // 90
    out = [
        max(0, min(k[:, 0].min(), x2) - p),
        max(0, min(k[:, 1].min(), y2) - p),
        min(W, max(k[:, 2].max(), x1) + p),
        min(H, max(k[:, 3].max(), y1) + p),
    ]
    return tuple(int(v) for v in out)


def figures(im, texts):
    """Drawings on a printed page: larger pieces of ink where no text was found."""
    import cv2, numpy as np

    H, W = im.shape[:2]
    dark = ink(im)
    m = W // 50
    dark[:m] = dark[-m:] = 0
    dark[:, :m] = dark[:, -m:] = 0
    for x1, y1, x2, y2 in texts:
        p = W // 150
        dark[max(0, y1 - p) : y2 + p, max(0, x1 - p) : x2 + p] = 0
    r = W // 35
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(dark, np.ones((r, r), np.uint8)))
    return [
        (int(x), int(y), int(x + w), int(y + h))
        for x, y, w, h, a in sorted(st[1:n].tolist(), key=lambda s: s[1])
        if w > 0.1 * W and h > 0.045 * H and dark[y : y + h, x : x + w].sum() > 0.0004 * W * H
    ]


AT = "http://127.0.0.1:11434/api/"
EYES = ("qwen3.5", "qwen3-vl", "qwen2.5vl", "gemma4", "gemma3", "minicpm-v", "llama3.2-vision")


def call(what, body=None, wait=5):
    q = urllib.request.Request(
        AT + what, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"}
    )
    return json.load(urllib.request.urlopen(q, timeout=wait))


def reader():
    """The model on this laptop that can read pictures: the one named "reader" in the settings, else
    the largest that fits. None without one."""
    try:
        have = {m["name"]: m["size"] for m in call("tags")["models"]}
    except (OSError, ValueError, KeyError):
        return None
    for n in (
        [own.READER]
        if own.READER
        else sorted(
            (n for n in have if n.split("/")[-1].split(":")[0] in EYES and have[n] < 6e9),
            key=lambda n: -have[n],
        )
    ):
        try:
            if "vision" in call("show", {"model": n}).get("capabilities", ()):
                return n
        except (OSError, ValueError):
            pass


COPY = """Transcribe this photographed page of notes exactly, line by line, from top to bottom.
- Copy what is written, also short forms and signs such as w/, b/w, +ve, -ve, w.r.t., i.e., &, ∴, →. Never replace them with other words, and never fix or explain anything.
- Copy every number, digit by digit.
- Formulas in plain Unicode text.
- A drawing or graph is marked with a red sign such as [DRAWING 1]. Copy that sign on a line of its own, and leave out the labels inside the drawing.
Output only the transcription."""
FIND = 'Find every drawing, diagram and graph on this page (not the text, not a printed logo, not the rings). For each give the box around the whole drawing with its labels. Answer as JSON: [{"bbox_2d": [x1, y1, x2, y2], "label": "short name"}]. Answer [] if there is none.'
LOCK = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "grab-throw/lock"


def throwing():
    """Somebody is throwing right now: the camera needs the whole processor to follow the hand."""
    try:
        pid = int(LOCK.read_text() or 0)
        return pid != os.getpid() and b"throw.py" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return False


def aside(body, most=600):
    """Reading takes minutes and most of the processor. It stops at once when a throw begins, and
    starts this question again after it."""
    while True:
        while throwing():
            time.sleep(0.5)
        line, got = http.client.HTTPConnection("127.0.0.1", 11434, timeout=most), {}

        def read():
            try:
                line.request(
                    "POST", "/api/chat", json.dumps(body), {"Content-Type": "application/json"}
                )
                r = line.getresponse()
                said = r.read()
                if r.status != 200:
                    raise OSError(f"the reader said {r.status}")
                got["said"] = json.loads(said)
            except Exception as e:
                got["error"] = e

        t = threading.Thread(target=read, daemon=True)
        t.start()
        stopped = False
        while t.is_alive():
            t.join(0.15)
            if t.is_alive() and not stopped and throwing():
                stopped = True
                try:
                    # the reader notices and stops working
                    line.sock and line.sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        line.close()
        if "said" in got:
            return got["said"]
        if not stopped:
            raise got["error"]


def ask(model, im, side, words, most):
    import cv2

    k = min(1, side / max(im.shape[:2]))
    small = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    pic = base64.b64encode(cv2.imencode(".png", small)[1]).decode()
    return aside(
        {
            "model": model,
            "stream": False,
            "think": False,
            "keep_alive": "40s",
            "messages": [{"role": "user", "content": words, "images": [pic]}],
            "options": {
                "num_thread": max(2, (os.cpu_count() or 4) // 2),
                "temperature": 0,
                "presence_penalty": 0,
                "num_ctx": 8192,
                "num_predict": most,
            },
        }
    )["message"]["content"]


def boxes(said, W, H):
    """The model counts from 0 to 1000 across the page. Anything odd is left out."""
    try:
        found = json.loads(re.search(r"\[.*\]", said, re.S)[0])
    except (TypeError, ValueError):
        return []
    out = []
    for f in found if isinstance(found, list) else []:
        b = f.get("bbox_2d") if isinstance(f, dict) else None
        if not (
            isinstance(b, list) and len(b) == 4 and all(isinstance(v, (int, float)) for v in b)
        ):
            continue
        x1, y1, x2, y2 = (min(1000, max(0, v)) / 1000 * s for v, s in zip(b, (W, H, W, H)))
        if x2 - x1 > 0.04 * W and y2 - y1 > 0.02 * H and (x2 - x1) * (y2 - y1) < 0.7 * W * H:
            out.append((int(x1), int(y1), int(x2), int(y2)))
    return sorted(out, key=lambda b: b[1])[:12]


def tidy(said):
    """The lines of a reading. A model that got stuck and repeats itself is cut off."""
    out = []
    for l in re.sub(r"^```\w*|```$", "", said.strip(), flags=re.M).splitlines():
        l = l.strip()
        if re.match(
            r"The (image|page|photo)\w* (provided|shown|is|contains|does)\b.*(blank|empty|no visible|not contain)",
            l,
        ):
            continue
        if re.fullmatch(r"\W*\[?DRAWING ?\d*\]?\W*", l):
            continue
        if l and len(out) > 3 and out[-3:] == [l] * 3:
            break
        if l or out and out[-1]:
            out.append(l)
    while out and not out[-1]:
        out.pop()
    # an empty line after every line says nothing
    return [l for l in out if l] if out.count("") > 0.3 * len(out) else out


def gap(lines, at):
    """The place nearest to `at` where a new thought begins, so that a drawing doesn't split a
    sentence."""
    new = lambda i: (
        i in (0, len(lines))
        or not lines[i]
        or not lines[i - 1]
        or isinstance(lines[i], tuple)
        or isinstance(lines[i - 1], tuple)
        or re.match(r"[ivx]+[.)]|\d+[.)]|[^\w\s(\[{\"']|[A-Z]", lines[i])
    )
    return min((i for i in range(len(lines) + 1) if new(i)), key=lambda i: abs(i - at))


def read(im, model):
    """[text line or (box of a drawing)] from top to bottom, as the page has them."""
    import cv2, numpy as np

    H, W = im.shape[:2]
    dark = ink(im)
    draw = []
    for b in boxes(ask(model, im, 1300, FIND, 500), W, H):
        b = around(im, b, dark)
        if all(
            min(b[2], o[2]) - max(b[0], o[0]) < 0.5 * (b[2] - b[0])
            or min(b[3], o[3]) - max(b[1], o[1]) < 0.5 * (b[3] - b[1])
            for o in draw
        ):
            draw.append(b)
    marked = im.copy()
    text = dark.copy()
    text[:, : W // 12] = text[:, -W // 4 :] = 0  # not the rings, nor the next page
    for x1, y1, x2, y2 in draw:
        text[y1:y2, x1:x2] = 0
    if text.mean() < 0.0004:
        return list(draw)
    for n, (x1, y1, x2, y2) in enumerate(draw, 1):
        t, s = f"[DRAWING {n}]", W / 1500
        (w, h), _ = cv2.getTextSize(t, 2, s, 3)
        x, y = (x1 + x2 - w) // 2, (y1 + y2 + h) // 2
        cv2.rectangle(marked, (x - 14, y - h - 14), (x + w + 14, y + 16), (255, 255, 255), -1)
        cv2.putText(marked, t, (x, y), 2, s, (0, 0, 220), 3, cv2.LINE_AA)
    cuts = [0, H]
    # two halves show the letters larger. The cut goes through the emptiest line near the middle,
    # never through a drawing
    if H > 0.9 * W:
        busy = np.convolve(dark.sum(1).astype(float), np.ones(25) / 25, "same")
        for _, y1, _, y2 in draw:
            busy[y1:y2] += W
        a = int(H * 0.38)
        cuts = [0, a + int(busy[a : int(H * 0.62)].argmin()), H]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        # asked about an empty half, the model makes something up
        lines = (
            tidy(ask(model, marked[max(0, a - 10) : b + 10], 1900, COPY, 1100))
            if text[a:b].mean() > 0.0004
            else []
        )
        here = [d for d in draw if a <= (d[1] + d[3]) / 2 < b]
        # where the model puts the sign is a guess, the height on the page is not
        for d in reversed(here):
            at = round(((d[1] + d[3]) / 2 - a) / (b - a) * len(lines))
            lines.insert(gap(lines, at), d)
        out += lines + [""]
    return out[:-1]


def document(pages, to, note):
    """An ordinary document (.odt) to go on working with: the text, the drawings cut out of the
    photo, and after that the photo itself. pages: (what read() found, the page) for each of
    them."""
    import cv2

    pics, body = [], [f'<text:p text:style-name="Note">{escape(note)}</text:p>']

    def frame(pic, wide):
        h, w = pic.shape[:2]
        wide = min(wide, 23.5 * w / h)
        n = f"Pictures/{len(pics)}.jpg"
        pics.append((n, cv2.imencode(".jpg", pic, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()))
        return f'<draw:frame draw:name="p{len(pics)}" text:anchor-type="as-char" svg:width="{wide:.2f}cm" svg:height="{wide * h / w:.2f}cm"><draw:image xlink:href="{n}" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/></draw:frame>'

    for n, (parts, im) in enumerate(pages):
        if n:
            body.append(f'<text:p text:style-name="New">Page {n + 1}</text:p>')
        for p in parts:
            if isinstance(p, tuple):
                x1, y1, x2, y2 = p
                body.append(
                    f'<text:p text:style-name="Line">{frame(im[y1:y2, x1:x2], max(5, 17 * (x2 - x1) / im.shape[1]))}</text:p>'
                )
            else:
                body.append(
                    f'<text:p text:style-name="Line">{escape(re.sub(r"[^\t -\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", p))}</text:p>'
                )
    for parts, im in pages:
        if parts != [(0, 0, im.shape[1], im.shape[0])]:
            body.append(f'<text:p text:style-name="New">{frame(im, 17)}</text:p>')
    names = (
        " ".join(
            f'xmlns:{k}="urn:oasis:names:tc:opendocument:xmlns:{v}:1.0"'
            for k, v in (
                ("office", "office"),
                ("text", "text"),
                ("style", "style"),
                ("draw", "drawing"),
                ("svg", "svg-compatible"),
                ("fo", "xsl-fo-compatible"),
            )
        )
        + ' xmlns:xlink="http://www.w3.org/1999/xlink"'
    )
    look = (
        '<style:style style:name="Line" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.12cm"/><style:text-properties fo:font-size="12pt"/></style:style>'
        '<style:style style:name="Note" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.4cm"/><style:text-properties fo:font-size="9pt" fo:color="#777777"/></style:style><style:style style:name="New" style:family="paragraph"><style:paragraph-properties fo:break-before="page"/></style:style>'
    )
    kind = "application/vnd.oasis.opendocument.text"
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", kind, zipfile.ZIP_STORED)
        z.writestr(
            "content.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {names} office:version="1.2"><office:automatic-styles>{look}</office:automatic-styles><office:body><office:text>{"".join(body)}</office:text></office:body></office:document-content>',
        )
        z.writestr(
            "META-INF/manifest.xml",
            '<?xml version="1.0" encoding="UTF-8"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
            + "".join(
                f'<manifest:file-entry manifest:full-path="{p}" manifest:media-type="{t}"/>'
                for p, t in [("/", kind), ("content.xml", "text/xml")]
                + [(n, "image/jpeg") for n, _ in pics]
            )
            + "</manifest:manifest>",
        )
        for n, data in pics:
            z.writestr(n, data, zipfile.ZIP_STORED)


def printed(text, boxes, texts, f, shot, way):
    """The text the phone read, with the drawings between the paragraphs they stand between on the
    page. boxes: where each paragraph is, texts: all text on the page, in parts of the photo's width
    and height."""
    import cv2, numpy as np

    im = cv2.imread(str(f))
    H, W = im.shape[:2]
    h, w = cv2.imread(str(shot)).shape[:2]

    def there(b):
        p = cv2.perspectiveTransform(
            np.float32(
                [
                    [
                        [b[0] * w, b[1] * h],
                        [b[2] * w, b[1] * h],
                        [b[2] * w, b[3] * h],
                        [b[0] * w, b[3] * h],
                    ]
                ]
            ),
            way.astype(np.float32),
        )[0]
        (x1, y1), (x2, y2) = p.min(0), p.max(0)
        return int(max(0, x1)), int(max(0, y1)), int(min(W, x2)), int(min(H, y2))

    lines, found = text.split("\n\n"), figures(im, [there(b) for b in texts]) if texts else []
    places = [there(b) for b in boxes]
    parts = [x for l in lines for x in l.split("\n") + [""]]
    if len(places) == len(lines):
        parts = []
        left = list(found)
        for l, b in zip(lines, places):
            for d in [
                d
                for d in left
                if (d[1] + d[3]) / 2 < (b[1] + b[3]) / 2 and min(d[2], b[2]) > max(d[0], b[0])
            ]:
                parts.append(d)
                left.remove(d)
            parts += l.split("\n") + [""]
        found = left
    return parts + found, im


SURE = 0.72  # how sure the phone must be of its reading on average; below this it is handwriting
PRINT, HAND = (
    "Read by the phone. The photo of the page is at the end.",
    "Read from handwriting by this laptop. Check numbers and formulas against the photo at the end.",
)
TOOK = Path.home() / ".cache/grab-throw/reading"


def tell(text, *more):
    try:
        subprocess.Popen(
            ["notify-send", "-a", "Athena", *more, "Athena", text],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        print(text, flush=True)  # a desktop without notifications


def took(seconds):
    TOOK.parent.mkdir(parents=True, exist_ok=True)
    TOOK.write_text(str(round(seconds)))


def long():
    """How long a page will take, going by the last one. Without the graphics card, which another
    program may be using, it takes several times as long."""
    try:
        n = max(1, round(float(TOOK.read_text()) / 60))
    except (OSError, ValueError):
        return "a few minutes"
    return f"about {n} minute{'s' * (n > 1)}"


def handwriting(photo, to, model):
    """Runs by itself after the throw. The picture is already open; the document opens when it is
    ready."""
    import cv2

    tell(f"Reading the handwriting on this laptop. The document opens in {long()}.", "-e")
    t = time.time()
    try:
        im = cv2.imread(str(photo))
        parts = read(im, model)
        if not any(isinstance(p, str) and p for p in parts):
            return tell("No text could be read on this page. The picture is in Pictures/Athena.")
        document([(parts, im)], to, HAND)
    except Exception as e:
        print("not read", repr(e), flush=True)
        return tell("The handwriting could not be read. The picture is in Pictures/Athena.")
    took(time.time() - t)
    subprocess.Popen(["xdg-open", str(to)], start_new_session=True)


if __name__ == "__main__":
    handwriting(*sys.argv[1:4])
