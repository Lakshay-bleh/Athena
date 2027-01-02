"""Finds on the laptop the very thing the S26 was showing, and opens it."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import html, json, re, shutil, subprocess, sys, time, unicodedata, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import quote, quote_plus, urlencode, urlsplit
from athena import HERE, boxed, chat, parcel, pick, spot

# the first entry with this app counts
KNOWN = {p: a for a in reversed(pick.KNOWN) for p in a["android"]}
# apps that are the same thing as their website
SITES = {p: a["web"] for p, a in KNOWN.items() if "web" in a}
# apps with a website, where the exact page can't be known from outside
FRONT = {
    p: "https://" + a["sites"][0] + "/"
    for p, a in KNOWN.items()
    if a.get("sites") and "web" not in a and not a.get("picture")
}
clean = lambda s: re.sub(r"[^\w]+", " ", (s or "").lower()).strip()


def ask(url, wait=4):
    q = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/142 Safari/537.36",
            "Accept-Language": "en",
            "Cookie": "SOCS=CAI",
        },
    )
    with urllib.request.urlopen(q, timeout=wait) as r:
        return r.read(4_000_000).decode("utf-8", "ignore")


def videos(page):
    """(id, title, channel, seconds) of every video in a YouTube results page, best first."""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    out = []

    def walk(o):
        if isinstance(o, dict):
            v = o.get("videoRenderer")
            if v and v.get("videoId"):
                out.append(
                    (
                        v["videoId"],
                        "".join(x.get("text", "") for x in v.get("title", {}).get("runs", [])),
                        "".join(x.get("text", "") for x in v.get("ownerText", {}).get("runs", [])),
                        seconds(v.get("lengthText", {}).get("simpleText")),
                    )
                )
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    if m:
        walk(json.loads(m[1]))
    return out


def seconds(clock):
    """10:35 or 1:02:03 as seconds."""
    return (
        sum(int(n) * 60**i for i, n in enumerate(reversed(clock.split(":"))))
        if re.fullmatch(r"\d+(:\d\d)*", clock or "")
        else 0
    )


def youtube(title, who, at, site="www", long=0):
    """The exact video, at the same second. None when none has this very title: never a wrong video,
    nor a list of them."""
    find = lambda words: "https://www.youtube.com/results?search_query=" + quote_plus(words.strip())
    # others upload copies under the same title, some cut or with something else inside
    maker = lambda n: clean(re.sub(r" - Topic$", "", n))
    same = lambda v: maker(v[2]) == maker(who)
    lasts = lambda v: bool(long) and abs(v[3] - long) <= 1

    def ask_one(words):
        try:
            hits = [v for v in videos(ask(find(words))) if clean(v[1]) == clean(title)]
        except (OSError, ValueError):
            return []
        if who:
            # YouTube names the channel itself; YouTube Music names the artist, whose channel may be
            # called something else
            hits = [v for v in hits if same(v) or site == "music" and lasts(v)]
        return sorted(hits, key=lambda v: (not same(v), not lasts(v)))

    hits = []
    # one search in five leaves out the original, so it is asked in three ways at once
    pool = ThreadPoolExecutor(3)
    for one in as_completed(
        [
            pool.submit(ask_one, q)
            for q in dict.fromkeys((f"{title} {who}", f"{who} {title}", title))
        ]
    ):
        hits = (
            one.result()
            if not hits or who and one.result() and not same(hits[0]) and same(one.result()[0])
            else hits
        )
        if hits and (not who or same(hits[0])):
            break
    pool.shutdown(wait=False, cancel_futures=True)
    if not hits:
        return None
    return f"https://{site}.youtube.com/watch?v={hits[0][0]}" + (
        f"&t={int(at)}s" if at > 5 and site == "www" else ""
    )


def saavn(title, who, long):
    """The very song on JioSaavn, whose app doesn't tell its address: the same title, one of the
    same singers and the same length. None when nothing fits all of it."""
    if not title or not who or not long:
        return None
    try:
        found = json.loads(
            ask(
                "https://www.jiosaavn.com/api.php?"
                + urlencode(
                    {
                        "__call": "search.getResults",
                        "q": f"{title} {who.split(',')[0]}",
                        "_format": "json",
                        "_marker": 0,
                        "n": 20,
                        "p": 1,
                        "api_version": 4,
                        "ctx": "web6dot0",
                    }
                )
            )
        ).get("results")
    except (OSError, ValueError, AttributeError):
        return None
    names = [clean(n) for n in re.split(r",|&| - ", who) if clean(n)]
    for s in found if isinstance(found, list) else ():
        try:
            more = s["more_info"]
            sung = {clean(html.unescape(a["name"])) for a in more["artistMap"]["artists"]}
            fits = (
                clean(html.unescape(s["title"])) == clean(title)
                and abs(int(more["duration"]) - long) <= 2
                and any(n in sung for n in names)
            )
        except (KeyError, TypeError, ValueError):
            continue
        if fits and on_site(s.get("perma_url"), {"sites": ["jiosaavn.com"]}):
            return s["perma_url"]


# the laptop's own is something else
NOT_HERE = {
    "settings",
    "camera",
    "gallery",
    "phone",
    "contacts",
    "chrome",
    "firefox",
    "brave",
    "internet",
    "edge",
    "opera",
    "clock",
}


def laptop_app(name, known=None):
    """The app with this name on the laptop: WhatsApp also finds "WhatsApp Web". known: its entry in
    the list, whose laptop names count too."""
    known = known or {}
    want = clean(known.get("name") or name)
    # its own website is better than another maker's app
    marks = [
        k
        for k in known.get("laptop", ())
        if len(k) > 3 and ("web" not in known or want and (want in clean(k) or clean(k) in want))
    ]
    if not want or known.get("local") or want in NOT_HERE and not marks:
        return None
    second = None
    for d in (
        Path.home() / ".local/share/applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
    ):
        for f in sorted(d.glob("*.desktop")) if d.is_dir() else ():
            head = f.read_text(errors="ignore").split("\n[", 1)[0]
            n = re.search(r"^Name=(.+)$", head, re.M)
            if not n or re.search(r"^(NoDisplay|Hidden)=true", head, re.M):
                continue
            if want not in NOT_HERE and clean(n[1]) in (want, want + " web", want + " desktop"):
                return str(f)
            if not second and any(k in f.stem.lower() for k in marks):
                second = str(f)
    return second


QUOTES = ('""', "''", "\u201c\u201d", "\u2018\u2019", "\u00ab\u00bb")


def names_of(w):
    """What the app and its website call themselves."""
    a = KNOWN.get(w.get("app") or "", {})
    hosts = [h.split("/")[0] for h in a.get("sites", ())]
    return {
        clean(n)
        for n in (a.get("name"), w.get("label"), *hosts, *(h.split(".")[0] for h in hosts))
        if n
    }


def thing(s, names=(), letters=True):
    """A title as words to look for: one line, without emoji, count, quotes around it or the app's
    own name. Empty when nothing is left to find."""
    s = "".join(
        " "
        if unicodedata.category(c) == "Cc"
        else ""
        if unicodedata.category(c) in ("So", "Cs", "Co", "Cn")
        or c in "\ufe0f\ufeff\u200b\u200e\u200f"
        else c
        for c in str(s or "")
    )
    s = pick.bare(" ".join(re.sub(r"(?<!\S)\u200d", "", s).split()))
    while True:
        old = s
        if len(s) > 1 and s[0] + s[-1] in QUOTES:
            s = s[1:-1].strip()
        head = re.match(r"([^:|]{1,30})\s*[:|]\s+(.+)$", s)
        tail = re.match(
            r"(.*\S)(?:\s+[-|/\u2013\u2014\u00b7\u2022]|\s*:)\s+([^-|/:\u2013\u2014\u00b7\u2022]{1,40})$",
            s,
        )
        if head and clean(head[1]) in names:
            s = head[2]
        elif tail and clean(tail[2]) in names:
            s = tail[1]
        if s == old:
            break
    if len(s) > 120:
        s = s[:121].rsplit(" ", 1)[0][:120]
    s = s.rstrip(" .\u2026")
    return (
        ""
        if not clean(s) or clean(s) in names or letters and not any(c.isalpha() for c in s)
        else s
    )


def fill(template, q):
    """The site's own search address. In the path of an address a slash would be another folder."""
    before = template.split("%s")[0]
    if "?" not in before and "#" not in before:
        q = q.replace("/", " ")
        if before.endswith("-"):
            q = "-".join(q.split())  # OLX's /items/q-blue-shoes: with %20 it says the page is gone
    return template.replace("%s", quote(q, safe=""))


