"""The carry: the card on the laptop, the encrypted line to the S26, and who holds the window right
now."""

import base64, errno, json, math, os, queue, secrets, socket, struct, subprocess, sys, threading, time
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from athena import (
    aim,
    bundle,
    chat,
    diary,
    door,
    own,
    parcel,
    pick,
    recent,
    spot,
    undo,
    update,
    whose,
)

SIDE = Path.home() / ".cache/grab-throw/s26-side"
CARD_SOCK = pick.RUN / "card.sock"
JSON, CARD, DATA = 0, 1, 2


def sign(text):
    """A small sign on the laptop's screen, for people who turned the sounds off. False when the
    desktop can't show it."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(str(CARD_SOCK))
            s.sendall((json.dumps({"do": "sign", "text": text}) + "\n").encode())
            return bool(json.loads(s.makefile("r").readline() or "{}").get("ok"))
    except (OSError, ValueError):
        return False


def wrapped(share, name=""):
    """The pink parcel on the laptop's screen while a file is on its way. share: how much has
    arrived, None when it is over."""
    # an older add-on shows the text
    m = {
        "do": "sign",
        "text": "" if share is None else f"{name[:40]}  {share:.0%}".strip(),
        "share": share,
    }
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(str(CARD_SOCK))
            s.sendall((json.dumps(m) + "\n").encode())
            s.makefile("r").readline()
    except OSError:
        pass


class Card:
    """The floating window drawn by the desktop add-on. If this program dies, the add-on puts the
    window back by itself."""

    stats = None  # how evenly the desktop drew the last carry

    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(1.5)
        self.s.connect(str(CARD_SOCK))
        self.f = self.s.makefile("r")
        self.ask(do="hello")

    def ask(self, **m):
        try:
            self.s.sendall((json.dumps(m) + "\n").encode())
            r = json.loads(self.f.readline() or "{}")
            self.new = "motion" in r
            self.stats = r.get("motion") or self.stats
            return bool(r.get("ok"))
        except (OSError, ValueError):
            return False

    def move(self, x, y):
        try:
            self.s.sendall(
                (json.dumps({"do": "move", "x": round(x, 4), "y": round(y, 4)}) + "\n").encode()
            )
        except OSError:
            pass

    def leave(self):
        self.s.close()


class Hint:
    """A quiet line round the window that a fist would lift now, while the open palm is seen. It
    lasts as long as the connection, so it can't stay behind, and no answer is waited for. Only the
    GNOME add-on draws it; elsewhere nothing happens."""

    def __init__(self):
        self.s = None

    @property
    def on(self):
        return self.s is not None

    def see(self, g, steady, items, ctx):
        """After every picture. items: what could go along, None until that is known."""
        if g.stage != "ready" or steady == "fist" or g.gone >= g.GONE:
            self.leave()
        elif steady == "open" and items and not self.on:
            self._show(items[0], ctx)

    def _show(self, item, ctx):
        if item["send"] == "none" or style(item, ctx) != "window":
            return  # something else would lift, or nothing
        m = {"do": "ready"}
        if item.get("tab") and (w := window_of(item["tab"], ctx)):
            m["title"] = w
        s = socket.socket(socket.AF_UNIX)
        s.setblocking(False)  # a busy desktop gets no hint, rather than a late grab
        try:
            s.connect(str(CARD_SOCK))
            s.sendall((json.dumps(m) + "\n").encode())
        except OSError:
            s.close()
        else:
            self.s = s

    def leave(self):
        if self.s:
            self.s.close()
            self.s = None


def my_address(peer):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((peer or "8.8.8.8", 9))
        return s.getsockname()[0]


PHONE_APPS = Path.home() / ".cache/grab-throw/phone-apps.json"


def keep_apps(apps):
    """Which apps the phone has, told at most once a day. It stays in this one file, which only you
    can read."""
    try:
        apps = [
            {
                "package": str(a["package"])[:200],
                "label": str(a.get("label") or "")[:200],
                **({"site": str(a["site"])[:500]} if a.get("site") else {}),
            }
            for a in apps[:2000]
        ]
        PHONE_APPS.parent.mkdir(parents=True, exist_ok=True)
        new = PHONE_APPS.with_suffix(".new")
        new.unlink(missing_ok=True)
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump(apps, f)
        new.replace(PHONE_APPS)
    except (OSError, TypeError, KeyError, AttributeError):
        pass  # the throw goes on without it


class LineGone(OSError):
    """The phone can't be reached any more. Not the same as a file that can't be read."""


def trouble(e):
    """Why it could not be sent, for a person."""
    if isinstance(e, FileNotFoundError):
        return "The file is not there any more, so nothing was sent."
    if isinstance(e, PermissionError):
        return "The laptop may not read all of it, so nothing was sent."
    if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT):
        return "The laptop's disk is full, so nothing was sent."
    return str(e) if isinstance(e, pick.TooBig) else "It could not be sent, so it is back here."


class Phone(threading.Thread):
    """Calls the S26 over its own line (address and a key for this one throw), then its app calls
    back and they talk."""

    teach = False  # it is only asked how far the fingers are out, see teach.py
    # told how much of the files is on the phone; whether it takes folders as they are
    tell, many = (
        None,
        False,
    )

    def __init__(self, device, peer, invite=None, keys=False):
        super().__init__(daemon=True)
        self.state, self.events, self.key = "", queue.Queue(), secrets.token_bytes(32)
        self.uploaded = self.moved = None  # when the last of it was sent; when a part of a file was
        self.parcel = parcel.Parcel()  # the file that is open there
        self.eyes = self.tells = False  # its camera sees now
        self.blind = False  # another app there has the camera, usually a video call
        self.steps = {}
        # for the diary: when the phone heard the call, and when its screen came
        self.born = time.time()
        # when it found the room dark; how quick it was in this throw
        self.dark, self.pace = (
            None,
            {},
        )
        self.box, self.sent, self.got, self.lock, self.conn, self.over = (
            AESGCM(self.key),
            0,
            0,
            threading.Lock(),
            None,
            False,
        )
        self.keys = keys
        self._open(peer)  # K: no hand this time, so the phone leaves its camera off
        self.invite = invite or self._find

    def _open(self, peer):
        self.peer, self.srv = peer, socket.create_server((my_address(peer), 0))
        self.srv.settimeout(12)
        self.call = "GT1 %s %d %s" % (
            *self.srv.getsockname(),
            base64.urlsafe_b64encode(self.key).decode(),
        ) + (" K" if self.keys else "")

    # seconds in which it is called again and again: its Wi-Fi may nap, or it is somewhere else by
    # now
    CALLS = 10

    def _find(self, text):
        import select
        from athena import old_way, where

        if self._direct(text):
            return
        old_way.ping(text)
        end = time.time() + self.CALLS
        # it may be here already, only its "heard" got lost
        while not self.over and time.time() < end and not select.select([self.srv], [], [], 0.3)[0]:
            now = where.find()
            if now and my_address(now) != self.srv.getsockname()[0]:
                self.srv.close()
                self._open(now)  # it reaches the laptop at another address there
            elif now:
                self.peer = now
            if self._direct(self.call):
                return

    def _direct(self, text):
        """Straight to the app. True when it heard."""
        heard = threading.Event()
        step = lambda k: self.steps.setdefault(k, round(time.time() - self.born, 2))

        def ring():
            how = door.ring(self.peer, text, lambda: (step("heard"), heard.set()))
            heard.over = True
            if how:
                step(how)
            if how == "covered" and not self.state:
                self.events.put({"t": "covered"})

        t = threading.Thread(target=ring, daemon=True)
        t.start()
        end = time.time() + 0.6
        while t.is_alive() and not heard.is_set() and time.time() < end:
            time.sleep(0.01)
        return heard.is_set()

    def _send(self, kind, body):
        with self.lock:
            c = self.box.encrypt(struct.pack(">IQ", 0, self.sent), bytes([kind]) + body, None)
            self.sent += 1
            try:
                self.conn.sendall(struct.pack(">I", len(c)) + c)
            except OSError as e:
                raise LineGone(str(e)) from e

    def say(self, **m):
        if self.conn and not self.over:
            try:
                self._send(JSON, json.dumps(m).encode())
            except OSError:
                pass

    def _exact(self, n):
        b = b""
        while len(b) < n:
            p = self.conn.recv(n - len(b))
            if not p:
                raise OSError("closed")
            b += p
        return b

    def run(self):
        try:
            self.invite(self.call)
            end = time.time() + 12
            # someone else knocking on the port fails the key check and is dropped
            while self.conn is None:
                c, _ = self.srv.accept()
                c.settimeout(5)
                self.conn = c
                try:
                    first = self._read()
                except Exception:
                    c.close()
                    self.conn = None
                    self.got = 0
                    if time.time() > end:
                        raise OSError("nobody came")
            self.srv.close()
            self.conn.settimeout(None)
            self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for o, v in (
                (getattr(socket, "TCP_KEEPIDLE", None) or socket.TCP_KEEPALIVE, 3),
                (socket.TCP_KEEPINTVL, 2),
                (socket.TCP_KEEPCNT, 4),
                *(
                    [(socket.TCP_USER_TIMEOUT, 11000)]
                    if hasattr(socket, "TCP_USER_TIMEOUT")
                    else []
                ),
            ):
                # Wi-Fi that went away is noticed in 11 seconds
                self.conn.setsockopt(socket.IPPROTO_TCP, o, v)
            self.conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            self.say(
                t="hello",
                grab="pinch" if own.PINCH else "fist",
                light=own.LIGHT,
                **({"whose": True} if own.WHOSE else {}),
                **({"teach": True} if self.teach else {}),
                **door.known(),
                **update.known(),
            )
            self.tells = bool(first.get("tells"))
            self.many = bool(first.get("many"))
            self.state = first.get("t", "")
            self.events.put(first)
            if isinstance(first.get("line"), int) and first["line"] > 1023:
                door.LINE.write_text(str(first["line"]))
            while True:
                e = self._read()
                if e.get("t") == "looking":
                    self.eyes, self.blind = time.time(), False
                    continue
                if e.get("t") == "blindfold":
                    self.eyes, self.blind = False, True
                    continue
                if e.get("t") == "dark":
                    self.dark = time.time()
                    continue
                if e.get("t") == "pace":
                    self.pace = {
                        k: round(min(e[k], 99999))
                        for k in ("looks", "look", "card")
                        if isinstance(e.get(k), (int, float)) and e[k] >= 0
                    }
                    continue
                if e.get("t") == "part":
                    continue
                if e.get("t") == "what" and e.get("files"):
                    self.parcel = bundle.Bundle(e["files"], e.get("folder"))
                if e.get("t") == "endfile":
                    self.parcel.end()
                    continue
                if e.get("t") == "nofile":
                    self.parcel.lose()
                    continue
                if e.get("t") == "apps":
                    keep_apps(e.get("list"))
                    continue
                self.events.put(e)
        except Exception as e:
            self.state = "gone"
            self.parcel.done.is_set() or self.parcel.lose()
            if not self.over:
                self.events.put({"t": "gone", "why": repr(e)})
        finally:
            self.srv.close()

    def _read(self):
        (n,) = struct.unpack(">I", self._exact(4))
        if not 17 <= n <= 1 << 23:
            raise OSError("bad size")
        p = self.box.decrypt(struct.pack(">IQ", 1, self.got), self._exact(n), None)
        self.got += 1
        if p[0] == DATA:
            self.parcel.add(p[1:])
            return {"t": "part"}
        return json.loads(p[1:]) if p[0] == JSON else {"t": "picture", "data": p[1:]}

    def give(self, item, picture):
        self.item, self.picture = item, picture
        threading.Thread(target=self._upload, daemon=True).start()

    typed = False  # something half written went along

    def _fresh(self, i):
        """Where exactly it is at this moment. Without an answer the thing itself still goes."""
        try:
            address, more = spot.fresh(i)
        except Exception as e:
            print("no place", type(e).__name__, flush=True)
            return i["value"], {}
        self.typed = bool(more.get("mail") or more.get("typed"))
        return address or i["value"], more

    def _upload(self):
        """Starts at the grab, so the item is usually there before the hand is."""
        try:
            while not self.conn or not self.state:  # still connecting
                if self.over or self.state == "gone":
                    return
                time.sleep(0.01)
            i = self.item
            address, more = self._fresh(i)
            # the picture, in case the S26 has no such app
            files = (
                i["value"]
                if i["send"] == "files"
                else [i["shot"]]
                if i["send"] == "app" and i.get("shot") and os.path.isfile(i["shot"])
                else []
            )
            # here, so a big folder never keeps the window from lifting off
            folder, files = (
                self.many
                and i["send"] == "files"
                and bundle.spread(files)
                or ("", [(pick.zipped(f) if os.path.isdir(f) else f, "") for f in files])
            )
            self._send(
                JSON,
                json.dumps(
                    {
                        "t": "item",
                        "judge": 1,
                        "send": i["send"],
                        "label": i.get("label") or "",
                        "size": sum(os.path.getsize(f) for f, _ in files),
                        **({"folder": folder} if folder else {}),
                        "at": int(i.get("at") or 0),
                        **more,
                        "page": int(i.get("page") or 0),
                        "keep": i.get("keep") or "",
                        **({"all": True} if i.get("all") else {}),
                        **(
                            {
                                "url": address,
                                "title": i.get("title") or "",
                                **({"chat": i["chat"]} if i.get("chat") else {}),
                            }
                            if i["send"] == "link"
                            else {
                                "app": i["value"],
                                "name": i["name"],
                                "store": i.get("store", True),
                            }
                            if i["send"] == "app"
                            else {"text": i["value"]}
                            if i["send"] == "text"
                            else {"urls": i["value"], "front": i["front"], "title": i["title"]}
                            if i["send"] == "tabs"
                            else {}
                        ),
                    }
                ).encode(),
            )
            pic = self.picture() if callable(self.picture) else self.picture
            if pic:
                self._send(CARD, pic)
            whole, sent, told = max(1, sum(os.path.getsize(f) for f, _ in files)), 0, 0.0
            for f, place in files:
                self._send(
                    JSON,
                    json.dumps(
                        {
                            "t": "file",
                            "name": os.path.basename(f),
                            **({"in": place} if place else {}),
                        }
                    ).encode(),
                )
                with open(f, "rb") as h:
                    while part := h.read(1 << 18):
                        self._send(DATA, part)
                        self.moved = now = time.time()
                        sent += len(part)
                        if self.tell and now - told > 0.12:
                            told = now
                            self.tell(sent / whole)
                self._send(JSON, b'{"t": "endfile"}')
            self._send(JSON, b'{"t": "all"}')
            self.uploaded = time.time()
        except LineGone:
            pass  # the reader reports it
        except Exception as e:  # never leave the phone waiting for something that will not come
            self.events.put({"t": "failed", "why": trouble(e), "error": type(e).__name__})

    def event(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def stop(self, cancel=False):
        if cancel:
            self.say(t="cancel")
        self.over = True
        if self.conn:
            try:
                self.conn.shutdown(socket.SHUT_WR)
            except OSError:
                pass


def style(item, ctx):
    """What lifts off the screen: the real window, or a small card when the item has no window that
    can be seen."""
    tab, cls = item.get("tab"), (ctx.get("wm_class") or "").lower()
    if (
        tab
        and tab.get("active")
        and (
            (pick.is_browser(cls) and (tab.get("focused") or same(ctx.get("title"), tab)))
            or window_of(tab, ctx)
            or not cls
            and tab.get("focused")
        )
    ):
        return (
            "window"  # without a word from the desktop, Chrome still knows its window is in front
        )
    if item["kind"] in (
        "open file",
        "open folder",
        "screenshot",
        "app",
        "text",
        "page in app",
        "call",
    ) or (item["kind"] == "song" and "spotify" in cls):
        return "window"
    return "item"


def same(title, tab):
    return pick.shows(title, tab)


def window_of(tab, ctx):
    """The full title of the visible window that shows this tab, also when another window is in
    front."""
    return next(
        (
            w
            for w in ctx.get("windows") or []
            if (
                "Chrom" in w
                or w == ctx.get("title")
                and pick.is_browser((ctx.get("wm_class") or "").lower())
            )
            and same(w, tab)
        ),
        None,
    )


def picture(item, ctx, look, now=None):
    """A small JPEG for the phone's card. `now` is the picture made at the grab, newer than the one
    from the shortcut. Without one the card shows only the name."""
    if item.get("secret"):
        return None
    try:
        return _picture(item, ctx, look, now)
    except Exception as e:
        print("no picture", repr(e), flush=True)


def _picture(item, ctx, look, now):
    import cv2

    if now:
        end = time.time() + 1
        while not os.path.exists(now) and time.time() < end:
            time.sleep(0.01)
        if os.path.exists(now):
            ctx = {**ctx, "shot": now}
    src = (
        item["value"][0]
        if item["send"] == "files"
        and look == "item"
        and str(item["value"][0]).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))
        else ctx.get("shot")
        if look != "item"
        else None
    )
    im = cv2.imread(src) if src else None
    if im is None:
        return None
    if look == "window" and item.get("tab"):
        im = im[top(item["tab"], im.shape[0]) :]
    if now:
        Path(now).unlink(missing_ok=True)
    k = 900 / max(im.shape[:2])
    if k < 1:
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    ok, j = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return j.tobytes() if ok else None


def top(tab, height=None):
    """Height of the tab strip and address bar: in window units, or in pixels of a picture that is
    `height` tall."""
    whole = tab.get("windowHeight") or 0
    t = max(0, whole - (tab.get("height") or whole))
    return int(t * height / whole) if height and whole else t


class Judge:
    """Which camera the hand is really facing. Each side sends a score (hand.score): size, how
    straight the hand and the face look at it."""

    # the hand often hides for a moment while it opens; a camera that only sees it from the side
    # waits this long before it takes over, longer when it sees it much worse, and hardly at all
    # when it sees it well
    AWAY, FAR, LEFT = (
        0.5,
        1.2,
        0.12,
    )
    # seconds without a hand; how much better the other must be; and for how long
    LOST, BETTER, SURE = (
        0.3,
        1.15,
        0.08,
    )
    # a hand counts as opened after a clear fist and this long open; without a clear fist it takes
    # longer
    FIST, OPEN, PLAIN = (
        0.15,
        0.2,
        0.45,
    )
    RUSH = 0.8  # picture widths a second: a fist that moves this fast is a blur and can look open
    # only for the grab. Real grabs scored .41 and up at the laptop, wrong ones .09 and .33. A
    # weaker fist, or one both cameras see about as well, waits this long for the other camera; a
    # find younger than BRIEF proves nothing yet; and how long a find counts
    WEAK, WAIT, BRIEF, FRESH = (
        0.4,
        0.4,
        0.15,
        0.5,
    )

    def __init__(self, now="laptop", usual=None):
        """usual: what each camera scores when the hand really is at it. A phone in front of you
        sees a hand far bigger than a camera at the side of the desk."""
        self.usual = usual or {"laptop": 1, "phone": 1}
        self.s, self.now, self.lead, self.moved = {}, now, None, 0

    def feed(self, side, shape, score, t, x=None):
        o = self.s.get(side)
        score /= self.usual[side]
        if shape == "none":
            return
        if o is None or t - o["t"] > self.LOST:
            again = o if o and t - o["t"] < 1.5 else {}  # it was only out of view for a moment
            o = self.s[side] = {
                "t": t,
                "shape": shape,
                "score": score,
                "armed": again.get("armed", False),
                "since": t,
                "closed": again.get("closed") or t,
                "proof": 0,
                "x": x,
                "rush": 0,
                "born": t,
                "clear": score,
            }
        if shape != o["shape"]:
            o["since"] = t
        dt = min(0.1, t - o["t"])
        if x is not None and o["x"] is not None and dt > 0.005:
            o["rush"] += (abs(x - o["x"]) / dt - o["rush"]) * 0.4
        o["x"] = x
        if shape == "open":
            o["proof"] += dt if o["rush"] < self.RUSH else 0
        elif shape == "fist":
            o["proof"] = max(0, o["proof"] - 2 * dt)
        # how well it is seen now, whatever its shape
        o["clear"] += (score - o["clear"]) * (1 - math.exp(-(t - o["t"]) / 0.1))
        if shape == "fist":
            k = 1 - math.exp(-(t - o["t"]) / 0.1)
            o["score"] += (
                score - o["score"]
            ) * k  # an opening hand looks bigger, so it no longer counts
            if t - o["since"] >= self.FIST:
                o["armed"] = True
        if shape == "open":
            o["closed"] = None
        elif o["closed"] is None:
            o["closed"] = t
        elif t - o["closed"] >= 0.6:
            o["armed"] = True  # closed for long, though blurred by the movement
        o["t"], o["shape"] = t, shape

    def grab(self, side, t, looks=True):
        """Before anything is held: may this fist take what is on this screen? True: now. False: the
        hand is really at the other screen. None: not sure yet, ask again.
        looks: the other camera is on. Without it there is nothing to wait for."""
        o, p = self.s.get(side), self.s.get("phone" if side == "laptop" else "laptop")
        if self.shape(side, t) != "fist":
            return None
        if p and t - p["t"] > self.FRESH:
            p = None
        if p and p["clear"] > self.BETTER * o["clear"]:
            return False if p["t"] - p["born"] >= self.BRIEF else None
        if (not p or o["clear"] >= p["clear"] and o["t"] - o["born"] >= self.BRIEF) and (
            o["clear"] >= self.WEAK or not looks
        ):
            return True
        return True if t - o["since"] >= self.WAIT else None

    def clear(self, t):
        return [
            round(o["clear"], 2) if (o := self.s.get(k)) and t - o["t"] <= self.FRESH else None
            for k in ("laptop", "phone")
        ]

    def holds(self, side, t):
        """Something is being carried here. A moving fist is often blurred, so it need not be a
        perfect one."""
        o = self.s.get(side)
        return (
            bool(o)
            and self.shape(side, t) in ("fist", "between")
            and (
                o["armed"]
                or o["closed"] is not None
                and t - o["closed"] >= 0.2
                or not self.seen("phone" if side == "laptop" else "laptop", t, 0.35)
            )
        )

    def opened(self, side, t):
        """A hand that comes into view half seen or blurred can look open for a moment, so it must
        stay open. An open hand held up always counts in the end."""
        o = self.s.get(side)
        return (
            bool(o)
            and self.shape(side, t) == "open"
            and o["proof"] >= (self.OPEN if o["armed"] else self.PLAIN)
        )

    def grabbed(self, side, t):
        o = self.s.get(side)
        return bool(o) and self.shape(side, t) == "fist" and o["armed"]

    def seen(self, side, t, ago):
        o = self.s.get(side)
        return bool(o) and t - o["t"] <= ago

    def shape(self, side, t):
        o = self.s.get(side)
        return o["shape"] if o and t - o["t"] <= self.LOST else "none"

    def owner(self, t):
        on = [k for k in ("laptop", "phone") if self.shape(k, t) != "none"]
        if len(on) == 2 and self.now:
            o, p = self.s[self.now], self.s["phone" if self.now == "laptop" else "laptop"]
            if (
                t - o["t"] > self.LEFT
                and t - p["t"] < 0.1
                and p["score"] >= 0.6 * o["score"]
                and p["shape"] != "open"
            ):
                on.remove(self.now)
        if len(on) < 2:
            self.lead = None
            if not on:
                return None
            o = self.s.get(self.now) if self.now and on[0] != self.now else None
            if o:
                well = self.s[on[0]]["score"] / (o["score"] or 1)
                if t - o["t"] < (self.FAR if well < 0.3 else self.AWAY if well < 0.6 else 0):
                    return self.now
            self.now = on[0]
            return self.now
        if self.now is None:
            self.now = max(on, key=lambda k: self.s[k]["score"])
        other = "phone" if self.now == "laptop" else "laptop"
        if (
            self.shape(other, t) == "open"
            or self.shape(self.now, t) == "open"
            or self.s[other]["score"] < self.BETTER * self.s[self.now]["score"]
        ):
            self.lead = None
        elif self.lead is None:
            self.lead = t
        elif t - self.lead >= self.SURE and (
            t - self.moved > 0.35 or self.s[other]["score"] > 2 * self.s[self.now]["score"]
        ):
            self.now, self.lead, self.moved = other, None, t
        return self.now


def hands_of(e):
    """The hands in one message of the phone, the way whose.py takes them. Whatever isn't a number
    is left out."""
    num = lambda v, low=-9, high=9: (
        min(high, max(low, float(v))) if isinstance(v, (int, float)) and v == v else 0.0
    )

    def one(o):
        k, tall = o.get("k"), num(e.get("tall") or 4 / 3, 0.4, 3)
        wide = min(1, 1 / tall)
        high = min(1, tall)  # both as a share of the longer side
        return dict(
            shape=o.get("shape") if o.get("shape") in ("fist", "open") else "between",
            x=num(o.get("x")) * wide,
            y=num(o.get("y", 0.5)) * high,
            raw=num(o.get("x")),
            size=num(o.get("size") or 0.2, 0.001, 2),
            side=num(o.get("side"), -1, 1),
            sure=o.get("sure") if isinstance(o.get("sure"), bool) else None,
            knuckles=[(num(a) * wide, num(b) * high) for a, b in zip(k[::2], k[1::2])]
            if isinstance(k, list) and len(k) == 8
            else None,
        )

    return [one(e), *(one(o) for o in (e.get("more") or [])[:3] if isinstance(o, dict))]


LEVELS = Path.home() / ".cache/grab-throw/levels.json"


def usual():
    try:
        return {"laptop": 0.06, "phone": 0.14, **json.loads(LEVELS.read_text())}
    except (OSError, ValueError):
        return {"laptop": 0.06, "phone": 0.14}


def learn(side, judge):
    """At a grab the hand really is at that screen, so this is what its camera usually scores."""
    u, (low, high) = usual(), {"laptop": (0.03, 0.15), "phone": (0.07, 0.3)}[side]
    now = judge.s[side]["score"] * judge.usual[side]
    u[side] = round(min(high, max(low, u[side] + (now - u[side]) * 0.3)), 4)
    try:
        LEVELS.write_text(json.dumps(u))
    except OSError:
        pass


class Held:
    """A window in the hand, between the two screens. It is in one place only: the other screen
    shows it after it has left this one."""

    # seconds without any hand (time to walk to another room); at all; and to fly off one screen
    WAIT, WHOLE, GAP = (
        {"laptop": 12, "phone": 90},
        200,
        0.1,
    )
    whose = None  # which hand has it, see whose.py
    CLASH = 0.6  # seconds the other camera may lag behind
    refused = 0
    opening = sends = away = resting = False
    goes = row = out = None
    # away: the phone was asleep or not there, so it can land later. here: when this camera last saw
    # the hand
    here = 0

    def begin(self, at, x, phone, judge):
        self.at, self.x, self.phone, self.judge, self.side, self.soon = (
            at,
            x,
            phone,
            judge,
            "right",
            [],
        )
        self.places = {"laptop": None, "phone": None}
        self.raw = self.far = None
        try:
            self.where = float(SIDE.read_text())
        except (OSError, ValueError):
            self.where = 0
        self.since = self.start = time.time()
        self.answered = phone.state == "ready" or getattr(phone, "nobody", False)
        self.trace = []

    def heard(self, e):
        return None

    def stuck(self, now):
        return now - self.start > 380

    def way(self, new):
        """Which side of the laptop the S26 stands on, from where the hand is when each of them
        holds the window. Learned once, kept for next time."""
        old = self.places["phone" if new == "laptop" else "laptop"]
        if self.raw is not None and old is not None:
            d = (self.raw - old) * (1 if new == "phone" else -1)
            if abs(d) > 0.06:
                self.where += (max(-1, min(1, d * 5)) - self.where) * 0.6
        self.side = "left" if self.where < 0 else "right"

    def keep_side(self):
        try:
            SIDE.write_text(f"{self.where:.2f}")
        except OSError:
            pass

    def hand(self, shape, gone, x, y, score=0, raw=None):
        """Called for every camera picture. Returns None while carrying, else how it ended: back,
        opened, or a problem text."""
        now = time.time()
        while e := self.phone.event():
            t = e.get("t")
            if t == "see":
                self.see(e, now)
            elif t == "ready":
                self.answered = True
            elif (
                self.row
                and self.at == "laptop"
                and not self.opening
                and t in ("locked", "nocamera", "covered", "gone", "left")
            ):
                # another device can still have it
                self.out, self.away = (
                    self.OUT.get(t),
                    t in ("locked", "gone") and not self.answered,
                )
            elif t == "locked":
                self.away = True
                return self.back(own.words("{phone} is locked. Unlock it, then grab again."))
            elif t == "nocamera":
                return self.back(own.words("Allow the camera in the Athena app on {phone}."))
            elif t == "covered" and not self.answered:
                return self.back(
                    own.words(
                        "{phone} is showing something that lets nothing else in front. Go to its home screen, then grab again."
                    )
                )
            elif t == "gone" and not self.answered:
                self.away = True
                # nothing will come any more
                return self.back(own.words("{phone} didn't answer. Unlock it and check its Wi-Fi."))
            elif t in ("left", "gone") and self.answered:
                return self.back(own.words("{phone} let go of it, so it is back here."))
            elif how := self.heard(e):
                return how
        while self.soon and now >= self.soon[0][0]:
            self.soon.pop(0)[1]()
        if self.opening:
            return self.back(own.words("{phone} took too long.")) if self.stuck(now) else None
        if not gone and shape != "none":
            if not self.whose or self.whose.lets("laptop", now):
                self.judge.feed("laptop", shape, score, now, raw)
            self.x, self.y, self.raw = x, y, raw
            if raw is not None:
                o = self.places[self.at]
                self.places[self.at] = raw if o is None else o + (raw - o) * 0.1
            self.here, self.resting = now, False
            if self.at == "laptop":
                self.card.move(x, y)
                if self.row and not self.soon:
                    self.row.hand(x, now)
        # a hand that was lost in the middle is often back at once
        elif (
            self.at == "laptop"
            and self.here
            and not self.resting
            and not self.soon
            and now - self.here > (1.2 if not 0.2 < self.x < 0.8 else 2.5)
        ):
            self.resting = True
            self.card.ask(do="rest", side="left" if self.x < 0.5 else "right")
        # Both cameras tell what they see; the one the hand is really facing has the window, and
        # only its open hand counts.
        who = self.judge.owner(now)
        mine, theirs = self.judge.shape("laptop", now), self.judge.shape("phone", now)
        if len(self.trace) < 80 and (not self.trace or now - self.trace[-1][0] > 0.25):
            # the last two must grow and shrink together
            self.trace.append(
                (
                    now,
                    *(
                        round(self.judge.s[k]["score"], 2)
                        if self.judge.shape(k, now) != "none"
                        else None
                        for k in ("laptop", "phone")
                    ),
                    self.at,
                    raw if raw is None else round(raw, 2),
                    self.far and round(self.far, 2),
                )
            )
        if who:
            self.since = now  # nobody sees the hand: the window simply waits where it is
        if who == self.at and not self.soon:
            other = "phone" if who == "laptop" else "laptop"
            if (
                self.judge.opened(who, now)
                or (
                    self.judge.opened(other, now)
                    and self.judge.shape(who, now) in ("between", "none")
                )
            ) and self.may_land(who, other, now):
                return self.land(who, now)
        if self.whose:
            self.doubts(now)
        if (
            who == "laptop"
            and self.at == "phone"
            and (self.judge.holds("laptop", now) or self.judge.opened("laptop", now))
            and self.can_leave()
        ):
            self.go("laptop", now)
        elif (
            who == "phone"
            and self.at == "laptop"
            and (self.judge.holds("phone", now) or self.judge.opened("phone", now))
        ):
            self.go("phone", now)
        if getattr(self.phone, "blind", False) and self.sends and self.answered:
            self.unseen(now)
        if self.goes and now >= self.goes:
            self.goes = None
            return self.land("phone", now)
        if now - self.since > self.WAIT[self.at]:
            self.away = not self.answered
            return self.back(
                own.words(self.out)
                if self.out
                else None
                if self.answered
                else own.words("{phone} didn't answer. Unlock it and check its Wi-Fi.")
            )
        return self.back() if now - self.start > self.WHOLE else None

    def go(self, new, now):
        """Off one screen, and a moment later onto the other."""
        self.way(new)
        self.at = new
        if new == "laptop":
            self.phone.say(t="drop", side=self.side)
            self.soon = [(now + self.GAP, self.arrive)]
        else:
            self.card.ask(do="off", side=self.side)
            self.soon = [(now + self.GAP, lambda: self.phone.say(t="hold", side=self.side))]

    # Whose hand it is

    def home(self):
        return "laptop" if self.sends else "phone"

    def stays(self, who):
        # nothing leaves then. On another computer's spot in the row it does, though the hand is
        # still here
        return who == self.home() and not (who == "laptop" and self.row and self.row.chosen())

    def see(self, e, now):
        """What the phone's camera saw. An older app only tells the shape, so there a fist must come
        first and nothing more is known."""
        shape, score, x = e["shape"], e["score"], e.get("x")
        if self.whose:
            if "near" in e:
                self.whose.felt("phone", e["near"] is True, now)
            hands = hands_of(e)
            i = self.whose.feed("phone", hands, now, old="side" not in e, choose=True)
            if i:
                # the phone followed another hand than the one that has it
                shape, x, score = (
                    hands[i]["shape"],
                    hands[i]["raw"],
                    score * hands[i]["size"] / (hands[0]["size"] or 1),
                )
            self.changed(now)
            if not self.whose.lets("phone", now):
                return
        self.judge.feed("phone", shape, score, now, x)
        self.far = x

    def saw(self, hands, now, first=True):
        """What the laptop's camera saw, just before hand() hears of the one it follows."""
        if not self.whose:
            return
        self.whose.feed("laptop", hands, now, first=first)
        self.changed(now)
        k = self.whose.main.get("laptop")
        if (
            first
            and hands
            and not k.ok
            and (o := next((q for q in self.whose.tracks["laptop"] if q.ok and q.t == now), None))
        ):
            # the eyes went to another hand while the right one is there
            self.given("laptop", o.x, o.y)

    def changed(self, now):
        """A fist bump: said on both screens, and heard."""
        if self.whose.gave:
            at, x, y = self.whose.gave
            self.whose.gave = None
            self.tell("gave", at, x, y)
            self.given(at, x, y)

    def given(self, camera, x, y):
        pass  # throw.py turns the laptop's eyes to that hand

    SAID = {"gave": "It's in the other hand now", "other": "That isn't the hand that grabbed it"}

    def tell(self, what, camera, x=None, y=None):
        self.refused += what == "other"
        if self.phone.state == "ready":
            self.phone.say(
                t="whose",
                say=what,
                text=self.SAID[what],
                **(
                    {"x": round(x, 3), "y": round(y, 3)}
                    if x is not None and camera == "phone"
                    else {}
                ),
            )
        threading.Thread(
            target=self.show, args=(self.SAID[what], what == "gave"), daemon=True
        ).start()

    def show(self, text, loud=False):
        sign(text)

    def may_land(self, who, other, now):
        """The hand is open. Is it the one that has it? Going back to where it came from needs less:
        nothing leaves then."""
        if not self.whose:
            return True
        there = self.judge.opened(who, now)
        said = self.whose.says(who if there else other, now)
        if said == "new":
            return self.whose.late(who if there else other, now)
        if not there and self.whose.says(who, now) in ("other", "new"):
            return False
        if said == "unsure":
            # nothing speaks against it, and nobody is ever asked: a throw is one movement
            return self.stays(who) or self.whose.alone(who if there else other, now)
        return said == "same" and (self.stays(who) or not self.whose.waits(who if there else other))

    def land(self, who, now):
        return self.land_laptop() if who == "laptop" else self.land_phone()

    def doubts(self, now):
        """A hand was opened and nothing came of it, so the person hears why."""
        for camera in ("laptop", "phone"):
            k = self.whose.main.get(camera)
            said = self.whose.says(camera, now)
            if camera in self.whose.old or not k or k.told or k.shape != "open" or said == "none":
                continue
            if said == "new":
                continue
            if (
                self.stays(camera)
                and said != "other"
                or said == "same"
                and k.clash < self.CLASH
                or k.opened < 0.35
            ):
                continue
            if said == "unsure" and self.whose.alone(camera, now):
                continue  # it is about to land
            k.told = True
            if not self.stays(camera):
                self.tell("other", camera)

    def unseen(self, now):
        """The phone's camera is busy, so only this one sees the hand. When it carries the window
        out of the picture, it goes to the phone and opens there."""
        if self.at == "phone":
            if self.judge.seen("laptop", now, 0.1):
                self.goes = None
        elif (
            not self.soon
            and (o := self.judge.s.get("laptop"))
            and o["armed"]
            and o["shape"] != "open"
            and now - o["t"] > (0.4 if self.raw is not None and not 0.2 < self.raw < 0.8 else 1.1)
        ):
            self.at = "phone"
            self.card.ask(do="off", side=self.side)
            self.soon = [(now + self.GAP, lambda: self.phone.say(t="hold", side=self.side))]
            self.goes = now + 0.6

    def by_itself(self):
        """The whole way without a hand. It waits until the other side is ready, then goes there and
        opens."""
        new = "phone" if self.at == "laptop" else "laptop"
        began = time.time()
        slow = False
        while not (self.phone.state == "ready" and self.can_leave() and time.time() - began > 0.35):
            if (how := self.hand("none", 0, 0.5, 0.45)) is not None:
                return how
            if not slow and new == "phone" and time.time() - began > 0.8:
                slow = True
                self.card.ask(do="busy")
            time.sleep(0.02)
        self.way(new)
        self.at = new
        if new == "phone":
            self.card.ask(do="off", side=self.side)
            time.sleep(self.GAP)
            self.phone.say(t="hold", side=self.side)
        else:
            self.phone.say(t="drop", side=self.side)
            time.sleep(self.GAP)
            self.arrive()
        end = time.time() + 0.55  # long enough to see it arrive
        while time.time() < end:
            if (how := self.hand("none", 0, 0.5, 0.45)) is not None:
                return how
            time.sleep(0.02)
        how = self.land_phone() if new == "phone" else self.land_laptop()
        while how is None:
            time.sleep(0.02)
            how = self.hand("none", 0, 0.5, 0.5)
        return how

    def can_leave(self):
        return True

    OUT = {
        "locked": "{phone} is locked. Unlock it, then grab again.",
        "nocamera": "Allow the camera in the Athena app on {phone}.",
        "gone": "{phone} didn't answer. Unlock it and check its Wi-Fi.",
        "covered": "{phone} is showing something that lets nothing else in front. Go to its home screen, then grab again.",
    }

    def arrive(self):
        self.resting = False
        self.row and self.row.fresh()
        self.card.ask(do="on")
        self.card.move(self.x, self.y)


