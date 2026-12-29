"""A call from the phone goes on here, completely: the laptop finds the same person on the app's own website, the phone hangs up, and the laptop calls them back at once.
No app lets another take a running call away, so it is a new call. The phone only hangs up when everything here is ready, and nobody but that very person is ever called."""
import json, os, socket, subprocess, time
from pathlib import Path
import own, pick

SITES = {"com.whatsapp": "whatsapp", "com.whatsapp.w4b": "whatsapp", "org.telegram.messenger": "telegram", "org.telegram.messenger.web": "telegram", "com.instagram.android": "instagram"}
NAMES = {"whatsapp": "WhatsApp", "telegram": "Telegram", "instagram": "Instagram"}
WHY = {"signin": "Sign in to {app} in Chrome on this laptop once, then throw the call again. It goes on at {{phone}}.",
       "several": "There are several chats with this name in {app}, so nobody was called. The call goes on at {{phone}}.",
       "nobody": "{app} on this laptop has no chat with exactly this name, so nobody was called. The call goes on at {{phone}}.",
       "nobutton": "{app} shows no call button here for this person. The call goes on at {{phone}}.",
       "slow": "{app} didn't open in time here. The call goes on at {{phone}}."}


def ask(**m):
    """One question to the add-on "Athena calls". None when it isn't there."""
    for s in pick.RUN.glob("calls-*.sock"):
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(5); c.connect(str(s)); c.sendall(json.dumps(m).encode()); a = json.loads(c.recv(65536) or b"{}")
                if isinstance(a, dict) and a.get("ok"): return a
        except (OSError, ValueError): pass


def step(wait, **m):
    """Starts something there and waits for how it ended."""
    if not ask(**m): return None
    end = time.time() + wait
    while time.time() < end:
        a = ask(do="how")
        if a and a.get("step") != "busy": return a.get("step")
        time.sleep(.15)
    return "slow"


def move(w, hang_up, camera=lambda: None):
    """w: what the phone said. hang_up(): the phone ends its call, True when it did. camera(): makes the webcam free for the browser. Returns (it goes on here, what to say)."""
    site = SITES.get(w.get("app")); say = lambda text: own.words(text.format(app=NAMES[site]))
    if not site: return False, own.words("Only calls in WhatsApp, Telegram and Instagram can move. This one goes on at {phone}.")
    if w.get("group"): return False, say("A group call can't be called again from here. Open {app} on the laptop and join it there.")
    if not w.get("caller"): return False, own.words("{phone} didn't say who is on the call, so it stays there. Go back into the call and throw it again.")
    who = {"site": site, "name": w["caller"], "video": bool(w.get("video"))}
    how = step(45, do="ready", **who)
    if how is None: return False, own.words("Chrome needs the add-on \"Athena calls\" for this, see the README. The call goes on at {phone}.")
    if how != "ready": return False, say(WHY.get(how, WHY["slow"]))
    if who["video"]: camera()
    if not hang_up(): return False, own.words("{phone} couldn't end the call there, so it goes on at {phone}.")
    time.sleep(1)   # the app's own service has to notice that you are free again
    for _ in range(2):
        how = step(12, do="call", **who)
        if how == "called": return True, ""
        if step(12, do="ready", **who) != "ready": break
    return True, say("The call ended on {{phone}}, but {app} here didn't start the new one. Its chat is open: press the call button there.")


def webcam():
    """The second phone as the webcam of the browser, until the browser stops using it."""
    here = Path(__file__).resolve().parent
    if own.CAMERA or not os.path.exists("/dev/video10"): return
    if subprocess.run(["systemctl", "--user", "-q", "is-active", "redmi-cam"]).returncode == 0: return
    subprocess.run(["sh", str(here / "redmi-cam.sh")], timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.Popen(["systemd-run", "--user", "-q", "--collect", "sh", "-c", 'n=0; sleep 40; while [ $n -lt 3 ]; do sleep 5; if fuser /dev/video10 2>/dev/null | tr " " "\\n" | grep -v "^$" | while read p; do grep -q scrcpy /proc/$p/comm || echo x; done | grep -q x; then n=0; else n=$((n+1)); fi; done; systemctl --user stop redmi-cam'],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
