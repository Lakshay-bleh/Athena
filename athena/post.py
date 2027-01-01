#!/usr/bin/python3
"""Files, links and words between the phone and this laptop, without a hand. They go over the lines
the two have already: door.py here, Line.java there.
athena send FILE...        to the phone
athena send --link ADDRESS
athena send --text         the words are read from stdin

Whoever receives leads. It says from which byte of which file it wants to go on, so a line that
broke continues where it stopped.
  sender    {"id", "files": [{"name", "size", "in"}], "folder"}  or  {"id", "link"}  or  {"id",
  "text"}
  receiver  {"t": "wait"}   {"t": "from", "n": 2, "at": 700}   {"t": "kept"}   {"t": "no", "why"}
  sender    the bytes, then {"t": "end", "sha": what the whole file adds up to}
"kept" is said only when every file has its length, adds up to the same, and lies in its place."""

import hashlib, hmac, json, os, re, secrets, shutil, socket, struct, subprocess, sys, tempfile, threading, time
from pathlib import Path
from athena import HERE

DATA, PART = 2, 1 << 18
MOST, WORDS, ADDRESS = 1000, 300_000, 8000  # files in one sending; letters; letters of an address
KEEP = 3 * 86400  # seconds that something half stays, in case the rest still comes
PATIENCE = 90  # seconds without a single byte before the sender gives up


class No(Exception):
    """It can't be done, and trying again won't help. Says why, for a person. mine: the half that is
    here belongs to it and goes."""

    def __init__(self, why, mine=True):
        super().__init__(why)
        self.mine = mine


# what comes in

_lock, _now = threading.Lock(), {}  # who is writing: {id of the sending: the newest line for it}


def sum_of(path, upto=None, busy=lambda: None):
    h, left, said = hashlib.sha256(), upto, time.monotonic()
    with open(path, "rb") as f:
        while left is None or left > 0:
            p = f.read(1 << 20 if left is None else min(1 << 20, left))
            if not p:
                break
            h.update(p)
            if left is not None:
                left -= len(p)
            if time.monotonic() - said > 2:
                said = time.monotonic()
                busy()
    return h


def listed(w):
    """The files it wants to send, with names that lead nowhere else. Raises No for everything
    odd."""
    from athena import parcel

    l = w.get("files")
    if not isinstance(l, list) or not l:
        raise No("There was no file in it.")
    if len(l) > MOST:
        raise No(f"More than {MOST} files at once. Put them into a folder first.")
    out = []
    for f in l:
        size = f.get("size") if isinstance(f, dict) else None
        if not isinstance(size, int) or isinstance(size, bool) or not 0 <= size < 1 << 44:
            raise No("The laptop could not read the list of files.")
        places = [parcel.safe(p) for p in str(f.get("in") or "").split("/") if p and p != "."]
        if len(places) > 20 or ".." in str(f.get("in") or "").split("/"):
            raise No("The laptop could not read the list of files.")
        out.append((parcel.safe(f.get("name")), size, places))
    return out


def tidy(box, now=None):
    """What never became whole goes after three days. Only Athena's own half things have such
    names."""
    for d in Path(box).glob(".on-its-way-*"):
        try:
            if (
                re.fullmatch(r"\.on-its-way-[0-9a-f]{32}", d.name)
                and d.is_dir()
                and not d.is_symlink()
                and (now or time.time()) - d.stat().st_mtime > KEEP
            ):
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def receive(w, hear, say, box=None, tell=lambda share, name: None):
    """Takes the files. Returns where they are now. Raises No, or OSError when the line broke; then
    the half of it waits for the rest."""
    from athena import parcel

    box, files, id_ = Path(box or parcel.BOX), listed(w), w["id"]
    room, me = box / f".on-its-way-{id_}", object()
    box.mkdir(parents=True, exist_ok=True)
    tidy(box)
    with _lock:
        _now[id_] = me  # an older line for the same thing may still hang; it writes nothing more
    try:
        room.mkdir(mode=0o700, exist_ok=True)
        plan, asked = room / "list.json", json.dumps(files)
        if not plan.exists():
            plan.write_text(asked)
        elif plan.read_text() != asked:
            raise No("These are not the files that began to come. Send them again.", mine=False)
        whole = sum(size for _, size, _ in files)
        have = lambda n: next(
            (p.stat().st_size for p in (room / f"{n}.ok", room / str(n)) if p.exists()), 0
        )
        if shutil.disk_usage(box).free < whole - sum(have(n) for n in range(len(files))) + (
            20 << 20
        ):
            raise No("The laptop's disk is full.")
        for n, (name, size, _) in enumerate(files):
            for turn in range(3):
                if (room / f"{n}.ok").exists() or one(
                    room,
                    n,
                    size,
                    me,
                    id_,
                    hear,
                    say,
                    lambda here: tell(
                        (sum(have(i) for i in range(n)) + here) / max(1, whole), name
                    ),
                ):
                    break
            else:
                raise No(f"“{name}” changed on the way. Send it again.")
        with _lock:
            if _now.get(id_) is not me:
                raise OSError("closed")
            return settle(room, box, files, str(w.get("folder") or ""))
    except No as e:
        if e.mine:
            shutil.rmtree(room, ignore_errors=True)
        raise
    except OSError as e:
        if e.errno in (28, 122):
            shutil.rmtree(room, ignore_errors=True)
            raise No("The laptop's disk is full.") from e  # ENOSPC, EDQUOT
        raise
    finally:
        with _lock:
            if _now.get(id_) is me:
                del _now[id_]


