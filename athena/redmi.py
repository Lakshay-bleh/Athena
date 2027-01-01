"""Keeps the Redmi usable without touching it: wakes its screen and repairs the Wi-Fi link."""

import asyncio, re, subprocess, sys
from pathlib import Path
from athena import own

# the router may give the Redmi a new address
SEEN, MAC = (
    Path.home() / ".cache/grab-throw/redmi-ip",
    own.CAMERA_MAC,
)
IP = SEEN.read_text().strip() if SEEN.exists() else own.CAMERA_IP
REDMI = f"{IP}:5555"
# Opening the camera while the screen sleeps jams it for half a minute, so the screen comes first,
# always.
# (Xiaomi refuses key presses from the laptop, so the Wake app turns the screen on.)
SCREEN_ON = (
    "s=$(dumpsys power | grep -c mWakefulness=Awake); am start -n in.grabthrow.wake/.Wake --ei secs %d; [ $s = 0 ] || exit 0; "
    "for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do dumpsys power | grep -q mWakefulness=Awake && { sleep 0.3; exit 0; }; sleep 0.1; done; echo Error: asleep"
)


def adb(*a, t=4):
    try:
        r = subprocess.run(["adb", *a], capture_output=True, text=True, timeout=t)
        return r.returncode == 0, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return False, "timeout"


def wake(secs=15, t=5):
    ok, out = adb("-s", REDMI, "shell", SCREEN_ON % int(secs), t=t)
    return ok and "Error" not in out


def unstick():
    """Closes Xiaomi's own Camera app, which can leave the camera open but without a picture."""
    adb("-s", REDMI, "shell", "am force-stop com.android.camera")


async def open_ports(host=None, ports=range(30000, 50000)):
    """Wireless debugging picks a random port; look for it on the Redmi itself when discovery finds nothing."""
    host = host or IP
    gate, hits = asyncio.Semaphore(700), []

    async def one(p):
        async with gate:
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection(host, p), 0.5)
                hits.append(p)
                w.close()
            except (OSError, asyncio.TimeoutError):
                pass

    await asyncio.gather(*(one(p) for p in ports))
    return hits


def relink():
    """Reconnects a dropped link. After a Redmi restart it uses the phone's Wireless debugging, if
    that is on."""
    adb("disconnect", REDMI)
    adb("connect", REDMI)
    if adb("-s", REDMI, "shell", "true", t=3)[0]:
        return True
    found = re.findall(
        r"_adb-tls-connect\._tcp\.?\s+(" + re.escape(IP) + r":\d+)", adb("mdns", "services")[1]
    )
    for addr in found or (f"{IP}:{p}" for p in asyncio.run(open_ports())):
        adb("connect", addr)
        if adb("-s", addr, "tcpip", "5555")[0]:
            subprocess.run(["sleep", "2"])
            adb("connect", REDMI)
            adb("disconnect", addr)
            return adb("-s", REDMI, "shell", "true")[0]
    return False


if __name__ == "__main__":
    s = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    sys.exit(0 if wake(s) or (relink() and wake(s)) else 1)
