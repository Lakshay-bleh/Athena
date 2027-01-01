#!/usr/bin/python3
"""A throw to a phone that is asleep or away is kept here, and lands when the phone is back. It can
be taken back, and is forgotten after a day.
`later.py` waits as long as anything is left, and then ends. The desktop starts it again after a
restart. Everything stays on this laptop, in files only you can read."""

import fcntl, json, os, shutil, subprocess, sys, tempfile, time, uuid
from contextlib import contextmanager
from pathlib import Path
from athena import HERE, own, pick, recent

HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "athena"
FILE, BOX = HOME / "waiting.json", HOME / "waiting"
DAY, OFTEN, MOST = 86400, 12, 50
KEEP = (
    "kind",
    "send",
    "value",
    "label",
    "title",
    "chat",
    "at",
    "page",
    "front",
    "tabs",
    "tab",
    "address",
    "stay",
    "all",
    "to",
    "throw",
)


@contextmanager
def list_(write=False):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(os.open(FILE.with_suffix(".lock"), os.O_RDWR | os.O_CREAT, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        try:
            l = [
                i
                for i in json.loads(FILE.read_text())
                if isinstance(i, dict) and i.get("id") and isinstance(i.get("item"), dict)
            ]
        except (OSError, ValueError, TypeError):
            l = []
        yield l
        if write:
            n, new = tempfile.mkstemp(prefix=".waiting-", dir=HOME)
            try:
                with os.fdopen(n, "w") as f:
                    json.dump(l, f, ensure_ascii=False)
                os.replace(new, FILE)
            except BaseException:
                Path(new).unlink(missing_ok=True)
                raise


def waiting():
    """What waits, the newest first, as lines for the list of throws."""
    with list_() as l:
        return [
            dict(i["line"], at=i["at"], n=1, waits=i["id"])
            for i in sorted(reversed(l), key=lambda i: -i["at"])
        ]


def can(item):
    # a window or a song is something you do now
    return (
        item["send"] in ("link", "tabs", "files", "text")
        and item["kind"] not in ("song", "app", "call")
        and not item.get("secret")
    )


def put(item, ctx):
    """Keeps it. False when it can't wait, such as something private."""
    line = can(item) and recent.made(item, ctx)
    if not line:
        return False
    i = {k: item[k] for k in KEEP if k in item}
    name = uuid.uuid4().hex
    if item["send"] == "files":
        i["value"] = files = [os.path.abspath(f) for f in item["value"]]
        for n, f in enumerate(files):  # what was made for this throw would be gone soon
            if not f.startswith((str(pick.RUN), "/tmp/")):
                continue
            d = BOX / name
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
            files[n] = str(shutil.copy(f, d / os.path.basename(f)))
            os.chmod(files[n], 0o600)
    with list_(True) as l:
        for old in [
            o
            for o in l
            if not o.get("going")
            and (o["item"]["send"], o["item"]["value"], o["item"].get("to"))
            == (i["send"], i["value"], i.get("to"))
        ]:
            l.remove(old)  # the same thing twice waits once
        if len(l) >= MOST:
            return False
        l.append(
            {
                "id": name,
                "at": round(time.time(), 3),
                "item": i,
                "line": line,
                "keep": recent.leaving(item, ctx),
                "app": ctx.get("wm_class") or "",
            }
        )
    start()
    return True


def drop(name, always=True):
    """Takes it out of the list. False when it is just landing or has landed."""
    with list_(True) as l:
        i = next((i for i in l if i["id"] == name), None)
        if not i or i.get("going") and not always:
            return False
        l.remove(i)
    d = BOX / name
    for f in d.glob("*") if d.is_dir() else ():
        f.unlink(missing_ok=True)
    if d.is_dir():
        d.rmdir()
    return True


def done(item):
    """It has just been thrown by hand after all, so the same thing doesn't land a second time
    later."""
    if not FILE.exists():
        return
    with list_() as l:
        same = [
            i["id"]
            for i in l
            if tuple(i["item"].get(k) for k in ("send", "value", "to"))
            == tuple(item.get(k) for k in ("send", "value", "to"))
        ]
    for name in same:
        drop(name, always=False)


def mark(name, how):
    with list_(True) as l:
        i = next((i for i in l if i["id"] == name), None)
        if i:
            i["going"] = how
        return bool(i)


def tell(text):
    subprocess.Popen(
        ["notify-send", "-e", "-a", "Athena", "Athena", own.words(text)], stderr=subprocess.DEVNULL
    )


def start():
    subprocess.Popen(
        [sys.executable, str(HERE), "later.py"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


# ---- the other way: what waited on the phone


def landed(name, add=False):
    """Whether this one was here before. The phone may ask twice when the Wi-Fi ends in the middle
    of an answer."""
    f = HOME / "landed.json"
    try:
        l = json.loads(f.read_text())
    except (OSError, ValueError):
        l = []
    if add:
        HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
            json.dump([*l, name][-100:], o)
    return name in l


def arrive(w, hear, say):
    """w: {"id", "what"}, the same as in a throw. The answer "later": the laptop is locked, so it
    goes on waiting on the phone."""
    from athena import bring, door, parcel

    what, name = w.get("what"), str(w.get("id") or "")[:64]
    no = lambda why: say({"t": "begun", "ok": False, "why": why})
    if not isinstance(what, dict) or not name or what.get("private"):
        return no("The laptop could not open it.")
    if landed(name):
        return say({"t": "begun", "ok": True})
    line, a = door.tell("card.sock", 2, do="awake")
    line and line.close()
    if not a.get("ok"):
        return say({"t": "begun", "ok": False, "later": True})
    found = bring.find(what)
    if what.get("file"):
        p = parcel.Parcel()
        say({"t": "send"})
        try:
            while (part := hear())[0] != 0:
                p.add(part[1:])
        except Exception:
            p.lose()
            raise
        p.end()
        if not p.wait(int(what.get("size") or 0)):
            return no(p.why or "The file did not come through.")
        found = "file", p.keep(parcel.safe(what["file"]))
    good = bool(found) and bring.show(found, what, None)[0]
    if not good:
        return no("There is nothing like it on the laptop.")
    landed(name, True)
    say({"t": "begun", "ok": True})
    recent.received(what, found)


def name_of(i):
    return "“" + recent.title(i["line"]) + "”"


def braces(s):
    return s.replace("{", "(").replace("}", ")")


def land(i, line, wait=time.sleep):
    """Puts one thing on the phone, without a hand. "later": the phone went away again before it
    could open. "gone": it may have opened, nobody knows. Else opened or failed."""
    item = i["item"]
    line.start()
    line.give(dict(item, keep=i.get("keep") or ""), None)
    end, sent, big = time.time() + 15, None, None
    try:
        while True:
            now = time.time()
            e = line.event() or {}
            t = e.get("t")
            if t in ("locked", "nocamera", "covered", "gone", "left"):
                return "gone" if sent else "later"
            if t == "failed":
                return "failed"
            if t == "opened":
                return "opened" if e.get("how") not in ("picture", "missing") else "missing"
            if not sent and line.state == "ready" and line.uploaded:
                if not mark(i["id"], "open"):
                    return "back"  # taken back meanwhile
                line.say(t="hold", side="right")
                wait(0.5)
                line.say(t="open")
                sent = time.time()
            elif sent and now - sent > 45:
                return "gone"
            elif not sent and now > end and now - max(getattr(line, "moved", None) or 0, 0) > 30:
                return "later"
            if not e:
                wait(0.02)
    finally:
        line.stop(cancel=not sent)


def close_here(item):
    """It has landed, so it leaves the laptop: only the very tab it was, if that still shows the
    same page."""
    tab = item.get("tab") or {}
    if item.get("stay") or "sock" not in tab:
        return
    if item["send"] == "tabs":
        pick.close_tabs(tab, item["tabs"])
    elif item["send"] == "link" and "id" in tab:
        pick.chrome_do(
            tab["sock"], do="close", id=tab["id"], url=item.get("address") or item["value"]
        )


def one(i, line):
    """Tries it once."""
    item = i["item"]
    if item["send"] == "files" and not all(os.path.exists(f) for f in item["value"]):
        drop(i["id"])
        return tell(f"{braces(name_of(i))} isn't on the laptop any more, so it didn't land.")
    if not mark(i["id"], "call"):
        return
    how = land(i, line)
    if how == "later":
        return mark(i["id"], "")
    if how == "back":
        return
    drop(i["id"])
    if how == "opened":
        close_here(item)
        recent.sent(item, {"wm_class": i.get("app") or ""})
    elif how == "gone":
        tell(f"{{phone}} went away while {braces(name_of(i))} was landing. It is still here.")
    elif how != "missing":
        tell(f"{{phone}} couldn't open {braces(name_of(i))}. It is still here.")


def to_mate(i):
    """The same for another computer. True when it doesn't wait any more."""
    from athena import mates

    item, m = i["item"], mates.get(i["item"]["to"])
    if not m:
        drop(i["id"])
        return True  # it was forgotten here
    if item["send"] == "files" and not all(os.path.exists(f) for f in item["value"]):
        drop(i["id"])
        tell(f"{braces(name_of(i))} isn't on this computer any more, so it didn't land.")
        return True
    if not mark(i["id"], "call"):
        return True
    item.setdefault("throw", i["id"])
    how, why = mates.give(m, item)
    if how == "later":
        mark(i["id"], "")
        return False
    drop(i["id"])
    if how != "failed":
        how == "opened" and close_here(item)
        recent.sent(item, {"wm_class": i.get("app") or ""})
    else:
        tell(braces(f"{why} {name_of(i)} is still here."))
    return True


def old(now=None):
    """What nobody came for in a day."""
    with list_() as l:
        gone = [i for i in l if (now or time.time()) - i["at"] > DAY]
    for i in gone:
        drop(i["id"])
        tell(
            f"{braces(name_of(i))} waited a day for {braces(recent.mate(i['item']['to'])) if i['item'].get('to') else '{phone}'} and is forgotten."
        )


def run():
    from athena import carry, door, page, phone

    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    only = open(os.open(HOME / "waiting.run", os.O_RDWR | os.O_CREAT, 0o600), "r+")
    try:
        fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # another one is waiting already
    with list_(True) as l:
        lost = [i for i in l if i.get("going") == "open"]
        for i in l:
            i["going"] = ""
    for i in lost:
        drop(i["id"])  # it was cut off in the middle: never twice
    while True:
        old()
        with list_() as l:
            left = sorted(l, key=lambda i: i["at"])
        if not left:
            return
        try:
            landed_, seen = False, set()
            for i in left:  # one that sleeps doesn't keep the others waiting
                to = i["item"].get("to")
                if to and to not in seen and not page.throwing():
                    seen.add(to)
                    landed_ |= to_mate(i)
            left = [i for i in left if not i["item"].get("to")]
            if not left:
                time.sleep(0.5 if landed_ else OFTEN)
                continue
            if not page.throwing() and (ip := phone.address()) and door.awake(ip):
                one(left[0], carry.Phone(own.PHONE, ip, keys=True))
                time.sleep(1.5)
            else:
                time.sleep(OFTEN)
        except Exception as e:
            print("later", repr(e), flush=True)
            time.sleep(OFTEN)


if __name__ == "__main__":
    run()
