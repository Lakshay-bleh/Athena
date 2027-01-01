"""Checks the app list, so a change can't break it. python check_apps.py          (no network)
python check_apps.py online [name ...]   also asks each search address and each Play Store page;
read the lines, sites block robots."""

import json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

LIST = Path(__file__).resolve().parent / "phone-app/app/src/main/assets/apps.json"
TYPES = {
    "name": str,
    "android": list,
    "sites": list,
    "laptop": list,
    "web": str,
    "open": str,
    "chat": str,
    "links": list,
    "window": list,
    "install": dict,
    "picture": bool,
    "store": bool,
    "local": bool,
    "find": str,
    "route": str,
    "private": bool,
    "stays": bool,
    "exact": bool,
    "books": bool,
    "hides": bool,
}
PACKAGE = r"[a-zA-Z]\w*(\.[a-zA-Z]\w*)+"
SITE = r"([a-z0-9-]+\.)+[a-z]{2,}(/[\w.:-]+)*"  # SharePoint marks the kind of a document with /:w:/


def check(apps):
    """Everything wrong with the list, one line each."""
    bad, names, ids, sites = [], set(), {}, []
    for a in apps:
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or not a["name"].strip():
            bad.append(f"no name: {a}")
            continue
        n = a["name"]
        say = lambda what: bad.append(f"{n}: {what}")
        if n in names:
            say("the name is there twice")
        names.add(n)
        for k, v in a.items():
            if k not in TYPES:
                say(f"unknown field {k}")
            elif not isinstance(v, TYPES[k]):
                say(f"{k} has the wrong kind of value")
        android = a.get("android") if isinstance(a.get("android"), list) else []
        if not android:
            say("no Android package")
        for p in android:
            if not isinstance(p, str) or not re.fullmatch(PACKAGE, p):
                say(f"not a package name: {p}")
                continue
            if android.count(p) > 1:
                say(f"{p} twice")
            elif p in ids and not a.get("laptop"):
                # an entry for a laptop app may list the phone's apps again
                say(f"{p} already belongs to {ids[p]}")
            ids.setdefault(p, n)
        for s in a.get("sites") or ():
            if not isinstance(s, str) or not re.fullmatch(SITE, s):
                say(f"a site is written without https:// or a slash at the end: {s}")
                continue
            for t, m in sites:  # the phone takes the first that fits
                if m != n and (
                    s == t
                    or s.partition("/")[0].endswith("." + t)
                    or "/" not in t
                    and s.startswith(t + "/")
                ):
                    say(f"{s} must come before {t} ({m})")
            sites.append((s, n))
        if isinstance(a.get("web"), str) and not re.fullmatch(r"https://\S+", a["web"]):
            say("web must be an https address")
        for k in ("find", "route"):
            v = a.get(k)
            if isinstance(v, str) and not (
                re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}/\S*", v) and v.count("%s") == 1
            ):
                say(f"{k} must be an https address with %s once")
        if a.get("private") and any(k in a for k in ("find", "route")):
            say("a private app has no search address")
        for l in a.get("links") or ():
            try:
                re.compile(l[0])
                assert len(l) == 2
            except (re.error, AssertionError, IndexError, TypeError):
                say(f"a link is [pattern, address]: {l}")
    return bad


def online(apps, only):
    from athena import bring

    def get(url):
        q = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Safari/537.36",
                "Accept": "text/html",
                "Accept-Language": "en",
            },
        )
        try:
            with urllib.request.urlopen(q, timeout=8) as r:
                return r.status, r.geturl()
        except urllib.error.HTTPError as e:
            return e.code, url
        except OSError as e:
            return "no answer", url

    for a in apps:
        if only and a["name"] not in only:
            continue
        asks = [bring.fill(a["find"], "blue shoes")] if "find" in a else []  # as Athena would ask
        if a.get("store", True):
            asks += [
                f"https://play.google.com/store/apps/details?id={p}&gl=IN" for p in a["android"]
            ]
        for url in asks:
            code, end = get(url)
            print(
                f"{a['name']}: {code} {url}" + (f" -> {end[:100]}" if end != url else ""),
                flush=True,
            )
            time.sleep(0.5)


def main(argv):
    apps = json.loads(LIST.read_text())
    bad = check(apps)
    for line in bad:
        print(line)
    if bad:
        return 1
    os.environ["ATHENA_APPS"] = "/nonexistent"
    from athena import bring  # only the public list is counted

    got = [bring.level(a["android"][0], a["name"], here=False) for a in apps]
    print(
        f"{len(apps)} apps, all well. On a laptop without any app: "
        + ", ".join(f"{k}: {got.count(k)}" for k in bring.LEVELS)
    )
    if argv[:1] == ["online"]:
        online(apps, set(argv[1:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
