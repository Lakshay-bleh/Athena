"""Other computers, paired with the same code as a phone. Each pair has a key of its own, and the
line is the one of door.py: whoever throws knocks there.
A mate may only bring things, ask whether this computer is there and take back what it just threw.
Everything else at the door is for the phone.
athena computers list, join CODE, ask NAME, always NAME, aim NAME, forget NAME"""

import base64, hashlib, hmac, json, os, queue, re, secrets, socket, struct, subprocess, sys, threading, time, urllib.parse
from pathlib import Path
from athena import door, own

PATIENCE = 25  # seconds the question stays
QUIET = 60  # after a no, the same computer can't ask again for so long
SHORT = 5  # who doesn't answer at first is called for so long
AGAIN = 12  # a line that broke in the middle is tried again for so long
PART = 1 << 18
GONE = "{} didn't answer. It is off, asleep or on another Wi-Fi."


# who they are


def file():
    return door.NOTE.with_name("computers.json")


def write(f, what):
    """Whole at every moment, and only you can read it."""
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_name(f"{f.name}.{os.getpid()}.{threading.get_ident()}")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
        o.write(what)
    os.replace(new, f)


def notes():
    try:
        d = json.loads(file().read_text())
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    d["all"] = [
        m
        for m in d.get("all") or ()
        if isinstance(m, dict)
        and re.fullmatch("[0-9a-f]{16}", str(m.get("id")))
        and re.fullmatch("[0-9a-f]{64}", str(m.get("key")))
        and isinstance(m.get("port"), int)
    ]
    return d


changing = threading.RLock()


def change(how):
    with changing:
        d = notes()
        how(d)
        write(file(), json.dumps(d))


def all_():
    return notes()["all"]


def get(id):
    return next((m for m in all_() if m["id"] == id), None)


def named(name):
    return next(
        (m for m in all_() if name and name.strip().casefold() in (m["name"].casefold(), m["id"])),
        None,
    )


def keep(m):
    """The same computer paired again gets the new key, and is asked about again."""
    change(lambda d: d.update(all=[m, *(o for o in d["all"] if o["id"] != m["id"])]))


def alter(id, **what):
    change(lambda d: [m.update(what) for m in d["all"] if m["id"] == id])


def forget(id):
    def how(d):
        d["all"] = [m for m in d["all"] if m["id"] != id]
        if d.get("aim") == id:
            d.pop("aim")

    change(how)


def aim(id=None):
    """Where the last throw without a camera on the other side went: the id of a computer, or "" for
    nowhere. aim("..") remembers it."""
    if id is not None:
        change(lambda d: d.update(aim=id))
        return id
    d = notes()
    return d["aim"] if d.get("aim") in ("", *(m["id"] for m in d["all"])) else None


def me():
    """This computer's own number, made up once. It says nothing about it."""
    f = door.NOTE.with_name("me")
    try:
        if re.fullmatch("[0-9a-f]{16}", id := f.read_text().strip()):
            return id
    except OSError:
        pass
    write(f, id := secrets.token_hex(8))
    return id


def clean(name):
    return (
        " ".join("".join(c for c in str(name or "") if c.isprintable() and c not in "{}").split())[
            :40
        ]
        or "Another computer"
    )


def name():
    return clean(own.fresh("name") or socket.gethostname().split(".")[0])


# the code: as a picture and for the clipboard the one of meet.py; for typing a short one

LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O or U, so nothing is mixed up


def stretched(short, host, port):
    """The typed code is shorter, so guessing it is made slow. It is also good for one computer
    only, and only while its window is open."""
    return hashlib.scrypt(
        short,
        salt=b"athena code" + socket.inet_aton(host) + struct.pack(">H", port),
        n=1 << 14,
        r=8,
        p=1,
        dklen=32,
    )