def one(room, n, size, me, id_, hear, say, tell):
    """One file, from wherever it stopped the last time. False when it doesn't add up; then it
    begins anew."""
    part = room / str(n)
    at = part.stat().st_size if part.exists() else 0
    if at > size:
        part.unlink()
        at = 0
    h = sum_of(part, at, lambda: say({"t": "wait"})) if at else hashlib.sha256()
    say({"t": "from", "n": n, "at": at})
    with open(part, "ab") as f:
        while True:
            p = hear()
            if p[0] == DATA:
                with _lock:
                    if _now.get(id_) is not me:
                        raise OSError("closed")
                    at += len(p) - 1
                    if at > size:
                        raise No("There was more in the file than it said.")
                    f.write(p[1:])
                h.update(p[1:])
                tell(at)
                continue
            m = json.loads(p[1:])
            if m.get("t") == "cancel":
                raise No("")
            if m.get("t") == "end":
                break
        f.flush()
        os.fsync(f.fileno())
    if at != size or not hmac.compare_digest(h.hexdigest(), str(m.get("sha"))):
        part.unlink()
        return False
    part.rename(room / f"{n}.ok")
    return True


def settle(room, box, files, folder):
    """All are here. A single file gets its name, several lie together in one folder. What is there
    already is never replaced."""
    from athena import bundle, parcel

    if len(files) == 1 and not folder and not files[0][2]:
        out = put(room / "0.ok", box, files[0][0])
    else:
        inside = room / "whole"
        for n, (name, _, places) in enumerate(files):
            to = inside.joinpath(*places)
            to.mkdir(parents=True, exist_ok=True)
            if (room / f"{n}.ok").exists():
                put(room / f"{n}.ok", to, name)
        label = parcel.safe(folder) if folder else bundle.name(len(files))
        for n in range(1, 1000):
            out = box / (label if n == 1 else f"{label} ({n})")
            try:
                out.mkdir(mode=0o700)
                break
            except FileExistsError:
                continue
        else:
            raise No("There are too many folders with this name.")
        for f in inside.iterdir():
            f.rename(out / f.name)  # into the empty one it just made
    shutil.rmtree(room, ignore_errors=True)
    return str(out)


def put(src, box, name):
    p = _parcel(src, box)
    return p.keep(name)


def _parcel(src, box):
    from athena import parcel

    p = parcel.Parcel(box)
    p.file, p.size = open(src, "rb"), src.stat().st_size
    return p


def arrive(w, hear, say):
    """At the door: the phone sends something. It is opened only when it is a link; words go to the
    clipboard, and files only lie there."""
    from athena import later

    id_ = w.get("id")
    try:
        if not isinstance(id_, str) or not re.fullmatch(r"[0-9a-f]{32}", id_):
            raise No("The laptop didn't understand this.")
        with _lock:
            before = later.landed("post " + id_)
        if before:
            return say({"t": "kept"})  # its answer got lost
        if "link" in w:
            link(w["link"])
        elif "text" in w:
            text(w["text"])
        else:
            say({"t": "wait"})
            sign = Sign()
            ends = None
            try:
                ends = receive(w, hear, say, tell=sign)
            finally:
                sign.over()
            if w.get("trial") is True:
                os.unlink(ends)  # only Check & fix, see trial()
                return say({"t": "kept"})
        with _lock:
            later.landed("post " + id_, True)
        say({"t": "kept"})
        if "files" in w:
            told(ends, len(w["files"]))
    except No as e:
        say({"t": "no", "why": str(e)})


class Sign:
    """The parcel on the screen, only when it takes a while."""

    def __init__(self):
        self.began, self.last = time.monotonic(), 0

    def __call__(self, share, name):
        now = time.monotonic()
        if now - self.began > 1.5 and now - self.last > 0.4:
            self.last = now
            show(share, name)

    def over(self):
        if self.last:
            show(None, "")


def show(share, name):
    from athena import carry

    carry.wrapped(share, name)


