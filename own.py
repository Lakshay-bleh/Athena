"""This laptop's own devices. They live in ~/.config/grab-throw/config.json, never in the code:
{"phone": "KDE Connect id of the phone", "camera_ip": "...", "camera_mac": "...", "home": "192.168.1.", "scrcpy": "/usr/bin/scrcpy"}"""
import json
from pathlib import Path
try: _all = json.loads((Path.home() / ".config/grab-throw/config.json").read_text())
except (OSError, ValueError): _all = {}
PHONE, CAMERA_IP, CAMERA_MAC, HOME = (_all.get(k, "") for k in ("phone", "camera_ip", "camera_mac", "home"))
SCRCPY = Path(_all.get("scrcpy") or "/usr/bin/scrcpy").expanduser()
