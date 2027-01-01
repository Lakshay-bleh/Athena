"""What only Windows needs changed in the shared parts. laptop/fit.py asks for it."""

import functools
import os
import re
import signal
import sys
from pathlib import Path

from athena.windows import local, lock


def first():
    """Before anything of Athena is loaded."""
    local.put_in()
    sys.modules.setdefault("fcntl", lock)
    if not hasattr(signal, "SIGUSR1"):
        signal.SIGUSR1, signal.SIGKILL = signal.SIGINT, signal.SIGTERM


def last():
    """Paths look different here."""
    from athena import parcel
    from athena import pick
    from athena.windows import front

    linux_files, linux_safe = pick.file_item, parcel.safe

    def safe(name):
        """Names that Windows can't have: "a:b", "con.txt", "end."."""
        name = re.sub(r'[<>:"|?*]', "_", linux_safe(name)).rstrip(". ") or "From the phone"
        return "_" + name if re.match(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name, re.I) else name

    parcel.safe = safe
    if os.environ.get("APPDATA"):  # where VS Code keeps its own notes
        pick.code_file = functools.partial(pick.code_file, home=Path(os.environ["APPDATA"]))
        pick.code_file.__name__ = "code_file"  # it is named in the log
    pick.at_home = front.real
    pick.file_item = lambda kind, files: linux_files(kind, [front.real(f) for f in files])
    pick.SYSTEM = tuple(
        os.environ[k] + "\\"
        for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)")
        if os.environ.get(k)
    )
