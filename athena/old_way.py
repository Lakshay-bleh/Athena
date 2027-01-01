"""The way things went before Athena had a line of its own for them: through KDE Connect. Only for a
phone whose Athena is older than that and doesn't say "post" when it is asked.
Everything about it is in this file and nothing else mentions it. When no such app is around any
more, delete it with its few callers (they all begin with old_way)."""

import re, shutil, subprocess, sys, time
from pathlib import Path
from athena import HERE, own


def may():
    """Only when it was chosen once, is still there, and the app on the phone never said that it can
    do without."""
    from athena import door

    if "unittest" in sys.argv[0] or Path(sys.argv[0]).name.startswith("test_"):
        return False  # a test must never reach the real phone
    return bool(
        own.PHONE and not (door.note() or {}).get("post") and shutil.which("kdeconnect-cli")
    )


def ping(text):
    """Calls the phone for a throw, when its own line sleeps."""
    if may():
        subprocess.run(
            ["kdeconnect-cli", "-d", own.PHONE, "--ping-msg", text], capture_output=True, timeout=8
        )


def deliver(kind, value):
    """True once the phone has begun to take it."""
    if not may():
        return False
    if kind == "files":
        if not send(own.PHONE, value):
            return False
        subprocess.Popen(
            ["/usr/bin/python3", str(HERE), "old_way.py", own.PHONE, *value],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    return (
        subprocess.run(
            [
                "kdeconnect-cli",
                "-d",
                own.PHONE,
                {"link": "--share", "text": "--share-text"}[kind],
                value,
            ],
            capture_output=True,
            timeout=10,
        ).returncode
        == 0
    )


def linked():
    """For the list on such a phone, which asks for it."""
    try:
        return (
            may()
            and own.PHONE
            in subprocess.run(
                ["kdeconnect-cli", "-l", "--id-only"], capture_output=True, text=True, timeout=5
            ).stdout.split()
        )
    except subprocess.TimeoutExpired:
        return False


# the phone fetches files from the laptop on these ports
NAME, PORTS = (
    "org.kde.kdeconnect",
    range(1739, 1765),
)


def ports():
    """(waiting for the phone, phone is fetching) on the file ports."""
    wait, busy = set(), set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        for line in Path(f).read_text().splitlines()[1:]:
            p = line.split()
            port = int(p[1].rsplit(":", 1)[1], 16)
            if port in PORTS and p[3] in ("0A", "01"):
                # listening, connected; closed ones don't count
                (wait if p[3] == "0A" else busy).add(port)
    return wait, busy


def share(device, files):
    urls = (
        "["
        + ", ".join("'" + Path(f).absolute().as_uri().replace("'", "%27") + "'" for f in files)
        + "]"
    )
    try:
        return (
            subprocess.run(
                [
                    "gdbus",
                    "call",
                    "--session",
                    "--timeout",
                    "4",
                    "--dest",
                    NAME,
                    "--object-path",
                    f"/modules/kdeconnect/devices/{device}/share",
                    "--method",
                    f"{NAME}.device.share.shareUrls",
                    urls,
                ],
                capture_output=True,
                timeout=6,
            ).returncode
            == 0
        )
    except subprocess.TimeoutExpired:
        return False


def taken(old, patience=6):
    """True once the phone has started fetching, or already has everything."""
    end, seen, start = time.time() + patience, False, time.time()
    while time.time() < end:
        wait, busy = ports()
        new = wait - old
        if busy:
            return True
        if new:
            seen = True
        elif seen or time.time() - start > 1:
            return True
        time.sleep(0.01)
    return False


def send(device, files):
    """KDE Connect belongs to its person and is never started afresh from here. When its link is
    jammed this says no."""
    return any(share(device, files) and taken(ports()[0]) for _ in range(2))


def progress():
    """{phone port: (bytes the phone confirmed, still open)} for transfers going on now."""
    out = subprocess.run(
        ["ss", "-tniH", "sport >= 1739 and sport <= 1764"], capture_output=True, text=True
    ).stdout
    return {
        m[2]: (int(m[3]), m[1] == "ESTAB")
        for m in re.finditer(
            r"^(ESTAB|FIN-WAIT-1|LAST-ACK|CLOSING)\s.*?:17\d\d\s+\S+:(\d+)[^\n]*\n[^\n]*?bytes_acked:(\d+)",
            out,
            re.M,
        )
    }


def cut_off(size=0, quiet=4, gap=1.5):
    """Waits for the transfer to end. None if all went well, else how many files had begun when the
    phone stopped answering."""
    got, moved, order, idle = {}, {}, [], time.time()
    while time.time() - idle < gap:
        live, t = progress(), time.time()
        # a closing one we never saw open is an old try
        live = {port: n for port, (n, is_open) in live.items() if is_open or port in got}
        for port, n in live.items():
            if port not in got:
                order.append(port)
            if got.get(port) != n:
                got[port], moved[port] = n, t
        if live:
            idle = t
        if order and t - moved[order[-1]] > quiet + 4:
            return len(order)  # silent too long: don't wait for the phone to give up
        # it just ended: after a silence means it failed
        if order and order[-1] not in live and got.get("last") != order[-1]:
            if t - moved[order[-1]] > quiet:
                return len(order)
            got["last"] = order[-1]
        time.sleep(0.03)
    got.pop("last", None)
    done = sum(got.values())
    print("phone confirmed", done, "of", size, flush=True)
    # small files can finish between two looks
    return max(1, len(order)) if size > 5_000_000 and done < size * 0.8 else None


def link():
    """Where it has a line open to the phone."""
    if not may():
        return None
    out = subprocess.run(["ss", "-tnpH"], capture_output=True, text=True).stdout
    m = re.search(r"(\d+\.\d+\.\d+\.\d+)\]?:\d+\s+users:\(\(\"kdeconnectd", out)
    return m and m[1]


def awake(ip, patience=40):
    """Waits until the phone answers three times in a row."""
    end = time.time() + patience
    while time.time() < end:
        if (
            subprocess.run(
                ["ping", "-c3", "-i0.2", "-W1", ip], capture_output=True, text=True
            ).stdout.count("bytes from")
            == 3
        ):
            return True
        time.sleep(0.5)
    return False


def follow(device, files, tries=4):
    """Stays with a transfer; when the phone's Wi-Fi drops out, waits for it and sends the rest
    again."""
    ip, sending = link(), True
    for n in range(1, tries + 1):
        begun = cut_off(sum(Path(f).stat().st_size for f in files)) if sending else 1
        if begun is None:
            print("arrived, try", n, flush=True)
            return True
        print("cut off, try", n, flush=True)
        if n == tries:
            break
        files = files[min(begun, len(files)) - 1 :]
        if ip:
            print("phone back:", awake(ip), flush=True)
        sending = send(device, files)
    return False


if __name__ == "__main__":  # python3 athena old_way.py DEVICE FILE...
    if not follow(sys.argv[1], sys.argv[2:]):
        subprocess.run(
            [
                "notify-send",
                "-e",
                "-a",
                "Athena",
                "Athena",
                own.words(
                    "{phone}'s Wi-Fi kept cutting out, so the file didn't arrive. Move closer to the router and throw again."
                ),
            ]
        )
