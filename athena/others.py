"""The phones that are connected besides the one this laptop throws to. Throws, calls and the
phone's screen belong to one phone at a time, the one in door.json. Every other one keeps a key of
its own here: it may send things and bring pages, and a click makes it the one that is thrown to.
Nobody loses a connection by that."""

import hashlib, hmac, json, os, re, secrets, socket, struct, subprocess, threading
from athena import asone, door, own

HEX = re.compile("[0-9a-f]{64}")
changing = threading.RLock()


def file():
    return door.NOTE.with_name("phones.json")


def all_():
    """[{"id", "name", "key", "line", "at"}], the newest first. What isn't whole is left out."""
    try:
        found = json.loads(file().read_text())["all"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [
        p
        for p in (found if isinstance(found, list) else [])
        if isinstance(p, dict)
        and re.fullmatch("[0-9a-f]{16}", str(p.get("id")))
        and HEX.fullmatch(str(p.get("key")))
        and isinstance(p.get("line"), int)
    ]


def _write(all_phones):
    from athena import mates

    mates.write(file(), json.dumps({"all": all_phones}))


def get(id):
    return next((p for p in all_() if p["id"] == id), None)


def keep(p):
    with changing:
        _write([p, *(o for o in all_() if o["id"] != p["id"])])


def alter(id, **what):
    with changing:
        now = all_()
        for p in now:
            if p["id"] == id and any(p.get(k) != v for k, v in what.items()):
                p.update(what)
                _write(now)


def drop(id):
    with changing:
        _write([p for p in all_() if p["id"] != id])


# the one that is thrown to


class First:
    """That phone, and where this computer keeps it. Windows and the Mac have one more file for it,
    see laptop/phones.py."""

    def me(self):
        """This computer's made-up number in a code. It says nothing about the computer."""
        d = door.note()
        return (
            hashlib.sha256(b"athena laptop" + bytes.fromhex(d["key"])).hexdigest()[:16]
            if d
            else secrets.token_hex(8)
        )

    def more(self, id, secret):
        """What else is kept of a phone that has read the code with this secret."""
        return {}

    def main(self):
        """It in the same words as the others, or None. An old one may have no number of its own:
        it was connected before there was a code."""
        d = door.note()
        if not d or not (d.get("phone") or door.LINE.exists()):
            return None
        try:
            line = int(door.LINE.read_text())
        except (OSError, ValueError):
            line = 0
        try:
            at = asone.AT.read_text().strip()
        except OSError:
            at = ""
        return {
            "id": d.get("phone")
            or hashlib.sha256(b"athena phone" + d["key"].encode()).hexdigest()[:16],
            "name": own.fresh("phone_name") or "Your phone",
            "key": d["key"],
            "line": line,
            "at": at,
            "post": bool(d.get("post")),
            "link": own.fresh("phone"),  # its name for old_way.py
        }

    def seen(self, at):
        """It was let in from this address."""
        asone.here(at)

    def welcome(self, p):
        """It has just been connected, for the first time or once more. False when its name could
        not be written down, because the settings file has a mistake in it."""
        door.keep(phone=p["id"])
        drop(p["id"])
        asone.here(p["at"])
        door.LINE.parent.mkdir(parents=True, exist_ok=True)
        door.LINE.write_text(str(p["line"]))
        try:
            # a name you gave it yourself stays
            asone.settle(**({} if own.fresh("phone_name") else {"phone_name": p["name"]}))
            return True
        except ValueError:
            return False

    def enter(self, p):
        """Everything that says which phone it is, in one go. The settings come first: a file with a
        mistake in it stops this before anything has changed."""
        from athena import where

        asone.settle(phone_name=p["name"], phone=p.get("link") or None)
        door.keep(key=p["key"], phone=p["id"], post=bool(p.get("post")))
        door.LINE.parent.mkdir(parents=True, exist_ok=True)
        door.LINE.write_text(str(p["line"]))
        for f, what in (
            (asone.AT, p.get("at") or ""),
            (where.SEEN, json.dumps([p["at"]] if p.get("at") else [])),
        ):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(what)
        # the door may still know the one before
        subprocess.run(["systemctl", "--user", "stop", "athena-door.service"], capture_output=True)

    def nobody(self):
        """There is none any more."""
        asone.settle(phone_name=None, phone=None)
        door.renew()
        asone.AT.parent.mkdir(parents=True, exist_ok=True)
        asone.AT.write_text("")


first = First()


def main():
    return first.main()


def use(id):
    """This laptop throws to that phone from now on. The one before stays connected. False when
    there is no such phone. ValueError when the settings have a mistake in them."""
    with changing:
        p, was = get(id), main()
        if not p:
            return False
        if was:
            keep(was)  # first, so that no key is ever in neither place
        try:
            first.enter(p)
        except ValueError:
            if was:
                drop(was["id"])
            raise
        drop(id)
        return True


def forget(id):
    """It can't get in any more. When it was the one that is thrown to, the next one takes its
    place."""
    with changing:
        now = main()
        if not now or now["id"] != id:
            return drop(id)
        rest = all_()
        if rest:
            first.enter(rest[0])
            return drop(rest[0]["id"])
        first.nobody()


# at the door


def whose(mine, theirs, sealed):
    """(the phone that sealed this first message, its line, what it says), or None."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    for p in all_():
        box = AESGCM(
            hmac.new(
                bytes.fromhex(p["key"]), b"athena door" + mine + theirs, hashlib.sha256
            ).digest()
        )
        try:
            return p, box, box.decrypt(struct.pack(">IQ", 1, 0), sealed, None)
        except InvalidTag:
            pass


# these would reach the other phone, or speak for it
ONE = ("throw", "check", "headset", "linked", "news", "newsgone", "clip")


def turned_down(w):
    """What a phone hears that asks for something only the one that is thrown to can have. Nothing
    when it may."""
    what = w.get("t")
    if what not in ONE:
        return []
    now = (main() or {}).get("name") or "another phone"
    why = f"The laptop throws to {now} now. Choose this phone there: Athena, Connect a device."
    if what in ("check", "headset"):
        return [{"state": "you", "text": why}, {"t": "done", "whole": True}]
    return [{"t": "begun", "ok": False, "why": why}]


def here(p, patience=2):
    """Whether this phone answers right now."""
    from athena import mates

    if not (p.get("at") and p["line"]):
        return False
    for key in (p["key"], p.get("friend")):  # an old app knows only the second one
        try:
            with socket.create_connection((p["at"], p["line"]), patience) as s:
                s.settimeout(patience)
                theirs, mine = door.exact(s, 16), os.urandom(16)
                s.sendall(mine)
                w = mates.Wire(s, mates.fresh(bytes.fromhex(key), b"athena line", theirs, mine), 0)
                w.say(ask="awake")
                return w.hear().get("t") == "awake"
        except (TimeoutError, ConnectionRefusedError):
            return False  # nobody is there, whatever the key
        except Exception:
            if not p.get("friend"):
                return False
    return False
