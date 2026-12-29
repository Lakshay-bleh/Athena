"""What Athena writes down in Windows: which program the browser's add-on may talk to, and whether it starts when you log in. Only for you, never for the whole computer."""
import json
import os
import sys
import winreg

from windows import commands, fit

HOST = "in.grabthrow.host"
ADDON = "gijkipkbeieijmnijkgiompmekbjgidg"
BROWSERS = (r"Software\Google\Chrome", r"Software\Microsoft\Edge", r"Software\Chromium", r"Software\BraveSoftware\Brave-Browser", r"Software\Vivaldi")
START = r"Software\Microsoft\Windows\CurrentVersion\Run"


def from_store():
    """An app from the Store has a package; then Windows itself keeps the list of what starts."""
    import ctypes
    n = ctypes.c_uint32()
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) == 122


def browsers():
    """Lets the add-on in Chrome, Edge and the like find Athena."""
    note = fit.SETTINGS / f"{HOST}.json"
    note.parent.mkdir(parents=True, exist_ok=True)
    path = sys.executable
    if not commands.FROZEN:   # run from its folder: a small file that starts it
        path = str(fit.SETTINGS / "athena-host.bat")
        words = " ".join(f'"{a}"' for a in commands.athena("host"))
        with open(path, "w") as f: f.write(f"@{words}\n")
    note.write_text(json.dumps({"name": HOST, "description": "Athena", "path": path, "type": "stdio", "allowed_origins": [f"chrome-extension://{ADDON}/"]}))
    for b in BROWSERS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{b}\NativeMessagingHosts\{HOST}") as k: winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(note))


def starts():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, START) as k: return bool(winreg.QueryValueEx(k, "Athena")[0])
    except OSError: return False


def start(on):
    """Your choice in the settings; off until you want it."""
    if from_store(): os.startfile("ms-settings:startupapps"); return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, START) as k:
        if on: winreg.SetValueEx(k, "Athena", 0, winreg.REG_SZ, " ".join(f'"{a}"' for a in commands.athena("quiet")))
        else:
            try: winreg.DeleteValue(k, "Athena")
            except FileNotFoundError: pass


def settings(): return json.loads(fit.Path(os.environ["ATHENA_CONFIG"]).read_text()) if os.path.exists(os.environ["ATHENA_CONFIG"]) else {}


def change(**new):
    s = {**settings(), **new}
    f = fit.Path(os.environ["ATHENA_CONFIG"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({k: v for k, v in s.items() if v is not None}, indent=1))


def remove():
    """Takes back everything above. The zip has no uninstaller, so the tray does it."""
    start(False) if not from_store() else None
    for b in BROWSERS:
        try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{b}\NativeMessagingHosts\{HOST}")
        except OSError: pass