def address(w):
    """The page's own address: the browser's, or a link on the screen. A link wins over an address
    that names only its site."""
    out = []
    for u in (w.get("url"), w.get("link")):
        u = (u or "").strip()
        if u and not re.match(r"https?://", u):
            u = "https://" + u
        if pick.web(u) and "." in (urlsplit(u).hostname or ""):
            out.append(u)
    bare = lambda u: (
        urlsplit(u).path in ("", "/") and not urlsplit(u).query and not urlsplit(u).fragment
    )
    if (
        len(out) == 2
        and bare(out[0])
        and not bare(out[1])
        and urlsplit(out[0]).hostname.removeprefix("www.")
        == urlsplit(out[1]).hostname.removeprefix("www.")
    ):
        return out[1]
    return out[0] if out else None


def on_site(url, known):
    u = urlsplit(url or "")
    host = u.hostname or ""
    return (
        u.scheme == "https"
        and u.path not in ("", "/")
        and any(
            host == h or host.endswith("." + h)
            for h in (s.split("/")[0] for s in known.get("sites", ()))
        )
        and bool(pick.web(url))
    )


def private(w):
    """A screen the phone keeps to itself, or a bank, payment or identity app: only the app, never
    its content or a picture."""
    return bool(w.get("private") or KNOWN.get(w.get("app") or "", {}).get("private"))