def link(address):
    from athena import door

    if (
        not isinstance(address, str)
        or len(address) > ADDRESS
        or not re.fullmatch(r"https?://[^\s\x00-\x1f\x7f]+", address, re.I)
    ):
        raise No("The laptop opens only web addresses.")
    s, a = door.tell("card.sock", 2, do="awake")
    s and s.close()
    if s and not a.get("ok"):
        raise No("Unlock the laptop first.")
    start(["xdg-open", address])


def text(words):
    from athena import asone, door

    if not isinstance(words, str) or not words.strip():
        raise No("There was nothing in it.")
    if len(words) > WORDS:
        raise No("That is too much text. Send it as a file.")
    s, a = door.tell("card.sock", 3, do="copy", text=words)
    s and s.close()
    if not a.get("ok"):
        raise No("The laptop can't take the words right now. Log out there and back in once.")
    asone.say("Copied on {phone}. Paste it here.")


def start(cmd):
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def told(path, n):
    """Says that it is here. It is opened only by a press."""
    from athena import recent

    try:
        recent.received({"title": os.path.basename(path)}, ("file", path))
    except Exception as e:
        print("not in the list", type(e).__name__, flush=True)
    start([sys.executable, str(HERE), "post.py", "--told", path, str(n)])


# what goes out


class Line:
    """The phone's own line, open for more than one question."""

    def __init__(self, ip, port, key, patience=30):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from athena import door

        self.exact, self.sent, self.got = door.exact, 0, 0
        self.s = socket.create_connection((ip, port), 3)
        self.s.settimeout(patience)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        try:
            theirs, mine = door.exact(self.s, 16), os.urandom(16)
            self.s.sendall(mine)
        except OSError:
            self.s.close()
            raise
        self.box = AESGCM(hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest())

    def send(self, body, kind=0):
        c = self.box.encrypt(
            struct.pack(">IQ", 0, self.sent),
            bytes([kind]) + (body if kind else json.dumps(body).encode()),
            None,
        )
        self.sent += 1
        self.s.sendall(struct.pack(">I", len(c)) + c)

    def hear(self):
        (n,) = struct.unpack(">I", self.exact(self.s, 4))
        if not 17 < n < 1 << 16:
            raise OSError("bad size")
        p = self.box.decrypt(struct.pack(">IQ", 1, self.got), self.exact(self.s, n), None)
        self.got += 1
        return json.loads(p[1:])

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.s.close()


def port():
    from athena import door

    return int(door.LINE.read_text())


def able(ip):
    """What the app there says about itself: True, False when it is too old for this, None when it
    isn't there."""
    from athena import door

    try:
        a = door.ask(ip, "awake", 3, port=port())
    except Exception:
        return None
    new = a.get("post") == 1
    if new != bool((door.note() or {}).get("post")):
        door.keep(post=new)
    return new


def there(patience=6):
    """(its address, whether it can take things this way)."""
    from athena import phone, where

    end, ip = time.monotonic() + patience, phone.address()
    while True:
        can = able(ip) if ip else None
        if can is not None:
            return ip, can
        if time.monotonic() > end:
            return None, None
        time.sleep(0.3)
        ip = where.find() or ip


def spread(files):
    """[(path, name, place)] and the name of the folder there. A folder with very much in it goes as
    one zip."""
    from athena import bundle, pick

    many = bundle.spread(files)
    folder, all_ = many or (
        "",
        [(pick.zipped(f) if os.path.isdir(f) else os.path.abspath(f), "") for f in files],
    )
    return folder, [(f, os.path.basename(f), place) for f, place in all_]


def give(line, id_, folder, files, tell=lambda share: None, more=None):
    """Everything the phone asks for, until it says that it has it all."""
    whole, before = max(1, sum(s for *_, s in files)), 0
    line.send(
        {
            **(more or {}),
            "ask": "post",
            "id": id_,
            "folder": folder,
            "files": [{"name": n, "size": s, "in": at} for _, n, at, s in files],
        }
    )
    while True:
        m = line.hear()
        t = m.get("t")
        if t == "kept":
            tell(1.0)
            return
        if t == "no":
            raise No(str(m.get("why") or "")[:200])
        if t != "from":
            continue
        n, at = m.get("n"), m.get("at")
        if (
            not isinstance(n, int)
            or not 0 <= n < len(files)
            or not isinstance(at, int)
            or not 0 <= at <= files[n][3]
        ):
            raise No("The phone asked for something that isn't there.")
        path, name, _, size = files[n]
        before = sum(s for *_, s in files[:n])
        try:
            if os.path.getsize(path) != size:
                raise No(f"“{name}” changed while it was on its way. Send it again.")
            h = sum_of(path, at, lambda: line.send({"t": "wait"}))
            with open(path, "rb") as f:
                f.seek(at)
                while at < size and (p := f.read(min(PART, size - at))):
                    h.update(p)
                    line.send(p, DATA)
                    at += len(p)
                    tell((before + at) / whole)
        except (FileNotFoundError, PermissionError) as e:
            raise No(f"“{name}” can't be read any more.") from e
        line.send({"t": "end", "sha": h.hexdigest()})