def short(host, port):
    """(what a person types, its key)."""
    s = secrets.token_bytes(8)
    b = socket.inet_aton(host) + struct.pack(">H", port) + s
    n = int.from_bytes(b + hashlib.sha256(b"athena code" + b).digest()[:1], "big")
    text = "".join(LETTERS[n >> 5 * i & 31] for i in reversed(range(24)))
    return "-".join(text[i : i + 4] for i in range(0, 24, 4)), stretched(s, host, port)


def home(a):
    """Only a home network, or this very computer in the tests."""
    p = [int(n) for n in a.split(".")]
    return (
        p[0] == 10
        or p[0] == 172
        and 15 < p[1] < 32
        or p[:2] in ([192, 168], [169, 254])
        or ALONE
        and p[0] == 127
    )


ALONE = bool(os.environ.get("ATHENA_ALONE"))  # two copies on one computer


def phones(short):
    """The key behind a code that a phone shows for typing. Android has PBKDF2 and no scrypt."""
    return hashlib.pbkdf2_hmac("sha256", short.encode(), b"athena phone code", 100_000)


def letters(text):
    """What was typed, as the other side wrote it: 24 letters, or None."""
    t = re.sub(r"[\s-]", "", str(text or "").upper()).translate(str.maketrans("OIL", "011"))
    return t if len(t) == 24 and not set(t) - set(LETTERS) else None


def unpacked(t):
    """(address, port, secret, "laptop" or "phone"), or None when a letter is wrong. The last byte
    checks the rest, and differs for the two kinds."""
    n = 0
    for c in t:
        n = n << 5 | LETTERS.index(c)
    b = n.to_bytes(15, "big")
    host, (port,) = socket.inet_ntoa(b[:4]), struct.unpack(">H", b[4:6])
    if not home(host) or port < 1024:
        return None
    for kind, label in (("laptop", b"athena code"), ("phone", b"athena phone code")):
        if hashlib.sha256(label + b[:14]).digest()[:1] == b[14:]:
            return host, port, b[6:14], kind


def kind(text):
    """What a code belongs to: "phone", "laptop", "" when it doesn't say, None when it is none."""
    a = str(text or "").split()
    if a[:1] == ["ATHENA1"] and len(a) == 6:
        first = a[1].split(",")[0]
        return first if first in ("phone", "laptop") else ""
    t = letters(text)
    got = t and unpacked(t)
    return got[3] if got else None


def read(text):
    """({hosts}, port, key) of either kind of code, or None when it isn't a whole one."""
    text = str(text or "").strip()
    a = text.split()
    try:
        if a[:1] == ["ATHENA1"] and len(a) == 6:
            hosts, port, key = (
                [
                    h
                    for h in a[1].split(",")
                    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", h) and home(h)
                ][:6],
                int(a[2]),
                base64.urlsafe_b64decode(a[3] + "=" * (-len(a[3]) % 4)),
            )
            return (hosts, port, key) if hosts and 1023 < port < 65536 and len(key) == 32 else None
        t = letters(text)
        got = t and unpacked(t)
        if not got:
            return None
        host, port, short, whose = got
        return [host], port, stretched(short, host, port) if whose == "laptop" else phones(t)
    except (ValueError, OSError):
        return None


# the line


class Wire:
    """Every message is sealed and numbered, as everywhere in Athena. side: 1 knocks, 0 answers."""

    def __init__(self, s, key, side):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.s, self.box, self.side, self.sent, self.got = s, AESGCM(key), side, 0, 0

    @classmethod
    def going(cls, s, box, sent, got):
        """A line that door.py has begun, and that goes on here."""
        w = cls.__new__(cls)
        w.s, w.box, w.side, w.sent, w.got = s, box, 0, sent, got
        return w

    def send(self, body, kind=0):
        c = self.box.encrypt(struct.pack(">IQ", self.side, self.sent), bytes([kind]) + body, None)
        self.sent += 1
        self.s.sendall(struct.pack(">I", len(c)) + c)

    def say(self, **m):
        self.send(json.dumps(m).encode())

    def read(self, most=1 << 21):
        (n,) = struct.unpack(">I", door.exact(self.s, 4))
        if not 17 <= n <= most:
            raise OSError("bad size")
        p = self.box.decrypt(
            struct.pack(">IQ", 1 - self.side, self.got), door.exact(self.s, n), None
        )
        self.got += 1
        return p

    def hear(self):
        return json.loads(self.read()[1:])


