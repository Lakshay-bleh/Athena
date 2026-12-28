#!/usr/bin/python3 -IS
"""Chrome keeps this open. It sleeps until the shortcut asks which tabs are in front or playing."""
import json, os, select, socket, struct, sys
run = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "grab-throw"); os.makedirs(run, 0o700, exist_ok=True)
path = os.path.join(run, f"chrome-{os.getpid()}.sock"); inp, out = sys.stdin.buffer.raw, sys.stdout.buffer
def read(n):
    b = b""
    while len(b) < n:
        p = inp.read(n - len(b))
        if not p: return None
        b += p
    return b
def message():
    h = read(4); return h and read(struct.unpack("=I", h)[0])
srv = socket.socket(socket.AF_UNIX); os.umask(0o177); srv.bind(path); srv.listen(2)
try:
    while True:
        ready, _, _ = select.select([srv, inp], [], [])
        if inp in ready and message() is None: break
        if srv in ready:
            c, _ = srv.accept()
            with c:
                c.settimeout(0.05)   # an older caller sends nothing and just wants the tabs
                try: ask = c.recv(65536)
                except OSError: ask = b""
                ask = ask.strip() or b'"tabs"'; c.settimeout(2)
                out.write(struct.pack("=I", len(ask)) + ask); out.flush()
                m = message() if select.select([inp], [], [], 1.2)[0] else b"[]"
                if m is None: break
                try: c.sendall(m)
                except OSError: pass
finally: os.unlink(path)
