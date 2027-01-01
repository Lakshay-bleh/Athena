"""The window in your hand. On Linux the desktop's add-on draws it (shell-ext/card.js); here a
see-through window on top of everything does,
see surface.py. throw.py drives it with the same words. When its line ends for any reason, the real
window comes back."""

import json
import os
import queue
import threading
import time
from pathlib import Path

import cv2

from athena.laptop import motion, surface, win
from athena.laptop.drawing import drawn

DENSE = surface.DENSE


class Cards(threading.Thread):
    """Owns the drawing. Everything that is said to it is done on its own thread, because both
    systems want that."""

    def __init__(self, notes, others=None):
        super().__init__(daemon=True, name="cards")
        # where it is written down which window is see-through, for after a crash
        self.notes = Path(notes)
        self.others = others or {}  # more words it understands: press, play, notify ...
        self.box = queue.Queue()
        self.m = self.real = self.target = self.was = None
        self.on_screen = surface.Surface()
        self.mode, self.owner, self.gaps, self.taken = "", None, [], None
        self.dark = 0.0
        self.waiting = lambda c, f: None

    # ---- the words, from any thread

    def ask(self, owner, m):
        """Returns the answer, or None when there is nothing to answer."""
        got = queue.Queue()
        self.box.put((owner, m, got))
        if m.get("do") == "move":
            return None
        try:
            return got.get(timeout=5)
        except queue.Empty:
            return False

    def serve(self, listener):
        while True:
            c, _ = listener.accept()
            threading.Thread(target=self._line, args=(c,), daemon=True).start()

    def _line(self, c):
        holds = False
        try:
            with c, c.makefile("r", encoding="utf-8") as f:
                for line in f:
                    try:
                        m = json.loads(line)
                    except ValueError:
                        m = {}
                    do = m.get("do")
                    if do == "waiting":
                        # a program that will throw next; the line is how it hears of it
                        return self.waiting(c, f)
                    if do in self.others:
                        said = self.others[do](m)
                    else:
                        holds |= do in ("hello", "grab")
                        said = self.ask(c, m)
                    if said is None:
                        continue
                    c.sendall(
                        (
                            json.dumps(
                                said
                                if isinstance(said, dict)
                                else {"ok": bool(said), "motion": self.stats()}
                            )
                            + "\n"
                        ).encode()
                    )
        except (OSError, ValueError):
            pass
        if holds:
            self.box.put((c, {"do": "left"}, queue.Queue()))

    def stats(self):
        g = sorted(self.gaps)
        return (
            [
                len(g),
                round(g[len(g) // 2] * 1000, 1),
                round(g[int(len(g) * 0.98)] * 1000),
                round(g[-1] * 1000),
            ]
            if len(g) > 20
            else None
        )

    # ---- on its own thread

    def run(self):
        self.on_screen.start()
        while True:
            self.on_screen.pump()
            try:
                owner, m, got = (
                    self.box.get(timeout=0.1) if self.m is None else self.box.get_nowait()
                )
                try:
                    got.put(self.do(owner, m))
                except Exception as e:
                    print("card", repr(e), flush=True)
                    got.put(False)
                if not self.box.empty():
                    continue
            except queue.Empty:
                pass
            if self.m:
                try:
                    self.frame()
                except Exception as e:
                    print("not drawn", repr(e), flush=True)
                    self.finish()
                self.on_screen.sync()

    def do(self, owner, m):
        do = m.get("do")
        if do == "hello":
            self.owner = owner
            return True
        if do == "left":
            return self.back() if owner is self.owner else False
        if do == "sign":
            return self.words(m)
        if owner is not self.owner:
            return False
        if do == "grab":
            return self.grab(m)
        if do == "names":
            return self.names(m)
        if do == "move":
            if self.m and self.mode == "rest":
                # a hand has it again
                self.mode, self.m.pull, self.m.heard = (
                    "carry",
                    motion.PULL,
                    None,
                )
            if self.m and self.mode == "carry":
                self.m.to(m["x"], m["y"], time.perf_counter())
            return True
        if do in ("rest", "off", "on", "back", "land", "gone", "close"):
            return {
                "rest": lambda: self.rest(m.get("side")),
                "off": lambda: self.off(m.get("side")),
                "on": self.on,
                "back": self.back,
                "land": self.land,
                "gone": self.finish,
                "close": lambda: self.close(m),
            }[do]()
        return False

    def names(self, m):
        """The devices without a camera, below the card, and the one the hand is on."""
        if not self.m or self.mode != "carry" or not m.get("names"):
            return False
        self.on_screen.names([str(n) for n in m["names"]], m.get("on", 0))
        return True

    def words(self, m):
        self.on_screen.sign(m.get("text") or "", m.get("share"))
        return True

    def grab(self, m):
        if self.m:
            self.finish()
        self.gaps = []
        self.real = None
        if m.get("title"):
            self.target = (
                next((h for h in win.windows() if win.title(h) == m["title"]), None) or self.target
            )
        whole, area = win.screen(self.target)
        ax, ay, aw, ah = whole
        self.guest = bool(m.get("picture"))
        if self.guest:
            im = cv2.imread(m["picture"], cv2.IMREAD_UNCHANGED)
            if im is None:
                return False
            high = int(ah * 0.62)
            wide = int(high * im.shape[1] / im.shape[0])
            im = cv2.resize(im, (wide * DENSE, high * DENSE), interpolation=cv2.INTER_AREA)
            y = ay + ah * (m["y"] if isinstance(m.get("y"), (int, float)) else 0.5) - high / 2
            home = (ax - wide - 40 if m.get("side") == "left" else ax + aw + 40, y, wide, high)
            small, scale = 0.86, 1.0
        elif m.get("item") or not self.target:
            wide, high = int(aw * motion.WIDTH), int(ah * motion.WIDTH)
            im = drawn(
                (m.get("item") or {}).get("label"),
                (m.get("item") or {}).get("path"),
                wide * DENSE,
                high * DENSE,
            )
            home, small, scale = (ax + (aw - wide) / 2, ay + (ah - high) / 2, wide, high), 1.0, 0.5
        else:
            im = win.picture(self.target)
            if im is None:  # it doesn't want to be seen, so only its name is carried
                wide, high = int(aw * motion.WIDTH), int(ah * motion.WIDTH)
                im, home, small, scale = (
                    drawn(win.title(self.target), None, wide * DENSE, high * DENSE),
                    (ax + (aw - wide) / 2, ay + (ah - high) / 2, wide, high),
                    1.0,
                    0.5,
                )
            else:
                if m.get("shot"):
                    threading.Thread(target=keep, args=(im, m["shot"]), daemon=True).start()
                home = win.rect(self.target)
                small, scale = min(1, aw * motion.WIDTH / home[2], ah * 0.45 / home[3]), 1.0
            self.real = self.target
        self.on_screen.lift(im, home[2:], whole)
        self.m = motion.Motion(whole, home, small, scale, time.perf_counter())
        self.mode, self.fade, self.seen = "carry", 1.0 if scale == 1 else 0.0, True
        if isinstance(m.get("x"), (int, float)):
            self.m.to(m["x"], m["y"], time.perf_counter())
        self.frame()
        if self.real:
            self.was = win.vanish(self.real)
            if self.was:
                self.write(self.was)
        return True

    def write(self, was):
        try:
            self.notes.write_text(json.dumps({**was, "pid": os.getpid()}))
        except OSError:
            pass

    def shown_again(self):
        """The real window is there again."""
        if self.was:
            win.appear(self.was)
            self.was = None
        self.notes.unlink(missing_ok=True)

    def frame(self):
        m, now = self.m, time.perf_counter()
        gap = now - m.last
        if 0 < gap and len(self.gaps) < 4000:
            self.gaps.append(gap)
        fade = self.fade = min(1.0, self.fade + gap / 0.16)
        dark = 110 if self.mode == "carry" else 46 if self.mode == "rest" else 0
        self.dark += motion.clamp(dark - self.dark, -gap * 360, gap * 340)
        if self.mode in ("back", "become"):
            t = (now - self.since) / (motion.GROW if self.mode == "back" else 0.46)
            p, (x0, y0, w0, h0) = motion.ease(t), self.start
            if self.mode == "become" and self.new:
                self.end = win.rect(self.new)
            x1, y1, w1, h1 = self.end
            x, y, wide, high = (
                x0 + (x1 - x0) * p,
                y0 + (y1 - y0) * p,
                w0 + (w1 - w0) * p,
                h0 + (h1 - h0) * p,
            )
            left = 1 - p if self.mode == "become" or not self.real else 1
            self.on_screen.paint([(x + wide / 2, y + high / 2, wide, high, (0, 0, 0), left)])
            if t >= 1:
                self.finish()
        else:
            m.step(now)
            if self.mode == "off" and m.out_of_sight():
                self.seen = False
            if self.mode == "land":
                self.look_for_it(now)
            if self.m is None or not self.seen:
                self.on_screen.hide()
            elif self.mode in ("back", "become"):
                return
            else:
                wide, high = m.size[0], m.size[1]
                sheets = [
                    (x, y, wide * s, high * s, tilt, k)
                    for x, y, s, tilt, k in reversed(m.ghosts(now))
                ]
                stretch = 1 + min(0.1, abs(m.v[0]) / 30000), 1 + min(0.1, abs(m.v[1]) / 30000)
                self.on_screen.paint(
                    [
                        *sheets,
                        (
                            m.x,
                            m.y,
                            wide * m.scale * stretch[0] / stretch[1],
                            high * m.scale * stretch[1] / stretch[0],
                            tuple(m.tilt),
                            fade,
                        ),
                    ]
                )
        if self.m is not None:
            self.on_screen.dim(self.dark)

    # ---- where it goes

    def rest(self, side):
        """No hand holds it: it drifts to this edge and waits there, a strip of it still in
        sight."""
        if not self.m or self.mode not in ("carry", "rest"):
            return False
        self.on_screen.names()
        self.edge, self.mode = side, "rest"
        self.m.rest(side)
        return True

    def off(self, side):
        """The phone has it now: it flies off this edge and arrives there."""
        if not self.m:
            return False
        self.on_screen.names()
        if self.mode == "rest":
            side = self.edge  # it is half out there already
        self.m.pull = motion.PULL
        ax, _, aw, _ = self.m.area
        half = self.m.size[0] * self.m.small / 2 + 260
        self.m.aim(ax - half if side == "left" else ax + aw + half, self.m.goal[1], self.m.small)
        self.mode = "off"
        return True

    def on(self):
        if not self.m:
            return False
        self.seen, self.mode, self.m.heard, self.m.track, self.m.pull = (
            True,
            "carry",
            None,
            [],
            motion.PULL,
        )
        self.m.last = time.perf_counter()
        return True

    def now_at(self):
        m = self.m
        wide, high = m.size[0] * m.scale, m.size[1] * m.scale
        return m.x - wide / 2, m.y - high / 2, wide, high

    def back(self):
        self.on_screen.names()
        if not self.m:
            return False
        if self.guest:
            return self.finish() if self.mode not in ("land", "become") else True
        if self.mode in ("back", "become"):
            return True
        self.start, self.mode, self.since, self.seen = (
            self.now_at(),
            "back",
            time.perf_counter(),
            True,
        )
        if self.real:
            self.end = win.rect(self.real)
        else:
            x, y = self.m.home
            wide, high = self.m.size[0] * 0.6, self.m.size[1] * 0.6
            self.end = x - wide / 2, y - high / 2, wide, high
        return True

    def land(self):
        """It opens here: the card waits in the middle and turns into its new window."""
        self.on_screen.names()
        if not self.m:
            return False
        ax, ay, aw, ah = self.m.area
        self.m.aim(ax + aw / 2, ay + ah / 2, 1)
        self.mode, self.since, self.before, self.first = (
            "land",
            time.perf_counter(),
            set(win.windows()),
            win.get_front(),
        )
        return True

    def look_for_it(self, now):
        if now - self.since > 8:
            self.finish()
            return
        if now - getattr(self, "looked", 0) < 0.05:
            return
        self.looked = now
        all, top = win.windows(), win.get_front()
        new = next((h for h in all if h not in self.before), None) or (
            top if top != self.first and top in all else None
        )
        if not new:
            return
        win.activate(new)
        self.new, self.start, self.end = new, self.now_at(), win.rect(new)
        self.mode, self.since = "become", now

    def close(self, m):
        """The phone has it, so here it closes. An app that asks about unsaved work comes back into
        view with its question."""
        h, self.real, was, self.was = self.real or self.target, None, self.was, None
        self.finish()

        def bring_back():
            if was:
                win.appear(was)
            self.notes.unlink(missing_ok=True)

        if m.get("window") and h:

            def go():
                win.close(h)
                end = time.time() + 1.5
                while win.exists(h) and win.visible(h) and time.time() < end:
                    time.sleep(0.03)
                bring_back()

            threading.Thread(target=go, daemon=True).start()
            return True
        bring_back()
        if m.get("key") and h:
            from athena import pick

            threading.Thread(
                target=win.close_tab, args=(h, m["key"], pick.bare), daemon=True
            ).start()
        return True

    def finish(self):
        self.on_screen.names()
        self.shown_again()
        self.m = self.real = None
        self.mode, self.dark = "", 0.0
        self.on_screen.end()
        return True


def keep(im, path):
    """For the phone's card. Written beside it first, so that half a picture is never read."""
    ok, png = cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    part = Path(str(path) + ".part")
    try:
        part.write_bytes(png.tobytes())
        part.replace(path)
    except OSError as e:
        print("no picture", repr(e), flush=True)
