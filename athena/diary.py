import json, math, sys, time
from pathlib import Path


def note(what, **more):
    """A short diary for finding faults: what happened, never page titles, links or file names. The
    last 300 lines are kept."""
    if "unittest" in sys.argv[0]:
        return  # tests throw nothing
    try:
        f = Path.home() / ".cache/grab-throw/diary.log"
        f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        old = f.read_text().splitlines()[-299:] if f.exists() else []
        f.write_text(
            "\n".join(
                old
                + [time.strftime("%d %b %H:%M:%S ") + what + " " + json.dumps(more, default=str)]
            )
            + "\n"
        )
    except (OSError, ValueError):
        pass  # a full disk must not stop a throw


FINGERS = []


def finger(t, shape, at, score, w):
    """How far each finger is out in this picture and where the hand was, as numbers: no picture,
    and not enough to tell whose hand it is. The last one is how near the tips are to their
    knuckles, see tucked in hand.py."""
    far = lambda i, j: math.dist(w[i], w[j])
    d = lambda i: far(i, 0)
    tips = sum(far(a, b) for a, b in ((8, 5), (12, 9), (16, 13), (20, 17))) / 4
    if len(FINGERS) < 3000:
        FINGERS.append(
            [
                round(t, 2),
                shape,
                round(at[0], 2),
                round(at[1], 2),
                round(score, 3),
                *(round(d(a) / (d(b) or 1), 2) for a, b in ((8, 6), (12, 10), (16, 14), (20, 18))),
                round(tips / (d(9) or 1), 2),
            ]
        )


def fingers(how):
    """Keeps the last ten throws, to find out why a hand was read wrong."""
    now, FINGERS[:] = list(FINGERS), []
    if "unittest" in sys.argv[0] or not now:
        return
    try:
        f = Path.home() / ".cache/grab-throw/fingers.log"
        old = f.read_text().splitlines()[-9:] if f.exists() else []
        f.touch(0o600)
        f.write_text(
            "\n".join(
                old
                + [
                    json.dumps(
                        {"at": time.strftime("%d %b %H:%M:%S"), "how": str(how), "hand": now}
                    )
                ]
            )
            + "\n"
        )
    except (OSError, ValueError):
        pass


def chat_facts(c):
    """How much is known about a chat, not which one it is."""
    return (
        {"id": bool(c.get("id")), "seen": len(c.get("seen") or ())} if isinstance(c, dict) else None
    )
