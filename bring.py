"""Finds on the laptop the very thing the S26 was showing, and opens it."""
import json, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path
from urllib.parse import quote, quote_plus
import pick

KNOWN = {p: a for a in reversed(pick.KNOWN) for p in a["android"]}   # the first entry with this app counts
SITES = {p: a["web"] for p, a in KNOWN.items() if "web" in a}   # apps that are the same thing as their website
FRONT = {p: "https://" + a["sites"][0] + "/" for p, a in KNOWN.items() if a.get("sites") and "web" not in a and not a.get("picture")}   # apps with a website, where the exact page can't be known from outside
clean = lambda s: re.sub(r"[^\w]+", " ", (s or "").lower()).strip()

def ask(url):
    q = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/142 Safari/537.36", "Accept-Language": "en", "Cookie": "SOCS=CAI"})
    with urllib.request.urlopen(q, timeout=4) as r: return r.read(4_000_000).decode("utf-8", "ignore")

def videos(page):
    """(id, title, channel) of every video in a YouTube results page, best first."""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S); out = []
    def walk(o):
        if isinstance(o, dict):
            v = o.get("videoRenderer")
            if v and v.get("videoId"): out.append((v["videoId"], "".join(x.get("text", "") for x in v.get("title", {}).get("runs", [])), "".join(x.get("text", "") for x in v.get("ownerText", {}).get("runs", []))))
            for x in o.values(): walk(x)
        elif isinstance(o, list):
            for x in o: walk(x)
    if m: walk(json.loads(m[1]))
    return out

def youtube(title, who, at, site="www"):
    """The exact video, at the same second. When none has this very title, the search results, never a wrong video."""
    look = "https://www.youtube.com/results?search_query=" + quote_plus(f"{title} {who}".strip())
    try: hits = [v for v in videos(ask(look)) if clean(v[1]) == clean(title)]
    except (OSError, ValueError): hits = []
    hits.sort(key=lambda v: clean(v[2]) != clean(re.sub(r" - Topic$", "", who)))
    if not hits: return look
    return f"https://{site}.youtube.com/watch?v={hits[0][0]}" + (f"&t={int(at)}s" if at > 5 and site == "www" else "")

NOT_HERE = {"settings", "camera", "gallery", "phone", "contacts", "chrome", "firefox", "brave", "internet", "edge", "opera", "clock"}   # the laptop's own is something else
def laptop_app(name, known=None):
    """The app with this name on the laptop: WhatsApp also finds "WhatsApp Web". known: its entry in the list, whose laptop names count too."""
    known = known or {}; want = clean(known.get("name") or name); marks = [k for k in known.get("laptop", ()) if len(k) > 3 and ("web" not in known or want and (want in clean(k) or clean(k) in want))]   # its own website is better than another maker's app
    if not want or known.get("local") or want in NOT_HERE and not marks: return None
    second = None
    for d in (Path.home() / ".local/share/applications", Path("/usr/share/applications"), Path("/var/lib/snapd/desktop/applications"), Path("/var/lib/flatpak/exports/share/applications"), Path.home() / ".local/share/flatpak/exports/share/applications"):
        for f in sorted(d.glob("*.desktop")) if d.is_dir() else ():
            head = f.read_text(errors="ignore").split("\n[", 1)[0]; n = re.search(r"^Name=(.+)$", head, re.M)
            if not n or re.search(r"^(NoDisplay|Hidden)=true", head, re.M): continue
            if want not in NOT_HERE and clean(n[1]) in (want, want + " web", want + " desktop"): return str(f)
            if not second and any(k in f.stem.lower() for k in marks): second = str(f)
    return second

def find(w):
    """w: what the S26's app says it shows. Returns (kind, what): page, site (a whole app that is a website), app or address of the laptop's own app. None: only a picture."""
    app, m = w.get("app") or "", w.get("media") or {}; title, who, at = m.get("title") or "", m.get("artist") or "", (m.get("at") or 0) / 1000
    u = (w.get("url") or "").strip()
    if u:
        u = u if re.match(r"https?://", u) else "https://" + u
        if pick.web(u): return "page", u
    if re.fullmatch(r"[a-z]{3}-[a-z]{4}-[a-z]{3}", w.get("meeting") or ""): return "page", "https://meet.google.com/" + w["meeting"]
    ours, own = title and m.get("app") == app, laptop_app(w.get("label"), KNOWN.get(app))
    if app == "com.google.android.youtube" and ours: return "page", youtube(title, who, at)
    if app == "com.google.android.apps.youtube.music" and ours: return "page", youtube(title, who, 0, "music")
    if app == "com.spotify.music" and ours:
        t = re.search(r"spotify:(track|episode):(\w+)", (m.get("id") or "") + " " + (m.get("uri") or ""))
        if own: return "address", f"spotify:{t[1]}:{t[2]}" if t else "spotify:search:" + quote(f"{title} {who}")
        return "page", f"https://open.spotify.com/{t[1]}/{t[2]}" if t else "https://open.spotify.com/search/" + quote(f"{title} {who}")
    if app == "com.google.android.gm" and w.get("subject"): return "page", "https://mail.google.com/mail/u/0/#search/" + quote_plus(f'subject:"{w["subject"]}"')
    if app.startswith("com.google.android.apps.docs") and w.get("name"): return "page", "https://drive.google.com/drive/search?q=" + quote(f'title:"{w["name"]}"')
    if own: return "app", own
    if app in SITES: return "site", SITES[app]
    if app in FRONT: return "front", FRONT[app]