# the name after com. is not the maker's own website
SHARED = {
    "google",
    "samsung",
    "sec",
    "android",
    "example",
    "github",
    "gitlab",
}
TOPS = ("com", "in", "org", "net", "io", "app", "co", "ai", "me", "tv", "dev", "club", "xyz")


def own_site(app, fetch=True):
    """The website of an app that isn't in the list, only when the site itself names this package
    (the file Android checks app links with). No guessing.
    Only the domain the package is named after is asked: under another ending, anybody could put up
    a file that names it."""
    p = app.split(".")
    if len(p) < 2 or p[0] not in TOPS or p[1] in SHARED or not re.fullmatch(r"[\w.]+", app):
        return None
    f = ASKED.with_name("sites.json")
    try:
        seen = json.loads(f.read_text())
    except (OSError, ValueError):
        seen = {}
    if not isinstance(seen, dict):
        seen = {}
    was = seen.get(app)  # an address, or the time the site last said no
    if isinstance(was, str):
        return was
    if not fetch or isinstance(was, (int, float)) and time.time() - was < 30 * 86400:
        return None
    domain = f"{p[1]}.{p[0]}".replace("_", "-")

    def names(host):
        """True, False, or None when nothing could be learned."""
        try:
            said = json.loads(ask(f"https://{host}/.well-known/assetlinks.json", 1.5))
        except urllib.error.HTTPError as e:
            return False if e.code in (404, 410) else None
        except ValueError:
            return False
        except OSError:
            return None
        return isinstance(said, list) and any(
            isinstance(x, dict)
            and isinstance(x.get("target"), dict)
            and x["target"].get("package_name") == app
            for x in said
        )

    hosts = (domain, "www." + domain)
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(names, hosts))
    site = next((f"https://{h}/" for h, yes in zip(hosts, got) if yes), None)
    if site or None not in got:
        seen[app] = site or int(time.time())
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(seen))
    return site


