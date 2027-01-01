"""How a part of Athena talks to the one that is always there, and which app here is the one from
the phone."""

import json
import re

from athena import pick
from athena.laptop import local


def ask(wait=3, **m):
    """Asks the part of Athena that is always there, beside the clock. {} when it isn't."""
    try:
        with local.Socket(local.LOCAL) as s:
            s.settimeout(wait)
            s.connect(str(pick.RUN / "card.sock"))
            s.sendall((json.dumps(m) + "\n").encode())
            return json.loads(s.makefile("r", encoding="utf-8").readline() or "{}")
    except (OSError, ValueError):
        return {}


def notify(*words):
    return ask(do="notify", title=words[0] if len(words) > 1 else "Athena", text=words[-1]).get(
        "ok"
    )


def play(path):
    return ask(do="play", path=str(path)).get("ok")


def web(url):
    return re.match(r"https?://", url or "")


def match(apps, name, known=None):
    """The same rules as bring.laptop_app. apps: {name: how to start it}."""
    from athena import bring

    known = known or {}
    want = bring.clean(known.get("name") or name)
    marks = [
        bring.clean(k)
        for k in known.get("laptop", ())
        if len(k) > 3
        and ("web" not in known or want and (want in bring.clean(k) or bring.clean(k) in want))
    ]
    if not want or known.get("local") or want in bring.NOT_HERE and not marks:
        return None
    second = None
    for n, how in apps.items():
        c = bring.clean(n)
        if c == want:
            return how
        if (
            c.startswith(want + " ")
            and len(want) > 3
            and not re.search(r"\b(uninstall|help|readme|manual|setup)\b", c)
            or c in marks
        ):
            second = second or how
    return second
