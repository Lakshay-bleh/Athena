"""Pictures for the card in the hand: round corners, a shadow, the small cards of files and texts,
and the sign. BGRA, already multiplied by its own alpha."""

import cv2
import numpy as np

from athena.laptop import names

MARGIN = 46  # room for the shadow


def letters(size):
    from PIL import ImageFont

    for f in names.DRAWN:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def rounded(im, r=12):
    """BGR or BGRA in, BGRA with round corners out, multiplied by its alpha."""
    high, wide = im.shape[:2]
    if im.shape[2] == 3:
        mask = np.zeros((high, wide), np.uint8)
        cv2.rectangle(mask, (r, 0), (wide - r - 1, high), 255, -1)
        cv2.rectangle(mask, (0, r), (wide, high - r - 1), 255, -1)
        for c in ((r, r), (wide - r - 1, r), (r, high - r - 1), (wide - r - 1, high - r - 1)):
            cv2.circle(mask, c, r, 255, -1, cv2.LINE_AA)
        im = np.dstack([im, mask])
    a = im[:, :, 3]
    return cv2.merge([cv2.multiply(c, a, scale=1 / 255) for c in cv2.split(im)[:3]] + [a])


def shadow(wide, high):
    """Drawn once, a quarter of the size: soft things need no detail."""
    k, m = 4, MARGIN // 4
    s = np.zeros((high // k + 2 * m, wide // k + 2 * m), np.uint8)
    cv2.rectangle(s, (m, m), (s.shape[1] - m, s.shape[0] - m), 150, -1)
    s = cv2.GaussianBlur(s, (0, 0), m / 2.6)
    return cv2.merge([np.zeros_like(s)] * 3 + [s])


def smaller(im):
    """The same picture at half, quarter and eighth the size, so that a small card is not full of
    jagged edges."""
    out = [im]
    while min(out[-1].shape[:2]) > 90 and len(out) < 4:
        out.append(cv2.resize(out[-1], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    return out


def over(under, top, share=1.0):
    """Puts one multiplied picture over another, in place."""
    if share < 1:
        top = cv2.convertScaleAbs(top, alpha=share)
    rest = cv2.bitwise_not(top[:, :, 3])
    cv2.add(cv2.multiply(under, cv2.merge([rest] * 4), scale=1 / 255), top, dst=under)


def warp(out, im, spot, seen, edge=0):
    """Only the part of the picture that changes is touched."""
    high, wide = im.shape[:2]
    grow = edge * float(np.linalg.norm(spot[1] - spot[0])) / max(1, wide - 2 * edge) if edge else 0
    a, b = (
        np.maximum(0, (spot.min(0) - grow - 2).astype(int)),
        np.minimum((out.shape[1], out.shape[0]), (spot.max(0) + grow + 3).astype(int)),
    )
    if (b - a).min() < 1:
        return
    flat = np.float32(
        [(edge, edge), (wide - edge, edge), (wide - edge, high - edge), (edge, high - edge)]
    )
    k = cv2.getPerspectiveTransform(flat, spot - a.astype(np.float32))
    over(
        out[a[1] : b[1], a[0] : b[0]],
        cv2.warpPerspective(im, k, (int(b[0] - a[0]), int(b[1] - a[1])), flags=cv2.INTER_LINEAR),
        seen,
    )


def drawn(label, path, wide, high):
    """Files, texts and pictures have no window of their own, so they get a small card with their
    name."""
    from PIL import Image, ImageDraw, ImageFont

    im = Image.new("RGB", (wide, high), "#f7f5f0")
    d = ImageDraw.Draw(im)
    size = max(18, high // 11)
    font = letters(size)
    top = 0
    if path and str(path).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")):
        try:
            p = Image.open(path).convert("RGB")
            p.thumbnail((wide - 44, high - 3 * size))
            im.paste(p, ((wide - p.width) // 2, 22))
            top = high - 2 * size
        except OSError:
            pass
    elif path:
        x, y, s = wide // 2 - high // 7, high // 6, high // 3.5
        d.polygon(
            [
                (x, y),
                (x + s * 0.62, y),
                (x + s, y + s * 0.38),
                (x + s, y + s * 1.25),
                (x, y + s * 1.25),
            ],
            fill="#F4401F",
        )
        d.polygon(
            [(x + s * 0.62, y), (x + s * 0.62, y + s * 0.38), (x + s, y + s * 0.38)], fill="#ffb7a8"
        )
        top = high - 2 * size
    words, lines = (label or "").split(), [""]
    for word in words:
        if d.textlength(f"{lines[-1]} {word}", font) > wide - 44 and lines[-1]:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    for i, line in enumerate(lines[: 1 if path else 5]):
        x = (wide - d.textlength(line, font)) / 2 if path else 24
        d.text((max(8, x), (top or 24) + i * size * 1.4), line, "#23211d", font)
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def pill(text, share=None, k=1.0):
    """The small sign that says the camera is on, or how much of a file has arrived."""
    from PIL import Image, ImageDraw, ImageFont

    font = letters(round(17 * k))
    long = ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font)
    wide, high = round(long + 58 * k), round(42 * k)
    im = Image.new("RGBA", (wide * 2, high * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, wide * 2 - 1, high * 2 - 1), high, (28, 26, 23, 235))
    if share is not None:
        d.rounded_rectangle(
            (0, 0, max(high * 2, wide * 2 * share), high * 2 - 1), high, (255, 111, 145, 255)
        )
    r = 6 * k * 2
    d.ellipse(
        (20 * k * 2 - r, high - r, 20 * k * 2 + r, high + r),
        "#ff5a4d" if share is None else "white",
    )
    im = im.resize((wide, high), Image.LANCZOS)
    ImageDraw.Draw(im).text((36 * k, high / 2), text, "white", font, anchor="lm")
    return rounded(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGBA2BGRA))


def named(names, on, k=1.0):
    """The row of devices a hand can choose from. The one it is on is pink."""
    from PIL import Image, ImageDraw

    font, one = letters(round(18 * k)), ImageDraw.Draw(Image.new("RGB", (1, 1)))
    names = [n if len(n) < 23 else n[:21] + "…" for n in names]
    wides = [round(one.textlength(n, font) + 36 * k) for n in names]
    high, gap = round(44 * k), round(8 * k)
    im = Image.new("RGBA", (sum(wides) + gap * (len(names) + 1), high + 2 * gap), (0, 0, 0, 0))
    d, x = ImageDraw.Draw(im), gap
    d.rounded_rectangle((0, 0, im.width - 1, im.height - 1), im.height / 2, (28, 26, 23, 235))
    for i, (n, wide) in enumerate(zip(names, wides)):
        if i == on:
            d.rounded_rectangle((x, gap, x + wide, gap + high), high / 2, "#ff9db5")
        d.text(
            (x + wide / 2, im.height / 2), n, "#3b1f33" if i == on else "white", font, anchor="mm"
        )
        x += wide + gap
    return rounded(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGBA2BGRA))


def words_in(text, k=1.0, most=64):
    """A message in a small box, in as many lines as it needs."""
    import textwrap

    from PIL import Image, ImageDraw

    font, lines = letters(round(15 * k)), textwrap.wrap(text, most)[:6] or [""]
    one = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    wide, step = round(max(one.textlength(l, font) for l in lines) + 44 * k), round(22 * k)
    im = Image.new("RGB", (wide, round(step * len(lines) + 24 * k)), "#1c1a17")
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text((22 * k, 12 * k + i * step), l, "white", font)
    return rounded(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR), round(14 * k))
