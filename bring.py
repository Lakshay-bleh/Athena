"""Finds on the laptop the very thing the S26 was showing, and opens it."""
import json, re, shutil, subprocess, time, urllib.request
from pathlib import Path
from urllib.parse import quote, quote_plus
import pick

SITES = {"com.whatsapp": "https://web.whatsapp.com/", "com.whatsapp.w4b": "https://web.whatsapp.com/", "org.telegram.messenger": "https://web.telegram.org/", "com.google.android.apps.messaging": "https://messages.google.com/web/",
         "com.google.android.calendar": "https://calendar.google.com/", "com.google.android.keep": "https://keep.google.com/", "com.google.android.apps.tachyon": "https://meet.google.com/"}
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
def laptop_app(name):
    """The app with this name on the laptop: WhatsApp also finds "WhatsApp Web"."""
    want = clean(name)
    if not want or want in NOT_HERE: return None
    for d in (Path.home() / ".local/share/applications", Path("/usr/share/applications"), Path("/var/lib/snapd/desktop/applications"), Path("/var/lib/flatpak/exports/share/applications"), Path.home() / ".local/share/flatpak/exports/share/applications"):
        for f in sorted(d.glob("*.desktop")) if d.is_dir() else ():
            head = f.read_text(errors="ignore").split("\n[", 1)[0]; n = re.search(r"^Name=(.+)$", head, re.M)
            if n and not re.search(r"^(NoDisplay|Hidden)=true", head, re.M) and clean(n[1]) in (want, want + " web", want + " desktop"): return str(f)

def find(w):
    """w: what the S26's app says it shows. Returns (kind, what): page, site (a whole app that is a website), app or address of the laptop's own app. None: only a picture."""
    app, m = w.get("app") or "", w.get("media") or {}; title, who, at = m.get("title") or "", m.get("artist") or "", (m.get("at") or 0) / 1000
    u = (w.get("url") or "").strip()
    if u:
        u = u if re.match(r"https?://", u) else "https://" + u
        if pick.web(u): return "page", u
    ours, own = title and m.get("app") == app, laptop_app(w.get("label"))
    if app == "com.google.android.youtube" and ours: return "page", youtube(title, who, at)
    if app == "com.google.android.apps.youtube.music" and ours: return "page", youtube(title, who, 0, "music")
    if app == "com.spotify.music" and ours:
        t = re.search(r"spotify:(track|episode):(\w+)", (m.get("id") or "") + " " + (m.get("uri") or ""))
        if own: return "address", f"spotify:{t[1]}:{t[2]}" if t else "spotify:search:" + quote(f"{title} {who}")
        return "page", f"https://open.spotify.com/{t[1]}/{t[2]}" if t else "https://open.spotify.com/search/" + quote(f"{title} {who}")
    if app == "com.google.android.gm" and w.get("subject"): return "page", "https://mail.google.com/mail/u/0/#search/" + quote_plus(f'subject:"{w["subject"]}"')
    if app.startswith("com.google.android.apps.docs") and w.get("name"): return "page", "https://drive.google.com/drive/search?q=" + quote(f'title:"{w["name"]}"')
    if own: return "app", own
    return ("site", SITES[app]) if app in SITES else None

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
    if kind: order = window(what, kind == "site") if kind in ("page", "site") else ["gio", "launch", what] if kind == "app" else ["xdg-open", what]
    else:
        if not shot or not Path(shot).exists(): return False, True
        box = Path.home() / "Pictures/Grab and Throw"; box.mkdir(parents=True, exist_ok=True)
        f = box / time.strftime("S26 %d %b %H.%M.%S.jpg"); shutil.copyfile(shot, f); order = ["xdg-open", str(f)]
    p = subprocess.Popen(order, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try: return p.wait(1.2) == 0, not kind
    except subprocess.TimeoutExpired: return True, not kind   # it runs on by itself
