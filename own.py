"""This laptop's own devices. They live in ~/.config/grab-throw/config.json, never in the code:
{"phone": "KDE Connect id of the phone", "camera": "/dev/video0", "camera_ip": "...", "camera_mac": "...", "home": "192.168.1.", "scrcpy": "/usr/bin/scrcpy"}
"camera" is an ordinary webcam. Leave it out to use a second Android phone as the camera; only that needs camera_ip, camera_mac and scrcpy."""
import json
from pathlib import Path
try: _all = json.loads((Path.home() / ".config/grab-throw/config.json").read_text())
except (OSError, ValueError): _all = {}
PHONE, CAMERA_IP, CAMERA_MAC, HOME = (_all.get(k, "") for k in ("phone", "camera_ip", "camera_mac", "home"))
CAMERA = _all.get("camera", "")
SCRCPY = Path(_all.get("scrcpy") or "/usr/bin/scrcpy").expanduser()