ASKED = Path.home() / ".cache/grab-throw/offered.json"
def offer(found, w, shot):
    """After it landed: where to get the app for this laptop, or the picture when only the website's front page could be opened. Asked once a month for each app; nothing is installed without a click."""
    app, name = w.get("app") or "", w.get("label") or "this app"; kind = found[0] if found else None; known = KNOWN.get(app, {}); get = known.get("install", {})
    if kind in ("page", "app", "address"): return None
    acts = {}
    if get.get("snap") and shutil.which("snap"): acts["install"] = ("Install", ["xdg-open", f"snap://{get['snap']}"])
    elif get.get("flatpak"): acts["install"] = ("Install", ["xdg-open", f"https://flathub.org/apps/{get['flatpak']}"])
    elif not kind and re.fullmatch(r"[\w.]+", app) and "." in app and not known.get("local") and clean(name) not in NOT_HERE: acts["about"] = ("What is it?", window(f"https://play.google.com/store/apps/details?id={app}"))
    if kind == "front" and not w.get("private") and shot and Path(shot).exists(): acts["picture"] = ("Show the picture", None)
    f = ASKED
    try: seen = json.loads(f.read_text())
    except (OSError, ValueError): seen = {}
    if time.time() - seen.get(app, 0) < 30 * 86400: acts = {k: v for k, v in acts.items() if k == "picture"}
    if not acts: return None
    if set(acts) - {"picture"}: seen[app] = int(time.time()); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(seen))
    text = f"{name} isn't on this laptop." if "install" in acts else f"There is no {name} for this laptop, so it came as a picture." if not kind else f"{name} opened at its front page. The exact place can't be read from the phone."
    return text, acts

def ask_later(found, w, shot):
    """Shows the offer in a small program of its own, so the throw itself is over."""
    o = offer(found, w, shot)
    if not o: return
    keep = ""
    if "picture" in o[1]: keep = str(Path(shot).with_name("offer.jpg")); shutil.copyfile(shot, keep); Path(keep).chmod(0o600)
    subprocess.Popen([sys.executable, __file__, json.dumps({"text": o[0], "acts": o[1], "picture": keep})], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

def wait_for_answer(o):
    cmd = ["notify-send", "-a", "Grab and Throw", "-t", "12000", *[f"--action={k}={v[0]}" for k, v in o["acts"].items()], "Grab and Throw", o["text"]]
    try: said = subprocess.run(cmd, capture_output=True, text=True, timeout=90).stdout.strip()
    except subprocess.TimeoutExpired: said = ""
    if said == "picture": subprocess.Popen(["xdg-open", keep_picture(o["picture"])], start_new_session=True)
    elif said in o["acts"]: subprocess.Popen(o["acts"][said][1], start_new_session=True)
    if o["picture"]: Path(o["picture"]).unlink(missing_ok=True)

def keep_picture(shot):
    box = Path.home() / "Pictures/Grab and Throw"; box.mkdir(parents=True, exist_ok=True); f = box / time.strftime("Phone %d %b %H.%M.%S.jpg"); shutil.copyfile(shot, f); return str(f)

def window(url, app=False):
    """Always a new window, so nothing that is already open changes. app: without tabs and address bar."""
    chrome = shutil.which("google-chrome")
    if not chrome: return ["xdg-open", url]
    try: profile = json.loads((Path.home() / ".config/google-chrome/Local State").read_text())["profile"]["last_used"]
    except (OSError, ValueError, KeyError): profile = "Default"
    return [chrome, f"--profile-directory={profile}", *([f"--app={url}"] if app else ["--new-window", url])]

def show(found, w, shot):
    """Returns (it opened, it is only a picture)."""
    kind, what = found or (None, None)
    if kind: order = window(what, kind in ("site", "front")) if kind in ("page", "site", "front") else ["gio", "launch", what] if kind == "app" else ["xdg-open", what]
    else:
        if not shot or not Path(shot).exists(): return False, True
        order = ["xdg-open", keep_picture(shot)]
    p = subprocess.Popen(order, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try: return p.wait(1.2) == 0, not kind
    except subprocess.TimeoutExpired: return True, not kind   # it runs on by itself

if __name__ == "__main__": wait_for_answer(json.loads(sys.argv[1]))