def start(w):
    """Where an installed web page begins, as the phone read it from the app itself."""
    u = w.get("site")
    return (
        u
        if isinstance(u, str)
        and pick.web(u)
        and u.startswith("https://")
        and "." in (urlsplit(u).hostname or "")
        else None
    )


CLOSE = re.compile(
    r"bank|pay|wallet|upi|loan|credit|invest|stock|trad(e|ing)|crypto|insur|authent|passw|vault|vpn|dating|date|couple|love|match|gay|lesbian|adult|sex|porn|18|period|pregnan|fertil|health|medic|doctor|clinic|pharma|therap|mental|hair|sober|quit|pray|church|bible|quran|relig|secure|hidden|private",
    re.I,
)


def sites(path=None):
    """Asks once for every app on the phone that isn't in the list, so a throw needn't. Each site
    gets the same plain request for its own public file and no word about other apps.
    Whoever runs the network still sees which sites were looked up, all in one go, so this runs only
    when you ask for it, and never for an app that sounds personal."""
    apps = phone_apps(path)
    if apps is None:
        return 1
    n = 0
    for a in apps:
        app, label = a["package"], a.get("label") or ""
        if (
            app in KNOWN
            or level(app, label, site=a.get("site")) != "picture only"
            or CLOSE.search(app + " " + label)
        ):
            continue
        site = own_site(app)
        if site:
            n += 1
            print(f"{label[:32]:32} {site}", flush=True)
    print(f"{n} more apps open their website.")
    return 0


def find(w):
    """w: what the S26's app says it shows. Returns (kind, what): page, site (a whole app that is a
    website), front (only a website's front page), app or address of the laptop's own app. None:
    only a picture."""
    if w.get("copied"):  # copied on the phone a moment ago, whatever app is in front there
        if w["copied"] == "file":
            return ("file", None) if w.get("file") else None
        return ("page", pick.web(w.get("text"))) if pick.web(w.get("text")) else ("copied", None)
    if w.get("app") == "in.grabthrow.helper" and w.get("paper") in ("text", "picture"):
        return "paper", w["paper"]
    if w.get("file") and not private(w):
        return "file", None  # still on its way; the carry fills in where it lies
    app, m = w.get("app") or "", w.get("media") or {}
    known = KNOWN.get(app, {})
    own = laptop_app(w.get("label"), KNOWN.get(app))
    if not private(w):
        got = exact(w, app, m, known, own) or looked_up(w, app, m, known, own)
        if got:
            return got
    if w.get("chat") and known.get("chat") and not own and not private(w):
        return "site", known["chat"]
    if own:
        return "app", own
    if app in SITES:
        return "site", SITES[app]
    if start(w) and not private(w):
        return "site", start(w)
    if app in FRONT:
        return "front", FRONT[app]
    site = not known and not private(w) and own_site(app)
    if site:
        return "front", site


