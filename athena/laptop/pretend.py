"""A phone that is only a program, for the tests: it scans the code, answers the laptop's call, and
does what the Athena app does with a throw."""

import base64
import hashlib
import hmac
import json
import os
import socket
import struct
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def exact(c, n):
    b = b""
    while len(b) < n:
        p = c.recv(n - len(b))
        if not p:
            raise OSError("closed")
        b += p
    return b


class Wire:
    def __init__(self, s, key, side):
        self.s, self.box, self.side, self.sent, self.got, self.lock = (
            s,
            AESGCM(key),
            side,
            0,
            0,
            threading.Lock(),
        )

    def send(self, body, kind=0):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        with self.lock:
            c = self.box.encrypt(
                struct.pack(">IQ", self.side, self.sent), bytes([kind]) + body, None
            )
            self.sent += 1
            self.s.sendall(struct.pack(">I", len(c)) + c)

    def read(self):
        (n,) = struct.unpack(">I", exact(self.s, 4))
        p = self.box.decrypt(struct.pack(">IQ", 1 - self.side, self.got), exact(self.s, n), None)
        self.got += 1
        return p[0], p[1:]

    def hear(self):
        return json.loads(self.read()[1])


def fresh(key, what, a, b):
    return hmac.new(key, what + a + b, hashlib.sha256).digest()


class Phone:
    """old: an app that keeps the laptop as if it were another phone."""

    def __init__(self, name="Test phone", old=False):
        self.id, self.name, self.old, self.key, self.friend, self.door = (
            os.urandom(8).hex(),
            name,
            old,
            None,
            None,
            None,
        )
        self.srv = socket.create_server(("", 0))
        self.port = self.srv.getsockname()[1]
        self.throws, self.plan = [], {}  # plan: what it does in the next throw
        self.wires = []
        threading.Thread(target=self._line, daemon=True).start()

    def scan(self, text):
        mark, hosts, port, secret, id, _ = text.split(" ")
        assert mark == "ATHENA1"
        secret = base64.urlsafe_b64decode(secret + "=")
        for host in hosts.split(",")[hosts.startswith("laptop,") :]:
            try:
                s = socket.create_connection((host, int(port)), 2)
            except OSError:
                continue
            with s:
                s.settimeout(5)
                theirs, mine = exact(s, 16), os.urandom(16)
                s.sendall(mine)
                w = Wire(s, fresh(secret, b"athena line", theirs, mine), 0)
                w.send({"pair": self.id, "name": self.name, "line": self.port})
                said = w.hear()
                if said.get("t") != "paired":
                    continue
                self.host = host
                if self.old:
                    self.friend = hmac.new(
                        secret, b"athena phones" + id.encode() + self.id.encode(), hashlib.sha256
                    ).digest()
                else:
                    self.door = said["door"]
                    self.key = bytes.fromhex(self.door["key"])
                return True
        return False

    def _line(self):
        while True:
            c, _ = self.srv.accept()
            threading.Thread(target=self._answer, args=(c,), daemon=True).start()

    def _answer(self, c):
        try:
            with c:
                c.settimeout(3)
                mine = os.urandom(16)
                c.sendall(mine)
                w = Wire(c, fresh(self.key or self.friend, b"athena line", mine, exact(c, 16)), 1)
                m = w.hear()
                if m.get("ask") == "health":
                    w.send({"t": "health", "steps": [{"state": "ok", "text": "The phone is fine"}]})
                    return
                if self.key:
                    _, ip, port, key, *more = m["call"].split()
                else:
                    ip, port, key, more = c.getpeername()[0], m["port"], m["key"], ["P"]
                w.send({"t": "heard"})
                threading.Thread(
                    target=self._throw, args=(ip, int(port), key, more), daemon=True
                ).start()
                time.sleep(0.1)
                w.send({"t": "up"})
        except Exception as e:
            print("phone line", repr(e), flush=True)

    def _throw(self, ip, port, key, more):
        t = {"files": {}, "said": [], "more": more, "began": time.time(), "over": False}
        self.throws.append(t)
        plan = self.plan
        try:
            with socket.create_connection((ip, port), 5) as s:
                s.settimeout(None)
                w = Wire(s, base64.urlsafe_b64decode(key), 1)
                self.wires.append(w)
                w.send({"t": plan.get("first", "ready"), "tells": 1, "line": self.port})
                if not more:
                    w.send({"t": "looking"})
                name = None
                while True:
                    kind, b = w.read()
                    if kind == 1:
                        t["card"] = b
                        continue
                    if kind == 2:
                        t["files"][name] += b
                        continue
                    m = json.loads(b)
                    what = m["t"]
                    t["said"].append(what)
                    t[what] = m
                    if what == "file":
                        name = m["name"]
                        t["files"][name] = b""
                    if what == "item" and "hand" in plan:
                        threading.Thread(target=self._hand, args=(w, plan), daemon=True).start()
                    if what == "all":
                        t["all"] = True
                    if (what in ("open", "all")) and "open" in t and "all" in t:
                        time.sleep(plan.get("slow", 0))
                        w.send({"t": "opened", "how": plan.get("how", "opened")})
                    if what == "grab":
                        self._give(w, plan)
                    if what in ("cancel", "landed", "stay"):
                        break
        except Exception as e:
            t["ended"] = repr(e)
        t["over"] = True

    def _hand(self, w, plan):
        """The hand comes over to the phone, so many seconds after the grab: a fist, then open."""
        time.sleep(plan["hand"])
        try:
            for i in range(60):
                w.send({"t": "see", "shape": "fist" if i < 22 else "open", "score": 0.9, "x": 0.5})
                time.sleep(0.033)
        except OSError:
            pass

    def _give(self, w, plan):
        w.send(plan["what"])
        w.send(plan["picture"], 1)
        for part in plan.get("file", ()):
            w.send(part, 2)
        if "file" in plan:
            w.send({"t": "endfile"})

    # ---- through the laptop's door

    def visit(self, *say, wait=20):
        """dict: words, bytes: a picture. Returns the first answer."""
        with socket.create_connection((self.host, self.door["port"]), 4) as s:
            s.settimeout(wait)
            theirs, mine = exact(s, 16), os.urandom(16)
            s.sendall(mine)
            w = Wire(s, fresh(self.key, b"athena door", theirs, mine), 1)
            for m in say:
                w.send(m, isinstance(m, bytes))
            return w.hear()
