"""The laptop's door for the phone: the button "Send to laptop" works without the shortcut. systemd
holds the port and starts this only when somebody knocks; it ends by itself after a quiet minute.
Only the paired phone gets in: it learns the key over the private line of a throw, and every visit
makes a new key out of it."""

import base64, hashlib, hmac, json, os, secrets, socket, struct, subprocess, sys, threading, time
from pathlib import Path
from athena import HERE


def tested():
    return "unittest" in (sys.argv[0] or "") or Path(sys.argv[0] or "").name.startswith("test_")


# ATHENA_ALONE: it has a home of its own already
if tested() and not os.environ.get("ATHENA_DOOR") and not os.environ.get("ATHENA_ALONE"):
    # a test must never change the pairing of the person who runs it, nor may a program it starts
    import atexit, shutil, tempfile

    _away = tempfile.mkdtemp(prefix="athena-test-")
    os.environ["ATHENA_DOOR"] = _away + "/door.json"
    atexit.register(shutil.rmtree, _away, True)
NOTE = Path(os.environ.get("ATHENA_DOOR") or Path.home() / ".config/grab-throw/door.json")
UNITS = Path.home() / ".config/systemd/user"


def known():
    """What the phone has to know, sent along the private line. Nothing when the door isn't set
    up."""
    try:
        d = json.loads(NOTE.read_text())
        return {
            "door": {
                "key": d["key"],
                "port": int(d["port"]),
                "name": socket.gethostname().split(".")[0] + ".local",
            }
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def setup():
    """Makes the key once and lets systemd watch the port."""
    try:
        d = json.loads(NOTE.read_text())
        d["key"], d["port"]
    except (OSError, ValueError, KeyError, TypeError):
        with socket.create_server(("", 0)) as s:
            port = s.getsockname()[1]
        NOTE.parent.mkdir(parents=True, exist_ok=True)
        NOTE.unlink(missing_ok=True)
        d = {"key": secrets.token_hex(32), "port": port}
        with open(os.open(NOTE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump(d, f)
    UNITS.mkdir(parents=True, exist_ok=True)
    (UNITS / "athena-door.socket").write_text(
        f"[Unit]\nDescription=Athena: pages from the phone\n[Socket]\nListenStream={d['port']}\n[Install]\nWantedBy=sockets.target\n"
    )
    (UNITS / "athena-door.service").write_text(
        f'[Unit]\nDescription=Athena: pages from the phone\n[Service]\nExecStart="{sys.executable}" "{HERE}" door.py\nKillMode=process\n'
    )
    for c in (
        ["daemon-reload"],
        ["enable", "-q", "athena-door.socket"],
        *afresh("athena-door"),
    ):
        subprocess.run(["systemctl", "--user", *c], check=True)


def afresh(name):
    """What to tell systemctl so that the port is held again. Nobody may hold it while its service
    still runs, as when the phone is just talking to it: systemd refuses, and nothing would listen
    any more once that service has gone to sleep."""
    return ["stop", f"{name}.socket", f"{name}.service"], ["start", f"{name}.socket"]


def note():
    """What door.json says, or None when there is none yet."""
    try:
        d = json.loads(NOTE.read_text())
        bytes.fromhex(d["key"]), int(d["port"])
        return d
    except (OSError, ValueError, KeyError, TypeError):
        return None


def keep(**more):
    """Writes these beside the key. The file is whole at every moment and only you can read it."""
    d = {**(note() or {}), **more}
    new = NOTE.with_suffix(f".{os.getpid()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(d, f)
    os.replace(new, NOTE)


def renew():
    """A new key on the same port, so that a phone that was replaced stays outside. setup() after
    this starts the door afresh."""
    if NOTE.exists():
        spare = NOTE.with_suffix(".before")
        spare.unlink(missing_ok=True)
        os.link(NOTE, spare)  # keep() puts a new file in its place, so this stays the old one
    keep(key=secrets.token_hex(32), phone="", post=False)
    LINE.unlink(missing_ok=True)
    # it may still know the old one
    subprocess.run(["systemctl", "--user", "stop", "athena-door.service"], capture_output=True)


def exact(c, n):
    b = b""
    while len(b) < n:
        p = c.recv(min(1 << 18, n - len(b)))
        if not p:
            raise OSError("closed")
        b += p
    return b


LINE = Path.home() / ".cache/grab-throw/phone-line"


def ring(ip, call, heard, patience=1.2):
    """Calls the phone directly, see Line.java there. heard(): it answered. Returns "up" when its
    screen came, "covered" when something there lets nothing in front, None when nobody is there."""
    try:
        key, port = bytes.fromhex(json.loads(NOTE.read_text())["key"]), int(LINE.read_text())
        with socket.create_connection((ip, port), patience) as s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            theirs, mine = exact(s, 16), os.urandom(16)
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM

            box = AESGCM(hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest())
            c = box.encrypt(
                struct.pack(">IQ", 0, 0), b"\0" + json.dumps({"call": call}).encode(), None
            )
            s.sendall(mine + struct.pack(">I", len(c)) + c)
            for n in range(2):
                size = struct.unpack(">I", exact(s, 4))[0]
                if not 17 < size < 999:
                    return None
                said = json.loads(
                    box.decrypt(struct.pack(">IQ", 1, n), exact(s, size), None)[1:]
                ).get("t")
                if said == "heard":
                    heard()
                    s.settimeout(4)
                else:
                    return said
    except Exception as e:
        # it is looked for and called again, see carry.py
        print("line", type(e).__name__, flush=True)


def ask(ip, what, patience=8, most=9999, port=None):
    """One question to the Athena app on the phone, over its own line."""
    key, port = bytes.fromhex(json.loads(NOTE.read_text())["key"]), port or int(LINE.read_text())
    with socket.create_connection((ip, port), min(3, patience)) as s:
        s.settimeout(patience)
        theirs, mine = exact(s, 16), os.urandom(16)
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        box = AESGCM(hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest())
        c = box.encrypt(struct.pack(">IQ", 0, 0), b"\0" + json.dumps({"ask": what}).encode(), None)
        s.sendall(mine + struct.pack(">I", len(c)) + c)
        size = struct.unpack(">I", exact(s, 4))[0]
        if not 17 < size < most:
            raise OSError("bad size")
        return json.loads(box.decrypt(struct.pack(">IQ", 1, 0), exact(s, size), None)[1:])


def health(ip):
    """What the Athena app on the phone found when it looked after itself: [(state, words)]. None
    when it doesn't answer."""
    try:
        return [
            (x["state"], str(x["text"])[:200])
            for x in ask(ip, "health")["steps"]
            if x.get("state") in ("ok", "fixed", "you", "tip")
        ]
    except Exception as e:
        print("health", type(e).__name__, file=sys.stderr, flush=True)


def awake(ip):
    """Whether somebody is using the phone right now: it is on, unlocked, and in no throw or
    call."""
    try:
        return ask(ip, "awake", 3).get("ok") is True
    except Exception:
        return False


def find(ip):
    """The app's port can change without the laptop hearing of it. Tries every open one; only the
    paired phone's app knows the key, so nothing else is taken for it."""
    import asyncio
    from athena import redmi

    was = LINE.read_text() if LINE.exists() else ""
    for p in sorted(asyncio.run(redmi.open_ports(ip, range(30000, 65536)))):
        LINE.write_text(str(p))
        if said := health(ip):
            return said
    LINE.write_text(was) if was else LINE.unlink(missing_ok=True)


def edit(w, jpeg=None):
    """What you did to a notebook on the phone. ok: also when there is nothing left to do."""
    from athena import book, shelf

    f, do = book.find(w.get("book")), w.get("do")
    try:
        if do == "delete":
            why = f and book.trash(f)
            return {"t": "begun", "ok": not why, "why": why or ""}
        if do == "page" and not f and jpeg and w.get("begin"):
            f = book.begin(jpeg, w.get("book"), w.get("name") or "")
            return {"t": "begun", "ok": True, "page": 1, "mark": mark(f / "01.jpg")}
        if not f:
            return {
                "t": "begun",
                "ok": False,
                "why": "This notebook is not on the laptop any more.",
            }
        if do == "rename":
            book.rename(f, w.get("name") or "")
            return {"t": "begun", "ok": True}
        if do == "page" and jpeg:
            n, p = book.write_on(
                f, w.get("page"), jpeg, w.get("kind") or "Photo", bool(w.get("new"))
            )
            return {"t": "begun", "ok": True, "page": n, "mark": mark(p)}
    except Exception as e:
        print("not changed", repr(e), flush=True)
        return {
            "t": "begun",
            "ok": False,
            "why": "The laptop's disk is full."
            if getattr(e, "errno", 0) in (28, 122)
            else "The laptop could not keep this change.",
        }
    return {"t": "begun", "ok": False, "why": "Update Athena on the laptop."}


def mark(p):
    st = p.stat()
    return f"{st.st_mtime_ns // 1000000}-{st.st_size}"


def notes(w):
    """The notebooks for the phone, only what it doesn't have yet. w["have"]: {"notebook/kind/page":
    mark}. Each page comes right after its name. "cute" lets one be written again."""
    from athena import shelf

    books = shelf.booklets()
    if w.get("t") == "cute":
        f = next((f for f in books if f.name == w.get("book")), None)
        if f:
            subprocess.Popen(
                [
                    sys.executable,
                    str(HERE),
                    "book.py",
                    "cute",
                    str(f),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        yield {
            "t": "begun",
            "ok": bool(f),
            "why": "" if f else "This notebook is not on the laptop any more.",
        }
        return
    have, send, said = w.get("have") if isinstance(w.get("have"), dict) else {}, [], []
    for f in books:
        title, when = shelf.name(f)
        one = {"id": f.name, "name": title, "when": when, "pages": {}}
        for kind in ("Photo", "Cute"):
            for n, p in sorted(shelf.pages(f).items()):
                p = p if kind == "Photo" else f / kind / p.name
                try:
                    now = mark(p)
                except OSError:
                    continue
                one["pages"].setdefault(kind, {})[str(n)] = now
                if have.get(f"{f.name}/{kind}/{n}") != now:
                    send.append((f.name, kind, n, now, p))
        said.append(one)
    # all: what isn't here was deleted, not only out of reach
    yield {
        "t": "books",
        "books": said,
        "coming": len(send),
        "all": shelf.HOME.is_dir(),
    }
    for book, kind, n, now, p in send:
        jpeg = leaf(p)
        if jpeg:
            yield {"t": "leaf", "book": book, "kind": kind, "page": n, "mark": now}
            yield jpeg
    yield {"t": "done", "whole": True}


def leaf(p, most=1_900_000):
    """One page, as sharp as a phone can show it."""
    import cv2

    im = cv2.imread(str(p))
    if im is None:
        return None
    k = 2200 / max(im.shape[:2])
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im
    for q in (88, 75, 55, 35):
        b = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()
        if len(b) < most:
            return b


def press():
    """The phone's own shortcut: the same as pressing the one here, so a second time cancels."""
    s, a = tell("card.sock", 3, do="press")
    if s:
        s.close()
    return {
        "t": "begun",
        "ok": bool(a.get("ok")),
        "why": ""
        if a.get("ok")
        else "Unlock the laptop first."
        if s
        else "Log out of the laptop and back in once, then this works.",
    }


def look():
    """Runs a whole check for the phone's button and passes on each thing as it is found. A throw
    may end it."""
    p = subprocess.Popen(
        [
            sys.executable,
            str(HERE),
            "heal.py",
            "--lines",
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    for l in p.stdout:
        try:
            yield json.loads(l)
        except ValueError:
            pass
    yield {"t": "done", "whole": p.wait() == 0}


RUN = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "grab-throw"


def tell(sock, wait, **m):
    """Asks one thing of a program on this desktop. Returns (the open line, its answer); (None, {})
    when nobody is there."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(wait)
    try:
        s.connect(str(RUN / sock))
        s.sendall((json.dumps(m) + "\n").encode())
        return s, json.loads(s.makefile("r").readline() or "{}")
    except (OSError, ValueError):
        s.close()
        return None, {}


class Plane:
    """The page flies in as a paper plane while it is still on its way (shell-ext/card.js). Without
    the desktop add-on, or with an older one, nothing flies and the page simply arrives."""

    def __init__(self, w):
        self.line, self.came = None, time.time()
        self.ready = threading.Thread(target=self._start, args=(w,), daemon=True)
        self.ready.start()

    def _start(self, w):
        f = RUN / f"plane-{secrets.token_hex(6)}.png"
        try:
            import cv2, numpy as np
            from athena import page

            num = lambda k, low, high: min(
                high, max(low, w[k] if isinstance(w.get(k), (int, float)) else 0)
            )
            im = cv2.imdecode(
                np.frombuffer(
                    base64.b64decode(str(w.get("picture") or ""), validate=True), np.uint8
                ),
                cv2.IMREAD_COLOR,
            )
            if im is None or max(im.shape[:2]) > 3000 or not 0.3 < im.shape[1] / im.shape[0] < 3:
                return
            im = page.flat(im)[0]
            edge = round(max(im.shape[:2]) * 0.008)
            im = im[edge:-edge, edge:-edge]
            k = 620 / im.shape[1]
            im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im
            ok, png = cv2.imencode(".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as o:
                o.write(png.tobytes())
            s, a = tell(
                "card.sock",
                3,
                do="plane",
                picture=str(f),
                left=int(num("page", 0, 999)) % 2 == 0,
                side=num("side", -2, 2),
                speed=num("speed", 0, 6),
                **{"in": max(0, num("in", 0, 3000) - (time.time() - self.came) * 1000)},
            )
            if s and a.get("ok"):
                self.line = s
            elif s:
                s.close()
        except Exception as e:
            print("no plane", repr(e), flush=True)
        finally:
            f.unlink(missing_ok=True)

    def land(self, book=0):
        """The page is safe. Returns when the plane touches its place, at most a few seconds later.
        book: so long, in ms, it may wait for the book to open."""
        self.ready.join(4)
        if not self.line:
            return
        try:
            self.line.settimeout(8)
            self.line.sendall((json.dumps({"do": "planeland", "wait": book}) + "\n").encode())
            self.line.recv(200)
            time.sleep(0.6)  # it fades by itself; closing earlier would be fine too
        except OSError:
            pass
        self.gone()

    def gone(self):
        """Ends its line. A plane whose page never came fades where it is."""
        s, self.line = self.line, None
        s and s.close()


def arrive(plane, w, show=None, load=None):
    """The page lies in the booklet. An open book turns to it as the plane touches it; a closed one
    opens at once, below the plane."""

    def turn():
        try:
            show(folder, w["page"])
        except Exception as e:
            print("not shown", repr(e), flush=True)

    folder, is_open = load(w["book"])["folder"] if show else None, False
    if show and plane:
        s, a = tell("book.sock", 1, do="where", folder=folder)
        s and s.close()
        is_open = bool(a.get("open"))
    # a book may take seconds to open; the plane doesn't lie about that long
    opens = threading.Thread(target=turn) if show and not is_open else None
    if opens:
        opens.start()
    try:
        if plane:
            plane.land(3000 if opens else 0)
    finally:
        if is_open:
            turn()
        if opens:
            opens.join()


def visit(c, key, add, there=None):
    """One visitor: a new key for this visit, then pages. Somebody without the key fails at the
    first message and hears nothing."""
    from athena import asone, own
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    with c:
        c.settimeout(6)
        mine = secrets.token_bytes(16)
        c.sendall(mine)
        theirs = exact(c, 16)
        box = AESGCM(hmac.new(key, b"athena door" + mine + theirs, hashlib.sha256).digest())
        got = sent = 0
        w = plane = other = None
        try:
            while True:
                (n,) = struct.unpack(">I", exact(c, 4))
                if not 17 <= n <= (1 << 23 if got else 1 << 20):
                    raise OSError("bad size")
                sealed = exact(c, n)
                try:
                    p = box.decrypt(struct.pack(">IQ", 1, got), sealed, None)
                except InvalidTag:
                    from athena import mates, others

                    if got:
                        raise
                    if who := mates.whose(mine, theirs, sealed):
                        m, own_key, p = who
                        wire = mates.Wire(c, own_key, 0)
                        wire.got = 1
                        c.settimeout(20)  # another computer: it may only throw
                        if c.family != socket.AF_UNIX:
                            mates.alter(m["id"], host=c.getpeername()[0].removeprefix("::ffff:"))
                        mates.visit(m, wire, json.loads(p[1:]))
                        return "computer"
                    if not (who := others.whose(mine, theirs, sealed)):
                        raise
                    other, box, p = who  # a phone besides the one that is thrown to
                got += 1
                c.settimeout(20)
                if got == 1 and c.family != socket.AF_UNIX:
                    at = c.getpeername()[0].removeprefix("::ffff:")
                    others.alter(other["id"], at=at) if other else asone.here(at)
                if p[0] == 0:
                    w = json.loads(p[1:])
                    if other and (no := others.turned_down(w)):
                        for say in no:
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent), b"\0" + json.dumps(say).encode(), None
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") == "edit" and w.get("picture"):
                        continue  # the page comes next
                    if w.get("t") == "edit":
                        a = box.encrypt(
                            struct.pack(">IQ", 0, sent), b"\0" + json.dumps(edit(w)).encode(), None
                        )
                        sent += 1
                        c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") in ("notes", "cute"):
                        for say in notes(w):
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent),
                                b"\0" + json.dumps(say).encode()
                                if isinstance(say, dict)
                                else b"\1" + say,
                                None,
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") == "touch":  # the phone as mouse and keyboard
                        from athena import remote

                        def hear():
                            nonlocal got
                            (n,) = struct.unpack(">I", exact(c, 4))
                            if not 17 <= n <= 1 << 16:
                                raise OSError("bad size")
                            m = json.loads(
                                box.decrypt(struct.pack(">IQ", 1, got), exact(c, n), None)[1:]
                            )
                            got += 1
                            return m if isinstance(m, dict) else {}

                        def say(m):
                            nonlocal sent
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent), b"\0" + json.dumps(m).encode(), None
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)

                        remote.touch(hear, say)
                        return
                    if w.get("t") == "headset":  # calls on the laptop: set up, tried, or undone
                        from athena import headset

                        steps = (
                            headset.pair(bool(w.get("bonded")))
                            if w.get("do") == "pair"
                            else headset.test()
                            if w.get("do") == "test"
                            else []
                        )
                        if w.get("do") == "undo":
                            headset.undo()
                        c.settimeout(20)
                        for say in steps:
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent), b"\0" + json.dumps(say).encode(), None
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)
                        a = box.encrypt(struct.pack(">IQ", 0, sent), b'\0{"t": "done"}', None)
                        sent += 1
                        c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") == "app":  # the phone wants its newer app
                        from athena import update

                        for say in update.bring():
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent),
                                b"\0" + json.dumps(say).encode()
                                if isinstance(say, dict)
                                else b"\2" + say,
                                None,
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") in ("check", "throw"):
                        for say in look() if w["t"] == "check" else [press()]:
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent), b"\0" + json.dumps(say).encode(), None
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") == "webcam" and sys.platform != "linux":
                        a = box.encrypt(
                            struct.pack(">IQ", 0, sent),
                            b"\0"
                            + json.dumps(
                                {
                                    "t": "begun",
                                    "ok": False,
                                    "why": "The phone can be the webcam of a Linux laptop only, for now.",
                                }
                            ).encode(),
                            None,
                        )
                        sent += 1
                        c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    # it waited on the phone until this laptop was back, or somebody sends it
                    if w.get("t") in (
                        "later",
                        "scan",
                        "post",
                        "webcam",
                    ):

                        def say(m):
                            nonlocal sent
                            a = box.encrypt(
                                struct.pack(">IQ", 0, sent), b"\0" + json.dumps(m).encode(), None
                            )
                            sent += 1
                            c.sendall(struct.pack(">I", len(a)) + a)

                        def hear():
                            nonlocal got
                            (n,) = struct.unpack(">I", exact(c, 4))
                            if not 17 <= n <= (1 << 23 if w["t"] == "scan" else 1 << 21):
                                raise OSError("bad size")
                            p = box.decrypt(struct.pack(">IQ", 1, got), exact(c, n), None)
                            got += 1
                            return p

                        if w["t"] == "webcam":
                            c.settimeout(6)
                            c.setsockopt(
                                socket.IPPROTO_TCP,
                                socket.TCP_NODELAY,
                                1,
                                # the phone says something every second
                            ) if c.family != socket.AF_UNIX else None
                        import importlib

                        importlib.import_module("athena." + w["t"]).arrive(w, hear, say)
                        return
                    if w.get("t") == "screen":  # a phone wants to see this screen
                        from athena import mates, others, screens, show

                        key_ = other["key"] if other else key.hex()
                        name = other["name"] if other else own.fresh("phone_name") or "Your phone"
                        c.settimeout(6)  # it says something every second
                        show.arrive(
                            w, mates.Wire.going(c, box, sent, got), screens.who(key_, name, "phone")
                        )
                        return
                    if w.get("t") in asone.DOES:
                        a = box.encrypt(
                            struct.pack(">IQ", 0, sent),
                            b"\0" + json.dumps(asone.visit(w)).encode(),
                            None,
                        )
                        sent += 1
                        c.sendall(struct.pack(">I", len(a)) + a)
                        return
                    if w.get("t") == "plane":
                        plane = plane or Plane(w)  # said before the page, which takes longer
                    continue
                if w and w.get("t") == "edit":
                    a = box.encrypt(
                        struct.pack(">IQ", 0, sent),
                        b"\0" + json.dumps(edit(w, p[1:])).encode(),
                        None,
                    )
                    sent += 1
                    c.sendall(struct.pack(">I", len(a)) + a)
                    return
                if not w or w.get("t") != "sheet":
                    raise OSError("no page")
                try:
                    say = {"t": "kept", "pages": add(w.get("book"), w.get("page"), w, p[1:])}
                except Exception as e:
                    print("not kept", repr(e), flush=True)
                    say = {
                        "t": "failed",
                        "why": "The laptop's disk is full."
                        if getattr(e, "errno", 0) in (28, 122)
                        else "The laptop could not keep this page.",
                    }
                a = box.encrypt(struct.pack(">IQ", 0, sent), b"\0" + json.dumps(say).encode(), None)
                sent += 1
                c.sendall(struct.pack(">I", len(a)) + a)
                if say["t"] == "kept" and (there or plane):
                    (there or arrive)(plane, w)
                    plane = None
                w = None
        finally:
            if plane:
                plane.ready.join(4)
                plane.gone()


def serve(srv, key, add, quiet=60, there=None):
    srv.settimeout(1)
    busy, last = threading.Semaphore(8), time.time()
    on = [0]

    def one(c):
        try:
            visit(c, key, add, there)
        except Exception as e:
            str(e) == "closed" or print("visitor left", type(e).__name__, flush=True)
        finally:
            on[0] -= 1
            busy.release()

    while on[0] or time.time() - last < quiet:
        try:
            c, _ = srv.accept()
        except TimeoutError:
            continue
        last = time.time()
        if busy.acquire(blocking=False):
            on[0] += 1
            threading.Thread(target=one, args=(c,), daemon=True).start()
        else:
            c.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["setup"]:
        setup()
    else:
        import functools, inspect
        from athena import book

        show, add = getattr(book, "show_page", None), book.add
        if show and "turn" in inspect.signature(add).parameters:
            add = functools.partial(add, turn=False)  # it shows here, when the plane lands
        book.clean()
        serve(
            socket.socket(fileno=3),
            bytes.fromhex(json.loads(NOTE.read_text())["key"]),
            add,
            there=lambda plane, w: arrive(plane, w, show, book.load),
        )