def exact(w, app, m, known, own):
    """The very thing: its address, the meeting, or an app that is known well."""
    title, who, at, long = (
        m.get("title") or "",
        m.get("artist") or "",
        (m.get("at") or 0) / 1000,
        (m.get("long") or 0) / 1000,
    )
    ours = title and m.get("app") == app
    if chat.letter(w):
        return "page", chat.COMPOSE
    u = address(w)
    if u:
        return "page", there(u, w, ours and title, at)
    way = w.get("way") if isinstance(w.get("way"), dict) else {}
    if known.get("route") and way.get("to"):
        return "page", spot.route(
            {
                "from": way.get("from"),
                "to": way["to"],
                "over": [s for s in way.get("over") or () if s],
                "mode": way.get("mode"),
            }
        )
    if re.fullmatch(r"[a-z]{3}-[a-z]{4}-[a-z]{3}", w.get("meeting") or ""):
        return "page", "https://meet.google.com/" + w["meeting"]
    # an invitation others can join by too, only to the known makers of meetings
    host = urlsplit(w.get("meeting") or "").hostname or ""
    if (
        str(w.get("meeting")).startswith("https://")
        and any(
            host == h or host.endswith("." + h)
            for h in (
                "zoom.us",
                "teams.microsoft.com",
                "teams.live.com",
                "teams.cloud.microsoft",
                "webex.com",
                "meet.jit.si",
            )
        )
        and pick.web(w["meeting"])
    ):
        return "page", w["meeting"]
    if ours:
        for u in (m.get("uri"), m.get("id")):
            if isinstance(u, str) and on_site(u, known):
                return "page", spot.timed(u, at)
    song = ours and (
        youtube(title, who, at, long=long)
        if app == "com.google.android.youtube"
        else youtube(title, who, 0, "music", long)
        if app == "com.google.android.apps.youtube.music"
        else saavn(title, who, long)
        if app == "com.jio.media.jiobeats"
        else None
    )
    if song:
        return "page", song
    if app == "com.spotify.music" and ours:
        t = re.search(
            r"spotify:(track|episode):(\w+)", (m.get("id") or "") + " " + (m.get("uri") or "")
        )
        if t:
            return (
                ("address", f"spotify:{t[1]}:{t[2]}")
                if own
                else ("page", spot.timed(f"https://open.spotify.com/{t[1]}/{t[2]}", at))
            )
    if app == "com.google.android.gm" and w.get("subject"):
        return "page", "https://mail.google.com/mail/u/0/#search/" + quote_plus(
            f'subject:"{" ".join(str(w["subject"]).replace(chr(34), " ").split())}"'
        )
    if app.startswith("com.google.android.apps.docs") and w.get("name"):
        name = thing(w["name"], names_of(w), False)
        if name:
            return "page", "https://drive.google.com/drive/search?q=" + quote(
                f'title:"{name.replace(chr(34), " ")}"'
            )


def there(u, w, song, at):
    """The same place on it: the variant in a shop, the second of its video, else the words that
    were in the middle of the screen."""
    u = spot.product(spot.meeting(u))
    # what plays may be in another tab
    now = (
        song
        and at
        and spot.clean(song) in spot.clean(f"{w.get('title') or ''} {w.get('window') or ''}")
    )
    return spot.timed(u, at) if now else spot.words(u, w.get("words"))


def looked_up(w, app, m, known, own):
    """The thing by its name, through the site's own search: what is playing in this app, else what
    is on the screen, else what was searched for."""
    names = names_of(w)
    title = thing(w.get("title"), names)
    if title and w.get("route") and known.get("route"):
        return "page", fill(known["route"], title)
    if not known.get("find"):
        return None
    song = m.get("app") == app and thing(m.get("title"), names, False)
    if known.get("exact") and (song or title):
        return None  # one song or product is meant, and a list of similar ones isn't it
    q = (
        thing(f"{song} {m.get('artist') or ''}", names, False)
        if song
        else title or thing(w.get("search"), (), False)
    )
    if not q:
        return None
    if app == "com.spotify.music" and own:
        return "address", "spotify:search:" + quote(q, safe="")
    return "page", fill(known["find"], q)


# these say the address, the song or the meeting
EXACT = {
    "com.google.android.youtube",
    "com.google.android.apps.youtube.music",
    "com.spotify.music",
    "com.google.android.gm",
    "com.google.android.apps.tachyon",
    "com.google.android.apps.meetings",
    "com.android.chrome",
    "com.chrome.beta",
    "com.chrome.dev",
    "com.chrome.canary",
    "com.sec.android.app.sbrowser",
    "com.sec.android.app.sbrowser.beta",
    "org.mozilla.firefox",
    "org.mozilla.firefox_beta",
    "org.mozilla.fenix",
    "com.microsoft.emmx",
    "com.brave.browser",
    "com.opera.browser",
    "com.vivaldi.browser",
    "com.duckduckgo.mobile.android",
}
LEVELS = ("exact", "search", "own app", "front page", "picture only", "stays on the phone")


