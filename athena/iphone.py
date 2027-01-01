#!/usr/bin/python3
"""An iPhone or iPad without an app: the laptop itself gives a small Athena page to the home
network, and Safari opens it after scanning a code. Any other browser can too.
What is thrown there waits here until the page has it. What the page sends arrives like any other
throw. How it is used is in docs/iphone.md.

A home network has no https, so the page seals everything itself (iphone/seal.js) with a key that
only it and this laptop know. The code that gives it the key works once, for ten minutes, and is too
long to guess.
Only devices on this laptop's own network get an answer, and nothing here tells which files there
are.

systemd holds the port and starts this when somebody knocks, like door.py; it ends after a few quiet
minutes.
iphone.py                    the window with the code
iphone.py send THING...      files, a link or text for the page"""

import base64, contextlib, fcntl, hashlib, hmac, ipaddress, json, mimetypes, os, queue, re, secrets, shutil, socket, struct, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from athena import asone, door, meet, own, parcel, pick

HERE = Path(__file__).resolve().parent
NOTE = door.NOTE.with_name("iphone.json")  # the port, and the key of each device
# what waits for the page
HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "athena/iphone"
CODES = door.RUN / "iphone-codes"  # the codes that work now. In memory only
SEEN = door.RUN / "iphone-seen"  # touched while a page is open
UNITS = ("athena-iphone.socket", "athena-iphone.service")
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without those that look alike
# a code: letters (100 bits), seconds, wrong attempts before it ends
LONG, LASTS, TRIES = (
    20,
    600,
    10,
)
JSON, DATA = 0, 2
PIECE, BIGGEST, DAY = 1 << 19, 300_000_000, 86400  # the page holds a file in its memory
SHARED = 64 << 20  # the most a Shortcut can send at once, written in letters
QUIET = 300
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/seal.js": ("seal.js", "text/javascript; charset=utf-8"),
    "/line.js": ("line.js", "text/javascript; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/icon.png": ("../laptop/athena.png", "image/png"),
}
RULES = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def mac(key, *parts):
    return hmac.new(key, b"".join(parts), hashlib.sha256).digest()


def box(key):
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

    return ChaCha20Poly1305(key)


def nonce(side, n):
    return struct.pack(">IQ", side, n)


# what is kept, in files only you can read