def fresh(key, what, first, second):
    return hmac.new(key, what + first + second, hashlib.sha256).digest()


def places(m):
    """Where this computer may be: where it was last, and by its name in case the router gave it
    another address."""
    yield m["host"]
    try:
        a = socket.gethostbyname(m["local"]) if m.get("local") else ""
    except (OSError, UnicodeError):
        a = ""
    if a and a != m["host"] and home(a):
        yield a


def dial(m, patience=3):
    """A line to this computer. OSError when it isn't there."""
    wrong = OSError("nobody there")
    for host in places(m):
        try:
            s = socket.create_connection((host, m["port"]), patience)
        except OSError as e:
            wrong = e
            continue
        try:
            s.settimeout(8)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            theirs, mine = door.exact(s, 16), os.urandom(16)
            s.sendall(mine)
            w = Wire(s, fresh(bytes.fromhex(m["key"]), b"athena door", theirs, mine), 1)
            if host != m["host"]:
                alter(m["id"], host=host)
            return s, w
        except OSError as e:
            s.close()
            wrong = e
    raise wrong


def whose(mine, theirs, c):
    """(the computer that sealed this first message, its line's key, what it says), or None when it
    is a stranger's."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    for m in all_():
        key = fresh(bytes.fromhex(m["key"]), b"athena door", mine, theirs)
        try:
            return m, key, AESGCM(key).decrypt(struct.pack(">IQ", 1, 0), c, None)
        except InvalidTag:
            pass


# pairing


def opened():
    """The port others knock at here, or None when this computer can only throw and not catch.
    laptop/fit.py has another way."""
    try:
        if not door.known() or not (door.UNITS / "athena-door.socket").exists():
            door.setup()
    except (OSError, subprocess.SubprocessError):
        return None
    return door.known()["door"]["port"]


def card():
    return {
        "mate": me(),
        "name": name(),
        "port": opened() or 0,
        "local": (door.known().get("door") or {}).get("name") or "",
    }


def lasting(key, shows, types):
    return hmac.new(
        key, b"athena computers" + shows.encode() + types.encode(), hashlib.sha256
    ).hexdigest()


def made(said, host, key):
    port, id = said.get("port"), str(said.get("mate"))
    if (
        not re.fullmatch("[0-9a-f]{16}", id)
        or id == me()
        or not isinstance(port, int)
        or port
        and not 1023 < port < 65536
    ):
        raise ValueError("not a computer")
    local = str(said.get("local") or "")
    m = {
        "id": id,
        "name": clean(said.get("name")),
        "host": host,
        "port": port,
        "key": key,
        "free": False,
        "local": local if re.fullmatch(r"[\w-]{1,63}\.local", local) else "",
    }
    keep(m)
    return m


def greet(asks, key, host):
    """Another computer has typed the code here. Returns (the answer for it, what the window
    says)."""
    mine = card()
    m = made(asks, host, lasting(key, mine["mate"], str(asks.get("mate"))))
    return {"t": "paired", **mine}, {
        "t": "mate",
        "name": m["name"],
        "catches": bool(mine["port"]),
        "there": bool(m["port"]),
    }


class No(Exception):
    """Why it didn't work, for a person."""


