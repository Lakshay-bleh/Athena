"""The laptop's keyboard and mouse on the phone. The desktop (shell-ext/keys.js) writes what is
typed and pointed here, one line of JSON each; it goes on over the encrypted line of asone.py, held
open.
Nothing typed is written down anywhere, not even in an error. It ends when the desktop closes its
end, when the phone says so, or after minutes without use."""

import hashlib, hmac, json, os, queue, socket, struct, sys, threading, time
from athena import asone, door, own

QUIET = 180  # seconds without a key or a move
OFTEN = 0.03  # pointer moves go this often at most
KINDS = ("m", "down", "up", "scroll", "key", "text", "do", "edit")


class Far:
    """The line to the phone, held open."""

    def __init__(self, ip):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        key, port = (
            bytes.fromhex(json.loads(door.NOTE.read_text())["key"]),
            int(door.LINE.read_text()),
        )
        self.s, self.n, self.got, self.lock = (
            socket.create_connection((ip, port), 2),
            0,
            0,
            threading.Lock(),
        )
        try:
            self.s.settimeout(4)
            self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            theirs, mine = door.exact(self.s, 16), os.urandom(16)
            self.box = AESGCM(
                hmac.new(key, b"athena line" + theirs + mine, hashlib.sha256).digest()
            )
            self.s.sendall(mine)
            self.say(ask="keys")
            self.hello = self.hear()
        except BaseException:
            self.s.close()
            raise

    def say(self, **m):
        with self.lock:
            c = self.box.encrypt(
                struct.pack(">IQ", 0, self.n), b"\0" + json.dumps(m).encode(), None
            )
            self.n += 1
            self.s.sendall(struct.pack(">I", len(c)) + c)

    def hear(self):
        (n,) = struct.unpack(">I", door.exact(self.s, 4))
        if not 17 < n < 1 << 16:
            raise OSError("bad size")
        p = self.box.decrypt(struct.pack(">IQ", 1, self.got), door.exact(self.s, n), None)
        self.got += 1
        return json.loads(p[1:])

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()


def call(patience=8):
    """The phone, or None. It naps while its screen is dark, so it is called a few times."""
    end = time.monotonic() + patience
    while True:
        for ip in asone.places():
            try:
                f = Far(ip)
                asone.here(ip)
                return f
            except Exception as e:
                print("not there", type(e).__name__, file=sys.stderr, flush=True)
        if time.monotonic() > end:
            return None
        time.sleep(0.4)


def bundle(events):
    """What came in the last moment, in as few messages as it takes: only the last of several moves,
    letters as one word, turns of the wheel added up."""
    out = []
    for e in events:
        k = next((k for k in KINDS if k in e), None)
        last = out[-1] if out else {}
        if not k:
            continue
        if k == "m" and "m" in last:
            out[-1] = {"m": e["m"]}
        elif k == "text" and "text" in last:
            last["text"] += e["text"]
        elif k == "scroll" and "scroll" in last:
            a, b = last["scroll"], e["scroll"]
            out[-1] = {"scroll": [b[0], b[1], a[2] + b[2], a[3] + b[3]]}
        else:
            out.append({k: e[k]})
    return out


def pass_on(far, lines, say, quiet=QUIET):
    """Until one side ends it. Returns what to tell the person, "" when they ended it themselves."""
    come, over = queue.Queue(), []

    def read():
        for l in lines:
            try:
                come.put(json.loads(l))
            except ValueError:
                pass
        come.put(None)

    def hear():
        try:
            while True:
                m = far.hear()
                if m.get("t") == "over":
                    over.append(str(m.get("why") or ""))
                    break
                if m.get("t") == "why":
                    say({"t": "why", "text": own.words(str(m.get("text") or ""))[:120]})
        except Exception:
            over.append("{phone} went away")
        come.put({})

    far.s.settimeout(None)
    [threading.Thread(target=f, daemon=True).start() for f in (read, hear)]
    used = pinged = time.monotonic()
    while True:
        try:
            e = come.get(timeout=1)
        except queue.Empty:
            e = {}
        now = time.monotonic()
        batch = [e]
        if e:
            used = now
            time.sleep(OFTEN)
        while not come.empty():
            batch.append(come.get())
        if over:
            return over[0]
        try:
            for m in bundle([b for b in batch if b]):
                far.say(**m)
            if None in batch:
                far.say(do="over")
                return ""
            if now - used > quiet:
                far.say(do="over")
                return "The keyboard is back: it wasn't used for some minutes"
            if now - pinged > 4:
                far.say(t="here")
                pinged = now
        except OSError:
            return "{phone} went away"


def ready():
    return bool(door.known()) and door.LINE.exists()


def main(say=lambda m: print(json.dumps(m), flush=True), lines=sys.stdin):
    if not ready():
        return say({"t": "over", "text": "Set up your phone first, in Athena > Connect a device"})
    far = call()
    if not far:
        return say(
            {
                "t": "over",
                "text": own.words("{phone} didn't answer. It is off, or on another Wi-Fi."),
            }
        )
    try:
        h = far.hello
        if h.get("t") != "keys":
            return say(
                {
                    "t": "over",
                    "text": own.words("Update Athena on {phone}, then it takes this keyboard."),
                }
            )
        if not h.get("ok"):
            return say(
                {
                    "t": "over",
                    "text": own.words(str(h.get("why") or "{phone} can't take the keyboard now.")),
                }
            )
        say(
            {
                "t": "on",
                "ratio": h["w"] / h["h"],
                "text": own.words("{phone} has this keyboard and mouse"),
            }
        )
        say({"t": "over", "text": own.words(pass_on(far, lines, say))})
    except (OSError, KeyError, TypeError, ZeroDivisionError) as e:
        print("ended", type(e).__name__, file=sys.stderr)
        say({"t": "over", "text": own.words("{phone} went away")})
    finally:
        far.close()


if __name__ == "__main__":
    main()
