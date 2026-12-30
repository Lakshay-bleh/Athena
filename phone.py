"""Sends files to the S26 through KDE Connect and makes sure the phone really takes them."""
import re, subprocess, sys, time
from pathlib import Path
import own

NAME, PORTS = "org.kde.kdeconnect", range(1739, 1765)   # the phone fetches files from the laptop on these ports

def ports():
    """(waiting for the phone, phone is fetching) on the file ports."""
    wait, busy = set(), set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        for line in Path(f).read_text().splitlines()[1:]:
            p = line.split(); port = int(p[1].rsplit(":", 1)[1], 16)
            if port in PORTS and p[3] in ("0A", "01"): (wait if p[3] == "0A" else busy).add(port)  # listening, connected; closed ones don't count
    return wait, busy

def reachable(device):
    r = subprocess.run(["kdeconnect-cli", "-a", "--id-only"], capture_output=True, text=True, timeout=5)
    return device in r.stdout.split()

def restart(device):
    """A jammed link never sends again until it is started afresh."""
    subprocess.run(["pkill", "-x", "kdeconnectd"]); end = time.time() + 15
    while subprocess.run(["pgrep", "-x", "kdeconnectd"], capture_output=True).returncode == 0:
        if time.time() > end - 12: subprocess.run(["pkill", "-9", "-x", "kdeconnectd"])
        time.sleep(0.05)
    while time.time() < end:  # asking for the devices starts it again
        try:
            if reachable(device): return True
        except subprocess.TimeoutExpired: pass
        time.sleep(0.2)
    return False

def share(device, files):
    urls = "[" + ", ".join("'" + Path(f).absolute().as_uri().replace("'", "%27") + "'" for f in files) + "]"
    try: return subprocess.run(["gdbus", "call", "--session", "--timeout", "4", "--dest", NAME, "--object-path", f"/modules/kdeconnect/devices/{device}/share",
                                "--method", f"{NAME}.device.share.shareUrls", urls], capture_output=True, timeout=6).returncode == 0
    except subprocess.TimeoutExpired: return False

def taken(old, patience=6):
    """True once the phone has started fetching, or already has everything."""
    end, seen, start = time.time() + patience, False, time.time()
    while time.time() < end:
        wait, busy = ports(); new = wait - old
        if busy: return True
        if new: seen = True
        elif seen or time.time() - start > 1: return True
        time.sleep(0.01)
    return False

def send(device, files):
    for again in (False, True):
        wait, busy = ports()
        if again or (wait and not busy):  # left over from a transfer that never happened
            print("phone link restarted", flush=True)
            if not restart(device): return False
            wait = ports()[0]
        if share(device, files) and taken(wait): return True
    return False

def progress():
    """{phone port: (bytes the phone confirmed, still open)} for transfers going on now."""
    out = subprocess.run(["ss", "-tniH", "sport >= 1739 and sport <= 1764"], capture_output=True, text=True).stdout
    return {m[2]: (int(m[3]), m[1] == "ESTAB") for m in re.finditer(r"^(ESTAB|FIN-WAIT-1|LAST-ACK|CLOSING)\s.*?:17\d\d\s+\S+:(\d+)[^\n]*\n[^\n]*?bytes_acked:(\d+)", out, re.M)}

def cut_off(size=0, quiet=4, gap=1.5):
    """Waits for the transfer to end. None if all went well, else how many files had begun when the phone stopped answering."""
    got, moved, order, idle = {}, {}, [], time.time()
    while time.time() - idle < gap:
        live, t = progress(), time.time()
        live = {port: n for port, (n, is_open) in live.items() if is_open or port in got}  # a closing one we never saw open is an old try
        for port, n in live.items():
            if port not in got: order.append(port)
            if got.get(port) != n: got[port], moved[port] = n, t
        if live: idle = t
        if order and t - moved[order[-1]] > quiet + 4: return len(order)       # silent too long: don't wait for the phone to give up
        if order and order[-1] not in live and got.get("last") != order[-1]:   # it just ended: after a silence means it failed
            if t - moved[order[-1]] > quiet: return len(order)
            got["last"] = order[-1]
        time.sleep(0.03)
    got.pop("last", None); done = sum(got.values())
    print("phone confirmed", done, "of", size, flush=True)
    return max(1, len(order)) if size > 5_000_000 and done < size * 0.8 else None  # small files can finish between two looks

def address():
    """The phone's address, or None. KDE Connect knows it as a rule; else it is looked for."""
    import where
    return where.phone(link())

def link():
    """Where KDE Connect has a line open to it."""
    out = subprocess.run(["ss", "-tnpH"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+\.\d+\.\d+\.\d+)\]?:\d+\s+users:\(\(\"kdeconnectd", out)
    return m and m[1]

def awake(ip, patience=40):
    """Waits until the phone answers three times in a row."""
    end = time.time() + patience
    while time.time() < end:
        if subprocess.run(["ping", "-c3", "-i0.2", "-W1", ip], capture_output=True, text=True).stdout.count("bytes from") == 3: return True
        time.sleep(0.5)
    return False

def follow(device, files, tries=4):
    """Stays with a transfer; when the phone's Wi-Fi drops out, waits for it and sends the rest again."""
    ip, sending = address(), True
    for n in range(1, tries + 1):
        begun = cut_off(sum(Path(f).stat().st_size for f in files)) if sending else 1
        if begun is None: print("arrived, try", n, flush=True); return True
        print("cut off, try", n, flush=True)
        if n == tries: break
        files = files[min(begun, len(files)) - 1:]
        if ip: print("phone back:", awake(ip), flush=True)
        sending = restart(device) and send(device, files)
    return False

if __name__ == "__main__":  # phone.py DEVICE FILE...
    if not follow(sys.argv[1], sys.argv[2:]):
        subprocess.run(["notify-send", "-e", "-a", "Athena", "Athena", own.words("{phone}'s Wi-Fi kept cutting out, so the file didn't arrive. Move closer to the router and throw again.")])