def level(app, label="", here=True, site=None):
    """How close a throw from this app can get, at best. here=False: as on a laptop without any app.
    Nothing is asked from the network."""
    known = KNOWN.get(app, {})
    own = here and laptop_app(label, KNOWN.get(app))
    if not known.get("private"):
        if app in EXACT or app.startswith("com.google.android.apps.docs"):
            return "exact"
        if known.get("find"):
            return "search"
    if own or app in SITES or start({"site": site}) and not known.get("private"):
        return "own app"
    if app in FRONT or not known and own_site(app, False):
        return "front page"
    # of a private app no picture is ever sent
    return "stays on the phone" if known.get("private") else "picture only"


def phone_apps(path=None):
    path = Path(path or Path.home() / ".cache/grab-throw/phone-apps.json")
    try:
        return [a for a in json.loads(path.read_text()) if a.get("package")]
    except (OSError, ValueError, AttributeError, TypeError):
        print(f"No list of the phone's apps at {path}")
        return None


def coverage(path=None):
    """What each app on the phone reaches, from the list of them the laptop keeps."""
    apps = phone_apps(path)
    if apps is None:
        return 1
    if not pick.MINE.exists():
        print(f"No apps of your own at {pick.MINE}")
    rows = sorted(
        (
            LEVELS.index(level(a["package"], a.get("label") or "", site=a.get("site"))),
            (a.get("label") or a["package"]).lower(),
            a.get("label") or "",
            a["package"],
        )
        for a in apps
    )
    for n, _, label, app in rows:
        print(f"{LEVELS[n]:18} {label[:32]:32} {app}")
    print(
        ", ".join(f"{name}: {sum(r[0] == n for r in rows)}" for n, name in enumerate(LEVELS)),
        f"(of {len(rows)})",
    )
    return 0


ASKED = Path.home() / ".cache/grab-throw/offered.json"


def offer(found, w, shot):
    """After it landed: where to get the app for this laptop, or the picture and a web search when
    the very thing could not be opened. The app is offered once a month; nothing is installed
    without a click."""
    app, name = w.get("app") or "", w.get("label") or "this app"
    kind = found[0] if found else None
    known = KNOWN.get(app, {})
    get = known.get("install", {})
    title = (
        thing(w.get("title") or (w.get("media") or {}).get("title"), names_of(w))
        if not private(w)
        and (
            kind == "front"
            or kind == "site"
            and known
            and not known.get("chat")
            or not known
            and kind in (None, "app")
        )
        else ""
    )
    if known.get("hides") and kind in ("app", "site", "front"):
        return (
            f"{name} is open. It doesn't tell other apps which chat it was, so open the chat there yourself.",
            {},
        )
    if kind == "page" and (w.get("way") or {}).get("unsure"):
        return (
            "The route is open from where you are now. The phone didn't show for certain where it starts.",
            {},
        )
    if kind == "page" and w.get("lost"):
        return (
            "Athena didn't find this file on the phone, so it searched your Drive for it. If it isn't there, download it on the phone and throw it again.",
            {},
        )
    if kind in ("page", "address", "paper", "file") or kind == "app" and not title:
        return None
    if not kind and w.get("lost"):
        return (
            "This file isn't saved on the phone, so it came as a picture. Download it there, then throw it again.",
            {"picture": ("Show the picture", None)},
        )
    acts = {}
    if kind == "app":
        pass
    elif get.get("snap") and shutil.which("snap"):
        acts["install"] = ("Install", ["xdg-open", f"snap://{get['snap']}"])
    elif get.get("flatpak"):
        acts["install"] = ("Install", ["xdg-open", f"https://flathub.org/apps/{get['flatpak']}"])
    elif (
        not kind
        and re.fullmatch(r"[\w.]+", app)
        and "." in app
        and not known.get("local")
        and clean(name) not in NOT_HERE
    ):
        acts["about"] = (
            "What is it?",
            window(f"https://play.google.com/store/apps/details?id={app}"),
        )
    if title and kind != "site":
        acts["search"] = (
            "Search the web",
            window("https://www.google.com/search?q=" + quote(title, safe="")),
        )
    if kind == "front" and not private(w) and shot and Path(shot).exists():
        acts["picture"] = ("Show the picture", None)
    f = ASKED
    try:
        seen = json.loads(f.read_text())
    except (OSError, ValueError):
        seen = {}
    each = ("picture", "search")  # about what was thrown, so offered every time
    if time.time() - seen.get(app, 0) < 30 * 86400:
        acts = {k: v for k, v in acts.items() if k in each}
    if not acts:
        return (
            (f"{name} is open, but not at that place. The phone doesn't show its address.", {})
            if kind == "site" and title
            else None
        )
    if set(acts) - set(each):
        seen[app] = int(time.time())
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(seen))
    text = (
        f"{name} opened, but not at that place."
        if kind == "app"
        else f"{name} isn't on this laptop."
        if "install" in acts
        else f"There is no {name} for this laptop, so it came as a picture."
        if not kind
        else f"{name} opened at its front page. The exact place can't be read from the phone."
    )
    return text, acts