def heard(c, keys, most=4096):
    """The first message of somebody who has the code: (which of the keys, the line, what it says).
    A stranger's fits none."""
    from cryptography.exceptions import InvalidTag

    c.settimeout(5)
    mine = os.urandom(16)
    c.sendall(mine)
    theirs = door.exact(c, 16)
    (n,) = struct.unpack(">I", door.exact(c, 4))
    if not 17 < n < most:
        raise OSError("bad size")
    sealed = door.exact(c, n)
    for i, key in enumerate(keys):
        w = Wire(c, fresh(key, b"athena line", mine, theirs), 1)
        try:
            p = w.box.decrypt(struct.pack(">IQ", 0, 0), sealed, None)
        except InvalidTag:
            continue
        w.got = 1
        return i, w, json.loads(p[1:])
    raise OSError("a stranger")


def join(text):
    """This computer types the code of the other one."""
    got = read(text)
    if not got:
        raise No("That isn't the whole code. Compare it once more.")
    hosts, port, key = got
    reached = False
    for host in hosts:
        try:
            with socket.create_connection((host, port), 3) as s:
                reached = True
                s.settimeout(8)
                theirs, mine = door.exact(s, 16), os.urandom(16)
                s.sendall(mine)
                w = Wire(s, fresh(key, b"athena line", theirs, mine), 0)
                hello = card()
                w.say(**hello)
                said = w.hear()
        except Exception as e:
            print("not met", type(e).__name__, file=sys.stderr, flush=True)
            continue
        if said.get("t") != "paired" or not said.get("mate"):
            raise No("The other computer has an older Athena. Update it there.")
        if said["mate"] == hello["mate"]:
            raise No("That is this computer's own code.")
        return made(said, host, lasting(key, said["mate"], hello["mate"]))
    raise No(
        "The other computer didn't take this code. Each one works once, so type the new one it shows."
        if reached
        else "The other computer can't be reached. Both must be on the same Wi-Fi, with the code still on its screen."
    )


# what goes over


class Stays(Exception):
    """Why this can't go to another computer."""


def pack(item):
    """(what the other computer hears, [(path, its place in the folder)], it is only a picture of
    it)."""
    from athena import pick, spot

    kind, send, v = item["kind"], item["send"], item["value"]
    out, files, folder = (
        {
            "send": send,
            "label": str(item.get("label") or "")[:200],
            "title": str(item.get("title") or "")[:200],
        },
        [],
        "",
    )
    if kind == "call" or send == "none":
        raise Stays(item.get("why") or "A call can't go to another computer.")
    if send == "link" and str(v).startswith("athena:"):
        from athena import recent

        at = recent.notebook(v)
        pdf = next(iter(Path(at[0]).glob("*.pdf")), None) if at else None
        if not pdf:
            raise Stays("This notebook has no PDF yet, so it can't go to another computer.")
        out.update(send="files", page=int(at[1]) if str(at[1]).isdigit() else 0)
        files, item["stay"] = [(str(pdf), "")], True
    elif send == "link":
        address, more = spot.fresh(item)
        if more.get("mail") or more.get("typed"):
            item["stay"] = True  # what is half written stays open here
        out.update(
            url=spot.words(address or v, more.get("words")),
            **{k: more[k] for k in ("song", "at", "long", "runs") if more.get(k)},
            **({"chat": True} if item.get("chat") else {}),
        )
    elif send == "tabs":
        out["urls"] = list(v)
    elif send == "text":
        out["text"] = str(v)
    elif send == "files":
        from athena import bundle

        folder, files = bundle.spread(v) or (
            "",
            [(pick.zipped(f) if os.path.isdir(f) else f, "") for f in v],
        )
        out.update(page=int(item.get("page") or 0), at=int(item.get("at") or 0))
    else:  # a program that only runs here
        if not item.get("shot") or not os.path.isfile(item["shot"]):
            raise Stays("This window can't go to another computer.")
        out.update(send="files")
        files = [(item["shot"], "")]
    out.update(
        folder=folder,
        files=[
            {"name": os.path.basename(f), "size": os.path.getsize(f), "in": place}
            for f, place in files
        ],
    )
    return out, files, send == "app"


