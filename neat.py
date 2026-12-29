"""Neat versions of a photographed page of notes. Nothing here asks a model or the internet.

clean: your own writing on fresh paper, without the squares, shadows, rings and table.
cute:  the lines that were read are written again in a round hand, each where it stood. Everything else on the
       page, such as drawings, formulas and words nobody was sure about, stays in your own hand. So nothing goes missing."""
import math, os, re, sys
from pathlib import Path

FONT = Path(__file__).with_name("phone-app") / "app/src/main/res/font/patrick_hand.ttf"
INK, HEAD, PAPER, DOT = (107, 50, 38), (46, 87, 228), (247, 253, 255), (238, 222, 213)   # blue, green, red


def pen(im):
    """Where the pen wrote. A coloured pen is told from the grey world around it by its colour; a black one only by its darkness and place."""
    import cv2, numpy as np
    H, W = im.shape[:2]
    small = cv2.resize(im, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
    sheet = np.dstack([cv2.medianBlur(cv2.dilate(small[:, :, i], np.ones((7, 7), np.uint8)), 25) for i in range(3)])   # wider than any drawing's lines are apart
    sheet = np.maximum(cv2.resize(sheet, (W, H)), 1).astype(np.float32)
    part = cv2.GaussianBlur(im, (0, 0), W / 2800).astype(np.float32) / sheet   # 1 is bare paper
    dark = np.clip(1 - part.min(2), 0, 1)
    paper = sheet.min(2)
    wide = cv2.GaussianBlur(part, (0, 0), W / 1700)
    tint = wide[:, :, 0] - wide[:, :, 2]   # how much bluer than the paper

    middle = np.zeros((H, W), bool)
    middle[H // 6:-H // 8, W // 6:-W // 6] = True
    sure = (dark > .42) & middle
    colour = float(np.median(tint[sure])) if sure.sum() > 500 else 0.
    coloured = abs(colour) > .1
    light = paper > .45 * np.median(paper[middle])   # on the sheet, not on the table beside it
    if coloured:
        tint *= np.sign(colour) / abs(colour)
        strong, weak = (dark > .36) & (tint > .4), (dark > .2) & (tint > .3)
        black = (dark > .5) & (tint < .2) | ~light
    else:
        strong, weak = dark > .42, dark > .3
        black = ~light

    n, lab, st, _ = cv2.connectedComponentsWithStats((weak & light).astype(np.uint8), connectivity=8)
    x, y, w, h, a = (st[:, i] for i in range(5))
    dot = (W / 750) ** 2
    keep = (np.bincount(lab[strong], minlength=n) > 2 * dot) & (a > 3 * dot)
    black = cv2.morphologyEx(black.astype(np.uint8), cv2.MORPH_OPEN, np.ones((W // 280 | 1, W // 280 | 1), np.uint8))   # more than the edge of a dot
    beside = cv2.dilate(black, np.ones((W // 250 | 1, W // 250 | 1), np.uint8)) > 0
    keep &= np.bincount(lab[beside], minlength=n) < .25 * a   # the shine on a ring, the shadow at the rim
    rim = (x < W * .006) | (x + w > W * .994) | (y < H * .004) | (y + h > H * .996)
    keep &= ~rim
    if coloured:   # a ring, a punched hole or print: as dark as ink, with hardly any of its colour
        mean = lambda v: np.bincount(lab.ravel(), v.ravel(), n) / np.maximum(a, 1)
        keep &= ~((mean(dark) > .62) & (mean(tint) < .55) & (a > 12 * dot))
    if not coloured: keep &= ~((w > .6 * W) & (h < .05 * H))   # the line printed at the top
    keep[0] = False
    out = keep[lab].astype(np.uint8)

    # small marks count when there is writing around them: a decimal point, a colon, the dots of a "therefore"
    big = keep & (a > (W / 150) ** 2)
    k = W // 14 | 1
    crowd = cv2.blur(big[lab].astype(np.float32), (k, k))
    faint = (dark > .22) & (tint > .06 if coloured else dark > .3) & light & ~beside & (cv2.dilate(out, np.ones((3, 3), np.uint8)) == 0)
    n, spots, st, at = cv2.connectedComponentsWithStats(faint.astype(np.uint8), connectivity=8)
    x, y, w, h, a = (st[:, i] for i in range(5))
    dots = (a > 2.5 * dot) & (np.bincount(spots[dark > .29], minlength=n) > 1.5 * dot) & ((np.bincount(spots[dark > .42], minlength=n) > dot) | (np.bincount(spots[tint > .2], minlength=n) > 1.5 * dot)) & (a < 60 * dot) & (np.maximum(w, h) < 2.5 * np.minimum(w, h)) & (a > .45 * w * h) & (crowd[at[:, 1].astype(int), at[:, 0].astype(int)] > .005)
    dots[0] = False
    out |= dots[spots].astype(np.uint8)

    n, lab, st, at = cv2.connectedComponentsWithStats(out, connectivity=8)   # dust: specks far from any writing
    alone = (st[:, 4] <= (W / 150) ** 2) & (crowd[at[:, 1].astype(int), at[:, 0].astype(int)] < .004)
    alone[0] = True
    out = (~alone[lab]).astype(np.uint8)
    # half as dark as the middle of the stroke is its edge, so pale and heavy strokes both keep their width
    peak = cv2.dilate(dark, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (W // 200 | 1, W // 200 | 1)))
    much = np.clip((dark / np.maximum(peak, .2) - .42) / .28, 0, 1)
    return out, much * cv2.dilate(out, np.ones((3, 3), np.uint8))


def draw(much, ink=INK, sheet=None):
    """Ink on fresh paper. much: how much of it, from 0 to 1."""
    import cv2, numpy as np
    H, W = much.shape
    a = cv2.GaussianBlur(much.astype(np.float32), (0, 0), W / 3200)
    a = (np.clip((a - .2) / .6, 0, 1) * .97)[:, :, None]
    sheet = np.full((H, W, 3), PAPER, np.uint8) if sheet is None else sheet
    return (sheet * (1 - a) + np.array(ink, np.float32) * a).astype(np.uint8)


def clean(im):
    return draw(pen(im)[1])


def seam(ink, middle):
    """The way through a piece of writing, from left to right, that crosses the least ink: for each column its height."""
    import numpy as np
    h, w = ink.shape
    cost = ink * 12. + np.abs(np.arange(h) - middle)[:, None] / h * 3
    cost[:max(1, h // 5)] += 99
    cost[-max(1, h // 5):] += 99
    back = np.zeros((h, w), np.int8)
    for x in range(1, w):
        p = np.pad(cost[:, x - 1], 1, constant_values=1e9)
        three = np.stack([p[:-2] + .4, p[1:-1], p[2:] + .4])
        back[:, x] = three.argmin(0) - 1
        cost[:, x] += three.min(0)
    y = [int(cost[:, -1].argmin())]
    for x in range(w - 1, 0, -1): y.append(y[-1] + int(back[y[-1], x]))
    return np.array(y[::-1])


def words(mask):
    """Each word as (x1, y1, x2, y2, number, height of its middle), the page with these numbers on it, and the lines drawn under words."""
    import cv2, numpy as np
    H, W = mask.shape
    flat = cv2.morphologyEx(cv2.dilate(mask, np.ones((3, 1), np.uint8)), cv2.MORPH_OPEN, np.ones((1, W // 40), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(flat, np.ones((3, W // 90), np.uint8)), connectivity=8)
    long = [i for i in range(1, n) if st[i][2] > W * .035 and st[i][3] < max(W * .012, .12 * st[i][2])]
    line = np.isin(lab, long) & (flat > 0) & (mask > 0)
    text = mask * ~line

    side = max(5, W // 95)
    apart, cuts = text.copy(), np.zeros((H, W), np.uint8)
    for turn in range(3):
        n, blob, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(apart, np.ones((3, side), np.uint8)) & (1 - cuts), connectivity=4)
        tall = float(np.median([s[3] for s in st[1:] if s[2] > W * .025] or [W / 45]))
        high = [i for i in range(1, n) if st[i][3] > 1.5 * tall and st[i][2] > .5 * tall]
        if not high or turn == 2: break
        for i in high:   # words of two lines that touch
            x, y, w, h, _ = st[i]
            here = (blob[y:y + h, x:x + w] == i) & (apart[y:y + h, x:x + w] > 0)
            count = max(2, round(h / (1.05 * tall)))
            cut = seam(here.astype(float), h / count if count > 2 else h / 2)
            for k in (-1, 0, 1, 2): cuts[np.clip(y + cut + k, 0, H - 1), np.arange(x, x + w)] = 1
        apart &= 1 - cuts

    blob = blob * (apart > 0)
    lost = (text > 0) & (blob == 0)   # what lay on a cut goes to the piece next to it
    blob = np.where(lost, cv2.dilate(blob.astype(np.float32), np.ones((9, 5), np.uint8)), blob).astype(np.int32) * (text > 0)
    out = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        ys, xs = np.where(blob[y:y + h, x:x + w] == i)
        if len(xs) > 7: out.append((int(x + xs.min()), int(y + ys.min()), int(x + xs.max()), int(y + ys.max()), i, float(y + np.median(ys))))
    under = [tuple(int(v) for v in st_) for st_ in cv2.connectedComponentsWithStats(cv2.dilate(line.astype(np.uint8), np.ones((5, W // 60), np.uint8)))[2][1:, :4]]
    return out, blob, under, line


def rows(found, W):
    """Words that stand on one line, from left to right. A wide gap starts another one: two columns are two lines."""
    import numpy as np
    tall = float(np.median([w[3] - w[1] for w in found if w[2] - w[0] > W * .02] or [W / 50]))
    out = []
    for w in sorted(found):
        best, far = None, 1.
        for r in out:
            l = next((q for q in reversed(r) if q[2] - q[0] > tall * .6), r[-1])   # not a dot
            off = abs(w[5] - l[5]) / tall
            if -tall < w[0] - r[-1][2] < W * .06 and off < min(far, .62): best, far = r, off
        if best is None: out.append([w])
        else: best.append(w)
    return sorted(out, key=lambda r: (np.median([w[5] for w in r]), r[0][0])), tall


def alike(text, row, wide):
    """How badly the words of a read line fit the words of a row, from 0, and how large the writing is. Word by word: a long word needs a long piece of ink.
    Two words may touch in the ink, and one may have a gap in it."""
    said = [max(20, wide(w)) for w in text.split()]
    ink = [(w[2] - w[0], w[0], w[2]) for w in row]
    n, m = len(said), len(ink)
    if not n or not m or not max(n, m) < 2.5 * min(n, m) + 2: return 9., 1.
    space = wide(" ")
    size = (ink[-1][2] - ink[0][1]) / wide(text)
    many = lambda a, k: sum(said[a:a + k]) + space * (k - 1)
    far = lambda a, b: abs(math.log((b + 6) / (a * size + 6))) * a * size   # weighed by its length
    best = {(0, 0): 0.}
    for i in range(n + 1):
        for j in range(m + 1):
            if not i and not j: continue
            ways = []
            for a, b, more in ((1, 1, 0), (2, 1, 5), (3, 1, 12), (1, 2, 5), (1, 3, 12), (2, 2, 12)):
                if i >= a and j >= b and (i - a, j - b) in best: ways.append(best[i - a, j - b] + far(many(i - a, a), ink[j - 1][2] - ink[j - b][1]) + more)
            if j and (i, j - 1) in best: ways.append(best[i, j - 1] + ink[j - 1][0] + 4)   # ink that wasn't read
            if i and (i - 1, j) in best: ways.append(best[i - 1, j] + said[i - 1] * size + 4)
            if ways: best[i, j] = min(ways)
    return best[n, m] / (sum(said) * size), size


def pairs(lines, found, wide):
    """{line: row}: both go down the page, so they are matched in order. A line without a good row stays without one."""
    import numpy as np
    n, m = len(lines), len(found)
    fit = [[alike(l, r, wide) for r in found] for l in lines]
    good = [f[j][1] for l, f in zip(lines, fit) for j in [min(range(m), key=lambda j: f[j][0])] if len(l.split()) > 3 and f[j][0] < .3]
    size = float(np.median(good)) if good else .5
    worth = np.zeros((n + 1, m + 1))
    way = {}
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            off, scale = fit[i - 1][j - 1]
            bad = off + .8 * abs(math.log(max(.05, scale / size)))
            use = worth[i - 1][j - 1] + (.55 - bad) * min(4, len(lines[i - 1].split()))
            worth[i][j], way[i, j] = max((worth[i - 1][j], 0), (worth[i][j - 1], 1), (use if bad < .55 else -1, 2))
    out, i, j = {}, n, m
    while i and j:
        if way[i, j] == 2: out[i - 1] = j - 1; i -= 1; j -= 1
        elif way[i, j] == 1: j -= 1
        else: i -= 1
    return out, fit, size


def certain(lines, found, wide, tall, inside):
    """Only the pairs to rely on. A long line proves itself by its words. A short one could stand in many places:
    it counts when the certain lines above and below leave just as many rows as there are lines. inside: rows in a drawing."""
    tied, fit, size = pairs(lines, found, wide)
    close = lambda i, j, off: fit[i][j][0] < off and .72 < fit[i][j][1] / size < 1.38
    out = {i: j for i, j in tied.items() if len(lines[i].split()) > 4 and len(lines[i]) > 20 and close(i, j, .25)}
    real = [j for j, r in enumerate(found) if j not in inside and sum(w[2] - w[0] for w in r) > 1.3 * tall]
    ends = [(-1, -1), *sorted(out.items()), (len(lines), len(found))]
    for (i1, j1), (i2, j2) in zip(ends, ends[1:]):
        some, there = list(range(i1 + 1, i2)), [j for j in real if j1 < j < j2]
        if len(some) == len(there): out.update({i: j for i, j in zip(some, there) if close(i, j, .42)})
        else:
            for i in some:   # else only one that fits just one row
                fits = [j for j in there if close(i, j, .3)]
                if len(fits) == 1 and tied.get(i) == fits[0] and len(lines[i]) > 9: out[i] = fits[0]
    return out, size


def plain(line):
    """Words, not a formula: only those are written again, a formula stays as it was drawn."""
    letters = sum(c.isalpha() and c.isascii() for c in line)
    odd = len(re.findall(r"[=^_\\∂∑∏∇σηΣΠ√∫≈≤≥|{}\[\]↑↓○→]", line))
    return re.search(r"[A-Za-z]{3}", line) and letters > .6 * len(line.replace(" ", "")) and odd <= len(line) / 40


def cute(im, parts):
    """The page with its read lines in a round hand. Returns (picture, how much of the text could be written again)."""
    import cv2, numpy as np
    from PIL import Image, ImageDraw, ImageFont
    H, W = im.shape[:2]
    mask, much = pen(im)
    boxes = [p for p in parts if not isinstance(p, str)]
    found, blob, under, line = words(mask)
    lines = [re.sub(r"\s+", " ", p).strip() for p in parts if isinstance(p, str) and p.strip() and "DRAWING" not in p]
    lined, tall = rows(found, W)
    hand = ImageFont.truetype(str(FONT), 100)
    middle = lambda r: ((r[0][0] + r[-1][2]) / 2, float(np.median([w[5] for w in r])))
    inside = {j for j, r in enumerate(lined) for x, y in [middle(r)] if any(b[0] < x < b[2] and b[1] < y < b[3] for b in boxes)}
    size, tied = 1, {}
    if lines and lined: tied, size = certain(lines, lined, hand.getlength, tall, inside)
    sure = {i: j for i, j in tied.items() if plain(lines[i])}

    gone = np.zeros(int(blob.max()) + 1, bool)
    write, heads, rest = [], [], [w for w in found if w[3] - w[1] < .62 * tall or w[2] - w[0] < .5 * tall]
    for i, j in sure.items():
        r = lined[j]
        for w in r: gone[w[4]] = True
        x1, x2, y = r[0][0], max(w[2] for w in r), float(np.median([w[5] for w in r if w[2] - w[0] > tall] or [r[0][5]]))
        level = lambda x: min(r, key=lambda w: abs((w[0] + w[2]) / 2 - x))[5]   # a line may climb
        for w in rest:   # dots and tails that belong to it
            x = (w[0] + w[2]) / 2
            if x1 - .3 * tall < x < x2 + .3 * tall and -.85 * tall < w[5] - level(x) < .85 * tall and not any(w in lined[k] and k != j for k in sure.values()): gone[w[4]] = True
        below = [u for u in under if u[0] < x2 and u[0] + u[2] > x1 and -.6 * tall < u[1] + u[3] / 2 - level(u[0] + u[2] / 2) < 1.4 * tall]
        head = sum(u[2] for u in below if u[1] + u[3] / 2 > level(u[0] + u[2] / 2) + .2 * tall) > .5 * (x2 - x1)
        write.append((lines[i], x1, x2, y, head))
        heads += below
    keep = 1 - gone[blob].astype(np.float32)
    for x, y, w, h in heads: keep[y:y + h, x:x + w][line[y:y + h, x:x + w]] = 0

    sheet = np.full((H, W, 3), PAPER, np.uint8)
    step = max(24, W // 36)
    for y in range(step, H, step):
        for x in range(step, W, step): cv2.circle(sheet, (x, y), max(1, W // 900), DOT, -1, cv2.LINE_AA)
    sheet = draw(much * cv2.erode(keep, np.ones((5, 5), np.uint8)) if write else much, sheet=sheet)

    page = Image.fromarray(sheet[:, :, ::-1])
    pen_ = ImageDraw.Draw(page)
    px = 100 * size * 1.02
    for text, x1, x2, y, head in write:
        ink = (HEAD if head else INK)[::-1]
        f = ImageFont.truetype(str(FONT), int(px * min(1.12, max(.8, (x2 - x1) / size / hand.getlength(text)))))
        base = y + f.getlength("x") * .42
        letters(pen_, x1, base, text, f, ink)
        if head: wave(pen_, x1, x1 + f.getlength(text), base + px * .17, ink, max(3, W // 420))
    return np.array(page)[:, :, ::-1].copy(), len(sure) / max(1, len(lines))


def letters(on, x, base, text, font, ink):
    """Signs the round hand doesn't have come from an ordinary font."""
    from PIL import ImageFont
    other = None
    for run in re.findall(r"[\x20-\x7e\u2018-\u201d•–—…]+|[^\x20-\x7e\u2018-\u201d•–—…]+", text):
        f = font
        if ord(run[0]) > 126 and run[0] not in "‘’“”•–—…":
            try: other = other or ImageFont.truetype("DejaVuSans.ttf", int(font.size * .72))
            except OSError: pass
            f = other or font
        on.text((x, base), run, font=f, fill=ink, anchor="ls")
        x += f.getlength(run)


def wave(on, x1, x2, y, ink, thick):
    """The line under a heading, drawn with a light hand."""
    n = max(8, int((x2 - x1) / 12))
    on.line([(x1 + (x2 - x1) * i / n, y + math.sin(i * .9) * thick * .55) for i in range(n + 1)], fill=ink, width=thick, joint="curve")
