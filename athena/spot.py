"""Where exactly somebody was, and how to go on there: the second of a song, the words in the middle
of a long page, a way on the map, one variant in a shop, what is half written.
What is written is read only when the hand takes it. It is never kept, never in an address and never
on a command line."""

import json, re, subprocess, sys, time
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, unquote_plus, urlsplit
from athena import pick

clean = lambda s: re.sub(r"[^\w]+", " ", (s or "").lower()).strip()


def host(url):
    return re.sub(r"^(www|m)\.", "", (urlsplit(url).hostname or "").lower())


# ---- a moment in a song or film

# seconds: so close to the beginning it just starts; and so close to the place nothing needs to jump
EARLY, NEAR = (
    5,
    3,
)


def timed(url, at):
    """The address at this second, on sites that have one. All others open the same thing, and
    follow() finds the second."""
    at, u, h = int(at or 0), urlsplit(url), host(url)
    if at <= EARLY:
        return url

    def ask(t):
        bare = re.sub(r"(?<=[?&])(t|start)=[^&#]*&?", "", url.split("#")[0]).rstrip("?&")
        return bare + ("&" if "?" in bare else "?") + t

    if h == "youtube.com" and u.path == "/watch" or h == "youtu.be" and len(u.path) > 1:
        return ask(f"t={at}s")
    if h == "open.spotify.com" and "/episode/" in u.path:
        return ask(f"t={at}")
    if h == "twitch.tv" and u.path.startswith("/videos/"):
        return ask(f"t={at}s")
    if h == "vimeo.com" and re.match(r"/\d+", u.path):
        return url.split("#")[0] + f"#t={at}s"
    if h == "soundcloud.com" and re.fullmatch(r"/[^/]+/[^/]+/?", u.path) and "/sets" not in u.path:
        return url.split("#")[0] + f"#t={at // 60}:{at % 60:02}"
    if re.search(r"\.(mp4|webm|m4v|mov|mp3|m4a|ogg|oga|opus|flac|wav)$", u.path, re.I):
        return url.split("#")[0] + f"#t={at}"
    return url


def same(a, b, long=0, other=0):
    """One song, by the name both sides call it. Some put the maker behind the title; then both must
    also last as long."""
    a, b = clean(a), clean(b)
    close = bool(long and other) and abs(long - other) <= 2
    return bool(a and b) and (
        a == b
        and (close or not (long and other))
        or close
        and min(len(a), len(b)) > 3
        and (a.startswith(b) or b.startswith(a))
    )


def player(item, seen, players):
    """The player that plays what is thrown: the one the item came from, the one the page names, or
    for a tab with sound the only one in a browser."""
    if item.get("player"):
        return next((p for p in players if p.get("dest") == item["player"]), None)
    tab = item.get("tab") or {}
    web = [
        p for p in players if re.search("chrom|firefox|brave|vivaldi|edge|opera", p.get("name", ""))
    ]
    title = pick.bare(tab.get("title"))
    hit = [
        p
        for p in web
        if same(p.get("title"), seen.get("song"), p.get("long"), seen.get("long"))
        or p.get("title")
        and title.startswith(p["title"])
    ]
    return (
        hit[0]
        if hit
        else web[0]
        if len(web) == 1 and web[0].get("playing") and tab.get("audible")
        else None
    )


def moment(item, seen, players=None):
    """{song, at, long, runs} of what plays in the thing that is thrown, or nothing."""
    tab = item.get("tab") or {}
    if seen.get("at") and seen.get("song"):
        return {k: seen[k] for k in ("song", "at", "long", "runs") if seen.get(k)}
    if not (
        item.get("player")
        or seen.get("at")
        or seen.get("song")
        or tab.get("audible")
        or item.get("kind") == "song"
    ):
        return {}  # nothing plays, so nobody is asked
    p = player(item, seen, pick.players() if players is None else players)
    if p and p.get("title") and p.get("at"):
        return {
            "song": p["title"],
            "at": p["at"],
            **({"long": p["long"]} if p.get("long") else {}),
            **({"runs": True} if p.get("playing") else {}),
        }
    return {k: seen[k] for k in ("at", "runs") if seen.get(k)}


# ---- a place on a page


def words(url, text):
    """The address of these words on a page, as browsers know it (a text fragment). Pages that use
    this part of the address themselves are left alone."""
    text = " ".join(str(text or "").split())[:300]
    name = urlsplit(url).fragment
    if len(text.split()) < 4 or re.match(r"[!/]|.*[=&]|.*:~:", name) or not pick.web(url):
        return url
    return url + ("" if "#" in url else "#") + ":~:text=" + quote(text, safe="").replace("-", "%2D")