def once(m, s, w, id, out, files, tell, over, asks):
    """One try. Returns (how, words): opened, later or failed. OSError when the line breaks."""
    w.say(t="give", id=id, item=out)
    while True:
        said = w.hear()
        t = said.get("t")
        if over():
            return "failed", ""
        if t == "asks":
            asks()
            continue
        if t == "send":
            whole, sent, told = max(1, sum(f["size"] for f in out["files"])), 0, 0.0
            tell(0)
            for (f, _), about in zip(files, out["files"]):
                left = about["size"]
                with open(f, "rb") as h:
                    while left:
                        part = h.read(min(PART, left))
                        if not part:
                            raise EOFError
                        if over():
                            return "failed", ""
                        w.send(part, 2)
                        left -= len(part)
                        sent += len(part)
                        if time.monotonic() - told > 0.12:
                            told = time.monotonic()
                            tell(sent / whole)
                w.say(t="endfile")
            tell(1)
            s.settimeout(30)
            continue
        return (t if t in ("opened", "later") else "failed"), clean_words(
            str(said.get("why") or "").replace("{here}", m["name"])
        )


def clean_words(s):
    return "".join(c for c in s if c.isprintable() and c not in "{}")[:200]


def give(m, item, tell=lambda share: None, over=lambda: False, asks=lambda: None):
    """Everything about one throw to another computer: opened, picture, later, or failed, and the
    words for it. The same id on every try, so nothing opens twice when only the answer was lost."""
    from athena import carry

    if not m["port"]:
        return "failed", f"{m['name']} can't catch: it has no systemd."
    id = item.setdefault("throw", secrets.token_hex(16))
    try:
        out, files, picture = pack(item)
    except Stays as e:
        return "failed", str(e)
    except OSError as e:
        return "failed", carry.trouble(e)
    # known: it has said something, so it is that computer and it knows this one
    end, known = (
        time.monotonic() + SHORT,
        False,
    )
    far = -1.0

    def alive(share=None):
        nonlocal end, known, far
        known = True
        if share is None or share > far:
            # a line that always breaks at the same place isn't tried for ever
            end, far = (
                time.monotonic() + AGAIN,
                far if share is None else share,
            )

    while True:
        there = False
        try:
            s, w = dial(m)
            there = True
            with s:
                how, why = once(
                    m,
                    s,
                    w,
                    id,
                    out,
                    files,
                    lambda share: (alive(share), tell(share)),
                    over,
                    lambda: (alive(), asks()),
                )
            return ("picture" if how == "opened" and picture else how), why or (
                ""
                if how == "opened"
                else f"{m['name']} is locked."
                if how == "later"
                else f"{m['name']} could not open it."
            )
        except EOFError:
            return "failed", "The file changed while it was on its way, so nothing was sent."
        except (FileNotFoundError, PermissionError) as e:
            return "failed", carry.trouble(e)
        except Exception as e:
            print("mate", type(e).__name__, flush=True)
        if over():
            return "failed", ""
        if time.monotonic() > end:
            return (
                ("failed", f"{m['name']} doesn't know this computer any more. Pair them again.")
                if there and not known
                else ("later", GONE.format(m["name"]))
            )
        time.sleep(0.4)


