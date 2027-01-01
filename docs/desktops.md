# Linux desktops

`./install.sh` finds out which desktop you use. `./install.sh --check` says what is missing without changing anything.

| Desktop | Shortcut | How it was tried |
| --- | --- | --- |
| GNOME 46, 48, 49, 50, 51 (Ubuntu 24.04 and 26.04, Debian 13, Fedora 43, Arch) | Super+G | A real GNOME without a screen: shortcut, carrying, landing, closing |
| GNOME 47 | Super+G | Only its list of changes was read |
| Cinnamon (Linux Mint) on X11 | Super+G | The real desktop on a pretend screen |
| XFCE on X11 | Super+G | Its real window manager on a pretend screen |
| Plasma 6 on X11 | Super+Shift+G | Its real window manager on a pretend screen |
| Plasma 6 on Wayland | Super+Shift+G | Its real window manager without a screen. The shortcut is registered and was called, but no key was pressed |
| Sway | Super+G | The real one without a screen |
| Hyprland with `hyprland.lua` | Super+G | The real one inside another desktop. The shortcut is registered, but no key was pressed |
| Hyprland with `hyprland.conf` | Super+G | Only its manual was read |
| MATE, LXQt, i3 and others on X11 | Super+G | Not tried. They follow the same rules for windows |

None of these except GNOME 46 has carried a window to a real phone yet. If you try one, [tell us](https://github.com/Lakshay-bleh/Athena/issues) how it went.

## What doesn't work

- **GNOME 45 and older**, so Debian 12 and Ubuntu 22.04. Their add-ons are written in another way, and their Python is too old.
- **Plasma 5 on Wayland.** Its X11 session may work.
- **Cinnamon, XFCE, LXQt and others on Wayland.** They have no agreed way yet to say which window is in front and to hide it. Choose the X11 session when you log in.
- **A desktop without a compositor**, such as plain i3. The real window stays visible while its picture follows your hand. `picom` changes that.

## What is different from GNOME

- The settings window is GNOME's. Elsewhere, `athena cameras` [chooses the camera](cameras.md), and the rest is set in `~/.config/grab-throw/config.json`. The phone needs nothing there: Athena > Connect a device does it.
- Other shortcuts go into `~/.config/grab-throw/desk.json`: `{"throw": "<Super><Alt>g", "send": "<Super>F9", "fetch": ""}`. Log in again afterwards. Cinnamon keeps them in its own keyboard settings, under Custom.
- A page sent by the phone's button simply opens. It doesn't fly in as a paper plane.
- A picked file is taken from GNOME's Files, Nemo, Caja, Thunar, Dolphin and PCManFM. The last five were not tried with the real programs. In any other file manager, copy it first with Ctrl+C.
- The phone can be the touchpad and keyboard only on GNOME.
- Plasma's shortcut has Shift in it, because Super+G already shows its grid of desktops.

## The phone's keyboard and screen

Type on the phone and Phone's screen are in Athena's window. For shortcuts, write `"keys": "<Super>k"` and `"mirror": "<Super><Shift>m"` into `desk.json`. `athena desk check` says what is missing for them.

- On Plasma 6, Sway and Hyprland the keyboard is taken over the layer shell, so `gtk-layer-shell` is needed. Shortcuts of the desktop itself may still work meanwhile. On X11 everything is taken.
- The phone's screen needs `scrcpy` and `adb`, and Athena > Connect a device > Allow the phone's screen once.
- Both end when the computer locks. swaylock, hyprlock, waylock, gtklock, i3lock and xsecurelock are recognised by their program; another locker has to tell systemd-logind.
- The typing window was tried on GTK's pretend display only, not on one of these desktops.

## Adding a desktop

Each one is a file in [`athena/desks/`](../athena/desks) with the few things in `Desk` in `athena/desks/base.py`: what is in front, a picture of it, hiding, showing and closing it, and a shortcut. The card, the clipboard and the line to `throw.py` are shared.
