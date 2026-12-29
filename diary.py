import json, sys, time
from pathlib import Path

def note(what, **more):
    """A short diary for finding faults: what happened, never page titles, links or file names. The last 300 lines are kept."""
    if "unittest" in sys.modules: return   # tests throw nothing
    try:
        f = Path.home() / ".cache/grab-throw/diary.log"; f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        old = f.read_text().splitlines()[-299:] if f.exists() else []
        f.write_text("\n".join(old + [time.strftime("%d %b %H:%M:%S ") + what + " " + json.dumps(more, default=str)]) + "\n")
    except (OSError, ValueError): pass   # a full disk must not stop a throw

def chat_facts(c):
    """How much is known about a chat, not which one it is."""
    return {"id": bool(c.get("id")), "seen": len(c.get("seen") or ())} if isinstance(c, dict) else None