OFFICE = (".odt", ".doc", ".docx", ".rtf")


def document(path, text):
    """LibreOffice goes to words when they stand behind the file's address. None when it isn't the
    program for this."""
    text = " ".join(str(text or "").split())[:120]
    if not path.lower().endswith(OFFICE) or len(text.split()) < 4 or "|" in text:
        return None
    try:
        app = subprocess.run(
            [
                "xdg-mime",
                "query",
                "default",
                subprocess.run(
                    ["xdg-mime", "query", "filetype", path],
                    capture_output=True,
                    text=True,
                    timeout=3,
                ).stdout.strip(),
            ],
            capture_output=True,
            text=True,
            timeout=3,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (
        ["libreoffice", "file://" + quote(path) + "#" + quote(text, safe="") + "|text"]
        if "libreoffice" in app
        else None
    )


# ---- a way on the map

MODES = ("driving", "bicycling", "walking", "transit")  # as Google counts them in its own address


def way(url):
    """A route on Google Maps in the form its maker documents for every device, with start, stops,
    destination and way of travel. Every other page comes back as it is."""
    u = urlsplit(url)
    if not re.search(
        r"(^|\.)google\.(com?\.)?[a-z]{2,3}$", u.hostname or ""
    ) or not u.path.startswith("/maps/dir/"):
        return url
    q = parse_qs(u.query)
    if q.get("api"):
        return url
    spots = [
        unquote_plus(s).strip(" '")
        for s in re.split(r"/(?:@|data=|am=)", u.path[len("/maps/dir/") :])[0]
        .removesuffix("/")
        .split("/")
    ]
    if len(spots) < 2 or not all(spots[1:]):
        return url  # still being filled in
    m = re.search(r"!3e(\d)", u.path + u.query)
    mode = MODES[int(m[1])] if m and int(m[1]) < 4 else None
    return route({"from": spots[0], "to": spots[-1], "over": spots[1:-1], "mode": mode})


def route(r):
    """An empty start is where you are."""
    e = lambda s: quote(str(s), safe="")
    return (
        "https://www.google.com/maps/dir/?api=1"
        + (f"&origin={e(r['from'])}" if r.get("from") else "")
        + f"&destination={e(r['to'])}"
        + (f"&waypoints={e('|'.join(r['over']))}" if r.get("over") else "")
        + (f"&travelmode={r['mode']}" if r.get("mode") in MODES else "")
    )


# ---- a meeting


def meeting(url):
    """The invitation behind a meeting that runs in the browser. The page it runs in means nothing
    to the app on the phone. Every other page comes back as it is."""
    u, h, q = urlsplit(url), host(url), parse_qs(urlsplit(url).query)
    if h == "zoom.us" or h.endswith(".zoom.us"):
        m = re.match(r"/wc/(?:join/(\d{9,11})|(\d{9,11})/(?:join|start))(?=/|$)", u.path)
        if m:
            return f"https://{'zoom.us' if h == 'app.zoom.us' else u.hostname}/j/{m[1] or m[2]}" + (
                f"?pwd={quote(q['pwd'][0], safe='')}" if q.get("pwd") else ""
            )
    # the page that asks: in the browser or in the app?
    if (
        h in ("teams.microsoft.com", "teams.live.com")
        and u.path == "/dl/launcher/launcher.html"
        and q.get("url")
    ):
        to = re.sub(r"^/_#", "", q["url"][0])
        if re.match(r"/(l/meetup-join|meet)/[^\s\\]+$", to) and pick.web(f"https://{h}{to}"):
            return f"https://{h}{to}"
    return url


# ---- a thing in a shop


def product(url, code=""):
    """The very product and variant, without what else the shop writes into its address. code: the
    variant the page itself has chosen."""
    u, h = urlsplit(url), host(url)
    q = parse_qs(u.query)
    if re.fullmatch(r"amazon\.(com?\.)?[a-z]{2,3}", h) and (
        m := re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})(?=[/?]|$)", u.path)
    ):
        # these two keep the chosen colour and size
        return f"https://{u.hostname}/dp/{code if re.fullmatch('[A-Z0-9]{10}', code or '') else m[1]}?th=1&psc=1"
    if h == "flipkart.com" and re.search(r"/p/itm\w+", u.path) and q.get("pid"):
        return f"https://{u.hostname}{u.path}?pid={quote(q['pid'][0], safe='')}"
    if h == "myntra.com" and (m := re.match(r"(/.*?/\d{4,})(/buy)?/?$", u.path)):
        return f"https://{u.hostname}{m[1]}/buy"
    return url


