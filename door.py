"""The laptop's door for the phone: the button "Send to laptop" works without the shortcut. systemd holds the port and starts this only when somebody knocks; it ends by itself after a quiet minute.
Only the paired phone gets in: it learns the key over the private line of a throw, and every visit makes a new key out of it."""
import hashlib, hmac, json, os, secrets, socket, struct, subprocess, sys, threading, time
from pathlib import Path

NOTE = Path(os.environ.get("ATHENA_DOOR") or Path.home() / ".config/grab-throw/door.json"); UNITS = Path.home() / ".config/systemd/user"
def known():
    """What the phone has to know, sent along the private line. Nothing when the door isn't set up."""
    try: d = json.loads(NOTE.read_text()); return {"door": {"key": d["key"], "port": int(d["port"]), "name": socket.gethostname().split(".")[0] + ".local"}}
    except (OSError, ValueError, KeyError, TypeError): return {}

def setup():
    """Makes the key once and lets systemd watch the port."""
    try: d = json.loads(NOTE.read_text()); d["key"], d["port"]
    except (OSError, ValueError, KeyError, TypeError):
        with socket.create_server(("", 0)) as s: port = s.getsockname()[1]
        NOTE.parent.mkdir(parents=True, exist_ok=True); NOTE.unlink(missing_ok=True); d = {"key": secrets.token_hex(32), "port": port}
        with open(os.open(NOTE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f: json.dump(d, f)
    UNITS.mkdir(parents=True, exist_ok=True); here = os.path.abspath(__file__)
    (UNITS / "athena-door.socket").write_text(f"[Unit]\nDescription=Athena: pages from the phone\n[Socket]\nListenStream={d['port']}\n[Install]\nWantedBy=sockets.target\n")
    (UNITS / "athena-door.service").write_text(f'[Unit]\nDescription=Athena: pages from the phone\n[Service]\nExecStart="{sys.executable}" "{here}"\nKillMode=process\n')
    for c in (["daemon-reload"], ["enable", "-q", "athena-door.socket"], ["restart", "athena-door.socket"]): subprocess.run(["systemctl", "--user", *c], check=True)

def exact(c, n):
    b = b""
    while len(b) < n:
        p = c.recv(min(1 << 18, n - len(b)))
        if not p: raise OSError("closed")
        b += p
    return b

def visit(c, key, add):
    """One visitor: a new key for this visit, then pages. Somebody without the key fails at the first message and hears nothing."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    with c:
        c.settimeout(6); mine = secrets.token_bytes(16); c.sendall(mine); box = AESGCM(hmac.new(key, b"athena door" + mine + exact(c, 16), hashlib.sha256).digest()); got = sent = 0; w = None
        while True:
            n, = struct.unpack(">I", exact(c, 4))
            if not 17 <= n <= (1 << 23 if got else 1 << 20): raise OSError("bad size")
            p = box.decrypt(struct.pack(">IQ", 1, got), exact(c, n), None); got += 1; c.settimeout(20)
            if p[0] == 0: w = json.loads(p[1:]); continue
            if not w or w.get("t") != "sheet": raise OSError("no page")
            try: say = {"t": "kept", "pages": add(w.get("book"), w.get("page"), w, p[1:])}
            except Exception as e: print("not kept", repr(e), flush=True); say = {"t": "failed", "why": "The laptop's disk is full." if getattr(e, "errno", 0) in (28, 122) else "The laptop could not keep this page."}
            a = box.encrypt(struct.pack(">IQ", 0, sent), b"\0" + json.dumps(say).encode(), None); sent += 1; c.sendall(struct.pack(">I", len(a)) + a); w = None

def serve(srv, key, add, quiet=60):
    srv.settimeout(1); busy, last = threading.Semaphore(8), time.time(); on = [0]
    def one(c):
        try: visit(c, key, add)
        except Exception as e: str(e) == "closed" or print("visitor left", type(e).__name__, flush=True)
        finally: on[0] -= 1; busy.release()
    while on[0] or time.time() - last < quiet:
        try: c, _ = srv.accept()
        except TimeoutError: continue
        last = time.time()
        if busy.acquire(blocking=False): on[0] += 1; threading.Thread(target=one, args=(c,), daemon=True).start()
        else: c.close()

if __name__ == "__main__":
    if sys.argv[1:] == ["setup"]: setup()
    else:
        import book
        book.clean(); serve(socket.socket(fileno=3), bytes.fromhex(json.loads(NOTE.read_text())["key"]), book.add)
