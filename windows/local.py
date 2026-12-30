"""Programs on one Linux desktop talk over sockets that are files. Python has none of these on Windows, so here such a file holds a port of
this computer and a password. Only somebody who can read your files knows it, and nothing of it can be reached from the network."""
import hmac
import os
import secrets
import socket
from pathlib import Path

LOCAL = -77   # what socket.AF_UNIX is on Windows
MARK = 32     # letters in the password
real = socket.socket


class Socket(real):
    """An ordinary socket, and for LOCAL one that takes a file's name instead of an address."""

    def __init__(self, family=-1, type=-1, proto=-1, fileno=None):
        self.is_local, self.password = family == LOCAL, None
        if self.is_local:
            family, type = socket.AF_INET, socket.SOCK_STREAM
        super().__init__(family, type, proto, fileno)

    def bind(self, address):
        if not self.is_local:
            return super().bind(address)
        super().bind(("127.0.0.1", 0))
        self.password = secrets.token_hex(MARK // 2)
        new = Path(str(address) + ".new")
        new.write_text(f"{self.getsockname()[1]} {self.password}")
        os.replace(new, address)

    def connect(self, address):
        if not self.is_local:
            return super().connect(address)
        try:
            port, password = Path(address).read_text().split()
        except ValueError:
            raise ConnectionRefusedError(address)
        super().connect(("127.0.0.1", int(port)))
        self.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sendall(password.encode())

    def accept(self):
        if not self.password:
            return super().accept()
        while True:
            c, who = super().accept()
            try:
                c.settimeout(1)
                said = b""
                while len(said) < MARK and (part := c.recv(MARK - len(said))):
                    said += part
                if hmac.compare_digest(said, self.password.encode()):
                    c.settimeout(None)
                    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    return c, who
            except OSError:
                pass
            c.close()


def listen(path):
    s = Socket(LOCAL)
    s.bind(str(path))
    s.listen(8)
    return s


def put_in():
    """From here on every part of Athena finds the sockets it knows."""
    if not hasattr(socket, "AF_UNIX"):
        socket.AF_UNIX = LOCAL
        socket.socket = Socket
