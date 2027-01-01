"""Says one word to the program that draws: athena throw [send|fetch]. Shortcuts of Sway
and Hyprland run this."""

import json
import os
import shlex
import socket
import sys
from pathlib import Path
from athena import HERE


def path():
    return (
        Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        / "grab-throw/card.sock"
    )


def order(which):
    return f"/usr/bin/python3 {shlex.quote(str(HERE))} desks/ask.py press {which}"


if __name__ == "__main__":
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        try:
            s.connect(str(path()))
        except OSError:
            sys.exit(
                "Athena's helper isn't running on this desktop. Log in again, or run install.sh."
            )
        s.sendall(
            (
                json.dumps(
                    {
                        "do": sys.argv[1],
                        **({"way": sys.argv[2]} if sys.argv[2:] and sys.argv[2] != "throw" else {}),
                    }
                )
                + "\n"
            ).encode()
        )
        s.recv(200)