# ---- what is half written

MOST = 20000  # characters of a draft


def mail(d):
    """A mail as far as it is written, or None when there is nothing in it."""
    if not isinstance(d, dict):
        return None
    to = {
        k: [
            a
            for a in d.get(k) or ()
            if isinstance(a, str) and re.fullmatch(r"[^\s@,;<>\"]+@[^\s@,;<>\"]+", a)
        ][:50]
        for k in ("to", "cc", "bcc")
    }
    out = {
        **{k: v for k, v in to.items() if v},
        **{
            k: str(d[k])[:MOST]
            for k in ("subject", "text")
            if isinstance(d.get(k), str) and d[k].strip()
        },
    }
    return out or None


def typed(s):
    return s[:MOST] if isinstance(s, str) and s.strip() else ""


# ---- at the grab


def fresh(item):
    """Asked in the moment the hand takes it: (its address, what else the phone needs to go on at
    the same place)."""
    tab, url, more = item.get("tab") or {}, item["value"] if item["send"] == "link" else "", {}
    if url.startswith("athena:") or item.get("kind") in ("call", "copied link"):
        return url, more
    seen = (
        pick.chrome_ask(tab["sock"], 1.2, do="spot", id=tab["id"], url=item.get("address") or url)
        if "id" in tab and tab.get("sock")
        else {}
    )
    seen = (seen or {}).get("spot") or {}
    if url and seen.get("link") and pick.web(seen["link"]) and host(seen["link"]) == host(url):
        url = seen["link"]  # a playlist is open, and this is the song in it that plays
    now = moment(item, seen)
    more = {**now, **({"at": int(now["at"]), "long": int(now.get("long") or 0)} if now else {})}
    if not url:
        return url, more
    if d := mail(seen.get("mail")):
        more["mail"] = d
    elif item.get("chat") and typed(seen.get("typed")):
        more["typed"] = typed(seen["typed"])
    if w := seen.get("words") or item.get("words"):
        # the phone adds them when a browser opens it; an app wouldn't know what they mean
        more["words"] = str(w)[:300]
    return timed(product(meeting(way(url)), seen.get("code")), now.get("at")), more


# ---- after it has landed on the laptop


def follow(want, most=90, pause=1):
    """Waits for the player that has this song and lets it go on at the second. Most pages start
    only when somebody presses play, so this takes a while; nothing else is ever touched."""
    end, began, asked = time.time() + most, time.time(), False
    while time.time() < end:
        for p in pick.players():
            here = (
                want.get("file")
                and unquote(urlsplit(p.get("url") or "").path) == want["file"]
                or same(p.get("title"), want.get("song"), p.get("long"), want.get("long"))
            )
            if not here or not p.get("playing"):
                continue
            if abs(p["at"] - want["at"]) > NEAR:
                pick._bus(
                    p["dest"],
                    "org.mpris.MediaPlayer2.Player.Seek",
                    f"int64 {int((want['at'] - p['at']) * 1e6)}",
                )
            return True
        if (
            want.get("open")
            and not asked
            and time.time() - began > 4
            and any(p["name"] == "spotify" for p in pick.players())
        ):
            asked = True
            # it was playing there, so it plays here
            pick._bus(
                "org.mpris.MediaPlayer2.spotify",
                "org.mpris.MediaPlayer2.Player.OpenUri",
                want["open"],
            )
        time.sleep(pause)
    return False


def after(w, found):
    """What follow() needs, from the phone's words and what was opened here. None when nothing was
    playing in it."""
    m = w.get("media") if isinstance(w.get("media"), dict) else {}
    at = (m.get("at") or 0) / 1000
    if (
        not found
        or w.get("private")
        or w.get("copied")
        or m.get("app") != w.get("app")
        or at <= EARLY
        or found[0] not in ("page", "address", "file")
    ):
        return None
    if found[0] == "page" and "t=" in found[1] and timed(found[1], at) == found[1]:
        return None  # its address says it
    uri = (
        found[1]
        if found[0] == "address" and found[1].startswith("spotify:") and m.get("runs")
        else None
    )
    return {
        "song": m.get("title") or "",
        "long": (m.get("long") or 0) / 1000,
        "at": at,
        **({"open": uri} if uri else {}),
        **({"file": found[1]} if found[0] == "file" else {}),
    }


def begin(want):
    """On its own, because the page may need longer than the throw."""
    p = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve())],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        text=True,
    )
    p.stdin.write(json.dumps(want))
    p.stdin.close()


if __name__ == "__main__":
    follow(json.load(sys.stdin))