def go(what, files=(), folder="", tell=lambda share: None, patience=PATIENCE, at=None):
    """Sends one thing and stays with it while the Wi-Fi comes and goes. Returns None when the phone
    has it, else why not, for a person."""
    from athena import door, own

    id_, moved, ip, high = secrets.token_hex(16), time.monotonic(), None, 0.0

    def on(share):
        nonlocal moved, high
        if share > high:
            high, moved = share, time.monotonic()
        tell(share)

    try:
        files = [(f, n, place, os.path.getsize(f)) for f, n, place in files]
    except OSError:
        return "The file is not there any more, so nothing was sent."
    if len(files) > MOST:
        return f"More than {MOST} files at once. Put them into a folder and send that."
    old, line, shut = False, None, 0
    while True:
        ip, can = at() if at else there()
        if can is False:
            old = True
            break
        if can:
            line, was = None, high
            try:
                with Line(ip, port(), bytes.fromhex(door.note()["key"])) as line:
                    if files:
                        give(line, id_, folder, files, on, what)
                        return None
                    line.send({"ask": "post", "id": id_, **what})
                    while (m := line.hear()).get("t") == "wait":
                        pass
                    if m.get("t") == "kept":
                        return None
                    return own.words("{phone} said no: ") + str(m.get("why") or "")[:200]
            except No as e:
                return str(e) or own.words("{phone} stopped it.")
            except Exception as e:
                # also a wrong answer: whoever that was, it hasn't got it
                print("the line broke", type(e).__name__, flush=True)
                # it answered and hung up at once: not the Wi-Fi, and it would do so again
                hung = line and line.got and high == was and not isinstance(e, TimeoutError)
                shut = shut + 1 if hung else 0
                if shut == 4:
                    return own.words(
                        "{phone} answered, but Athena there couldn't take it. Update Athena on {phone}, then send it again."
                    )
        if time.monotonic() - moved > patience:
            break
        time.sleep(0.4)
    return (
        own.words("Update Athena on {phone}, then it can take this.")
        if old
        else own.words(
            "{phone} didn't answer. It must be on and on the same Wi-Fi."
            if not high
            else "{phone}'s Wi-Fi kept cutting out, so not all of it arrived. Move closer to the router and send it again."
        )
    )


def trial():
    """Check & fix: a few bytes really go to the phone and some really come back; both sides throw
    them away. (whether it worked, what a person is told), or None when nobody is there."""
    from athena import door, own

    ip, can = there(3)
    if not ip:
        return None
    try:
        knows = door.ask(ip, "awake", 3, port=port()).get("trial") == 1
    except Exception:
        return None
    if not can or not knows:
        return False, own.words("Update Athena on {phone}. This one can't check sending")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "Athena test.txt"
        f.write_text("Athena looks whether files arrive.")
        wrong = go({"trial": True}, [(str(f), f.name, "")], patience=6)
    if wrong:
        return False, own.words("Files don't get to {phone}: ") + wrong
    try:
        wrong = door.ask(ip, "trial", 20, port=port()).get("why")
    except Exception as e:
        print("trial", type(e).__name__, file=sys.stderr, flush=True)
        wrong = own.words("{phone} stopped answering.")
    if wrong:
        return False, own.words("Files don't get from {phone} to the laptop: ") + str(wrong)[:200]
    return True, own.words("Files go to {phone} and back")


def main(a):
    from athena import asone, carry

    if a[:1] == ["--told"]:
        path, n = a[1], int(a[2])
        if (
            asone.say(
                f"{n} files are here from {{phone}}"
                if n > 1
                else os.path.basename(path).replace("{", "(").replace("}", ")") + " is here",
                "Show",
                wait=True,
            )
            == "Show"
        ):
            start(["xdg-open", path if os.path.isdir(path) else os.path.dirname(path)])
        return 0
    if a[:1] == ["--link"] and len(a) == 2:
        wrong = go({"link": a[1]}, patience=8)
    elif a == ["--text"]:
        wrong = go({"text": sys.stdin.read(WORDS)}, patience=8)
    elif a and not a[0].startswith("--"):
        try:
            folder, files = spread(a)
        except Exception as e:
            wrong = carry.trouble(e)
        else:
            sign = Sign()
            name = files[0][1] if len(files) == 1 else f"{len(files)} files"
            try:
                wrong = go({}, files, folder, lambda share: sign(share, name))
            finally:
                sign.over()
    else:
        print(__doc__)
        return 2
    if wrong:
        asone.say(wrong.replace("{", "(").replace("}", ")"))
        print(wrong, flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
