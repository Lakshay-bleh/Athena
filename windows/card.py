"""The window in your hand. On Linux the desktop's add-on draws it (shell-ext/card.js); here it is a see-through window on top of everything that
lets every click through. throw.py drives it with the same words. When its line ends for any reason, the real window comes back."""
import ctypes
import json
import os
import queue
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

import cv2
import numpy as np

from windows import motion, win

MARGIN = 46   # room for the shadow
Proc = ctypes.WINFUNCTYPE(win.LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", Proc), ("a", ctypes.c_int), ("b", ctypes.c_int), ("instance", w.HINSTANCE), ("icon", w.HANDLE), ("cursor", w.HANDLE),
                ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


class BLEND(ctypes.Structure):
    _fields_ = [("op", w.BYTE), ("flags", w.BYTE), ("alpha", w.BYTE), ("format", w.BYTE)]


def_proc = win.ask(win.user, "DefWindowProcW", win.LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
create = win.ask(win.user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, win.PTR)
update = win.ask(win.user, "UpdateLayeredWindow", w.BOOL, w.HWND, w.HDC, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), w.HDC, ctypes.POINTER(w.POINT), w.COLORREF,
                 ctypes.POINTER(BLEND), w.DWORD)
place = win.ask(win.user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT)
show = win.ask(win.user, "ShowWindow", w.BOOL, w.HWND, ctypes.c_int)
module = win.ask(win.kernel, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
_proc = Proc(lambda h, m, a, b: def_proc(h, m, a, b))   # kept, or Windows would call something that is gone


def layer(name):
    """A window that nobody can click, that never takes the keyboard and isn't in the taskbar. Only the thread that made it may draw it."""
    c = WNDCLASS(proc=_proc, instance=module(None), name="AthenaLayer")
    win.user.RegisterClassW(ctypes.byref(c))
    return create(win.LAYERED | win.CLICK_THROUGH | win.TOOL | win.TOPMOST | win.NO_ACTIVATE, "AthenaLayer", name, 0x80000000, 0, 0, 1, 1, None, None, module(None), None)


class Layer:
    def __init__(self, name): self.window, self.b, self.on = layer(name), None, False

    def draw(self, im, x, y, alpha=255):
        """im: BGRA, already multiplied by its own alpha."""
        high, wide = im.shape[:2]
        if not self.b or self.b.pixels.shape[0] < high or self.b.pixels.shape[1] < wide:
            old = self.b.pixels.shape if self.b else (0, 0)
            if self.b: self.b.close()
            self.b = win.Bitmap(max(wide, old[1]), max(high, old[0]))
        self.b.pixels[:high, :wide] = im
        update(self.window, None, w.POINT(int(x), int(y)), w.SIZE(wide, high), self.b.dc, w.POINT(0, 0), 0, BLEND(0, 0, int(alpha), 1), 2)
        if not self.on:
            self.on = True
            place(self.window, w.HWND(-1), 0, 0, 0, 0, 0x0053)

    def hide(self):
        if self.on: self.on = False; show(self.window, 0)


def rounded(im, r=12):
    """BGR or BGRA in, BGRA with round corners out, multiplied by its alpha."""
    high, wide = im.shape[:2]
    if im.shape[2] == 3:
        mask = np.zeros((high, wide), np.uint8)
        cv2.rectangle(mask, (r, 0), (wide - r - 1, high), 255, -1)
        cv2.rectangle(mask, (0, r), (wide, high - r - 1), 255, -1)
        for c in ((r, r), (wide - r - 1, r), (r, high - r - 1), (wide - r - 1, high - r - 1)): cv2.circle(mask, c, r, 255, -1, cv2.LINE_AA)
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
    """The same picture at half, quarter and eighth the size, so that a small card is not full of jagged edges."""
    out = [im]
    while min(out[-1].shape[:2]) > 90 and len(out) < 4: out.append(cv2.resize(out[-1], None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))
    return out


def over(under, top, share=1.0):
    """Puts one multiplied picture over another, in place."""
    if share < 1: top = cv2.convertScaleAbs(top, alpha=share)
    rest = cv2.bitwise_not(top[:, :, 3])
    cv2.add(cv2.multiply(under, cv2.merge([rest] * 4), scale=1 / 255), top, dst=under)


def drawn(label, path, wide, high):
    """Files, texts and pictures have no window of their own, so they get a small card with their name."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (wide, high), "#f7f5f0")
    d = ImageDraw.Draw(im)
    size = max(18, high // 11)
    try: font = ImageFont.truetype("segoeui.ttf", size)
    except OSError: font = ImageFont.load_default(size)
    top = 0
    if path and str(path).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")):
        try:
            p = Image.open(path).convert("RGB")
            p.thumbnail((wide - 44, high - 3 * size))
            im.paste(p, ((wide - p.width) // 2, 22))
            top = high - 2 * size
        except OSError: pass
    elif path:
        x, y, s = wide // 2 - high // 7, high // 6, high // 3.5
        d.polygon([(x, y), (x + s * .62, y), (x + s, y + s * .38), (x + s, y + s * 1.25), (x, y + s * 1.25)], fill="#F4401F")
        d.polygon([(x + s * .62, y), (x + s * .62, y + s * .38), (x + s, y + s * .38)], fill="#ffb7a8")
        top = high - 2 * size
    words, lines = (label or "").split(), [""]
    for word in words:
        if d.textlength(f"{lines[-1]} {word}", font) > wide - 44 and lines[-1]: lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    for i, line in enumerate(lines[:1 if path else 5]):
        x = (wide - d.textlength(line, font)) / 2 if path else 24
        d.text((max(8, x), (top or 24) + i * size * 1.4), line, "#23211d", font)
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def pill(text, share=None):
    """The small sign that says the camera is on, or how much of a file has arrived."""
    from PIL import Image, ImageDraw, ImageFont
    k = max(1, win.screen()[0][3] / 1080)
    try: font = ImageFont.truetype("segoeui.ttf", round(17 * k))
    except OSError: font = ImageFont.load_default(round(17 * k))
    long = ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font)
    wide, high = round(long + 58 * k), round(42 * k)
    im = Image.new("RGBA", (wide * 2, high * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, wide * 2 - 1, high * 2 - 1), high, (28, 26, 23, 235))
    if share is not None: d.rounded_rectangle((0, 0, max(high * 2, wide * 2 * share), high * 2 - 1), high, (255, 111, 145, 255))
    r = 6 * k * 2
    d.ellipse((20 * k * 2 - r, high - r, 20 * k * 2 + r, high + r), "#ff5a4d" if share is None else "white")
    im = im.resize((wide, high), Image.LANCZOS)
    ImageDraw.Draw(im).text((36 * k, high / 2), text, "white", font, anchor="lm")
    return rounded(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGBA2BGRA))


class Cards(threading.Thread):
    """Owns the drawing. Everything that is said to it is done on its own thread, because Windows wants that."""

    def __init__(self, notes, others=None):
        super().__init__(daemon=True, name="cards")
        self.notes = Path(notes)          # where it is written down which window is see-through, for after a crash
        self.others = others or {}        # more words it understands: press, play, notify ...
        self.box = queue.Queue()
        self.m = self.real = self.target = self.was = self.sprites = None
        self.mode, self.owner, self.gaps, self.taken = "", None, [], None
        self.dark = 0.0
        self.waiting = lambda c, f: None

    # ---- the words, from any thread

    def ask(self, owner, m):
        """Returns the answer, or None when there is nothing to answer."""
        got = queue.Queue()
        self.box.put((owner, m, got))
        if m.get("do") == "move": return None
        try: return got.get(timeout=5)
        except queue.Empty: return False

    def serve(self, listener):
        while True:
            c, _ = listener.accept()
            threading.Thread(target=self._line, args=(c,), daemon=True).start()

    def _line(self, c):
        holds = False
        try:
            with c, c.makefile("r", encoding="utf-8") as f:
                for line in f:
                    try: m = json.loads(line)
                    except ValueError: m = {}
                    do = m.get("do")
                    if do == "waiting": return self.waiting(c, f)   # a program that will throw next; the line is how it hears of it
                    if do in self.others: said = self.others[do](m)
                    else:
                        holds |= do in ("hello", "grab")
                        said = self.ask(c, m)
                    if said is None: continue
                    c.sendall((json.dumps(said if isinstance(said, dict) else {"ok": bool(said), "motion": self.stats()}) + "\n").encode())
        except (OSError, ValueError): pass
        if holds: self.box.put((c, {"do": "left"}, queue.Queue()))

    def stats(self):
        g = sorted(self.gaps)
        return [len(g), round(g[len(g) // 2] * 1000, 1), round(g[int(len(g) * .98)] * 1000), round(g[-1] * 1000)] if len(g) > 20 else None

    # ---- on its own thread

    def run(self):
        win.sharp()
        self.dim, self.card, self.sign = Layer("Athena dim"), Layer("Athena card"), Layer("Athena sign")
        black = np.zeros((8, 8, 4), np.uint8)
        black[:, :, 3] = 255
        self.black = black
        msg = w.MSG()
        while True:
            while win.user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1): win.user.DispatchMessageW(ctypes.byref(msg))
            try:
                owner, m, got = self.box.get(timeout=.1) if self.m is None else self.box.get_nowait()   # Windows itself also has something to say now and then
                try: got.put(self.do(owner, m))
                except Exception as e: print("card", repr(e), flush=True); got.put(False)
                if not self.box.empty(): continue
            except queue.Empty: pass
            if self.m:
                try: self.frame()
                except Exception as e: print("not drawn", repr(e), flush=True); self.finish()
                win.dwm.DwmFlush()   # until the screen has shown it

    def do(self, owner, m):
        do = m.get("do")
        if do == "hello": self.owner = owner; return True
        if do == "left": return self.back() if owner is self.owner else False
        if do == "sign": return self.words(m)
        if owner is not self.owner: return False
        if do == "grab": return self.grab(m)
        if do == "move":
            if self.m and self.mode == "carry": self.m.to(m["x"], m["y"], time.perf_counter())
            return True
        if do in ("off", "on", "back", "land", "gone", "close"):
            return {"off": lambda: self.off(m.get("side")), "on": self.on, "back": self.back, "land": self.land, "gone": self.finish, "close": lambda: self.close(m)}[do]()
        return False

    def words(self, m):
        text, share = m.get("text") or "", m.get("share")
        if not text: self.sign.hide(); return True
        im = pill(text, share)
        (x, y, wide, _), _ = win.screen()
        self.sign.draw(im, x + (wide - im.shape[1]) // 2, y + 14)
        return True

    def grab(self, m):
        if self.m: self.finish()
        self.gaps = []
        self.real = None
        if m.get("title"): self.target = next((h for h in win.windows() if win.title(h) == m["title"]), None) or self.target
        whole, area = win.screen(self.target)
        ax, ay, aw, ah = whole
        self.guest = bool(m.get("picture"))
        if self.guest:
            im = cv2.imread(m["picture"], cv2.IMREAD_UNCHANGED)
            if im is None: return False
            high = int(ah * .62)
            im = cv2.resize(im, (int(high * im.shape[1] / im.shape[0]), high), interpolation=cv2.INTER_AREA)
            y = ay + ah * (m["y"] if isinstance(m.get("y"), (int, float)) else .5) - high / 2
            home = (ax - im.shape[1] - 40 if m.get("side") == "left" else ax + aw + 40, y, im.shape[1], high)
            small, scale = .86, 1.0
        elif m.get("item") or not self.target:
            wide, high = int(aw * motion.WIDTH), int(ah * motion.WIDTH)
            im = drawn((m.get("item") or {}).get("label"), (m.get("item") or {}).get("path"), wide, high)
            home, small, scale = (ax + (aw - wide) / 2, ay + (ah - high) / 2, wide, high), 1.0, .5
        else:
            im = win.picture(self.target)
            if im is None:   # it doesn't want to be seen, so only its name is carried
                wide, high = int(aw * motion.WIDTH), int(ah * motion.WIDTH)
                im, home, small, scale = drawn(win.title(self.target), None, wide, high), (ax + (aw - wide) / 2, ay + (ah - high) / 2, wide, high), 1.0, .5
            else:
                if m.get("shot"): threading.Thread(target=keep, args=(im, m["shot"]), daemon=True).start()
                home = win.rect(self.target)
                small, scale = min(1, aw * motion.WIDTH / home[2], ah * .45 / home[3]), 1.0
            self.real = self.target
        self.sprites, self.soft = smaller(rounded(im)), shadow(im.shape[1], im.shape[0])
        self.m = motion.Motion(whole, home, small, scale, time.perf_counter())
        self.mode, self.fade, self.seen = "carry", 1.0 if scale == 1 else 0.0, True
        if isinstance(m.get("x"), (int, float)): self.m.to(m["x"], m["y"], time.perf_counter())
        self.frame()
        if self.real:
            self.was = win.vanish(self.real)
            if self.was: self.write(self.was)
        return True

    def write(self, was):
        try: self.notes.write_text(json.dumps({**was, "pid": os.getpid()}))
        except OSError: pass

    def shown_again(self):
        """The real window is there again."""
        if self.was: win.appear(self.was); self.was = None
        self.notes.unlink(missing_ok=True)

    def frame(self):
        m, now = self.m, time.perf_counter()
        gap = now - m.last
        if 0 < gap and len(self.gaps) < 4000: self.gaps.append(gap)
        fade = self.fade = min(1.0, self.fade + gap / .16)
        dark = 110 if self.mode == "carry" else 0
        self.dark += motion.clamp(dark - self.dark, -gap * 360, gap * 340)
        if self.mode in ("back", "become"):
            t = (now - self.since) / (motion.GROW if self.mode == "back" else .46)
            p, (x0, y0, w0, h0) = motion.ease(t), self.start
            if self.mode == "become" and self.new: self.end = win.rect(self.new)
            x1, y1, w1, h1 = self.end
            x, y, wide, high = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p, w0 + (w1 - w0) * p, h0 + (h1 - h0) * p
            left = 1 - p if self.mode == "become" or not self.real else 1
            self.paint([(x + wide / 2, y + high / 2, wide, high, (0, 0, 0), left)])
            if t >= 1: self.finish()
        else:
            m.step(now)
            if self.mode == "off" and m.out_of_sight(): self.seen = False
            if self.mode == "land": self.look_for_it(now)
            if self.m is None or not self.seen: self.card.hide()
            elif self.mode in ("back", "become"): return
            else:
                wide, high = m.size[0], m.size[1]
                sheets = [(x, y, wide * s, high * s, tilt, k) for x, y, s, tilt, k in reversed(m.ghosts(now))]
                stretch = 1 + min(.1, abs(m.v[0]) / 30000), 1 + min(.1, abs(m.v[1]) / 30000)
                self.paint([*sheets, (m.x, m.y, wide * m.scale * stretch[0] / stretch[1], high * m.scale * stretch[1] / stretch[0], tuple(m.tilt), fade)])
        if self.m is None: return
        if self.dark > 2:
            x, y, wide, high = m.area
            if not self.dim.on:
                self.dim.draw(np.repeat(np.repeat(self.black[:1, :1], high, 0), wide, 1), x, y, self.dark)
                place(self.card.window, w.HWND(-1), 0, 0, 0, 0, 0x0013)
            else: update(self.dim.window, None, None, None, None, None, 0, BLEND(0, 0, int(self.dark), 1), 2)
        else: self.dim.hide()

    def paint(self, sheets):
        """The last sheet is the card itself; those before it are its trail."""
        ax, ay, aw, ah = self.m.area
        spots = [np.float32(motion.corners(x, y, wide, high, tilt)) for x, y, wide, high, tilt, _ in sheets]
        every = np.concatenate(spots)
        x0, y0 = (max(a, int(v) - MARGIN) for a, v in zip((ax, ay), every.min(0)))
        x1, y1 = (min(a, int(v) + MARGIN + 12) for a, v in zip((ax + aw, ay + ah), every.max(0)))
        if x1 - x0 < 2 or y1 - y0 < 2: self.card.hide(); return
        out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        for n, ((_, _, wide, high, _, seen), spot) in enumerate(zip(sheets, spots)):
            if seen < .02: continue
            last = n == len(sheets) - 1
            spot = spot - np.float32([x0, y0])
            if last: self.warp(out, self.soft, spot + np.float32([0, 9]), seen, MARGIN // 4)
            i = next((i for i in reversed(range(len(self.sprites))) if self.sprites[i].shape[1] >= wide * .95), 0)
            self.warp(out, self.sprites[i if last else min(i + 1, len(self.sprites) - 1)], spot, seen)
        self.card.draw(out, x0, y0)

    @staticmethod
    def warp(out, im, spot, seen, edge=0):
        """Only the part of the picture that changes is touched."""
        high, wide = im.shape[:2]
        grow = edge * float(np.linalg.norm(spot[1] - spot[0])) / max(1, wide - 2 * edge) if edge else 0
        a, b = np.maximum(0, (spot.min(0) - grow - 2).astype(int)), np.minimum((out.shape[1], out.shape[0]), (spot.max(0) + grow + 3).astype(int))
        if (b - a).min() < 1: return
        flat = np.float32([(edge, edge), (wide - edge, edge), (wide - edge, high - edge), (edge, high - edge)])
        k = cv2.getPerspectiveTransform(flat, spot - a.astype(np.float32))
        over(out[a[1]:b[1], a[0]:b[0]], cv2.warpPerspective(im, k, (int(b[0] - a[0]), int(b[1] - a[1])), flags=cv2.INTER_LINEAR), seen)

    # ---- where it goes

    def off(self, side):
        """The phone has it now: it flies off this edge and arrives there."""
        if not self.m: return False
        ax, _, aw, _ = self.m.area
        half = self.m.size[0] * self.m.small / 2 + 260
        self.m.aim(ax - half if side == "left" else ax + aw + half, self.m.goal[1], self.m.small)
        self.mode = "off"
        return True

    def on(self):
        if not self.m: return False
        self.seen, self.mode, self.m.heard, self.m.track = True, "carry", None, []
        self.m.last = time.perf_counter()
        return True

    def now_at(self):
        m = self.m
        wide, high = m.size[0] * m.scale, m.size[1] * m.scale
        return m.x - wide / 2, m.y - high / 2, wide, high

    def back(self):
        if not self.m: return False
        if self.guest: return self.finish() if self.mode not in ("land", "become") else True
        if self.mode in ("back", "become"): return True
        self.start, self.mode, self.since, self.seen = self.now_at(), "back", time.perf_counter(), True
        if self.real: self.end = win.rect(self.real)
        else:
            x, y = self.m.home
            wide, high = self.m.size[0] * .6, self.m.size[1] * .6
            self.end = x - wide / 2, y - high / 2, wide, high
        return True

    def land(self):
        """It opens here: the card waits in the middle and turns into its new window."""
        if not self.m: return False
        ax, ay, aw, ah = self.m.area
        self.m.aim(ax + aw / 2, ay + ah / 2, 1)
        self.mode, self.since, self.before, self.first = "land", time.perf_counter(), set(win.windows()), win.get_front()
        return True

    def look_for_it(self, now):
        if now - self.since > 8: self.finish(); return
        if now - getattr(self, "looked", 0) < .05: return
        self.looked = now
        all, top = win.windows(), win.get_front()
        new = next((h for h in all if h not in self.before), None) or (top if top != self.first and top in all else None)
        if not new: return
        win.activate(new)
        self.new, self.start, self.end = new, self.now_at(), win.rect(new)
        self.mode, self.since = "become", now

    def close(self, m):
        """The phone has it, so here it closes. An app that asks about unsaved work comes back into view with its question."""
        h, self.real, was, self.was = self.real or self.target, None, self.was, None
        self.finish()
        def bring_back():
            if was: win.appear(was)
            self.notes.unlink(missing_ok=True)
        if m.get("window") and h:
            def go():
                win.close(h)
                end = time.time() + 1.5
                while win.exists(h) and win.visible(h) and time.time() < end: time.sleep(.03)
                bring_back()
            threading.Thread(target=go, daemon=True).start()
            return True
        bring_back()
        if m.get("key") and h:
            import pick
            threading.Thread(target=win.close_tab, args=(h, m["key"], pick.bare), daemon=True).start()
        return True

    def finish(self):
        self.shown_again()
        self.m = self.sprites = self.real = None
        self.mode, self.dark = "", 0.0
        self.card.hide()
        self.dim.hide()
        return True


def keep(im, path):
    """For the phone's card. Written beside it first, so that half a picture is never read."""
    ok, png = cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    part = Path(str(path) + ".part")
    try:
        part.write_bytes(png.tobytes())
        part.replace(path)
    except OSError as e: print("no picture", repr(e), flush=True)
