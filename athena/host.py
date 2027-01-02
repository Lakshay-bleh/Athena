#!/usr/bin/python3 -IS
"""The browser keeps this open. It sleeps until the shortcut asks which tabs are in front or
playing."""

import json, os, select, socket, struct, sys, time

run = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
# In a Flatpak only this folder is also there outside. A Snap has one of its own already.
box = os.path.exists("/.flatpak-info") and os.environ.get("FLATPAK_ID")
if box:
    run = os.path.join(run, "app", box)
run = os.path.join(run, "grab-throw")
os.makedirs(run, 0o700, exist_ok=True)
# the numbers of programs in a Flatpak are small and come again, the clock doesn't
me = time.time_ns() if box else os.getpid()
path = os.path.join(
    run, f"chrome-{me}{'-fox' if 'grab-throw@athena' in sys.argv else ''}.sock"
)
# Firefox says which add-on calls; the other browsers give an address
inp, out = (
    sys.stdin.buffer.raw,
    sys.stdout.buffer,
)


def read(n):
    b = b""
    while len(b) < n:
        p = inp.read(n - len(b))
        if not p:
            return None
        b += p
    return b


def message():
    h = read(4)
    return h and read(struct.unpack("=I", h)[0])


def pressed(m):
    """The add-on's own button, the only thing Chrome says without being asked. It is the shortcut,
    nothing more."""
    if m != b'{"press":true}':
        return False
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(1)
            c.connect(os.path.join(run, "card.sock"))
            c.sendall(b'{"do":"press"}\n')
            c.recv(4096)
    except OSError:
        pass
    return True


def answer(end):
    """Chrome's next message, or False when it isn't here in time."""
    while select.select([inp], [], [], max(0, end - time.monotonic()))[0]:
        m = message()
        if not pressed(m):
            return m
    return False


WAIT = 2.5
# answers that were too late for who asked; each comes before the answer to anything asked after it
owed = 0
srv = socket.socket(socket.AF_UNIX)
os.umask(0o177)
srv.bind(path)
srv.listen(2)
try:
    while True:
        ready, _, _ = select.select([srv, inp], [], [])
        if inp in ready:
            m = message()
            if m is None:
                break
            if not pressed(m):
                owed = max(0, owed - 1)
            continue
        if srv in ready:
            c, _ = srv.accept()
            with c:
                c.settimeout(0.05)  # an older caller sends nothing and just wants the tabs
                try:
                    ask = c.recv(65536)
                except OSError:
                    ask = b""
                while len(ask) > 4096:  # a long draft comes in pieces
                    try:
                        json.loads(ask)
                        break
                    except ValueError:
                        pass
                    try:
                        part = c.recv(65536)
                    except OSError:
                        part = b""
                    if not part:
                        ask = b"{}"
                        break
                    ask += part
                ask = ask.strip() or b'"tabs"'
                c.settimeout(2)
                m, end = b"", time.monotonic() + WAIT
                while owed and m is not None and m is not False:
                    m = answer(end)
                    owed -= m is not False
                if m is None:
                    break
                if m is not False:  # Chrome is free again
                    out.write(struct.pack("=I", len(ask)) + ask)
                    out.flush()
                    m = answer(time.monotonic() + WAIT)
                    owed += m is False
                if m is None:
                    break
                m = m or b"[]"
                try:
                    c.sendall(m)
                except OSError:
                    pass
finally:
    os.unlink(path)