@contextlib.contextmanager
def kept(f, write=False):
    """The JSON in f. With write, changes to it are saved, whole at every moment."""
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(os.open(f.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        was = json.dumps(d)
        yield d
        if write and json.dumps(d) != was:
            new = f.with_suffix(f".{os.getpid()}-{threading.get_ident()}")
            with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
                json.dump(d, o)
            os.replace(new, f)


def devices():
    with kept(NOTE) as d:
        return dict(d.get("devices") or {})


def forget(id_):
    with kept(NOTE, True) as d:
        (d.get("devices") or {}).pop(id_, None)


# the codes


def code(old=None):
    """A new code for one device. old: the device whose place it takes, when the page moves to the
    Home Screen."""
    c = "".join(secrets.choice(LETTERS) for _ in range(LONG))
    with kept(CODES, True) as d:
        d[c] = {"until": time.time() + LASTS, "left": TRIES, **({"old": old} if old else {})}
    return c


def end_code(c):
    with kept(CODES, True) as d:
        d.pop(c, None)


def met(w):
    """A page has read the code. Whoever doesn't know it can neither ask nor read the answer. The
    answer for it, or None."""
    n, sealed = str(w.get("n") or ""), str(w.get("box") or "")
    if not re.fullmatch("[0-9a-f]{32}", n) or len(sealed) > 4000:
        return None
    with kept(CODES, True) as d:
        for c, about in list(d.items()):
            if about["until"] < time.time() or about["left"] < 1:
                del d[c]
                continue
            key = mac(c.encode(), b"athena page pair", bytes.fromhex(n))
            try:
                asks = json.loads(box(key).decrypt(nonce(1, 0), base64.b64decode(sealed), None))
            except Exception:
                about["left"] -= 1
                continue
            del d[c]
            break  # good for one device
        else:
            return None
    id_, mine = secrets.token_hex(8), secrets.token_hex(32)
    name = (
        " ".join("".join(c for c in str(asks.get("name") or "") if c.isprintable()).split())[:40]
        or "iPhone"
    )
    with kept(NOTE, True) as d:
        all_ = d.setdefault("devices", {})
        all_.pop(about.get("old"), None)
        all_[id_] = {"key": mine, "name": name, "at": round(time.time())}
    a = {"id": id_, "key": mine, "laptop": socket.gethostname().split(".")[0][:40]}
    return {
        "box": base64.b64encode(
            box(key).encrypt(nonce(0, 0), json.dumps(a).encode(), None)
        ).decode()
    }


# what waits for the page


def put(things, name=""):
    """things: [{"kind": "file", "path"} | {"kind": "link", "url"} | {"kind": "text", "text"}].
    Returns their ids."""
    ids = []
    with kept(HOME / "waiting.json", True) as d:
        for t in things:
            id_ = secrets.token_hex(12)
            one = {**t, "at": time.time(), "name": t.get("name") or name}
            if t["kind"] == "file":
                f = os.path.abspath(t["path"])
                one.update(
                    path=f,
                    name=os.path.basename(f),
                    size=os.path.getsize(f),
                    type=mimetypes.guess_type(f)[0] or "application/octet-stream",
                )
                if one["size"] > BIGGEST:
                    raise ValueError(f"{one['name']} is too big for a page in a browser.")
                if f.startswith((str(pick.RUN), "/tmp/")):  # made for this throw, and soon gone
                    (HOME / "files").mkdir(mode=0o700, parents=True, exist_ok=True)
                    one["path"] = str(shutil.copyfile(f, HOME / "files" / id_))
                    os.chmod(one["path"], 0o600)
            d[id_] = one
            ids.append(id_)
    return ids


def drop(*ids):
    with kept(HOME / "waiting.json", True) as d:
        gone = [i for i in (d.pop(id_, None) for id_ in ids) if i]
    for i in gone:
        if str(i.get("path") or "").startswith(str(HOME / "files") + os.sep):
            Path(i["path"]).unlink(missing_ok=True)  # only our own copy


def got(id_):
    """True once a page shows it, None when it isn't waiting any more."""
    with kept(HOME / "waiting.json") as d:
        return bool(d[id_].get("got")) if id_ in d else None


def coming(who, have):
    """What this device doesn't have yet. Each thing goes to one device; when that one doesn't show
    it within two minutes, another may ask."""
    now, out, old = time.time(), [], []
    with kept(HOME / "waiting.json", True) as d:
        for id_, i in d.items():
            if now - i["at"] > DAY:
                old.append(id_)
                continue
            if i.get("for") not in (None, who) and (i.get("got") or now - i.get("asked", 0) < 120):
                continue
            if i.get("for") != who:
                i.update({"for": who, "asked": now})
            if id_ not in have:
                out.append(
                    {
                        "id": id_,
                        **{
                            k: i[k]
                            for k in ("kind", "name", "size", "type", "url", "text")
                            if k in i
                        },
                    }
                )
    if old:
        drop(*old)
    return out


# what comes from the page


def awake():
    """Whether somebody can see what opens here."""
    line, a = door.tell("card.sock", 2, do="awake")
    line and line.close()
    return bool(a.get("ok")) or line is None  # without the desktop's part nobody knows, so it opens


def land(found, what):
    from athena import bring, recent

    good = bring.show(found, what, None)[0]
    if good:
        recent.received(what, found)
    return good


def words(text):
    """A link opens, other text is ready to paste."""
    text = text.strip()
    if not text:
        return {"ok": False, "why": "There is nothing in it."}
    if not awake():
        return {"ok": False, "why": "The laptop is locked. Unlock it, then send again."}
    if pick.web(text):
        return {
            "ok": land(("page", text), {"url": text}),
            "how": "The link is open on the laptop",
            "why": "The laptop could not open it.",
        }
    line, a = door.tell("card.sock", 3, do="copy", text=text)
    line and line.close()
    if a.get("ok"):
        asone.say("Text from the iPhone. Paste it anywhere.")
        return {"ok": True, "how": "The text is copied on the laptop. Paste it anywhere"}
    p = parcel.Parcel()
    p.add(text.encode())
    p.end()
    if not p.file:
        return {"ok": False, "why": p.why}
    return {
        "ok": land(("file", p.keep("Text.txt")), {"file": "Text.txt"}),
        "how": "The text is open on the laptop",
        "why": "The laptop could not open it.",
    }


def arrived(p, name, more=False, many=False):
    """A whole file. more: others are still coming, so nothing opens yet. many: the folder opens
    instead of each one."""
    f = p.keep(name)
    where = "It is in Downloads, Athena"
    if more:
        return {"ok": True}
    if not awake():
        return {"ok": True, "how": "The laptop is locked. " + where}
    return (
        {
            "ok": True,
            "how": ("They are" if many else "It is") + " on the laptop, in Downloads, Athena",
        }
        if land(("file", str(parcel.BOX) if many else f), {"file": os.path.basename(f)})
        else {"ok": True, "how": where + " on the laptop"}
    )


class Session:
    """One open page. Every message has a number that counts only once, so nothing recorded can be
    played again."""

    def __init__(self, id_, key):
        self.id, self.box, self.used, self.low, self.lock, self.up, self.at = (
            id_,
            box(key),
            set(),
            0,
            threading.Lock(),
            {},
            time.time(),
        )

    def read(self, n, sealed):
        p = self.box.decrypt(nonce(1, n), sealed, None)
        with self.lock:
            if n < self.low or n in self.used:
                raise ValueError("said before")
            self.used.add(n)
            self.at = time.time()
            if len(self.used) > 512:
                self.low = sorted(self.used)[256]
                self.used = {u for u in self.used if u >= self.low}
        return p

    def end(self):
        for p, *_ in self.up.values():
            p.done.is_set() or p.lose()


class Page:
    """What the server knows while it runs."""

    WAIT = 20

    def __init__(self):
        self.sessions, self.numbers, self.lock, self.last, self.sharing = (
            {},
            {},
            threading.Lock(),
            time.time(),
            threading.Lock(),
        )

    def hello(self, w):
        id_, mine = str(w.get("id") or ""), str(w.get("n") or "")
        d = devices().get(id_)
        if not d or not re.fullmatch("[0-9a-f]{32}", mine):
            return None
        theirs, sid = secrets.token_bytes(16), secrets.token_hex(8)
        s = Session(id_, mac(bytes.fromhex(d["key"]), b"athena page", bytes.fromhex(mine), theirs))
        with self.lock:
            while len(self.sessions) >= 32:
                old = min(
                    self.sessions, key=lambda k: (bool(self.sessions[k].used), self.sessions[k].at)
                )
                self.sessions.pop(old).end()  # those that never said a true word go first
            self.sessions[sid] = s
        return {"s": sid, "n": theirs.hex()}

    def talk(self, sid, n, sealed):
        """(the sealed answer), or None when this session isn't known."""
        s = self.sessions.get(sid)
        if not s or s.id not in devices():
            return None
        p = s.read(n, sealed)
        SEEN.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        SEEN.touch()
        a = self.take(s, p[1:]) if p[0] == DATA else self.answer(s, json.loads(p[1:]))
        return s.box.encrypt(
            nonce(0, n),
            bytes([DATA]) + a if isinstance(a, bytes) else bytes([JSON]) + json.dumps(a).encode(),
            None,
        )

    def take(self, s, b):
        """A piece of a file: its name, its place in the row, its content."""
        up = s.up.get(b[:16].decode("ascii", "replace"))
        (at,) = struct.unpack(">I", b[16:20])
        if not up or up[0].done.is_set():
            return {"ok": False, "why": up and up[0].why or "The laptop lost it. Send it again."}
        if at != up[3]:
            # the same one twice: its answer got lost
            return {
                "ok": at < up[3],
                "why": "A piece is missing. Send it again.",
            }
        up[0].add(b[20:])
        up[3] += 1
        if up[0].size > up[2]:
            up[0].lose("It is bigger than it said")
        return {"ok": not up[0].done.is_set(), "why": up[0].why}

    def answer(self, s, w):
        t = w.get("t")
        if t == "next":
            have = set(map(str, w.get("have") or ()))
            end = time.time() + min(self.WAIT, max(0, float(w.get("wait", self.WAIT))))
            told = None
            while True:
                try:
                    now = (HOME / "waiting.json").stat().st_mtime_ns
                except OSError:
                    now = 0
                if now != told:
                    told = now
                    if items := coming(s.id, have):
                        return {"t": "items", "items": items}
                if time.time() >= end:
                    return {"t": "items", "items": []}
                SEEN.touch()
                time.sleep(0.2)
        if t == "piece":
            with kept(HOME / "waiting.json") as d:
                i = d.get(str(w.get("id")))
            if not i or i.get("for") != s.id or i["kind"] != "file":
                return {"ok": False, "why": "It isn't on the laptop any more."}
            try:
                with open(i["path"], "rb") as f:
                    f.seek(PIECE * max(0, int(w.get("n") or 0)))
                    return f.read(PIECE)
            except OSError:
                return {"ok": False, "why": "The laptop can't read this file any more."}
        if t == "got":
            with kept(HOME / "waiting.json", True) as d:
                if (i := d.get(str(w.get("id")))) and i.get("for") == s.id:
                    i["got"] = True
            return {"ok": True}
        if t == "gone":
            with kept(HOME / "waiting.json") as d:
                mine = (d.get(str(w.get("id"))) or {}).get("for") == s.id
            if mine:
                drop(str(w["id"]))
            return {"ok": True}
        if t == "begin":
            size = w.get("size")
            if not isinstance(size, int) or not 0 <= size <= 4 << 30:
                return {"ok": False, "why": "This file is too big."}
            if shutil.disk_usage(Path.home()).free < size + (200 << 20):
                return {"ok": False, "why": "The laptop's disk is full."}
            if len(s.up) >= 4:
                old = next(iter(s.up))
                p = s.up.pop(old)[0]
                p.done.is_set() or p.lose()
            id_ = secrets.token_hex(8)
            s.up[id_] = [parcel.Parcel(), str(w.get("name") or "From the iPhone"), size, 0]
            return {"ok": True, "up": id_}
        if t == "end":
            up = s.up.pop(str(w.get("up")), None)
            if not up:
                return {"ok": False, "why": "The laptop lost it. Send it again."}
            p, name, size, _ = up
            p.size or p.add(b"")
            p.end()
            if not p.wait(size):
                return {"ok": False, "why": p.why or "Not all of it arrived. Send it again."}
            return arrived(p, name, bool(w.get("more")), bool(w.get("many")))
        if t == "text":
            return words(str(w.get("text") or "")[:1_000_000])
        if t == "move":
            return {"ok": True, "code": code(s.id)}
        if t == "shortcut":
            return {"ok": True, "id": s.id, "key": shortcut_key(devices()[s.id]["key"])}
        return {"ok": False, "why": "Reload this page. The laptop has a newer one."}

    # a Shortcut can't seal, only sign

    def number(self):
        with self.lock:
            now = time.time()
            self.numbers = {k: v for k, v in self.numbers.items() if now - v < 120}
            if len(self.numbers) > 50:
                return None
            n = secrets.token_hex(16)
            self.numbers[n] = now
            return n

    def shared(self, w):
        """The answer is a sentence, because the Shortcut shows it as it is."""
        id_, n, name, data, sign = (
            str(w.get(k) or "") for k in ("id", "number", "name", "data", "sign")
        )
        d = devices().get(id_)
        with self.lock:
            known = self.numbers.pop(n, None)
        if not d or not known or time.time() - known > 120:
            return None
        key = shortcut_key(d["key"])
        if not hmac.compare_digest(
            hashlib.sha256("\n".join((key, n, name, data, key)).encode()).hexdigest(),
            sign.strip().lower(),
        ):
            return None
        try:
            b = base64.b64decode(data, validate=False)
        except ValueError:
            return "The laptop could not read it."
        # a shared link or text comes as a small text
        if re.search(r"\.(txt|url|webloc)$", name, re.I) or "." not in name:
            try:
                text = b.decode()
            except UnicodeDecodeError:
                text = ""
            if text and len(text) < 100_000:
                a = words(text)
                return a["how"] if a["ok"] else a["why"]
        name = name or "From the iPhone"
        # Shortcuts often leaves the ending out
        name += "" if re.search(r"\.\w{2,5}$", name) else ending(b)
        p = parcel.Parcel()
        p.add(b)
        p.end()
        if not p.wait(len(b)):
            return p.why or "The laptop could not keep it."
        return arrived(p, name)["how"]


def ending(b):
    """What kind of file it is, from its first bytes."""
    if b[4:8] == b"ftyp":
        return (
            ".heic"
            if b[8:12] in (b"heic", b"heix", b"mif1")
            else ".mov"
            if b[8:12] == b"qt  "
            else ".mp4"
        )
    return next(
        (
            e
            for start, e in (
                (b"\xff\xd8\xff", ".jpg"),
                (b"\x89PNG", ".png"),
                (b"GIF8", ".gif"),
                (b"%PDF", ".pdf"),
            )
            if b.startswith(start)
        ),
        "",
    )


def shortcut_key(key):
    return mac(bytes.fromhex(key), b"athena shortcut").hex()


# who is let in


class Near:
    """Whether an address is on a network this laptop itself is on at home. Asked again every half
    minute."""

    def __init__(self):
        self.at, self.nets = -99, []

    def __call__(self, ip):
        if time.monotonic() - self.at > 30:
            try:
                all_ = json.loads(asone.run("ip", "-j", "-4", "addr", "show", "up") or "[]")
            except ValueError:
                all_ = []
            self.nets = [
                ipaddress.ip_network(f"{a['local']}/{a['prefixlen']}", strict=False)
                for i in all_
                if not meet.INSIDE.match(i.get("ifname", ""))
                for a in i.get("addr_info", [])
                if a.get("local") and meet.home(a["local"])
            ]
            self.at = time.monotonic()
        try:
            a = ipaddress.ip_address(ip.removeprefix("::ffff:"))
        except ValueError:
            return False
        return any(a in n for n in self.nets)


near = Near()


def ours(host):
    """Whether the browser really asked for this laptop. A page from the internet that points its
    own name here is turned away."""
    name = host.rsplit(":", 1)[0].lower()
    return (
        name == socket.gethostname().split(".")[0].lower() + ".local"
        or bool(re.fullmatch(r"\d+(\.\d+){3}", name))
        and all(int(n) < 256 for n in name.split("."))
        and meet.home(name)
    )


class Visit(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "Athena", "", 40

    def log_message(self, *a):
        pass  # no list of who asked for what

    def give(self, code_, body=b"", kind="text/plain; charset=utf-8"):
        self.send_response(code_)
        for k, v in {**RULES, "Content-Type": kind, "Content-Length": str(len(body))}.items():
            self.send_header(k, v)
        if code_ >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def say(self, a, no=403):
        self.give(200, json.dumps(a).encode(), "application/json") if a else self.give(no)

    def let(self):
        host, origin = self.headers.get("Host") or "", self.headers.get("Origin")
        good = (
            near(self.client_address[0])
            and ours(host)
            and (origin is None or origin == "http://" + host)
        )
        if not good:
            self.close_connection = True  # nothing is said at all
        return good

    def do_GET(self):
        if not self.let():
            return
        page = self.server.page
        page.last = time.time()
        if self.path == "/number":
            n = page.number()
            return self.give(200, n.encode()) if n else self.give(429)
        f = FILES.get("/icon.png" if self.path.startswith("/apple-touch-icon") else self.path)
        if not f:
            return self.give(404)
        self.give(200, (HERE / "iphone" / f[0]).read_bytes(), f[1])

    def do_POST(self):
        if not self.let():
            return
        page = self.server.page
        page.last = time.time()
        try:
            n = int(self.headers.get("Content-Length") or -1)
        except ValueError:
            n = -1
        most = {"/pair": 8000, "/hello": 500, "/talk": PIECE * 2, "/share": SHARED}.get(self.path)
        if most is None:
            return self.give(404)
        if not 0 < n <= most:
            return self.give(413)
        # a big one at a time
        only = page.sharing if self.path == "/share" else contextlib.nullcontext()
        with only:
            b = self.rfile.read(n)
            if len(b) != n:
                self.close_connection = True
                return
            try:
                if self.path == "/talk":
                    a = page.talk(b[:8].hex(), struct.unpack(">Q", b[8:16])[0], b[16:])
                    return self.give(200, a, "application/octet-stream") if a else self.give(401)
                w = json.loads(b)
                if not isinstance(w, dict):
                    return self.give(400)
                if self.path == "/pair":
                    return self.say(met(w))
                if self.path == "/hello":
                    return self.say(page.hello(w))
                said = page.shared(w)
                self.give(
                    200 if said else 403,
                    (
                        said
                        or "The laptop doesn't know this shortcut. Copy the key from the Athena page again."
                    ).encode(),
                )
            except (OSError, ConnectionError):
                self.close_connection = True
            except Exception as e:
                print("page", type(e).__name__, flush=True)
                self.give(400)
        page.last = time.time()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, sock):
        super().__init__(sock.getsockname(), Visit, bind_and_activate=False)
        self.socket.close()
        self.socket = sock
        self.page, self.room = Page(), threading.Semaphore(24)

    def process_request(self, c, a):
        if not self.room.acquire(blocking=False):
            self.shutdown_request(c)
            return
        super().process_request(c, a)

    def process_request_thread(self, c, a):
        try:
            super().process_request_thread(c, a)
        finally:
            self.room.release()

    def handle_error(self, c, a):
        pass  # they went away


def serve(sock, quiet=QUIET):
    s = Server(sock)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    while time.time() - s.page.last < quiet:
        time.sleep(1)
    s.shutdown()
    for one in s.page.sessions.values():
        one.end()


def setup():
    """A port that stays the same, held by systemd. Returns it."""
    with kept(NOTE, True) as d:
        if not isinstance(d.get("port"), int):
            with socket.create_server(("", 0)) as s:
                d["port"] = s.getsockname()[1]
        port = d["port"]
    door.UNITS.mkdir(parents=True, exist_ok=True)
    py = HERE / ".venv/bin/python"
    (door.UNITS / UNITS[0]).write_text(
        f"[Unit]\nDescription=Athena: the page for an iPhone\n[Socket]\nListenStream=0.0.0.0:{port}\n[Install]\nWantedBy=sockets.target\n"
    )
    (door.UNITS / UNITS[1]).write_text(
        f'[Unit]\nDescription=Athena: the page for an iPhone\n[Service]\nExecStart="{py if py.exists() else sys.executable}" "{HERE / "iphone.py"}" serve\nKillMode=process\n'
    )
    for c in (["daemon-reload"], ["enable", "-q", UNITS[0]], *door.afresh("athena-iphone")):
        subprocess.run(["systemctl", "--user", *c], check=True)
    return port


def rest():
    """Without a single paired device nobody may knock, so the port is closed again. Opening the
    window brings it back."""
    if devices():
        return
    subprocess.run(["systemctl", "--user", "disable", "-q", "--now", UNITS[0]], capture_output=True)
    subprocess.run(["systemctl", "--user", "stop", UNITS[1]], capture_output=True)
    for u in UNITS:
        (door.UNITS / u).unlink(missing_ok=True)
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)


def address(port):
    """By name when this laptop tells its name to the network, because the page's key belongs to the
    address. Else by number."""
    if (
        subprocess.run(
            ["systemctl", "-q", "is-active", "avahi-daemon"], capture_output=True
        ).returncode
        == 0
    ):
        return f"http://{socket.gethostname().split('.')[0].lower()}.local:{port}/"
    all_ = meet.hosts()
    return f"http://{all_[0]}:{port}/" if all_ else None


# a throw with the hand, to the page


def here():
    """Whether a page is open now."""
    try:
        return time.time() - SEEN.stat().st_mtime < 5
    except OSError:
        return False


class Line:
    """Stands where carry.Phone stands. The page can't see a hand, so this laptop's camera watches
    alone: carried out of its picture, the thing goes there."""

    blind, tells, eyes, many, typed, dark, tell = True, False, False, False, False, None, None
    TAKES, hint = 7, "Carry it out of this picture to send it to the iPhone."

    def __init__(self):
        (
            self.state,
            self.events,
            self.over,
            self.uploaded,
            self.moved,
            self.steps,
            self.pace,
            self.parcel,
            self.ids,
        ) = "", queue.Queue(), False, None, None, {}, {}, parcel.Parcel(), []

    def start(self):
        self.state = "ready"
        self.events.put({"t": "ready"})

    def is_alive(self):
        return not self.over

    def event(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def give(self, item, picture):
        self.item = item
        self.uploaded = time.time()

    def say(self, **m):
        if self.over:
            return
        if m["t"] == "grab":
            self.events.put(
                {
                    "t": "failed",
                    "why": "No other program may see an iPhone's screen. Send it from the Athena page there.",
                }
            )
        if m["t"] == "open":
            threading.Thread(target=self._open, daemon=True).start()

    def _open(self):
        try:
            all_, how = things(self.item)
            if not all_:
                return self.events.put({"t": "failed", "why": how})
            self.ids = put(all_, self.item.get("title") or self.item.get("label") or "")
            size = sum(os.path.getsize(t["path"]) for t in all_ if t["kind"] == "file")
            end = time.time() + self.TAKES + size / 300_000
            while time.time() < end and not self.over:
                self.uploaded = time.time()  # it has as long as it needs
                if all(got(i) for i in self.ids):
                    self.ids = []
                    return self.events.put({"t": "opened", "how": how})
                time.sleep(0.1)
            drop(*self.ids)
            self.events.put(
                {
                    "t": "failed",
                    "why": "The iPhone didn't take it. Open the Athena page there, then throw again.",
                }
            )
        except Exception as e:
            print("not on the page", repr(e), flush=True)
            drop(*self.ids)
            from athena import carry

            self.events.put(
                {
                    "t": "failed",
                    "why": str(e) if type(e) is ValueError else carry.trouble(e),
                    "error": type(e).__name__,
                }
            )

    def stop(self, cancel=False):
        self.over = True


def things(item):
    """What the page gets for this, and how it opened; or nothing, and why."""
    send, v = item["send"], item.get("value")
    if item["kind"] == "call":
        return [], "A call can't go to an iPhone's browser. It goes on here."
    if send == "link":
        if not pick.web(v):
            return [], "An iPhone can't open this."
        from athena import spot

        try:
            v = pick.web(spot.fresh(item)[0]) or v  # where exactly it is now
        except Exception as e:
            print("no place", type(e).__name__, flush=True)
        return [{"kind": "link", "url": v}], "itself"
    if send == "tabs":
        return [{"kind": "link", "url": u, "name": u} for u in v if pick.web(u)], "itself"
    if send == "text":
        return [{"kind": "text", "text": v}], "itself"
    if send == "files":
        return [
            {"kind": "file", "path": pick.zipped(f) if os.path.isdir(f) else f} for f in v
        ], "itself"
    if send == "app" and item.get("shot") and os.path.isfile(item["shot"]):
        return [{"kind": "file", "path": item["shot"]}], "picture"
    return [], "An iPhone can't open this."


def send(args):
    """From the command line. Waits until the page shows it, for a minute."""
    if not devices():
        print("Open “Athena: iPhone” first and scan its code.")
        return 1
    all_ = [
        {"kind": "file", "path": pick.zipped(a) if os.path.isdir(a) else a}
        if os.path.exists(a)
        else {"kind": "link", "url": a}
        if pick.web(a)
        else {"kind": "text", "text": a}
        for a in args
    ]
    try:
        ids = put(all_)
    except (OSError, ValueError) as e:
        print(e)
        return 1
    end = time.time() + 60
    while time.time() < end:
        if all(got(i) is not False for i in ids):
            print("It is there.")
            return 0
        time.sleep(0.3)
    print("It waits until the page is open, for a day.")
    return 0


# the window


def behind(say, orders):
    """What is behind the window: one line of JSON for each thing. orders: "forget ID". Ends with
    it, and so does the code."""
    try:
        port = setup()
    except (OSError, subprocess.SubprocessError):
        return say({"t": "no", "why": "This needs systemd, which isn't here."})
    over, todo, now, was, until = threading.Event(), [], None, None, 0
    threading.Thread(
        target=lambda: ([todo.append(l.strip()) for l in orders], over.set()), daemon=True
    ).start()
    try:
        while not over.is_set():
            while todo:
                what, _, id_ = todo.pop(0).partition(" ")
                if what == "forget":
                    forget(id_)
            with kept(CODES) as d:
                alive = now in d and d[now]["left"] > 0
            if not alive or time.time() > until - 30:
                if now:
                    end_code(now)
                where = address(port)
                if not where:
                    say({"t": "no", "why": "Join a Wi-Fi first, the same one as the iPhone."})
                    now = None
                    over.wait(3)
                    continue
                now, until = code(), time.time() + LASTS
                say(
                    {
                        "t": "code",
                        "png": base64.b64encode(meet.drawn(where + "#" + now)).decode(),
                        "text": " ".join(now[i : i + 4] for i in range(0, LONG, 4)),
                        "where": where,
                    }
                )
            all_ = [{"id": i, "name": d["name"]} for i, d in devices().items()]
            if all_ != was:
                say({"t": "devices", "all": all_, "new": was is not None and len(all_) > len(was)})
                was = all_
            over.wait(0.4)
    finally:
        now and end_code(now)
        rest()


def window():
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, GLib, Gtk

    app = Adw.Application(application_id="in.grabthrow.IPhone")

    def show(app):
        if app.get_active_window():
            app.get_active_window().present()
            return
        css = Gtk.CssProvider()
        css.load_from_data(meet.STYLE, -1)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
        w = Adw.ApplicationWindow(
            application=app,
            title="iPhone or iPad",
            default_width=480,
            default_height=680,
            css_classes=["meet"],
        )
        text = lambda cls: Gtk.Label(
            css_classes=[cls],
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=44,
            selectable=cls == "say",
        )
        big, say, picture, rows = (
            text("big"),
            text("say"),
            Gtk.Picture(halign=Gtk.Align.CENTER, visible=False),
            Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10),
        )
        picture.set_size_request(300, 300)
        inner = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            valign=Gtk.Align.CENTER,
            vexpand=True,
            margin_start=28,
            margin_end=28,
            margin_bottom=28,
        )
        for x in (big, picture, say, rows):
            inner.append(x)
        whole = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        whole.append(Adw.HeaderBar(css_classes=["flat"], show_title=False))
        whole.append(inner)
        w.set_content(Gtk.WindowHandle(child=whole))
        p = subprocess.Popen(
            [
                os.environ.get("ATHENA_PYTHON") or str(HERE / ".venv/bin/python"),
                str(HERE / "iphone.py"),
                "behind",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

        def order(words):
            try:
                p.stdin.write(words + "\n")
                p.stdin.flush()
            except (OSError, ValueError):
                pass

        def heard(m):
            if m["t"] == "no":
                picture.set_visible(False)
                big.set_label("Not yet")
                say.set_label(m["why"])
            elif m["t"] == "code":
                picture.set_paintable(
                    Gdk.Texture.new_from_bytes(GLib.Bytes.new(base64.b64decode(m["png"])))
                )
                picture.set_visible(True)
                picture.update_property([Gtk.AccessibleProperty.LABEL], ["Code for the iPhone"])
                big.set_label("iPhone or iPad")
                say.set_label(
                    f"Point its camera here and open the page in Safari.\nOr open {m['where']} and type\n{m['text']}"
                )
            elif m["t"] == "devices":
                while r := rows.get_first_child():
                    rows.remove(r)
                if m["new"]:
                    big.set_label("Connected")
                for d in m["all"]:
                    r = Gtk.Box(spacing=12, css_classes=["row"])
                    r.append(Gtk.Label(label="✓", css_classes=["tick"]))
                    r.append(Gtk.Label(label=d["name"], xalign=0, hexpand=True, wrap=True))
                    b = Gtk.Button(label="Remove", css_classes=["go"], valign=Gtk.Align.CENTER)
                    b.connect(
                        "clicked",
                        lambda b, i=d["id"]: (b.set_sensitive(False), order("forget " + i)),
                    )
                    r.append(b)
                    rows.append(r)
            return False

        def read():
            for l in p.stdout:
                try:
                    GLib.idle_add(heard, json.loads(l))
                except ValueError:
                    pass

        def shut(*_):
            try:
                p.stdin.close()
            except OSError:
                pass
            return False

        big.set_label("One moment")
        w.connect("close-request", shut)
        w.present()
        threading.Thread(target=read, daemon=True).start()

    app.connect("activate", show)
    app.run([])


if __name__ == "__main__":
    what = sys.argv[1:2]
    if what == ["serve"]:
        serve(socket.socket(fileno=3))
    elif what == ["behind"]:
        behind(lambda m: print(json.dumps(m), flush=True), sys.stdin)
    elif what == ["send"] and sys.argv[2:]:
        sys.exit(send(sys.argv[2:]))
    elif not what:
        window()
    else:
        print(__doc__)
        sys.exit(2)
