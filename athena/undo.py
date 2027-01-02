"""One press right after a throw brings it back to where it was. "Undo" shows on both screens for a
few seconds; Super+Z does the same.
What is needed for it lies in memory only, for as long as it can be pressed. No file is ever
deleted: what arrived stays in Downloads/Athena."""

import json, os, shutil, subprocess, sys, time
from pathlib import Path
from athena import HERE, asone, boxed, bring, door, pick

SECONDS = 10


def note():
    return pick.RUN / "undo.json"


def offer(d):
    """Starts a little program for it, so the throw itself is over."""
    if "unittest" in sys.argv[0] or not (pick.RUN / "card.sock").exists():
        return
    f = note()
    with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as o:
        json.dump(d, o)
    subprocess.Popen(
        [sys.executable, str(HERE), "undo.py"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def safely(f):
    def run(*a, **k):
        try:
            f(*a, **k)
        except Exception as e:
            print("no undo", type(e).__name__, flush=True)  # never the reason why a throw fails

    return run


def sent(item, going):
    """What it takes to open it here again, or None when there is nothing to take back."""
    ctx, how, tab = going.ctx, getattr(going, "closing", None), item.get("tab")
    if item["send"] in ("none", "text"):
        return None
    d = {
        "way": "sent",
        **({"to": item["to"], "throw": item.get("throw")} if item.get("to") else {}),
    }
    if how in ("window", "tab", "keys"):
        if item["send"] == "link" and str(item.get("address") or item["value"]).startswith("http"):
            d.update(
                link=item.get("address") or item["value"],
                fox=pick.is_fox((ctx.get("wm_class") or "").lower()),
                app=pick.web_app(ctx.get("wm_class")),
            )
            if how != "window" and tab and tab.get("sock"):
                d["sock"] = tab["sock"]  # among the tabs it came from
        elif going.look == "window":
            d["program"] = ctx.get("app_id") or ""
            if item["send"] == "files" and item["kind"] in ("open file", "open folder"):
                d["files"] = [f for f in item["value"][:1] if os.path.exists(f)]
            if item["send"] == "link":
                d["link"] = item["value"]  # a notebook
    if item["kind"] == "song" or item.get("pause"):
        d["music"] = str(item.get("title") or item.get("label") or "")
    return d


@safely
def left(item, going):
    d = sent(item, going)
    if d:
        offer(d)


@safely
def came(w, since, closing):
    """It opened here, and went away there."""
    if w.get("call") or w.get("copied") == "text":
        return
    offer(
        {
            "way": "received",
            "since": since,
            "again": {
                "app": w.get("app") or "",
                "copied": bool(w.get("copied") or w.get("paper")),
                "closed": closing == "closed",
                "url": w.get("url") if pick.web(w.get("url") or "") else "",
            },
        }
    )


@safely
def from_mate(m, id, since, item):
    """The same for what another computer threw here."""
    if item.get("send") != "text":
        offer({"way": "received", "since": since, "to": m["id"], "throw": id})


def desktop(app_id):
    """Where this program's own file lies, or None."""
    if not app_id or "/" in app_id:
        return None
    dirs = [
        os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share"),
        *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"),
        "/var/lib/snapd/desktop",
        "/var/lib/flatpak/exports/share",
    ]
    return next((f for d in dirs if os.path.isfile(f := f"{d}/applications/{app_id}")), None)


def order(d):
    """The program that opens it here again, or None."""
    link, files, app = d.get("link"), d.get("files") or [], desktop(d.get("program"))
    if link and link.startswith("athena:notes/"):
        from athena import recent

        return recent.order({"open": link})
    if link and pick.web(link):
        if d.get("fox") and (
            fox := "firefox"
            if shutil.which("firefox")
            else boxed.command("org.mozilla.firefox.desktop")
        ):
            return [fox, "--new-window", link]
        return bring.window(link, bool(d.get("app")))
    if app:
        return ["gio", "launch", app, *files]
    return ["xdg-open", files[0]] if files else None


def back(d):
    """Undoes it. The laptop's window, if one opened, has been closed by the desktop already."""
    if d["way"] == "received":
        return there(d) if d.get("to") else asone.ask({"ask": "again", **d["again"]}, 4)
    if not (d.get("sock") and pick.chrome_do(d["sock"], do="open", url=d["link"])):
        cmd = order(d)
        if cmd:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    if d.get("music"):
        for p in pick.players():
            if p["title"] and pick.bare(p["title"]) in d["music"]:
                pick._bus(p["dest"], "org.mpris.MediaPlayer2.Player.Play")
    return there(d) if d.get("to") else asone.ask({"ask": "away"}, 4)


def there(d):
    """The other computer closes it, or opens it again."""
    from athena import mates

    return mates.undone(d["throw"], d["to"])


def main():
    f, mine = note(), note().with_suffix(f".{os.getpid()}")
    try:
        os.rename(f, mine)  # once only
    except OSError:
        return "nothing"
    d = json.loads(mine.read_text())
    mine.unlink()
    import threading

    on = pick.RUN / "undo-mate"
    if d.get("to"):
        # so that the other side can only undo this very throw
        on.write_text(json.dumps({"id": d["throw"]}))
    else:
        threading.Thread(
            target=lambda: asone.ask({"ask": "offer", "seconds": SECONDS}, 0, 2), daemon=True
        ).start()
    s, a = door.tell(
        "card.sock",
        SECONDS + 5,
        do="undo-offer",
        seconds=SECONDS,
        **({"opened": round(time.time() - d["since"], 2)} if d.get("since") else {}),
    )
    if s:
        s.close()
    if d.get("to"):
        on.unlink(missing_ok=True)
    if not a.get("ok"):
        return "not wanted"
    back(d)
    return "back"


if __name__ == "__main__":
    print(main(), flush=True)