class Carry(Held):
    """From the laptop to the S26."""

    sends = True

    def __init__(self, item, ctx, x, y, phone, judge=None, card=None):
        self.item, self.ctx, self.look = item, ctx, style(item, ctx)
        self.card = card or Card()
        self.y = y
        m = {"do": "grab", "x": x, "y": y}
        now = None
        if self.look == "window":
            now = m["shot"] = str(pick.RUN / f"grab-{time.time_ns()}.png")
            if item.get("tab") and (w := window_of(item["tab"], ctx)):
                m["title"] = w
        if self.look == "item":
            m["item"] = {
                "label": item.get("label") or item["kind"],
                **({"path": item["value"][0]} if item["send"] == "files" else {}),
            }
        if not self.card.ask(**m):
            raise OSError("no card")
        self.begin("laptop", x, phone, judge or Judge())
        self.row = aim.row(self.card)
        phone.give(
            dict(item, keep=recent.leaving(item, ctx)), lambda: picture(item, ctx, self.look, now)
        )

    def heard(self, e):
        if e.get("t") == "opened":
            if e.get("how") in ("picture", "missing"):
                self.missing = e["how"] == "missing"
                self.item = dict(self.item, kind="screenshot")  # so the app stays here
            return self.opened()
        if e.get("t") == "away":
            self.away = True
            return self.back(e["why"])  # another computer that sleeps
        if e.get("t") == "failed":
            self.fault = e.get("error")
            return self.back(e.get("why") or own.words("{phone} could not open it."))

    def land_laptop(self):
        m = self.row and self.row.chosen()
        if self.row and self.row.seen:
            from athena import mates

            mates.aim(m["id"] if m else "")
        if m:
            return self.throw_to(m)
        if self.row and self.row.seen or not self.out:
            self.away = False
            return self.back()
        return self.back(own.words(self.out))

    def throw_to(self, m):
        """The hand opened on the name of another computer. The phone hears that it is over, and
        from here on that computer is the other side."""
        from athena import mates

        self.phone.stop(cancel=True)
        self.phone = mates.Far(m)
        own.NAMES["phone"], self.away, self.out, self.answered = m["name"], False, None, True
        self.phone.give(self.item)
        self.phone.start()
        self.at = "phone"
        self.card.ask(do="off", side="right")
        return self.land_phone()

    ANSWER = 8  # seconds the phone has to say that it opened, once it has everything

    def land_phone(self):
        self.opening = True
        self.let_go = time.time()
        self.phone.say(t="open")
        if self.item["send"] == "files" and not self.phone.uploaded:
            self.phone.tell = wrapped
            wrapped(0)

    def unwrap(self):
        if getattr(self.phone, "tell", None) is wrapped:
            self.phone.tell = None
            wrapped(None)

    def stuck(self, now):
        """A big file may take many minutes, as long as it keeps moving."""
        if self.phone.uploaded:
            # a browser that is only starting takes its time
            return now - max(self.phone.uploaded, self.let_go) > (
                40 if self.item["send"] == "tabs" else self.ANSWER
            )
        moved = getattr(self.phone, "moved", None)
        return now - max(moved or 0, self.let_go) > (60 if moved else 380)

    def back(self, why=None):
        if self.at == "phone" and not self.opening and self.phone.state == "ready":
            self.phone.say(t="drop", side=self.side)
            time.sleep(0.2)  # it flies off there before it is back here
        self.phone.stop(cancel=True)
        self.unwrap()
        self.card.ask(do="back")
        time.sleep(0.4)
        self.card.leave()
        return why or "back"

    def opened(self):
        """Only now does it leave the laptop. Files themselves are never touched."""
        self.phone.stop()
        self.unwrap()
        tab, kind = self.item.get("tab"), self.item["kind"]
        if kind == "call":
            from athena import talk

            self.card.ask(do="back")
            time.sleep(0.4)
            self.card.leave()
            good, said = talk.move(self.item, self.ctx)
            diary.note("call to the phone", moved=good, why=said)
            return "opened" if good else said
        if (
            kind in ("screenshot", "text", "page in app")
            or self.item.get("stay")
            or getattr(self.phone, "typed", False)
        ):
            self.card.ask(do="back")
            # a laptop-only app: the phone got a picture, the app stays. So does what is half
            # written, until it is sent from one of the two
            time.sleep(0.4)
        elif kind == "tabs":
            self.closing = "tabs" if pick.close_tabs(tab, self.item["tabs"]) else "tabs failed"
            self.card.ask(do="close", window=False)
        else:
            address, cls = (
                self.item.get("address", self.item["value"]),
                self.ctx.get("wm_class") or "",
            )
            if tab and "id" not in tab and not pick.is_fox(cls.lower()):
                tab = pick.tab_again(tab, address, self.ctx.get("pid"))
            if tab and "id" not in tab and self.look == "window" and pick.web_app(cls):
                tab = dict(tab, alone=True)  # an installed web app has no other tabs
            # the add-on is silent, so the window gets Ctrl+W
            by_key = bool(tab) and "id" not in tab
            closed = None
            # the tab goes, and the window comes back with the others
            others = bool(tab) and not tab.get("alone")
            if others and "id" in tab:
                closed = pick.close_tab(tab, address)
            self.card.ask(
                do="close",
                window=self.look == "window" and not others,
                **({"key": tab["title"]} if by_key and self.look == "window" else {}),
            )
            if tab and "id" in tab and not others and self.look != "window":
                closed = pick.close_tab(tab, address)
            # for the diary
            self.closing = (
                "keys"
                if by_key and others
                else "window"
                if closed is None
                else "tab"
                if closed
                else "tab failed"
            )
        if kind == "song" or self.item.get("pause"):
            pick.pause_music()
        self.card.leave()
        return "opened"


