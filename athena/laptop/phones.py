"""The phone that is thrown to. A code on the screen makes the two friends once, see meet.py; after
that the laptop calls the phone's own line.
peer.json holds which phone it is and where it was last. When the router gave it another address, it
is looked for by the number it made up for itself. More phones are in phones.json, as on Linux, see
others.py."""

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import struct
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from athena import door
from athena import mates
from athena import others
from athena import own

PEER = door.NOTE.with_name("peer.json")


def load():
    try:
        p = json.loads(PEER.read_text())
    except (OSError, ValueError):
        return {}
    return p if isinstance(p, dict) else {}


def store(p):
    mates.write(PEER, json.dumps(p))


def met(host=None, line=None):
    """The phone was just heard from there."""
    p = load()
    now = {**p, **({"host": host} if host else {}), **({"line": line} if line else {})}
    if p and now != p:
        store(now)


def home(host):
    """Only addresses of a home network, never one on the internet."""
    try:
        a = ipaddress.ip_address(host)
    except ValueError:
        return False
    return a.version == 4 and a.is_private and not a.is_unspecified


def addresses():
    """Where a phone on the same Wi-Fi reaches this laptop, the likeliest first."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 9))  # sends nothing, but shows which way it would go
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        out += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(out) if home(a) and not a.startswith("127.")][:6]


# ---- the door: its key and port, made once


def door_note():
    """The key the phone keeps, and the port it knocks at."""
    try:
        d = json.loads(door.NOTE.read_text())
        d["key"], d["port"]
        return d
    except (OSError, ValueError, KeyError, TypeError):
        pass
    with socket.create_server(("", 0)) as s:
        d = {"key": secrets.token_hex(32), "port": s.getsockname()[1]}
    mates.write(door.NOTE, json.dumps(d))
    return d


# ---- talking over the line, see Line.java and Wire.java


class Wire:
    """side 0 asks, side 1 answers. Every message is sealed and numbered."""

    def __init__(self, s, key, side):
        self.s, self.box, self.side, self.sent, self.got = s, AESGCM(key), side, 0, 0

    def say(self, **m):
        c = self.box.encrypt(
            struct.pack(">IQ", self.side, self.sent), b"\0" + json.dumps(m).encode(), None
        )
        self.sent += 1
        self.s.sendall(struct.pack(">I", len(c)) + c)

    def hear(self, most=9999):
        (size,) = struct.unpack(">I", door.exact(self.s, 4))
        if not 17 < size < most:
            raise OSError("bad size")
        p = self.box.decrypt(
            struct.pack(">IQ", 1 - self.side, self.got), door.exact(self.s, size), None
        )
        self.got += 1
        return json.loads(p[1:])


def fresh(key, first, second):
    return hmac.new(key, b"athena line" + first + second, hashlib.sha256).digest()


def dial(key, host, port, patience=1.2):
    s = socket.create_connection((host, port), patience)
    try:
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        theirs, mine = door.exact(s, 16), os.urandom(16)
        s.sendall(mine)
        return s, Wire(s, fresh(key, theirs, mine), 0)
    except BaseException:
        s.close()
        raise


def keys(p):
    """The phone knows this laptop by its door. An app that only knows other phones keeps the key
    they made together."""
    out = [("door", bytes.fromhex(door_note()["key"]))]
    if re.fullmatch("[0-9a-f]{64}", p.get("key") or ""):
        out.append(("friend", bytes.fromhex(p["key"])))
    return out[::-1] if p.get("way") == "friend" else out


def call(ask, heard=lambda: None, patience=1.2, look=True):
    """ask(way): what to say. Returns the last word of the phone and which way it was known, or
    (None, None)."""
    p = load()
    if not p.get("line"):
        return None, None
    for turn in range(2 if look else 1):
        if turn:
            found = find(p.get("id") or "")
            if not found or found == (p.get("host"), p.get("line")):
                break
            p["host"], p["line"] = found
        for way, key in keys(p):
            said = None
            try:
                s, wire = dial(key, p["host"], p["line"], patience)
                with s:
                    wire.say(**ask(way))
                    said = wire.hear()
                    while said.get("t") == "heard":
                        heard()
                        s.settimeout(4)
                        said = wire.hear()
            except Exception as e:  # not this key, or somebody else lives there now
                print("line", way, type(e).__name__, flush=True)
                if not said:
                    if isinstance(e, (TimeoutError, ConnectionRefusedError)):
                        break
                    continue
            now = load()
            new = {**now, "host": p["host"], "line": p["line"], "way": way}
            # another phone may have been chosen while this one was called
            if now.get("id") == p.get("id") and new != now:
                store(new)
            return said, way
    return None, None


def ring(ip, text, heard, patience=1.2):
    """Calls the phone for one throw. The same answers as door.ring: up, covered or None."""
    _, host, port, key, *more = text.split()

    def ask(way):
        return (
            {"call": text}
            if way == "door"
            else {"call": text, "port": int(port), "key": key, "line": door_note()["port"]}
        )

    said, _ = call(ask, heard, patience)
    return said and {"busy": "covered", "mine": None}.get(said.get("t"), said.get("t"))


def health(ip=None):
    """What the Athena app found when it looked after itself. None when it doesn't answer, [] when
    it is too old to say."""
    said, way = call(lambda way: {"ask": "health"}, patience=2)
    if not said:
        return [] if way else None
    return [
        (x["state"], str(x["text"])[:200])
        for x in said.get("steps") or []
        if x.get("state") in ("ok", "fixed", "you", "tip")
    ]


def address():
    return load().get("host")


# ---- finding it again: one question to everybody on the Wi-Fi, "who is <number>?"


def name(parts):
    return b"".join(bytes([len(p)]) + p.encode() for p in parts) + b"\0"


def read_name(b, at, deep=0):
    out = []
    while (n := b[at]) and deep < 9:
        if n >= 0xC0:
            return out + read_name(b, (n & 63) << 8 | b[at + 1], deep + 1)[0], at + 2
        out.append(b[at + 1 : at + 1 + n].decode("utf-8", "replace"))
        at += 1 + n
    return out, at + 1


def answers(b, id):
    """(address or None, port or None) out of one answer."""
    host = port = None
    asked, *said = struct.unpack(">4H", b[4:12])
    at = 12
    for _ in range(asked):
        at = read_name(b, at)[1] + 4
    for _ in range(sum(said)):
        who, at = read_name(b, at)
        kind, _, _, n = struct.unpack(">HHIH", b[at : at + 10])
        at += 10
        if kind == 33 and who and who[0].startswith(id):
            port = struct.unpack(">H", b[at + 4 : at + 6])[0]
        if kind == 1 and n == 4:
            host = socket.inet_ntoa(b[at : at + 4])
        at += n
    return host, port


def find(id, patience=2.0, to=("224.0.0.251", 5353)):
    """(address, port) of the phone with this number, or None."""
    if not re.fullmatch("[0-9a-f]{16}", id):
        return None
    # the answer comes straight back
    ask = (
        struct.pack(">6H", 0, 0, 1, 0, 0, 0)
        + name([id, "_athena", "_tcp", "local"])
        + struct.pack(">HH", 33, 0x8001)
    )
    socks = []
    for a in addresses() or [""]:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            s.bind((a if to[0].startswith("224.") else "", 0))
            s.settimeout(0.1)
            socks.append(s)
        except OSError:
            s.close()
    began, sent = time.time(), 0
    try:
        while time.time() - began < patience:
            if time.time() - began > sent * 0.6:
                sent += 1
                for s in socks:
                    try:
                        s.sendto(ask, to)
                    except OSError:
                        pass
            for s in socks:
                try:
                    b, who = s.recvfrom(9000)
                except OSError:
                    continue
                try:
                    host, port = answers(b, id)
                except (IndexError, struct.error):
                    continue
                if port and home(who[0]):
                    return who[0], port  # from where it really came
        return None
    finally:
        for s in socks:
            s.close()


# ---- which phone it is


def me():
    """This laptop's own number, made up once. It says nothing about it."""
    return mates.me()


