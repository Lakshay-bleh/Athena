"""Athena on desktops other than GNOME. There an add-on inside the desktop does this part
(shell-ext); here a small program beside it does the same.
It hears the shortcut, says what is in front, and draws the window in your hand. Throwing itself is
the same code everywhere.
x11.py: Cinnamon, XFCE, MATE, Plasma on X11 and others. kwin.py: Plasma 6. sway.py and hypr.py:
those two. card.py draws."""


def kwin_keys(short):
    """ "<Super>g" as "Meta+G"."""
    out = []
    for name, own in (
        ("<super>", "Meta"),
        ("<ctrl>", "Ctrl"),
        ("<control>", "Ctrl"),
        ("<alt>", "Alt"),
        ("<shift>", "Shift"),
    ):
        i = short.lower().find(name)
        if i >= 0:
            out.append(own)
            short = short[:i] + short[i + len(name) :]
    return "+".join([*out, short.upper() if len(short) == 1 else short])