def rounded(jpg):
    """The phone's screen as a card: smaller, so the desktop loads it at once, and with round
    corners like the phone's own."""
    import cv2, numpy as np

    im = cv2.imread(str(jpg))
    if im is None:
        return jpg
    k = 1100 / im.shape[0]
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    h, w = im.shape[:2]
    r = int(w * 0.085)
    mask = np.zeros((h * 2, w * 2), np.uint8)
    R = 2 * r
    cv2.rectangle(mask, (R, 0), (2 * w - R, 2 * h), 255, -1)
    cv2.rectangle(mask, (0, R), (2 * w, 2 * h - R), 255, -1)
    for c in ((R, R), (2 * w - R, R), (R, 2 * h - R), (2 * w - R, 2 * h - R)):
        cv2.circle(mask, c, R, 255, -1)
    out = jpg.with_name("from-phone.png")
    cv2.imwrite(
        str(out),
        np.dstack([im, cv2.resize(mask, (w, h), interpolation=cv2.INTER_AREA)]),
        [cv2.IMWRITE_PNG_COMPRESSION, 1],
    )
    out.chmod(0o600)
    return out


MEET = ("com.google.android.apps.tachyon", "com.google.android.apps.meetings")


class Bring(Held):
    """From the S26 to the laptop. The card is a picture of the S26's screen; the real thing opens
    here."""

    item, look = {"kind": "from the phone"}, "phone"

    def __init__(self, phone, judge, card=None):
        self.card = card or Card()
        self.y, self.what, self.shot, self.card_pic, self.made, self.found, self.ready = (
            0.5,
            None,
            None,
            None,
            False,
            None,
            threading.Event(),
        )
        self.begin("phone", 0.5, phone, judge)
        self.asked = phone.state == "ready"
        self.asked and phone.say(t="grab")

    def heard(self, e):
        if e.get("t") == "what":
            if e.get("paper") == "none":
                return self.back(
                    own.words("Take the picture of the page on {phone} first, then throw it.")
                )
            if e.get("paper") == "reading":
                return self.back(
                    own.words("{phone} is still reading the page. Throw it again in a moment.")
                )
            if e.get("home"):
                return self.back(
                    own.words(
                        "Only the home screen is open on {phone}. Open what you want to bring, then grab it."
                    )
                )
            self.what = e
            threading.Thread(target=self._find, daemon=True).start()
        elif e.get("t") == "picture":
            self.shot = pick.RUN / "from-phone.jpg"
            self.shot.touch(0o600)
            self.shot.write_bytes(e["data"])
            self.card_pic = rounded(self.shot)
        elif e.get("t") == "asleep":
            return self.back(
                own.words(
                    "{phone} can't see its own screen. In the Athena app there, turn step 4 off and on."
                )
            )
        elif e.get("t") == "failed":
            return self.back(
                e.get("why") or own.words("{phone} couldn't see what is open there. Try again.")
            )
        elif e.get("t") == "blind":
            return self.back(
                own.words(
                    "Turn on step 4 in the Athena app on {phone}, so it can see its own screen."
                )
            )

    def _find(self):
        from athena import bring

        try:
            if self.what.get("copied") == "text" and not pick.web(self.what.get("text")):
                from athena import box

                self.typing = box.Typing(str(self.what.get("text") or ""))
            self.found = bring.find(self.what)
        except Exception:
            self.found = None
        self.ready.set()

    def can_leave(self):
        if not self.asked and self.phone.state == "ready":
            self.asked = True
            self.phone.say(t="grab")  # it was still connecting
        return self.card_pic is not None

    def arrive(self):
        if self.made:
            return super().arrive()
        self.begin_call()
        self.made = self.card.ask(
            do="grab",
            picture=str(self.card_pic),
            side="left" if self.side == "left" else "right",
            x=self.x,
            y=self.y,
        )
        if not self.made:
            self.card.ask(do="back")

    def land_phone(self):
        return self.back()

    def land_laptop(self):
        from athena import bring

        self.ready.wait(9)  # longer only when the phone is still looking for the file
        w = self.what or {}
        hidden = own.words(
            f"{w.get('label') or 'This app'} keeps this screen private, and there is nothing like it on the laptop. It stays on {{phone}}."
        )
        # a meeting that others can join too goes on here by its address
        if w.get("call") and not (
            w.get("meeting") and self.found and self.found[0] in ("page", "address")
        ):
            if w.get("app") in MEET:
                return self.back(
                    own.words(
                        "Meet isn't showing the meeting's code, so the call stays on {phone}. Tap the meeting's name there, then grab again."
                    )
                )
            return self.take_call()
        if w.get("webcam"):
            return self.be_webcam()
        if not self.found and w.get("private"):
            return self.back(hidden)
        if w.get("lost") == "ask" and not w.get("url"):
            return self.back(
                own.words(
                    "Athena may not look for files on {phone} yet. Open Athena there and tap “Find the PDF you're reading”, then throw it again."
                )
            )
        if w.get("copied") == "file" and not w.get("file"):
            return self.back(
                own.words("What you copied on {phone} did not come through. Try again.")
            )
        self.card.ask(do="land")
        if w.get("copied") == "text":
            return self.take_copy(w)
        if w.get("file"):
            name = getattr(self.phone.parcel, "label", None) or parcel.safe(w["file"])
            here = self.phone.parcel.wait(
                int(w.get("size") or 0), lambda share: wrapped(share, name)
            )
            wrapped(None)
            if not here:
                return self.back(
                    own.words(
                        f"{self.phone.parcel.why or 'The file did not come through'}, so it is still on {{phone}}. Try again."
                    )
                )
            self.found = "file", self.phone.parcel.keep(name)
        since = time.time()
        good, picture = bring.show(self.found, self.what or {}, self.shot)
        c = good and not picture and self.found and self.found[0] in ("site", "app") and chat.of(w)
        # a chat program of the laptop's own can't be asked
        c = (
            c
            if c and (c.get("unsaid") or self.found[0] == "site" or "/chrome-" in self.found[1])
            else None
        )
        diary.note(
            "from the phone",
            app=w.get("app"),
            chat=diary.chat_facts(w.get("chat")),
            asked=bool(c),
            found=self.found and self.found[0],
            good=good,
        )
        if c:
            chat.begin(c)
        letter = good and self.found and self.found[1] == chat.COMPOSE and chat.letter(w)
        later = good and not picture and spot.after(w, self.found)
        if letter:
            chat.begin(letter)
        if later:
            spot.begin(later)
        self.item = {
            "kind": "from the phone"
            + (
                ", chat"
                if c
                else ", picture"
                if picture
                else ", file"
                if w.get("file")
                else ", file not found"
                if w.get("lost")
                else ""
            )
        }
        self.phone.say(t="landed" if good else "stay")
        good or self.card.ask(do="gone")
        good and bring.ask_later(self.found, self.what or {}, self.shot)
        time.sleep(0.45)
        self.phone.stop()
        self.card.leave()
        if good and w.get("more"):
            bring.tell("Only the first of the copied files came. Throw the others one by one.")
        good and recent.received(w, self.found, picture)
        if (
            good
            and not picture
            and not w.get("call")
            and not w.get("copied")
            and not letter
            and not w.get("typed")
        ):
            self.close_there(w.get("app"))
        good and undo.came(w, since, getattr(self, "closing", None))
        return "opened" if good else hidden if w.get("private") else "The laptop could not open it."

    def be_webcam(self):
        """The camera app was thrown: the phone becomes this laptop's webcam. It calls the door
        itself once its camera app is closed, see webcam.py."""
        if sys.platform != "linux":
            return self.back("The phone can be the webcam of a Linux laptop only, for now.")
        from athena import webcam

        kind, _, why = webcam.where()
        diary.note("webcam", kind=kind)
        if not kind:
            return self.back(why)
        self.item = {"kind": "from the phone, webcam"}
        self.card.ask(do="land")
        self.phone.say(t="landed", webcam=True)
        time.sleep(0.45)
        self.phone.stop()
        self.card.ask(do="gone")
        self.card.leave()
        return "opened"

    def take_copy(self, w):
        """Copied text is ready to paste here. A copied link opens as well."""
        from athena import bring

        here = self.card.ask(do="copy", text=str(w.get("text") or ""))
        page = self.found and self.found[0] == "page"
        good = bring.show(self.found, w, None)[0] if page else here
        diary.note("copied", link=bool(page), copied=here, good=good)
        if not good:
            return self.back(
                own.words("The laptop could not take what you copied, so it is still on {phone}.")
            )
        recent.received(w, self.found)
        self.item = {"kind": "from the phone, copy"}
        self.phone.say(t="landed")
        time.sleep(0.45)
        self.phone.stop()
        self.card.ask(do="gone")
        self.card.leave()
        typed = not page and bool(self.typing) and self.typing.into()
        diary.note("typed", typed=typed) if self.typing else None
        if not page and not typed:
            bring.tell(
                "Copied. It was very long, so only the first part came."
                if w.get("cut")
                else "Copied. Paste it anywhere."
            )
        return "opened"

    def close_there(self, app):
        """It is here now, so it doesn't stay open there. Only with the straight way into the phone;
        else it is just put away."""
        from athena import direct

        try:
            self.closing = "closed" if direct.close(app) else "put away"
        except Exception as e:
            print("not closed", repr(e), flush=True)

    early = typing = None

    def begin_call(self):
        """The hand is here with a call in it: its Bluetooth line starts now, so that it is there
        when the hand lets go."""
        w = self.what or {}
        if (
            self.early
            or not w.get("call")
            or w.get("sim")
            or w.get("meeting")
            or w.get("app") in MEET
        ):
            return
        from athena import headset

        if headset.noted():
            self.early = headset.Early(w)

    def take_call(self):
        """Any other call: the very same call goes on here, see call.py."""
        from athena import call

        self.card.ask(do="land")
        good, said = call.move(self.what, lambda: self.phone.say(t="callscreen"), self.early)
        diary.note(
            "call", app=self.what.get("app"), sim=bool(self.what.get("sim")), moved=good, why=said
        )
        if not good:
            return self.back(said)
        self.item = {"kind": "from the phone, call"}
        self.phone.say(t="landed")
        time.sleep(0.45)
        self.phone.stop()
        self.card.ask(do="gone")
        self.card.leave()
        recent.received(self.what, self.found)
        return "opened"

    def back(self, why=None):
        self.phone.parcel.lose()
        self.early and self.early.cancel()
        if self.at == "laptop" and self.made:
            self.card.ask(do="off", side=self.side)
            time.sleep(0.15)
        self.phone.say(t="stay", fault=bool(why))
        time.sleep(0.05)
        self.phone.stop()
        self.card.ask(do="gone")
        self.card.leave()
        return why or "back"
