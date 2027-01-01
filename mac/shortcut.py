"""The shortcut's name and what the Mac calls it."""

MODS = {"Cmd": 0x100, "Shift": 0x200, "Option": 0x800, "Ctrl": 0x1000}
OTHER = {"Command": "Cmd", "Alt": "Option", "Control": "Ctrl", "Win": "Cmd"}
FIRST = "Ctrl+Option+G"
KEYS = {
    **dict(zip("ASDFHGZXCV", range(10))),
    **dict(zip("BQWERYT", range(11, 18))),
    "1": 18,
    "2": 19,
    "3": 20,
    "4": 21,
    "6": 22,
    "5": 23,
    "9": 25,
    "7": 26,
    "8": 28,
    "0": 29,
    "O": 31,
    "U": 32,
    "I": 34,
    "P": 35,
    "L": 37,
    "J": 38,
    "K": 40,
    "N": 45,
    "M": 46,
    "Space": 49,
    "F1": 122,
    "F2": 120,
    "F3": 99,
    "F4": 118,
    "F5": 96,
    "F6": 97,
    "F7": 98,
    "F8": 100,
    "F9": 101,
    "F10": 109,
    "F11": 103,
    "F12": 111,
    "F13": 105,
    "F14": 107,
    "F15": 113,
    "F16": 106,
    "F17": 64,
    "F18": 79,
    "F19": 80,
    "Home": 115,
    "End": 119,
    "PageUp": 116,
    "PageDown": 121,
    "Left": 123,
    "Right": 124,
    "Down": 125,
    "Up": 126,
}


def parts(text):
    *held, key = [p.strip() for p in (text or "").split("+")]
    key = key.upper() if len(key) == 1 or key[:1] in "fF" and key[1:].isdigit() else key
    return {OTHER.get(h.capitalize(), h.capitalize()) for h in held}, key


def read(text):
    """(what is held, which key), or None when it is no shortcut."""
    held, key = parts(text)
    if held - set(MODS) or key not in KEYS:
        return None
    plain = not (key[0] == "F" and key[1:])
    if plain and held <= {"Shift"} or plain and held == {"Option"}:
        return None  # that would be a letter gone everywhere
    return sum(MODS[h] for h in held), KEYS[key]


def word(text):
    """The same shortcut, always written the same way."""
    held, key = parts(text)
    return "+".join([m for m in ("Ctrl", "Option", "Shift", "Cmd") if m in held] + [key])


def held(event=None):
    """Tk says it in the event itself."""
    return [
        n
        for n, bit in (("Ctrl", 4), ("Option", 16), ("Shift", 1), ("Cmd", 8))
        if event is not None and event.state & bit
    ]


def name(event):
    """The key itself, because with Option held it writes another letter."""
    try:
        from Quartz import CGEventSourceKeyState

        down = [n for n, code in KEYS.items() if CGEventSourceKeyState(1, code)]
        if len(down) == 1:
            return down[0]
    except ImportError:
        pass
    k = event.keysym
    return {"space": "Space", "Prior": "PageUp", "Next": "PageDown"}.get(
        k, k.upper() if len(k) == 1 else k
    )
