"""Which page of a PDF the phone was showing. Its viewers rarely say it, but the picture of the screen does, however far the page was zoomed or scrolled."""
import subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2, numpy as np

WIDE, PATIENCE, SURE, AHEAD = 600, 6, 14, 1.35   # pixels across a page; seconds; points that must lie right; how clearly it must beat the next page

def points(im, most):
    return cv2.SIFT_create(nfeatures=most, contrastThreshold=.02).detectAndCompute(im, None)

def agree(seen, sheet, tall=1, high=1):
    """How many points of the screen lie on this page in one and the same size and place, not turned, and how much of the screen the page fills. tall, high: of the screen and the page."""
    (a, x), (b, y) = seen, sheet; none = 0, 0
    if x is None or y is None or len(b) < 8: return none
    far = -2 * x @ y.T; far += (x * x).sum(1)[:, None]; far += (y * y).sum(1)
    two = np.argpartition(far, 1, axis=1)[:, :2]; near = np.take_along_axis(far, two, 1); first = near.argmin(1); row = np.arange(len(x))
    # the same letter stands on a page many times, so the size has to fit as well: all of the page has one
    good = near[row, first] < .72 * near[row, 1 - first]; i, j = row[good], two[row, first][good]
    if len(i) < 6: return none
    size = np.log2(np.float32([b[k].size for k in j]) / np.float32([a[k].size for k in i])); mid = max(size, key=lambda s: (abs(size - s) < .3).sum()); fit = abs(size - mid) < .3; i, j = i[fit], j[fit]
    if len(i) < 6: return none
    to, ok = cv2.estimateAffinePartial2D(np.float32([a[k].pt for k in i]), np.float32([b[k].pt for k in j]), ransacReprojThreshold=4, maxIters=4000)
    if to is None or not .15 < to[0, 0] < 4 or abs(to[1, 0]) > .05 * to[0, 0]: return none
    return len(set(j[ok.ravel() > 0].tolist())), (min(high, to[1, 2] + to[0, 0] * tall) - max(0, to[1, 2])) / to[0, 0] / tall

def screen(shot):
    im = cv2.imread(str(shot), cv2.IMREAD_GRAYSCALE)
    if im is None: return None
    h, w = im.shape; im = im[int(h * .09):int(h * .91)]   # without the bars of the phone and the viewer
    if w > 1080: im = cv2.resize(im, None, fx=1080 / w, fy=1080 / w, interpolation=cv2.INTER_AREA)
    return 255 - im if np.median(im) < 90 else im   # a viewer that shows pages dark

def page(pdf, shot, patience=PATIENCE):
    """The number of the page, or 0 when that isn't certain."""
    end = time.monotonic() + patience
    try:
        im = screen(shot)
        if im is None: return 0
        seen = [(points(i, 900), len(i)) for i in (im, cv2.resize(im, None, fx=.6, fy=.6, interpolation=cv2.INTER_AREA))]   # small letters and, zoomed in, large ones
        many = int(next(l.split()[1] for l in subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, errors="replace", timeout=3).stdout.splitlines() if l.startswith("Pages:")))
        def look(n):
            left = end - time.monotonic()
            if left <= 0: return None
            out = Path(d) / str(n)
            subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-singlefile", "-gray", "-scale-to-x", str(WIDE), "-scale-to-y", "-1", str(pdf), str(out)], capture_output=True, timeout=left)
            f = out.with_suffix(".pgm"); sheet = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE); f.unlink(missing_ok=True)
            return max(agree(s, p, tall, len(sheet)) for p in [points(sheet, 2200)] for s, tall in seen) if sheet is not None else (0, 0)
        with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor(6) as at: all = list(at.map(look, range(1, many + 1)))
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError, cv2.error): return 0
    if None in all:   # a thick book: not all of it was looked at, so only a page that fits beyond doubt counts
        all = [x or (0, 0) for x in all]
        if max(all)[0] < 60: return 0
    best = max(all)[0]; near = [n for n, x in enumerate(all) if x[0] >= SURE and x[0] * AHEAD > best]
    # two pages share the screen while it is scrolled from one to the next, then the larger part counts; twins far apart would be a guess
    return 1 + max(near, key=lambda n: all[n][1]) if near and max(near) - min(near) < 2 else 0
