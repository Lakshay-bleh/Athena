"""The browsers of the Mac: which one is yours, what is open in front, and a new window in it."""

import subprocess

CHROMIUM = {
    "com.google.Chrome": "google-chrome",
    "com.google.Chrome.beta": "google-chrome-beta",
    "org.chromium.Chromium": "chromium",
    "com.microsoft.edgemac": "msedge",
    "com.brave.Browser": "brave",
    "com.vivaldi.Vivaldi": "vivaldi",
    "com.operasoftware.Opera": "opera",
    "company.thebrowser.Browser": "arc",
}
SAFARI = {"com.apple.Safari": "safari", "com.apple.SafariTechnologyPreview": "safari"}
FOX = {
    "org.mozilla.firefox": "firefox",
    "org.mozilla.firefoxdeveloperedition": "firefox",
    "app.zen-browser.zen": "zen",
}
CLASS = {**CHROMIUM, **SAFARI, **FOX}
ASKED = {**CHROMIUM, **SAFARI}  # these answer to scripts

# The name of the app is put in by us, from the list above, because a script has to know it when it
# is read. What a page says is only ever an argument.
FRONT = {
    "chromium": """on run a
tell application id "%s"
if (count of windows) is 0 then return ""
set w to window 1
set t to active tab of w
return (URL of t) & linefeed & (title of t) & linefeed & (mode of w)
end tell
end run""",
    "safari": """on run a
tell application id "%s"
if (count of windows) is 0 then return ""
set t to current tab of window 1
return (URL of t) & linefeed & (name of t) & linefeed & ""
end tell
end run""",
}
NEW_SAFARI = """on run a
tell application id "%s"
activate
make new document with properties {URL:item 1 of a}
end tell
end run"""


def script(text, *args, wait=2.0):
    """What a small script answers, or None. A script that waits for a question of the Mac is
    ended."""
    try:
        r = subprocess.run(
            ["/usr/bin/osascript", "-e", text, *args], capture_output=True, text=True, timeout=wait
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        print("script", r.stderr.strip()[-120:], flush=True)
        return None
    return r.stdout.rstrip("\n")


def front(app):
    """{url, title, private} of the page in front, asked from the browser itself."""
    if app not in ASKED:
        return {}
    said = script(FRONT["safari" if app in SAFARI else "chromium"] % app)
    if not said:
        return {}
    url, title, mode = (said.split("\n") + ["", "", ""])[:3]
    return {
        "url": url if url != "missing value" else "",
        "title": title,
        "private": mode == "incognito",
    }


def standard():
    """The browser that opens your links, by the name the Mac knows it by."""
    from AppKit import NSBundle, NSURL, NSWorkspace

    at = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(
        NSURL.URLWithString_("https://example.com")
    )
    b = at and NSBundle.bundleWithURL_(at)
    return str(b.bundleIdentifier() or "") if b else ""


def window(url, app=False, which=None):
    """The command for a new window, so nothing that is open already changes. app: without tabs and
    address bar, where the browser can."""
    b = standard() if which is None else which
    if b in CHROMIUM and b != "company.thebrowser.Browser":
        return [
            "/usr/bin/open",
            "-n",
            "-b",
            b,
            "--args",
            *([f"--app={url}"] if app else ["--new-window", url]),
        ]
    if b in SAFARI:
        return ["/usr/bin/osascript", "-e", NEW_SAFARI % b, url]
    if b in FOX:
        return ["/usr/bin/open", "-n", "-b", b, "--args", "--new-window", url]
    return ["xdg-open", url]
