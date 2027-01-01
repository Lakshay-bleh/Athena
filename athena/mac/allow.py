"""What macOS lets Athena do. Each is asked for on the first page, never in the middle of a
throw."""

import ctypes
import errno
import json
import socket
import struct
import subprocess
import sys

NAMES = {
    "access": "Accessibility",
    "screen": "Screen Recording",
    "camera": "Camera",
    "scripts": "Browser and Finder",
    "network": "Local Network",
}
PANES = {
    "access": "Privacy_Accessibility",
    "screen": "Privacy_ScreenCapture",
    "camera": "Privacy_Camera",
    "scripts": "Privacy_Automation",
    "network": "Privacy_LocalNetwork",
}
FINDER = "com.apple.finder"


def access():
    from ApplicationServices import AXIsProcessTrusted

    return bool(AXIsProcessTrusted())


def screen():
    from Quartz import CGPreflightScreenCaptureAccess

    return bool(CGPreflightScreenCaptureAccess())


def camera():
    from AVFoundation import AVCaptureDevice, AVMediaTypeVideo

    return AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo) == 3


class AEDesc(ctypes.Structure):
    _pack_ = 2  # as in Apple's AEDataModel.h
    _fields_ = [("kind", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def may_ask(app, ask=False):
    """Whether Athena may ask this app something: True, False, or None when it can't be told,
    because the app doesn't run. ask: the Mac may show its question."""
    ae = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
    d, name = AEDesc(), app.encode()
    ae.AECreateDesc.argtypes = [
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.c_long,
        ctypes.POINTER(AEDesc),
    ]
    if ae.AECreateDesc(code("bund"), name, len(name), ctypes.byref(d)):
        return None
    try:
        f = ae.AEDeterminePermissionToAutomateTarget
        f.argtypes, f.restype = (
            [ctypes.POINTER(AEDesc), ctypes.c_uint32, ctypes.c_uint32, ctypes.c_ubyte],
            ctypes.c_int32,
        )
        return {0: True, -1743: False, -1744: False}.get(
            f(ctypes.byref(d), code("****"), code("****"), ask)
        )
    finally:
        ae.AEDisposeDesc(ctypes.byref(d))


def code(four):
    return struct.unpack(">I", four.encode())[0]


def asked():
    """The apps that have to answer: the Finder and the browser that opens your links."""
    from athena.mac import browser

    b = browser.standard()
    return [FINDER] + ([b] if b in browser.ASKED else [])


def scripts():
    return not any(may_ask(a) is False for a in asked())


def network():
    """macOS 15 and later keep a program from the devices on the Wi-Fi until you allow it. It
    doesn't say so, but then nothing can be sent there."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 9))  # is there any network at all?
    except OSError:
        return True
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
            s.sendto(
                struct.pack(">6H", 0, 0, 1, 0, 0, 0)
                + b"\x07_athena\x04_tcp\x05local\0"
                + struct.pack(">HH", 12, 0x8001),
                ("224.0.0.251", 5353),
            )
        return True
    except OSError as e:
        return e.errno != errno.EHOSTUNREACH


ALL = {"access": access, "screen": screen, "camera": camera, "scripts": scripts, "network": network}


def missing():
    out = []
    for key, f in ALL.items():
        try:
            good = f()
        except Exception as e:
            print("not told", key, repr(e), file=sys.stderr, flush=True)
            good = True  # what can't be looked at isn't asked for
        if not good:
            out.append(key)
    return out


def ask_for(key):
    """The Mac shows its own question the first time; after that only its settings help, so they are
    opened too."""
    if key == "access":
        from ApplicationServices import AXIsProcessTrustedWithOptions

        AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
    elif key == "screen":
        from Quartz import CGRequestScreenCaptureAccess

        CGRequestScreenCaptureAccess()
    elif key == "camera":
        from AVFoundation import AVCaptureDevice, AVMediaTypeVideo

        if AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo) == 0:
            import threading

            done = threading.Event()
            AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                AVMediaTypeVideo, lambda good: done.set()
            )
            done.wait(60)
            return
    elif key == "scripts":
        said = [may_ask(a, True) for a in asked()]
        if False not in said:
            return
    settings(key)


def settings(key):
    subprocess.run(
        ["/usr/bin/open", f"x-apple.systempreferences:com.apple.preference.security?{PANES[key]}"]
    )


def main():
    print(json.dumps(missing()), flush=True)
