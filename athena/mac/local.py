"""Python on the Mac has the sockets that are files, so there is little to do. Their names may only
be 103 letters long, and only you may open them."""

import os
import socket

LOCAL = socket.AF_UNIX
Socket = socket.socket


def listen(path):
    path = str(path)
    if os.path.lexists(path):
        os.unlink(path)  # left behind by one that ended; whoever starts holds the lock
    s = Socket(LOCAL)
    old = os.umask(0o177)
    try:
        s.bind(path)
    finally:
        os.umask(old)
    s.listen(8)
    return s
