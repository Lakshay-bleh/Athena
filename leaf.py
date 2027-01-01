"""Which page of a PDF the phone was showing. Its viewers rarely say it, but the picture of the
screen does, however far the page was zoomed or scrolled.
Drawing every page of a thick book takes too long. So the words on the screen are looked up in the
book's own text first, or, when nobody read them, how long the words of each line are; then only the
few pages that fit are drawn."""

import collections, re, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2, numpy as np

THICK = 40  # pages: fewer are all drawn in time
# pixels across a page; seconds; points that must lie right; how clearly it must beat the next page
WIDE, PATIENCE, SURE, AHEAD = (
    600,
    6,
    14,
    1.35,
)


def points(im, most):
    return cv2.SIFT_create(nfeatures=most, contrastThreshold=0.02).detectAndCompute(im, None)


def agree(seen, sheet, tall=1, high=1):
    """How many points of the screen lie on this page in one and the same size and place, not
    turned, and how much of the screen the page fills. tall, high: of the screen and the page."""
    (a, x), (b, y) = seen, sheet
    none = 0, 0
    if x is None or y is None or len(b) < 8:
        return none
    far = -2 * x @ y.T
    far += (x * x).sum(1)[:, None]
    far += (y * y).sum(1)
    two = np.argpartition(far, 1, axis=1)[:, :2]
    near = np.take_along_axis(far, two, 1)
    first = near.argmin(1)
    row = np.arange(len(x))
    # the same letter stands on a page many times, so the size has to fit as well: all of the page
    # has one
    good = near[row, first] < 0.72 * near[row, 1 - first]
    i, j = row[good], two[row, first][good]
    if len(i) < 6:
        return none
    size = np.log2(np.float32([b[k].size for k in j]) / np.float32([a[k].size for k in i]))
    mid = max(size, key=lambda s: (abs(size - s) < 0.3).sum())
    fit = abs(size - mid) < 0.3
    i, j = i[fit], j[fit]
    if len(i) < 6:
        return none
    to, ok = cv2.estimateAffinePartial2D(
        np.float32([a[k].pt for k in i]),
        np.float32([b[k].pt for k in j]),
        ransacReprojThreshold=4,
        maxIters=4000,
    )
    if to is None or not 0.15 < to[0, 0] < 4 or abs(to[1, 0]) > 0.05 * to[0, 0]:
        return none
    return len(set(j[ok.ravel() > 0].tolist())), (
        min(high, to[1, 2] + to[0, 0] * tall) - max(0, to[1, 2])
    ) / to[0, 0] / tall


def screen(shot):
    im = cv2.imread(str(shot), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return None
    h, w = im.shape
    im = im[int(h * 0.09) : int(h * 0.91)]  # without the bars of the phone and the viewer
    if w > 1080:
        im = cv2.resize(im, None, fx=1080 / w, fy=1080 / w, interpolation=cv2.INTER_AREA)
    return 255 - im if np.median(im) < 90 else im  # a viewer that shows pages dark


# pages that are drawn after a look at the text; how clearly a page must beat all that aren't beside
# it
FEW, CLEAR = (
    8,
    1.5,
)


def threes(text):
    w = re.findall(r"\w+", text.lower())
    return {tuple(w[i : i + 3]) for i in range(len(w) - 2)}


def by_words(pdf, text, wait):
    """{page: how many groups of three words it shares with the screen}, each group counting less
    the more pages have it. A misread letter spoils only three of them."""
    seen = threes(text or "")
    if len(seen) < 8:
        return {}
    book = subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, text=True, errors="replace", timeout=wait
    ).stdout.split("\f")
    on = [seen & threes(p) for p in book]
    many = collections.Counter(t for p in on for t in p)
    return {n: s for n, p in enumerate(on, 1) if (s := sum(1 / many[t] for t in p)) >= 1}


def surely(found, least=8):
    """The one page all of it speaks for, or 0. Beside it the next page may be on the screen as
    well."""
    if not found:
        return 0
    best = max(found, key=found.get)
    far = max((s for n, s in found.items() if abs(n - best) > 1), default=0)
    return best if found[best] >= least and found[best] > CLEAR * far else 0


