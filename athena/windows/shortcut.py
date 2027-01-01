"""The shortcut's name and what Windows calls it. Win+G belongs to the Xbox Game Bar, so here it is
Ctrl+Alt+G until you choose another."""

MODS = {"Alt": 1, "Ctrl": 2, "Shift": 4, "Win": 8}
FIRST = "Ctrl+Alt+G"
NAMED = {
    "Space": 0x20,
    "Home": 0x24,
    "End": 0x23,
    "Insert": 0x2D,
    "PageUp": 0x21,
    "PageDown": 0x22,
    "Pause": 0x13,
    "Left": 0x25,
    "Up": 0x26,
    "Right": 0x27,
    "Down": 0x28,
}


def read(text):
    """(what is held, which key), or None when it is no shortcut."""
    *held, key = [p.strip() for p in (text or "").split("+")]
    if any(h.capitalize() not in MODS for h in held):
        return None
    held = {h.capitalize() for h in held}
    code = (
        ord(key.upper())
        if len(key) == 1 and key.isascii() and key.isalnum()
        else 0x6F + int(key[1:])
        if key[:1] in "Ff" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24
        else NAMED.get(key)
    )
    if not code or not held and code < 0x70 or held == {"Shift"} and code < 0x70:
        return None  # a bare letter would be gone everywhere
    return sum(MODS[h] for h in held), code


def held(event=None):
    from athena.windows import win

    return [
        n
        for n, codes in (
            ("Win", (0x5B, 0x5C)),
            ("Ctrl", (0x11,)),
            ("Alt", (0x12,)),
            ("Shift", (0x10,)),
        )
        if win.held(*codes)
    ]


def name(event):
    """The key of a key press in a window."""
    return chr(event.keycode) if 0x30 <= event.keycode <= 0x5A else event.keysym.capitalize()


def word(text):
    """The same shortcut, always written the same way."""
    *held, key = [p.strip() for p in text.split("+")]
    held = {h.capitalize() for h in held}
    return "+".join(
        [m for m in ("Win", "Ctrl", "Alt", "Shift") if m in held]
        + [key.upper() if len(key) < 4 else key]
    )
