"""A newer Athena: the laptop asks once a day whether there is a new release, says so once, and one
tap puts it in place.
athena update: updates. athena update back: the version before. athena update look: the daily look,
started by systemd. athena update setup: lets systemd look once a day.
Only this folder is touched, only forwards along the released history, and only while nobody has
changed anything in it. If the new version doesn't start, the old one comes back by itself.
Git's ordinary question to GitHub is all that goes out. "updates": false in the settings switches it
off."""

import datetime, fcntl, json, os, re, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from athena import HERE, ROOT, own, python

HOME = "https://github.com/Lakshay-bleh/Athena"
CACHE = Path.home() / ".cache/grab-throw"
NOTE = CACHE / "update.json"
UNITS = Path.home() / ".config/systemd/user"
COMMAND = Path.home() / ".local/bin/athena"
APPS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"


def wanted():
    return own._read().get("updates", True) is not False


def read():
    try:
        d = json.loads(NOTE.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def keep(**change):
    """None takes one out."""
    d = {k: v for k, v in {**read(), **change}.items() if v is not None}
    NOTE.parent.mkdir(parents=True, exist_ok=True)
    new = NOTE.with_suffix(".new")
    new.write_text(json.dumps(d))
    new.replace(NOTE)


def git(*a, t=120):
    """What git says, or None when it says no. It never asks anybody for a password."""
    try:
        r = subprocess.run(
            ["git", "-C", str(ROOT), "-c", "credential.helper=", *a],
            capture_output=True,
            text=True,
            timeout=t,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def blocked():
    """Why this folder is left alone, or None."""
    top = git("rev-parse", "--show-toplevel")
    if not top or Path(top) != ROOT:
        return "Athena's folder didn't come from git, so it can't be updated here."
    if git("symbolic-ref", "-q", "--short", "HEAD") != "main":
        return "Athena's folder is on a branch of your own, so nothing was changed."
    if git("status", "--porcelain", "--untracked-files=no") != "":
        return "You changed something in Athena's folder, so nothing was updated."


def newest():
    """The highest released version, such as v0.3.0."""
    all = re.findall(
        r"refs/tags/(v(\d+)\.(\d+)\.(\d+))$", git("ls-remote", "--tags", HOME) or "", re.M
    )
    return max(all, key=lambda m: tuple(map(int, m[1:])))[0] if all else None


def fits(v):
    """ "have", "yes", "no" when this folder went another way since, or "away" when it can't be
    fetched."""
    if (
        git("rev-parse", "-q", "--verify", f"refs/tags/{v}^{{commit}}") is None
        and git("fetch", "-q", "--no-tags", HOME, f"refs/tags/{v}:refs/tags/{v}", t=600) is None
    ):
        return "away"
    if git("merge-base", "--is-ancestor", v, "HEAD") is not None:
        return "have"
    return "yes" if git("merge-base", "--is-ancestor", "HEAD", v) is not None else "no"


def app():
    """Which phone app belongs to the version in this folder. The phone hears its number with the
    next throw."""
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v*")
    m = tag and re.search(
        r'versionCode (\d+); versionName "([\w.]+)"',
        git("show", f"{tag}:phone-app/app/build.gradle") or "",
    )
    keep(app={"code": int(m[1]), "name": m[2], "tag": tag} if m else None)


def known():
    """For the phone, along the private line of a throw."""
    a = read().get("app")
    return {"app": {k: a[k] for k in ("code", "name")}} if a and wanted() else {}


def look():
    today = datetime.date.today().isoformat()
    if not wanted() or read().get("looked") == today:
        return
    keep(looked=today)
    app()  # also when there is no network: tomorrow is early enough
    if blocked():
        return keep(new=None)
    v = newest()
    s = read()
    if not v:
        return
    if v == s.get("bad") or fits(v) != "yes":
        return keep(new=None)
    keep(new=v)
    if s.get("told") != v:
        keep(told=v)
        offer(v)


def offer(v):
    """One quiet notice for each version. It waits in the list of notices, without a sound or a
    banner."""
    try:
        said = subprocess.run(
            [
                "notify-send",
                "-a",
                "Athena",
                "-u",
                "low",
                "--action=now=Update",
                "Athena",
                own.words("Athena {v} is there", v=v[1:]),
            ],
            capture_output=True,
            text=True,
            timeout=12 * 3600,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return
    if said == "now":
        now()


def tell(text, **more):
    subprocess.run(
        ["notify-send", "-e", "-a", "Athena", "Athena", own.words(text, **more)],
        capture_output=True,
    )


def sh(*a, t=900):
    try:
        return subprocess.run(
            ["sh", *a],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=t,
            start_new_session=True,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(a, 1, "", repr(e))


def gnome():
    return re.search("gnome", os.environ.get("XDG_CURRENT_DESKTOP", "gnome"), re.I)


def packed():
    """Whether the version in the folder now has its parts in athena/. Going back can leave it."""
    return (ROOT / "athena/__main__.py").exists()


def units():
    """install.sh writes everything that names a file, except what starts the page for an iPhone.
    That is put right here, in both directions."""
    f = UNITS / "athena-iphone.service"
    old, new = f'"{ROOT / "iphone.py"}"', f'"{ROOT / "athena"}" iphone.py'
    try:
        text = f.read_text()
    except OSError:
        return
    now = text.replace(old, new) if packed() else text.replace(new, old)
    if now != text:
        f.write_text(now)


def not_known():
    """A version from before the command "athena", or from before its one window, doesn't know what
    starts them, so that goes before that one comes."""
    mine = [] if packed() else [COMMAND]
    if not (ROOT / "athena/desks/entries.sh").exists():
        mine += APPS / "in.grabthrow.Athena.desktop", desktop() / "Athena.desktop"
    for f in mine:
        try:
            if f'"{ROOT}/athena"' in f.read_text():
                f.unlink()
        except (OSError, ValueError):
            pass


def desktop():
    """The folder that lies on the desktop, as install.sh asks for it."""
    try:
        r = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return Path.home() / "Desktop"


def place():
    """The same as after a git clone. Without a terminal it can't ask for a password, so a version
    that needs new packages doesn't get in this way."""
    if "Missing:" in sh("install.sh", "--check").stdout:
        return False
    if not gnome():
        # install.sh starts the new one
        helper = [str(HERE), "desks/__main__.py"] if packed() else [str(ROOT / "desks")]
        subprocess.run(["/usr/bin/python3", *helper, "quit"], capture_output=True)
    good = sh("install.sh").returncode == 0
    if good and gnome():
        sh("shell-ext/update.sh")
    return good


STARTS = "import sys; from athena import carry, door, heal, later, ready, throw; sys.exit(3 if heal.windows()[0] == heal.YOU else 0)"


def starts():
    """0: it runs. 3: only its window helper doesn't, as before the first login after installing.
    Anything else: it is broken."""
    try:
        return subprocess.run(
            [python(), "-B", "-c", STARTS],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=60,
        ).returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def quiet(patience=300):
    """No throw and no check is interrupted for this."""
    from athena import ready

    end = time.time() + patience
    while time.time() < end:
        if not ready.busy_now():
            return True
        time.sleep(1)
    return False


def now():
    """Returns whether the newest version is in place."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / "update.lock", "a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return step()


def step():
    why = blocked()
    if why:
        tell(why)
        return False
    v = newest() or read().get("new")
    how = fits(v) if v else "away"
    if how == "have":
        keep(new=None)
        tell("Athena is up to date.")
        return True
    if how == "away":
        tell("The new version couldn't be fetched. Try again later.")
        return False
    if how == "no":
        tell("The new version doesn't fit this folder, so nothing was changed.")
        return False
    if not quiet():
        tell("A throw is running. Try again in a moment.")
        return False
    before, was = git("rev-parse", "HEAD"), starts()
    if git("merge", "-q", "--ff-only", v) is None:
        tell("The new version doesn't fit this folder, so nothing was changed.")
        return False
    keep(before=before, at=v)
    runs = starts() if place() else 1
    if runs == 0 or runs == 3 and was != 0:
        keep(new=None, bad=None)
        app()
        tell("Athena {v} is in place.", v=v[1:])
        return True
    tell(
        "Athena {v} didn't start here, so the version before is back."
        if undo()
        else "Athena {v} doesn't start here, and going back didn't work. Run install.sh in its folder once more.",
        v=v[1:],
    )
    return False


def undo():
    """--keep: files somebody changed meanwhile are never written over; then git refuses."""
    s = read()
    good = s.get("before") and git("reset", "-q", "--keep", s["before"]) is not None
    if good:
        units()
        not_known()
        place()
        keep(before=None, new=None, at=None, bad=s.get("at") or s.get("bad"))
        app()
    return bool(good)


def back():
    """By hand: the version before the last update. The one it replaces isn't offered again."""
    why = blocked() if read().get("before") else "There is no earlier version to go back to."
    if why:
        tell(why)
        return False
    good = undo()
    tell("The version before is back." if good else "Going back didn't work. Nothing was changed.")
    return good


# ---- The phone's app. It is fetched when somebody taps for it on the phone, and the phone looks
# whose it is before it opens it
MOST = 400_000_000


def fetch(tag, to):
    half = to.with_suffix(".part")
    try:
        with (
            urllib.request.urlopen(
                urllib.request.Request(
                    f"{HOME}/releases/download/{tag}/athena.apk", headers={"User-Agent": "Athena"}
                ),
                timeout=20,
            ) as r,
            open(half, "wb") as f,
        ):
            for n in iter(lambda: r.read(1 << 18), b""):
                f.write(n)
                if f.tell() > MOST:
                    raise OSError("too big")
        with open(half, "rb") as f:
            good = f.read(2) == b"PK"
        if not good:
            raise OSError("not an app")
        for old in CACHE.glob("athena-v*.apk"):
            old.unlink(missing_ok=True)
        half.replace(to)
    except Exception as e:
        print("app", repr(e), flush=True)
        half.unlink(missing_ok=True)


def bring():
    """The answer to the phone: what it is, its parts, and that it is over."""
    a = read().get("app") if wanted() else None
    f = a and CACHE / f"athena-{a['tag']}.apk"
    if not a:
        yield {"t": "no", "why": "There is no newer app on the laptop."}
    else:
        if not f.exists():
            t = threading.Thread(target=fetch, args=(a["tag"], f), daemon=True)
            t.start()
            while t.is_alive():
                t.join(4)
                if t.is_alive():
                    yield {"t": "wait"}
        if not f.exists():
            yield {"t": "no", "why": "The laptop couldn't fetch the app. Is it online?"}
        else:
            with open(f, "rb") as r:
                yield {"t": "app", "size": os.fstat(r.fileno()).st_size}
                for part in iter(lambda: r.read(1 << 18), b""):
                    yield part
    yield {"t": "done"}


def setup():
    UNITS.mkdir(parents=True, exist_ok=True)
    units()
    (UNITS / "athena-update.service").write_text(
        f'[Unit]\nDescription=Athena: is there a newer version\n[Service]\nExecStart="{python()}" "{HERE}" update.py look\nKillMode=process\nNice=10\n'
    )
    (UNITS / "athena-update.timer").write_text(
        "[Unit]\nDescription=Athena: once a day\n[Timer]\nOnCalendar=daily\nPersistent=true\nRandomizedDelaySec=2h\n[Install]\nWantedBy=timers.target\n"
    )
    for c in (["daemon-reload"], ["enable", "-q", "--now", "athena-update.timer"]):
        subprocess.run(["systemctl", "--user", *c], check=True)
    app()


if __name__ == "__main__":
    do = {"look": look, "now": now, "back": back, "setup": setup}.get("".join(sys.argv[1:]))
    if not do:
        sys.exit("athena update look | now | back | setup")
    sys.exit(do() is False)