class First(others.First):
    """What Linux keeps of the phone that is thrown to, and peer.json beside it. That file was there
    first and is the one that counts, so a phone that was connected before stays connected."""

    def me(self):
        return me()

    def more(self, id, secret):
        """An app that only knows other phones makes a key of its own out of the code."""
        return {
            "friend": hmac.new(
                secret, b"athena phones" + me().encode() + id.encode(), hashlib.sha256
            ).hexdigest()
        }

    def main(self):
        p = load()
        if not p:
            return None
        d = door_note()
        return {
            # one without a number can't be found again, but it can be shown and removed
            "id": p.get("id")
            or hashlib.sha256(b"athena phone" + d["key"].encode()).hexdigest()[:16],
            "name": own.fresh("phone_name") or p.get("name") or "Your phone",
            "key": d["key"],
            "line": p.get("line") or 0,
            "at": p.get("host") or "",
            "post": bool(d.get("post")),
            "link": own.fresh("phone"),
            **({"friend": p["key"]} if p.get("key") else {}),
            **({"way": p["way"]} if p.get("way") else {}),
        }

    def seen(self, at):
        super().seen(at)
        met(host=at)

    def welcome(self, p):
        was = load()
        good = super().welcome(p)
        if was.get("id") == p["id"] and not p.get("friend"):
            p = {**p, "friend": was.get("key")}
        self.note(p)
        return good

    def enter(self, p):
        super().enter(p)
        self.note(p)

    def nobody(self):
        super().nobody()
        PEER.unlink(missing_ok=True)

    @staticmethod
    def note(p):
        """In the words this file always had."""
        store(
            {
                "id": p["id"],
                "name": p["name"],
                "host": p.get("at") or "",
                "line": p["line"],
                **({"key": p["friend"]} if p.get("friend") else {}),
                **({"way": p["way"]} if p.get("way") else {}),
            }
        )