def tell(text):
    from athena import page

    page.tell(text)


def ask_later(found, w, shot):
    """Shows the offer in a small program of its own, so the throw itself is over."""
    o = offer(found, w, shot)
    if not o:
        return
    keep = ""
    if "picture" in o[1]:
        keep = str(Path(shot).with_name("offer.jpg"))
        shutil.copyfile(shot, keep)
        Path(keep).chmod(0o600)
    subprocess.Popen(
        [
            sys.executable,
            str(HERE),
            "bring.py",
            json.dumps({"text": o[0], "acts": o[1], "picture": keep}),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def wait_for_answer(o):
    cmd = [
        "notify-send",
        "-a",
        "Athena",
        "-t",
        "12000",
        *[f"--action={k}={v[0]}" for k, v in o["acts"].items()],
        "Athena",
        o["text"],
    ]
    try:
        said = subprocess.run(cmd, capture_output=True, text=True, timeout=90).stdout.strip()
    except subprocess.TimeoutExpired:
        said = ""
    if said == "picture":
        subprocess.Popen(["xdg-open", keep_picture(o["picture"])], start_new_session=True)
    elif said in o["acts"]:
        subprocess.Popen(o["acts"][said][1], start_new_session=True)
    if o["picture"]:
        Path(o["picture"]).unlink(missing_ok=True)


def keep_picture(shot):
    box = Path.home() / "Pictures/Athena"
    box.mkdir(parents=True, exist_ok=True)
    f = box / time.strftime("Phone %d %b %H.%M.%S.jpg")
    shutil.copyfile(shot, f)
    return str(f)


def leafed(path, shot, said=0, patience=6, text=""):
    """The page of a PDF somebody was on: what the viewer said, else what the words on the screen or
    its picture show. 0 when none of it is certain."""
    if said or not shot or not path.lower().endswith(".pdf"):
        return int(said or 0)
    try:
        from athena import leaf

        return leaf.page(path, shot, patience, text)
    except Exception as e:
        print("page not found", repr(e), flush=True)
        return 0


def keep_page(what, w, shot):
    """A page on paper, taken with the phone's camera. Returns what to open now: the page seen from
    above, or for print a document with its text and drawings. Handwriting is read afterwards, and
    its document opens by itself."""
    from athena import page

    name = time.strftime("Page %d %b %H.%M.%S")
    if not shot or not Path(shot).exists():  # the picture got lost on the way, the text did not
        box = Path.home() / "Documents/Athena"
        box.mkdir(parents=True, exist_ok=True)
        f = box / (name + ".txt")
        f.write_text(str(w.get("text") or "").strip() + "\n")
        return str(f)
    box = Path.home() / "Pictures/Athena"
    box.mkdir(parents=True, exist_ok=True)
    f = box / (name + ".jpg")
    way = page.save(shot, f)
    if what != "text" or way is None:
        return str(f)
    box = Path.home() / "Documents/Athena"
    box.mkdir(parents=True, exist_ok=True)
    doc = box / (name + ".odt")
    text = str(w.get("text") or "").strip()
    if text and float(w.get("sure") or 1) >= page.SURE:
        page.document(
            [page.printed(text, w.get("boxes") or [], w.get("texts") or [], f, shot, way)],
            doc,
            page.PRINT,
        )
        return str(doc)
    model = page.reader()
    if model:
        subprocess.Popen(
            [sys.executable, str(HERE), "page.py", str(f), str(doc), model],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    else:
        page.tell(
            "This looks like handwriting, so you got the picture. The README says how this laptop can learn to read it."
        )
    return str(f)


# the name of the desktop's own entry, and the command
BROWSERS = (
    ("firefox", "firefox"),
    ("librewolf", "librewolf"),
    ("microsoft-edge", "microsoft-edge"),
    ("brave", "brave-browser"),
    ("vivaldi", "vivaldi"),
    ("chromium", "chromium"),
)


def standard():
    """The command of the browser that opens this person's links. None for Chrome as a package, and
    for one that isn't known here."""
    try:
        said = subprocess.run(
            ["xdg-mime", "query", "default", "x-scheme-handler/https"],
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if own := boxed.command(said):
        return own
    said = said.lower()
    return next(
        (path for name, command in BROWSERS if name in said and (path := shutil.which(command))),
        None,
    )


def window(url, app=False):
    """Always a new window, so nothing that is already open changes. app: without tabs and address
    bar. A page opens in the person's own browser; an app's website and a mail to go on writing open
    in Chrome, where the add-on is."""
    if not app and url != chat.COMPOSE and (own := standard()):
        return [own, "--new-window", url]
    chrome = shutil.which("google-chrome")
    if not chrome and (chrome := boxed.command("com.google.Chrome.desktop")):
        return [chrome, *([f"--app={url}"] if app else ["--new-window", url])]
    if not chrome:
        return ["xdg-open", url]
    try:
        profile = json.loads((Path.home() / ".config/google-chrome/Local State").read_text())[
            "profile"
        ]["last_used"]
    except (OSError, ValueError, KeyError):
        profile = "Default"
    return [
        chrome,
        f"--profile-directory={profile}",
        *([f"--app={url}"] if app else ["--new-window", url]),
    ]


def tabs(urls):
    """All of them in one new window."""
    urls = [u for u in urls if pick.web(u)]
    if not urls:
        return None
    first = window(urls[0])
    return [*first, *(urls[1:] if first[0] != "xdg-open" else [])]


def show(found, w, shot):
    """Returns (it opened, it is only a picture)."""
    kind, what = found or (None, None)
    if kind == "paper":
        try:
            order = ["xdg-open", keep_page(what, w, shot)]
        except OSError as e:
            print("page not kept", repr(e), flush=True)
            return False, False
    elif kind == "file":
        order = spot.document(what, w.get("words")) or parcel.order(
            what,
            leafed(what, shot, w.get("page"), text=str(w.get("read") or "")),
            (spot.after(w, found) or {}).get("at", 0),
        )
    elif kind:
        order = (
            window(what, kind in ("site", "front"))
            if kind in ("page", "site", "front")
            else ["gio", "launch", what]
            if kind == "app"
            else ["xdg-open", what]
        )
    else:
        if private(w) or not shot or not Path(shot).exists():
            return False, True
        order = ["xdg-open", keep_picture(shot)]
    p = subprocess.Popen(
        order,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        return p.wait(1.2) == 0, not kind
    except subprocess.TimeoutExpired:
        return True, not kind  # it runs on by itself


if __name__ == "__main__":
    if sys.argv[1] == "coverage":
        sys.exit(coverage(*sys.argv[2:3]))
    if sys.argv[1] == "sites":
        sys.exit(sites(*sys.argv[2:3]))
    wait_for_answer(json.loads(sys.argv[1]))