def rows(boxes):
    """Words, as (left, top, right, bottom), put together into lines. Of each: where its words begin
    and end, in parts of its length."""
    out, line = {}, []

    def done():
        if len(line) > 4:
            line.sort()
            a, b = line[0][0], line[-1][2]
            if b > a:
                out.setdefault(len(line), []).append(
                    [(v - a) / (b - a) for w in line for v in (w[0], w[2])]
                )
        line.clear()

    for w in sorted(boxes, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        if line and (w[1] + w[3]) / 2 > line[-1][3] - 0.25 * (line[-1][3] - line[-1][1]):
            done()
        line.append(w)
    done()
    return out


def by_shape(pdf, im, wait):
    """{page: how many lines of the screen could be its own}, going by the lengths of the words.
    Works without reading a letter."""
    text = subprocess.run(
        ["pdftotext", "-bbox", str(pdf), "-"],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=wait,
    ).stdout
    book = collections.defaultdict(lambda: ([], []))
    for n, sheet in enumerate(text.split("<page ")[1:], 1):
        for k, lines in rows(
            [
                tuple(map(float, m))
                for m in re.findall(
                    r'xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)"', sheet
                )
            ]
        ).items():
            book[k][0].extend(lines)
            book[k][1].extend([n] * len(lines))
    book = {k: (np.float32(a), np.int32(b)) for k, (a, b) in book.items()}
    ink = cv2.adaptiveThreshold(im, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    found = collections.Counter()
    high = [
        h for _, _, _, h, a in cv2.connectedComponentsWithStats(ink)[2][1:] if 4 < h < 60 and a > 8
    ]
    if not high:
        return {}
    high = float(np.median(high))
    for gap in (0.25, 0.4):  # the space between two words, as a part of a letter's height
        wide = max(2, round(high * gap)) | 1
        blocks = cv2.connectedComponentsWithStats(
            cv2.dilate(ink, np.ones((3 if high > 6 else 1, wide), np.uint8))
        )[2][1:]
        votes = collections.Counter()
        for k, lines in rows(
            [
                (x + wide // 2, y, x + w - wide // 2, y + h)
                for x, y, w, h, _ in blocks
                if 0.6 * high < h < 4 * high and w > 0.4 * high
            ]
        ).items():
            if k not in book:
                continue
            for l in lines:
                far = np.abs(book[k][0] - np.float32(l)).max(1)
                near = set(book[k][1][far < 0.012].tolist())
                if 0 < len(near) < 6:
                    votes.update(dict.fromkeys(near, 1 / len(near)))
        for n, v in votes.items():
            found[n] = max(found[n], v)
    return dict(found)


def page(pdf, shot, patience=PATIENCE, text=""):
    """The number of the page, or 0 when that isn't certain. text: what somebody read on the screen
    already."""
    end = time.monotonic() + patience
    left = lambda: max(0.1, end - time.monotonic())
    try:
        found = by_words(pdf, text, left())
    except (OSError, ValueError, subprocess.SubprocessError):
        found = {}
    if n := surely(found):
        return n
    try:
        im = screen(shot)
        if im is None:
            return 0
        # small letters and, zoomed in, large ones
        seen = [
            (points(i, 900), len(i))
            for i in (im, cv2.resize(im, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))
        ]
        many = int(
            next(
                l.split()[1]
                for l in subprocess.run(
                    ["pdfinfo", str(pdf)],
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=3,
                ).stdout.splitlines()
                if l.startswith("Pages:")
            )
        )
        if many > THICK and not found:
            try:
                found = by_shape(pdf, im, left())
            except (OSError, ValueError, subprocess.SubprocessError, cv2.error):
                found = {}
            if n := surely(found, 6):
                return n  # six lines whose words are all just as long
        fits = (
            sorted(found, key=found.get, reverse=True)[:FEW]
            if many > THICK and max(found.values(), default=0) >= 2
            else []
        )

        def look(n):
            if time.monotonic() >= end:
                return None
            out = Path(d) / str(n)
            subprocess.run(
                [
                    "pdftoppm",
                    "-f",
                    str(n),
                    "-l",
                    str(n),
                    "-singlefile",
                    "-gray",
                    "-scale-to-x",
                    str(WIDE),
                    "-scale-to-y",
                    "-1",
                    str(pdf),
                    str(out),
                ],
                capture_output=True,
                timeout=left(),
            )
            f = out.with_suffix(".pgm")
            sheet = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
            f.unlink(missing_ok=True)
            return (
                max(
                    agree(s, p, tall, len(sheet)) for p in [points(sheet, 2200)] for s, tall in seen
                )
                if sheet is not None
                else (0, 0)
            )

        with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(6) as at:
            all = [(0, 0)] * many if fits else list(at.map(look, range(1, many + 1)))
            for n, x in zip(fits, at.map(look, fits)):
                all[n - 1] = x
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError, cv2.error):
        return 0
    # a thick book: not all of it was looked at, so only a page that fits beyond doubt counts
    if None in all:
        all = [x or (0, 0) for x in all]
        if max(all)[0] < 60:
            return 0
    if fits and max(all)[0] < 30:
        return 0  # it was compared with only a few others
    best = max(all)[0]
    near = [n for n, x in enumerate(all) if x[0] >= SURE and x[0] * AHEAD > best]
    # two pages share the screen while it is scrolled from one to the next, then the larger part
    # counts; twins far apart would be a guess
    return 1 + max(near, key=lambda n: all[n][1]) if near and max(near) - min(near) < 2 else 0