class Far(threading.Thread):
    """Another computer in the place of carry.Phone, so the hand and the card needn't know the
    difference. It sees no hand; it gets the thing when the hand opens."""

    typed = eyes = blind = tells = False
    tell = uploaded = None
    many = True
    dark = conn = None

    def __init__(self, m):
        super().__init__(daemon=True)
        (
            self.mate,
            self.state,
            self.events,
            self.over,
            self.moved,
            self.pace,
            self.steps,
            self.go,
        ) = m, "ready", queue.Queue(), False, None, {}, {}, threading.Event()
        self.item = None

    def event(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def give(self, item, picture=None):
        self.item = item
        item["to"] = self.mate["id"]

    def say(self, t="", **m):
        if t == "open":
            self.go.set()

    def stop(self, cancel=False):
        self.over = self.over or cancel
        self.go.set()

    def asks(self):
        self.moved = time.time()

    def far(self, share):
        self.moved = time.time()
        if self.tell:
            self.tell(share)

    def run(self):
        self.go.wait()
        if self.over or not self.item:
            return
        how, why = give(self.mate, self.item, self.far, lambda: self.over, self.asks)
        if not self.over:
            self.events.put(
                {"t": "opened", "how": "picture" if how == "picture" else "opened"}
                if how in ("opened", "picture")
                else {"t": "away" if how == "later" else "failed", "why": why}
            )


class Nobody(Far):
    """The place of a phone where none was set up: the thing can only go to a computer."""

    nobody = True

    def __init__(self):
        super().__init__(None)
        self.state = ""

    def give(self, item, picture=None):
        pass


def button():
    """Where "throw without a hand" goes: the computer that got the last one, the only one there is
    when no phone was set up, or None for the phone."""
    all = all_()
    id = aim()
    return get(id) if id else all[0] if all and id is None and not phone_there() else None


def phone_there():
    """A phone was set up here."""
    return bool(own.PHONE or door.LINE.exists() or (door.note() or {}).get("phone"))


def everyone(item):
    """A throw for all devices also goes to the computers, each at its own pace: later.py takes it
    there."""
    from athena import later

    rest = {k: v for k, v in item.items() if k not in ("tab", "throw", "to", "all")}
    for id in [*(m["id"] for m in all_()), *([None] if phone_there() else [])]:
        if id != item.get("to"):
            later.put({**rest, "stay": True, **({"to": id} if id else {})}, {})


# what comes in

asked, refused, opening, working = threading.Lock(), {}, {}, threading.Lock()


def question(text):
    """ "yes", "always" or "no". Nobody there is a no. On Windows and Mac laptop/ask.py asks."""
    try:
        said = subprocess.run(
            [
                "notify-send",
                "-a",
                "Athena",
                "-u",
                "critical",
                "-t",
                str(PATIENCE * 1000),
                "--action=yes=Let it in",
                "--action=always=Always",
                "--action=no=Not now",
                "Athena",
                text,
            ],
            capture_output=True,
            text=True,
            timeout=PATIENCE,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        said = ""
    return said if said in ("yes", "always") else "no"


def what(item):
    """The thing in a few words. A link names its site, because its title can say anything."""
    send, files = item.get("send"), item.get("files") or []
    if send == "link":
        return urllib.parse.urlsplit(str(item.get("url"))).hostname or "a link"
    if send == "tabs":
        return f"{len(item.get('urls') or ())} tabs"
    if send == "text":
        return "some text"
    return (
        "the folder " + clean_words(str(item["folder"]))[:40]
        if item.get("folder")
        else f"{len(files)} files"
        if len(files) > 1
        else clean_words(str((files or [{}])[0].get("name") or "a file"))[:40]
    )


def awake():
    """Somebody could see it open. A desktop that can't say it is asked in another way."""
    from athena import locked

    s, a = door.tell("card.sock", 2, do="awake")
    s and s.close()
    return bool(a["ok"]) if "ok" in a else not locked.now()


def allowed(m, item, say):
    """None when it may come in, else the answer."""
    if m["free"]:
        return None
    if time.monotonic() - refused.get(m["id"], -QUIET) < QUIET:
        return {"t": "failed", "why": "{here} didn't let it in."}
    if not asked.acquire(blocking=False):
        return {"t": "failed", "why": "{here} is being asked about another throw."}
    try:
        got = queue.Queue()
        threading.Thread(
            target=lambda: got.put(question(f"{m['name']} wants to throw {what(item)}")),
            daemon=True,
        ).start()
        for _ in range(PATIENCE + 2):
            say(t="asks")  # raises when the other one has gone
            try:
                said = got.get(timeout=1)
                break
            except queue.Empty:
                said = "no"
    finally:
        asked.release()
    if said == "always":
        alter(m["id"], free=True)
    if said in ("yes", "always"):
        return None
    refused[m["id"]] = time.monotonic()
    return {"t": "failed", "why": "{here} didn't let it in."}


def good(item):
    """Only what a throw can be, whatever the other side says."""
    from athena import pick

    send = item.get("send")
    files = item.get("files") or []
    if send == "link":
        return bool(pick.web(item.get("url")) or re.match(r"spotify:[\w:]+$", str(item.get("url"))))
    if send == "tabs":
        return (
            isinstance(item.get("urls"), list)
            and 0 < len(item["urls"]) < 200
            and all(isinstance(u, str) and pick.web(u) for u in item["urls"])
        )
    if send == "text":
        return isinstance(item.get("text"), str) and bool(item["text"].strip())
    return (
        send == "files"
        and isinstance(files, list)
        and 0 < len(files) <= 300
        and all(
            isinstance(f, dict) and isinstance(f.get("size"), int) and f["size"] >= 0 for f in files
        )
    )


def words(item):
    """The same as bring.py hears it from a phone, so everything opens the same way."""
    num = lambda k: item[k] if isinstance(item.get(k), (int, float)) and item[k] > 0 else 0
    play = {
        "app": "computer",
        "title": str(item.get("song") or "")[:200],
        "at": num("at") * 1000,
        "long": num("long") * 1000,
        "runs": bool(item.get("runs")),
    }
    return {
        "app": "computer",
        "label": str(item.get("label") or "")[:200],
        "title": str(item.get("title") or "")[:200],
        **({"url": item["url"]} if item.get("url") else {}),
        **({"page": int(num("page"))} if num("page") else {}),
        **({"media": play} if num("at") else {}),
        **({"chat": {}} if item.get("chat") else {}),
        **({"copied": "text", "text": item["text"]} if item.get("send") == "text" else {}),
    }


def caught(item, w, files):
    """Opens it here. Returns (what was opened, None) or (None, why not)."""
    from athena import bring, spot

    send = item["send"]
    if send == "text":
        s, a = door.tell("card.sock", 3, do="copy", text=item["text"])
        s and s.close()
        if not a.get("ok"):
            return None, "{here} could not take the text."
        bring.tell("Copied. Paste it anywhere.")
        return ("text", ""), None
    if send == "tabs":
        try:
            subprocess.Popen(
                bring.tabs(item["urls"]),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            return None, "{here} could not open the tabs."
        return ("tabs", " ".join(item["urls"])), None
    found = (
        ("file", files)
        if send == "files"
        else ("page" if item["url"].startswith("http") else "address", item["url"])
    )
    if not bring.show(found, w, None)[0]:
        return (
            None,
            "{here} has the file in Downloads, but could not open it."
            if send == "files"
            else "{here} could not open it.",
        )
    if follow := spot.after(w, found):
        spot.begin(follow)
    return found, None


def visit(m, wire, asks):
    """A paired computer has knocked, see door.py."""
    t = asks.get("t")
    if t == "undo":
        return wire.say(t="begun", ok=pressed(str(asks.get("id") or "")))
    if t == "hello":
        return wire.say(t="hello", ok=awake())
    if t != "give" or not isinstance(asks.get("item"), dict):
        return wire.say(t="failed", why="Update Athena on {here}.")
    id, item = str(asks.get("id") or "")[:64], asks["item"]
    if not id or not good(item):
        return wire.say(t="failed", why="{here} could not open it.")
    with working:
        mine = opening.setdefault(m["id"] + id, threading.Lock())
    with mine:
        wire.say(**take(m, wire, id, item))  # a second try waits for the first one


def take(m, wire, id, item):
    from athena import bundle, later, parcel, recent, undo

    if later.landed(m["id"] + id):
        return {"t": "opened"}
    if not awake():
        return {"t": "later"}
    if no := allowed(m, item, wire.say):
        return no
    files = None
    if item["send"] == "files":
        about = item["files"]
        several = len(about) > 1 or item.get("folder")
        p = bundle.Bundle(about, item.get("folder") or "") if several else parcel.Parcel()
        left = [f["size"] for f in about]
        whole, moved = max(1, sum(left)), 0
        wire.say(t="send")
        wire.s.settimeout(parcel.STALLED)
        told = 0.0
        try:
            while left:
                part = wire.read()
                if part[0] == 2:
                    left[0] -= len(part) - 1
                    moved += len(part) - 1
                    if left[0] < 0:
                        raise OSError("more than it said")
                    p.add(part[1:])
                    if time.monotonic() - told > 0.2:
                        told = time.monotonic()
                        wrapped(moved / whole, what(item))
                elif left.pop(0):
                    raise OSError("less than it said")
                else:
                    if not several and not about[0]["size"]:
                        p.add(b"")
                    p.end()
                if p.done.is_set() and p.why:
                    return {
                        "t": "failed",
                        "why": p.why.replace("The laptop", "{here}").replace(
                            "the laptop", "{here}"
                        ),
                    }
            if not p.wait(sum(f["size"] for f in about)):
                return {"t": "failed", "why": p.why or "It did not come through."}
            files = p.keep(parcel.safe(str(about[0].get("name"))))
        except BaseException:
            p.lose()
            raise
        finally:
            wrapped(None)
    since, w = time.time(), words(item)
    try:
        found, why = caught(item, w, files)
    except Exception as e:
        print("not opened", type(e).__name__, flush=True)
        found, why = None, "{here} could not open it."
    if why:
        return {"t": "failed", "why": why}
    later.landed(m["id"] + id, True)
    recent.received(
        {
            **w,
            **({"file": os.path.basename(files)} if files else {}),
            "from": m["name"],
            "tabs": item.get("send") == "tabs",
        },
        found,
    )
    undo.from_mate(m, id, since, item)
    return {"t": "opened"}


def wrapped(share, name=""):
    from athena import carry

    carry.wrapped(share, name)


# taking it back


def pressed(id):
    """The other side pressed Undo for this very throw."""
    try:
        on = json.loads((door.RUN / "undo-mate").read_text())
    except (OSError, ValueError):
        return False
    if not id or on.get("id") != id:
        return False
    s, a = door.tell("card.sock", 3, do="undo-press")
    s and s.close()
    return bool(a.get("ok"))


def undone(id, to):
    """Tells the other side. It has a few seconds, like a person."""
    m = get(to)
    if not m:
        return None
    try:
        s, w = dial(m)
        with s:
            w.say(t="undo", id=id)
            return w.hear()
    except Exception as e:
        print("not undone there", type(e).__name__, flush=True)


def main(args):
    do, who = args[0] if args else "", " ".join(args[1:])
    if do == "list":
        for m in all_():
            print(
                f"{m['name']}  {'always' if m['free'] else 'asks each time'}{'  last throw' if aim() == m['id'] else ''}"
            )
        return 0
    if do == "join":
        try:
            print(f"{join(who)['name']} and this computer know each other now.")
            return 0
        except No as e:
            print(e)
            return 1
    m = named(who)
    if do in ("ask", "always", "aim", "forget") and m:
        {
            "ask": lambda: alter(m["id"], free=False),
            "always": lambda: alter(m["id"], free=True),
            "aim": lambda: aim(m["id"]),
            "forget": lambda: forget(m["id"]),
        }[do]()
        return 0
    print(f"There is no computer called {who}." if who else __doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
