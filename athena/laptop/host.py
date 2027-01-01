"""Chrome and Edge keep this open. It sleeps until a throw asks which tabs are in front. The same as
host.py on Linux, with a thread for
each side, because Windows can't wait for a pipe and a socket at once."""

import os
import queue
import struct
import sys
import time

from athena.laptop import local

WAIT = 2.5


def message(f):
    head = f.read(4)
    if len(head) < 4:
        return None
    (n,) = struct.unpack("=I", head)
    b = f.read(n)
    return b if len(b) == n else None


def main(inp, out, run):
    import threading

    os.makedirs(run, exist_ok=True)
    path = os.path.join(run, f"chrome-{os.getpid()}.sock")
    # owed: answers that were too late for who asked
    srv, said, owed = (
        local.listen(path),
        queue.Queue(),
        [0],
    )

    def answer(end):
        try:
            return said.get(timeout=max(0.001, end - time.monotonic()))
        except queue.Empty:
            return None

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            try:
                with c:
                    c.settimeout(0.2)
                    try:
                        ask = c.recv(65536)
                    except OSError:
                        ask = b""
                    ask = ask.strip() or b'"tabs"'
                    c.settimeout(2)
                    m, end = b"", time.monotonic() + WAIT
                    while owed[0] and m is not None:
                        m = answer(end)
                        owed[0] -= m is not None
                    if m is not None:  # the browser is free again
                        while not said.empty():
                            said.get_nowait()
                        out.write(struct.pack("=I", len(ask)) + ask)
                        out.flush()
                        m = answer(time.monotonic() + WAIT)
                        owed[0] += m is None
                    c.sendall(m or b"[]")
            except OSError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    try:
        while (m := message(inp)) is not None:
            said.put(m)
    finally:
        srv.close()
        os.unlink(path)


def pipes():
    from athena.laptop import names

    return names.pipes()
