"""This laptop's own devices. They live in ~/.config/grab-throw/config.json, never in the code. README.md lists the settings."""
import json, os, re
from pathlib import Path
try: _all = json.loads(Path(os.environ.get("ATHENA_CONFIG") or Path.home() / ".config/grab-throw/config.json").read_text())
except (OSError, ValueError): _all = {}
PHONE, CAMERA_IP, CAMERA_MAC, HOME = (_all.get(k, "") for k in ("phone", "camera_ip", "camera_mac", "home"))
SCRCPY = Path(_all.get("scrcpy") or "/usr/bin/scrcpy").expanduser()
_cam = str(_all.get("camera", "")).strip()
WEBCAM = "/dev/video" + _cam if _cam.isdigit() else _cam   # an ordinary webcam; empty means a second phone is the camera
CAMERA = WEBCAM or "/dev/video10"
NAMES = {"phone": _all.get("phone_name") or "your phone", "camera": _all.get("camera_name") or ("the webcam" if WEBCAM else "the camera phone")}

def words(text):
    """Puts the devices' own names into a message: "{phone} is locked." """
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"(?<=[.!?] )", text.format(**NAMES)))
