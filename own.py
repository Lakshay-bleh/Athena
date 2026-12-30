"""This laptop's own devices. They live in ~/.config/grab-throw/config.json, never in the code:
{"camera": "/dev/video0", "camera_ip": "...", "camera_mac": "...", "home": "192.168.1.", "scrcpy": "/usr/bin/scrcpy"}
"camera" is an ordinary webcam. Leave it out to use a second Android phone as the camera; only that needs camera_ip, camera_mac and scrcpy.
"sounds": false shows a small sign on the screen instead of the beeps. "grab": "pinch" grabs with thumb and finger instead of a fist.
"phone" is only from the time before the code on the screen, see old_way.py; new ones have none.
"light": false never turns on a flash or a bright screen in a dark room.
"same_hand": false lets any hand put it down. "ask_me": true asks for your fingerprint on the phone, or Enter on the laptop, each time. "mirrored": true for a webcam that shows you as a mirror does.
"phone_mouse": true lets the phone be the touchpad and keyboard here. "commands": {"name": "shell line"} is what the phone may start; both are empty until you say so.
"updates": false never asks GitHub whether there is a newer Athena.
"reader": the Ollama model on this laptop that reads handwriting, such as "qwen3.5:4b". Left out, one that can read pictures is found by itself."""
import json, os, re
from pathlib import Path
def _read():
    try: return json.loads(Path(os.environ.get("ATHENA_CONFIG") or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "grab-throw/config.json").read_text())
    except (OSError, ValueError): return {}
_all = _read()
def fresh(k): return _read().get(k) or ""   # as it stands now, for a program that waits while it is being set up
PHONE, CAMERA_IP, CAMERA_MAC, HOME = (_all.get(k, "") for k in ("phone", "camera_ip", "camera_mac", "home"))
CAMERA = _all.get("camera", "")
PINCH = _all.get("grab") == "pinch"   # thumb and finger together grab, apart lets go; for hands that can't make a fist
SOUNDS = _all.get("sounds", True) is not False   # false: a sign on the screen instead
WHOSE = _all.get("same_hand", True) is not False   # only the hand that grabbed puts it down, or the one it was given to with a fist bump
SURE = _all.get("ask_me") is True   # asks each time before something lands on the other device: the phone's own lock there, Enter here
MIRRORED = _all.get("mirrored") is True   # this webcam already turns its picture round like a mirror, so left and right hands are swapped
def _hand():
    try: h = json.loads(MY_HAND.read_text()); up, down = float(h["up"]), float(h["down"]); return (up, down) if .9 <= down <= up <= 1.6 else (1.15, 1.15)
    except (OSError, ValueError, KeyError, TypeError): return 1.15, 1.15
MY_HAND = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "grab-throw/my-hand.json"   # what teach.py found out about your hand: two numbers
UP, DOWN = _hand()   # a finger this far out is open; one no further out than this is closed. See classify in throw.py
LIGHT = _all.get("light", True) is not False   # in a dark room the camera phone's flash and the other phone's screen light the hand
READER = _all.get("reader", "")   # the Ollama model that reads handwriting; found by itself when left out
SCRCPY = Path(_all.get("scrcpy") or "/usr/bin/scrcpy").expanduser()
NAMES = {"phone": _all.get("phone_name") or "your phone", "camera": _all.get("camera_name") or ("the webcam" if CAMERA else "the camera phone")}

def words(text, **more):
    """Puts the devices' own names, and whatever else belongs there, into a message: "{phone} is locked." """
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"(?<=[.!?] )", text.format(**NAMES, **more)))
