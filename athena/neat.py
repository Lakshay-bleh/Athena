"""Neat versions of a photographed page of notes. Nothing here asks a model or the internet.

clean: your own writing on fresh paper, without the squares, shadows, rings and table.
cute:  the lines that were read are written again in a round hand, each where it stood. Everything
else on the
       page, such as drawings, formulas and words nobody was sure about, stays in your own hand. So
       nothing goes missing."""

import math, os, re, sys
from pathlib import Path

FONT = Path(__file__).with_name("phone-app") / "app/src/main/res/font/patrick_hand.ttf"
# blue, green, red
INK, HEAD, PAPER, DOT = (
    (107, 50, 38),
    (46, 87, 228),
    (247, 253, 255),
    (238, 222, 213),
)


def pen(im):
    """Where the pen wrote. A coloured pen is told from the grey world around it by its colour; a
    black one only by its darkness and place."""
    import cv2, numpy as np

    H, W = im.shape[:2]
    small = cv2.resize(im, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
    # wider than any drawing's lines are apart
    sheet = np.dstack(
        [
            cv2.medianBlur(cv2.dilate(small[:, :, i], np.ones((7, 7), np.uint8)), 25)
            for i in range(3)
        ]
    )
    sheet = np.maximum(cv2.resize(sheet, (W, H)), 1).astype(np.float32)
    part = cv2.GaussianBlur(im, (0, 0), W / 2800).astype(np.float32) / sheet  # 1 is bare paper
    dark = np.clip(1 - part.min(2), 0, 1)
    paper = sheet.min(2)
    wide = cv2.GaussianBlur(part, (0, 0), W / 1700)
    tint = wide[:, :, 0] - wide[:, :, 2]  # how much bluer than the paper

    middle = np.zeros((H, W), bool)
    middle[H // 6 : -H // 8, W // 6 : -W // 6] = True
    sure = (dark > 0.42) & middle
    colour = float(np.median(tint[sure])) if sure.sum() > 500 else 0.0
    coloured = abs(colour) > 0.1
    light = paper > 0.45 * np.median(paper[middle])  # on the sheet, not on the table beside it
    if coloured:
        tint *= np.sign(colour) / abs(colour)
        strong, weak = (dark > 0.36) & (tint > 0.4), (dark > 0.2) & (tint > 0.3)
        black = (dark > 0.5) & (tint < 0.2) | ~light
    else:
        strong, weak = dark > 0.42, dark > 0.3
        black = ~light

    n, lab, st, _ = cv2.connectedComponentsWithStats(
        (weak & light).astype(np.uint8), connectivity=8
    )
    x, y, w, h, a = (st[:, i] for i in range(5))
    dot = (W / 750) ** 2
    keep = (np.bincount(lab[strong], minlength=n) > 2 * dot) & (a > 3 * dot)
    # more than the edge of a dot
    black = cv2.morphologyEx(
        black.astype(np.uint8), cv2.MORPH_OPEN, np.ones((W // 280 | 1, W // 280 | 1), np.uint8)
    )
    beside = cv2.dilate(black, np.ones((W // 250 | 1, W // 250 | 1), np.uint8)) > 0
    # the shine on a ring, the shadow at the rim
    keep &= np.bincount(lab[beside], minlength=n) < 0.25 * a
    rim = (x < W * 0.006) | (x + w > W * 0.994) | (y < H * 0.004) | (y + h > H * 0.996)
    keep &= ~rim
    if coloured:  # a ring, a punched hole or print: as dark as ink, with hardly any of its colour
        mean = lambda v: np.bincount(lab.ravel(), v.ravel(), n) / np.maximum(a, 1)
        keep &= ~((mean(dark) > 0.62) & (mean(tint) < 0.55) & (a > 12 * dot))
    if not coloured:
        keep &= ~((w > 0.6 * W) & (h < 0.05 * H))  # the line printed at the top
    keep[0] = False
    out = keep[lab].astype(np.uint8)

    # small marks count when there is writing around them: a decimal point, a colon, the dots of a
    # "therefore"
    big = keep & (a > (W / 150) ** 2)
    k = W // 14 | 1
    crowd = cv2.blur(big[lab].astype(np.float32), (k, k))
    faint = (
        (dark > 0.22)
        & (tint > 0.06 if coloured else dark > 0.3)
        & light
        & ~beside
        & (cv2.dilate(out, np.ones((3, 3), np.uint8)) == 0)
    )
    n, spots, st, at = cv2.connectedComponentsWithStats(faint.astype(np.uint8), connectivity=8)
    x, y, w, h, a = (st[:, i] for i in range(5))
    dots = (
        (a > 2.5 * dot)
        & (np.bincount(spots[dark > 0.29], minlength=n) > 1.5 * dot)
        & (
            (np.bincount(spots[dark > 0.42], minlength=n) > dot)
            | (np.bincount(spots[tint > 0.2], minlength=n) > 1.5 * dot)
        )
        & (a < 60 * dot)
        & (np.maximum(w, h) < 2.5 * np.minimum(w, h))
        & (a > 0.45 * w * h)
        & (crowd[at[:, 1].astype(int), at[:, 0].astype(int)] > 0.005)
    )
    dots[0] = False
    out |= dots[spots].astype(np.uint8)

    # dust: specks far from any writing
    n, lab, st, at = cv2.connectedComponentsWithStats(out, connectivity=8)
    alone = (st[:, 4] <= (W / 150) ** 2) & (
        crowd[at[:, 1].astype(int), at[:, 0].astype(int)] < 0.004
    )
    alone[0] = True
    out = (~alone[lab]).astype(np.uint8)
    # half as dark as the middle of the stroke is its edge, so pale and heavy strokes both keep
    # their width
    peak = cv2.dilate(
        dark, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (W // 200 | 1, W // 200 | 1))
    )
    much = np.clip((dark / np.maximum(peak, 0.2) - 0.42) / 0.28, 0, 1)
    return out, much * cv2.dilate(out, np.ones((3, 3), np.uint8))


def draw(much, ink=INK, sheet=None):
    """Ink on fresh paper. much: how much of it, from 0 to 1."""
    import cv2, numpy as np

    H, W = much.shape
    a = cv2.GaussianBlur(much.astype(np.float32), (0, 0), W / 3200)
    a = (np.clip((a - 0.2) / 0.6, 0, 1) * 0.97)[:, :, None]
    sheet = np.full((H, W, 3), PAPER, np.uint8) if sheet is None else sheet
    return (sheet * (1 - a) + np.array(ink, np.float32) * a).astype(np.uint8)


def clean(im):
    return draw(pen(im)[1])


def seam(ink, middle):
    """The way through a piece of writing, from left to right, that crosses the least ink: for each
    column its height."""
    import numpy as np

    h, w = ink.shape
    cost = ink * 12.0 + np.abs(np.arange(h) - middle)[:, None] / h * 3
    cost[: max(1, h // 5)] += 99
    cost[-max(1, h // 5) :] += 99
    back = np.zeros((h, w), np.int8)
    for x in range(1, w):
        p = np.pad(cost[:, x - 1], 1, constant_values=1e9)
        three = np.stack([p[:-2] + 0.4, p[1:-1], p[2:] + 0.4])
        back[:, x] = three.argmin(0) - 1
        cost[:, x] += three.min(0)
    y = [int(cost[:, -1].argmin())]
    for x in range(w - 1, 0, -1):
        y.append(y[-1] + int(back[y[-1], x]))
    return np.array(y[::-1])


def words(mask):
    """Each word as (x1, y1, x2, y2, number, height of its middle), the page with these numbers on
    it, and the lines drawn under words."""
    import cv2, numpy as np

    H, W = mask.shape
    # the bar of a t is shorter
    flat = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, W // 55), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(
        cv2.dilate(flat, np.ones((5, W // 55), np.uint8)), connectivity=8
    )
    much = np.bincount(lab.ravel(), flat.ravel(), n)
    long = [
        i
        for i in range(1, n)
        if st[i][2] > W * 0.055
        and st[i][3] < W * 0.008 + 0.07 * st[i][2]
        and much[i] > 2.2 * st[i][2]
    ]

    # under a line that was drawn below words is paper; through the middle of a word there is more
    # ink
    def bare(
        i,
    ):
        x, y, w, h = st[i][:4]
        part = (lab[y : y + h, x : x + w] == i) & (flat[y : y + h, x : x + w] > 0)
        cols = np.where(part.any(0))[0]
        low = y + h - 1 - part[::-1, cols].argmax(0)
        return (
            np.mean([mask[b + 3 : b + 3 + W // 170, x + c].any() for b, c in zip(low, cols)]) < 0.3
        )

    line = np.isin(lab, [i for i in long if bare(i)]) & (flat > 0)
    text = mask * ~line

    side = max(5, W // 95)
    apart, cuts = text.copy(), np.zeros((H, W), np.uint8)
    for turn in range(3):
        n, blob, st, _ = cv2.connectedComponentsWithStats(
            cv2.dilate(apart, np.ones((3, side), np.uint8)) & (1 - cuts), connectivity=4
        )
        some = sorted(
            (s[3], s[2]) for s in st[1:].tolist() if s[2] > W * 0.025 and s[3] < W / 15
        ) or [(W // 45, 1)]
        half = np.cumsum([w for _, w in some])
        # long words have an f or a g in them, short ones often don't
        tall = float(some[int(np.searchsorted(half, half[-1] / 2))][0])
        high = [i for i in range(1, n) if st[i][3] > 1.45 * tall and st[i][2] > 0.5 * tall]
        if not high or turn == 2:
            break
        for i in high:  # words of two lines that touch
            x, y, w, h, _ = st[i]
            here = (blob[y : y + h, x : x + w] == i) & (apart[y : y + h, x : x + w] > 0)
            count = max(2, round(h / (1.3 * tall)))
            cut = seam(here.astype(float), h / count if count > 2 else h / 2)
            if here[cut, np.arange(w)].mean() > (0.13 if h < 2.4 * tall else 0.2):
                continue  # through a word, not between two lines
            for k in (-1, 0, 1, 2):
                cuts[np.clip(y + cut + k, 0, H - 1), np.arange(x, x + w)] = 1
        apart &= 1 - cuts

    blob = blob * (apart > 0)
    lost = (text > 0) & (blob == 0)  # what lay on a cut goes to the piece next to it
    blob = np.where(
        lost, cv2.dilate(blob.astype(np.float32), np.ones((9, 5), np.uint8)), blob
    ).astype(np.int32) * (text > 0)
    out = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        ys, xs = np.where(blob[y : y + h, x : x + w] == i)
        if len(xs) > 7:
            out.append(
                (
                    int(x + xs.min()),
                    int(y + ys.min()),
                    int(x + xs.max()),
                    int(y + ys.max()),
                    i,
                    float(y + np.median(ys)),
                )
            )
    under = [
        tuple(int(v) for v in st_)
        for st_ in cv2.connectedComponentsWithStats(
            cv2.dilate(line.astype(np.uint8), np.ones((5, W // 60), np.uint8))
        )[2][1:, :4]
    ]
    return out, blob, under, line


def rows(found, W):
    """Words that stand on one line, from left to right. A wide gap starts another one: two columns
    are two lines."""
    import numpy as np

    tall = float(np.median([w[3] - w[1] for w in found if w[2] - w[0] > W * 0.02] or [W / 50]))
    out = []
    for w in sorted(found):
        best, far = None, 1.0
        for r in out:
            l = next((q for q in reversed(r) if q[2] - q[0] > tall * 0.6), r[-1])  # not a dot
            off = abs(w[5] - l[5]) / tall
            if -tall < w[0] - r[-1][2] < W * 0.06 and off < min(far, 0.62):
                best, far = r, off
        if best is None:
            out.append([w])
        else:
            best.append(w)
    out.sort(key=lambda r: r[0][0])
    k = 0
    while k < len(out):  # pieces of one row
        r = out[k]
        n = next(
            (
                q
                for q in out[k + 1 :]
                if -0.3 * tall < q[0][0] - r[-1][2] < W * 0.06
                and abs(q[0][5] - r[-1][5]) < 0.5 * tall
                and max(q[0][2] - q[0][0], r[-1][2] - r[-1][0]) > 0.5 * tall
            ),
            None,
        )
        if n:
            r += n
            out.remove(n)
        else:
            k += 1
    return sorted(out, key=lambda r: (np.median([w[5] for w in r]), r[0][0])), tall


def alike(text, row, wide):
    """How badly the words of a read line fit the words of a row, from 0, and how large the writing
    is. Word by word: a long word needs a long piece of ink.
    Two words may touch in the ink, and one may have a gap in it."""
    said = [max(20, wide(w)) for w in text.split()]
    ink = [(w[2] - w[0], w[0], w[2]) for w in row]
    n, m = len(said), len(ink)
    if not n or not m or not max(n, m) < 2.5 * min(n, m) + 2:
        return 9.0, 1.0
    space = wide(" ")
    size = (ink[-1][2] - ink[0][1]) / wide(text)
    many = lambda a, k: sum(said[a : a + k]) + space * (k - 1)
    far = lambda a, b: abs(math.log((b + 6) / (a * size + 6))) * a * size  # weighed by its length
    best = {(0, 0): 0.0}
    for i in range(n + 1):
        for j in range(m + 1):
            if not i and not j:
                continue
            ways = []
            for a, b, more in ((1, 1, 0), (2, 1, 5), (3, 1, 12), (1, 2, 5), (1, 3, 12), (2, 2, 12)):
                if i >= a and j >= b and (i - a, j - b) in best:
                    ways.append(
                        best[i - a, j - b]
                        + far(many(i - a, a), ink[j - 1][2] - ink[j - b][1])
                        + more
                    )
            if j and (i, j - 1) in best:
                ways.append(best[i, j - 1] + ink[j - 1][0] + 4)  # ink that wasn't read
            if i and (i - 1, j) in best:
                ways.append(best[i - 1, j] + said[i - 1] * size + 4)
            if ways:
                best[i, j] = min(ways)
    return best[n, m] / (sum(said) * size), size


LINES = """Each row of this picture is one line of handwritten notes, with its number in red in front of it.
Copy every row exactly, as `number: text`. Copy short forms such as +ve, -ve, i.e., signs such as &, ∴, →, small letters below a line such as xᵢ, and every digit. Never fix or explain anything.
Write `number: ?` for a row that is a drawing, a formula or not readable.
Output only these rows."""


def strips(much, blob, lined, tall, side=1500, most=14):
    """The rows cut out, one below the other with their numbers, on as many sheets as it takes. The
    reader can't mix them up this way."""
    import cv2, numpy as np

    k, high = min(1.0, (side - 110) / max(r[-1][2] - r[0][0] + 20 for r in lined)), int(3 * tall)
    sheets = []
    for first in range(0, len(lined), most):
        some = lined[first : first + most]
        sheet = np.full((int(high * k) * len(some) + 20, side, 3), 255, np.uint8)
        for n, r in enumerate(some):
            x1, x2 = max(0, r[0][0] - 10), min(much.shape[1], max(w[2] for w in r) + 10)
            strip = np.zeros((high, x2 - x1), np.float32)
            for w in r:  # each word on the same height, also when the line climbed
                a, b = w[1], w[3] + 1
                to = int(high / 2 + a - w[5])
                lo, hi = max(0, -to), min(b - a, high - to)
                if hi <= lo:
                    continue
                piece = much[a + lo : a + hi, w[0] : w[2] + 1] * (
                    blob[a + lo : a + hi, w[0] : w[2] + 1] == w[4]
                )
                strip[to + lo : to + hi, w[0] - x1 : w[2] + 1 - x1] = np.maximum(
                    strip[to + lo : to + hi, w[0] - x1 : w[2] + 1 - x1], piece
                )
            small = cv2.resize(strip, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            y = 10 + n * int(high * k)
            part = sheet[y : y + small.shape[0], 100 : 100 + small.shape[1]]
            part[:] = (
                255
                - (255 - np.array(INK))
                * np.clip(small[: part.shape[0], : part.shape[1], None] * 1.2, 0, 1)
            ).astype(np.uint8)
            cv2.putText(
                sheet,
                str(first + n + 1),
                (6, y + int(high * k * 0.58)),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.1,
                (0, 0, 220),
                3,
                cv2.LINE_AA,
            )
        sheets.append(sheet)
    return sheets


def layout(im):
    """Where the words are on a page: what write_again needs."""
    mask, much = pen(im)
    found, blob, under, line = words(mask)
    lined, tall = rows(found, im.shape[1])

    def text(r):  # rows of words, neither dots nor the large pieces of a drawing
        wide = [w for w in r if w[2] - w[0] > 0.6 * tall]
        return (
            sum(w[2] - w[0] for w in r if w[3] - w[1] > 0.4 * tall) > 1.6 * tall
            and sum(w[3] - w[1] > 2.1 * tall for w in wide) <= len(wide) / 4
            and max(w[3] - w[1] for w in r) < 3 * tall
        )

    return {
        "much": much,
        "found": found,
        "blob": blob,
        "under": under,
        "line": line,
        "rows": [r for r in lined if text(r)],
        "tall": tall,
    }


def read(im, ask):
    """{number of the row: its text}. ask(picture, words) is the reader on this laptop."""
    a = layout(im)
    if not a["rows"]:
        return {}
    out = {}
    for sheet in strips(a["much"], a["blob"], a["rows"], a["tall"]):
        for l in ask(sheet, LINES).splitlines():
            m = re.match(r"\s*(\d+)\s*[:.)]\s*(.*\S)", l)
            if m and 0 < int(m[1]) <= len(a["rows"]) and m[2] != "?":
                out.setdefault(int(m[1]) - 1, m[2].strip("`"))
    return out


def known():
    """Ordinary English words, where the system has a list of them."""
    if not hasattr(known, "words"):
        try:
            known.words = {
                w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8")
            }
        except OSError:
            known.words = set()
    return known.words


def sound(line):
    """Mostly real words. A misread short line would otherwise turn into nonsense; a long one may
    have some names in it."""
    said = [w for w in re.findall(r"[a-z]{3,}", line.lower())]
    return (
        not known()
        or not said
        or sum(w in known() for w in said) >= (0.99 if len(said) < 3 else 0.6) * len(said)
    )


def plain(line):
    """Words, not a formula: only those are written again, a formula stays as it was drawn."""
    letters = sum(c.isalpha() and c.isascii() for c in line)
    odd = len(re.findall(r"[=^_\\∂∑∏∇σηΣΠ√∫≈≤≥|{}\[\]↑↓○→]", line))
    return (
        re.search(r"[A-Za-z]{3}", line)
        and letters > 0.6 * len(line.replace(" ", ""))
        and odd <= len(line) / 40
    )


def cute(im, read):
    """The page with its read lines in a round hand. Returns (picture, how much of the text could be
    written again)."""
    import cv2, numpy as np
    from PIL import Image, ImageDraw, ImageFont

    H, W = im.shape[:2]
    a = layout(im)
    much, found, blob, under, line, lined, tall = (
        a[k] for k in ("much", "found", "blob", "under", "line", "rows", "tall")
    )
    hand = ImageFont.truetype(str(FONT), 100)
    fit = {j: alike(t, lined[j], hand.getlength) for j, t in read.items() if j < len(lined)}
    good = [scale for j, (off, scale) in fit.items() if off < 0.3 and len(read[j].split()) > 3]
    size = float(np.median(good)) if good else 0.75
    sure = {
        j: j
        for j, (off, scale) in fit.items()
        if off < 0.42 and 0.66 < scale / size < 1.5 and plain(read[j]) and sound(read[j])
    }
    lines = read

    gone = np.zeros(int(blob.max()) + 1, bool)
    write, heads, rest = (
        [],
        [],
        [w for w in found if w[3] - w[1] < 0.62 * tall or w[2] - w[0] < 0.5 * tall],
    )
    for i, j in sure.items():
        r = lined[j]
        for w in r:
            gone[w[4]] = True
        x1, x2, y = (
            r[0][0],
            max(w[2] for w in r),
            float(np.median([w[5] for w in r if w[2] - w[0] > tall] or [r[0][5]])),
        )
        level = lambda x: min(r, key=lambda w: abs((w[0] + w[2]) / 2 - x))[5]  # a line may climb
        for w in rest:  # dots and tails that belong to it
            x = (w[0] + w[2]) / 2
            if (
                x1 - 0.3 * tall < x < x2 + 0.3 * tall
                and -0.85 * tall
                < w[5] - level(x)
                < (1.15 if w[3] - w[1] < 0.5 * tall and w[2] - w[0] < tall else 0.85) * tall
                and not any(w in lined[k] and k != j for k in sure.values())
            ):
                gone[w[4]] = True
        below = [
            u
            for u in under
            if u[0] < x2
            and u[0] + u[2] > x1
            and -0.6 * tall < u[1] + u[3] / 2 - level(u[0] + u[2] / 2) < 1.4 * tall
        ]
        head = sum(
            u[2] for u in below if u[1] + u[3] / 2 > level(u[0] + u[2] / 2) + 0.2 * tall
        ) > 0.5 * (x2 - x1)
        write.append((lines[i], x1, x2, y, head))
        heads += below
    keep = 1 - gone[blob].astype(np.float32)
    for x, y, w, h in heads:
        keep[y : y + h, x : x + w][line[y : y + h, x : x + w]] = 0

    sheet = np.full((H, W, 3), PAPER, np.uint8)
    step = max(24, W // 36)
    for y in range(step, H, step):
        for x in range(step, W, step):
            cv2.circle(sheet, (x, y), max(1, W // 900), DOT, -1, cv2.LINE_AA)
    sheet = draw(much * cv2.erode(keep, np.ones((5, 5), np.uint8)) if write else much, sheet=sheet)

    page = Image.fromarray(sheet[:, :, ::-1])
    pen_ = ImageDraw.Draw(page)
    px = 100 * size * 1.02
    for text, x1, x2, y, head in write:
        ink = (HEAD if head else INK)[::-1]
        f = ImageFont.truetype(
            str(FONT), int(px * min(1.12, max(0.8, (x2 - x1) / size / hand.getlength(text))))
        )
        base = y + f.getlength("x") * 0.42
        letters(pen_, x1, base, text, f, ink)
        if head:
            wave(pen_, x1, x1 + f.getlength(text), base + px * 0.17, ink, max(3, W // 420))
    return np.array(page)[:, :, ::-1].copy(), len(sure) / max(1, len(lines))


def letters(on, x, base, text, font, ink):
    """Signs the round hand doesn't have come from an ordinary font."""
    from PIL import ImageFont

    other = None
    for run in re.findall(r"[\x20-\x7e\u2018-\u201d•–—…]+|[^\x20-\x7e\u2018-\u201d•–—…]+", text):
        f = font
        if ord(run[0]) > 126 and run[0] not in "‘’“”•–—…":
            try:
                other = other or ImageFont.truetype("DejaVuSans.ttf", int(font.size * 0.72))
            except OSError:
                pass
            f = other or font
        on.text((x, base), run, font=f, fill=ink, anchor="ls")
        x += f.getlength(run)


def wave(on, x1, x2, y, ink, thick):
    """The line under a heading, drawn with a light hand."""
    n = max(8, int((x2 - x1) / 12))
    on.line(
        [(x1 + (x2 - x1) * i / n, y + math.sin(i * 0.9) * thick * 0.55) for i in range(n + 1)],
        fill=ink,
        width=thick,
        joint="curve",
    )
