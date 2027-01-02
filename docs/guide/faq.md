# Questions and answers

After this page you know whether Athena fits you, and what it does with your data.

## What works with it

### Does it work on KDE Plasma?

Yes, Plasma 6, on Wayland and on X11. The shortcut is **Super+Shift+G**, because Super+G already shows Plasma's grid of desktops. It was tried with Plasma's real window manager without a screen, and not yet with a real phone. So please [tell us](https://github.com/Lakshay-bleh/Athena/issues/new/choose) how it goes. Plasma 5 works at most in its X11 session.

### Which Linux do I need?

One with Python 3.12 or newer and one of these desktops. Only the first one is used every day with a real phone.

| Desktop | State |
|---|---|
| GNOME 46 on Ubuntu 24.04 | In daily use with a phone |
| GNOME 48 to 51 | Tried on a real GNOME without a screen, not with a phone |
| GNOME 47 | Should work. Not tried. |
| Plasma 6, Cinnamon and XFCE on X11, Plasma 6 and Sway on Wayland | Tried with the real window manager, without a real screen or phone |
| Hyprland | The same with `hyprland.lua`. With `hyprland.conf` it was not tried. |
| MATE, LXQt, i3 and others on X11 | Not tried |
| GNOME 45 and older, Cinnamon or XFCE on Wayland | Don't work |

[Desktops](../desktops.md) has the details. The processor must be a 64-bit one from Intel, AMD or ARM.

### Does it work on Windows or a Mac?

Not ready for daily use. The code for both is there, but it was only tried on a stand-in, never on a real Windows computer or a real Mac. There is no download yet, so you start it from the source: [Windows](../windows.md) 10 and 11, [Mac](../mac.md) with macOS 13 or later. If you try it, you would be the first, and your report helps a lot.

### Does it work with an iPhone?

There is no app for it. Instead the laptop, if it runs Linux, offers a page that Safari opens. You can throw links, text and files to it, and send some back with a button. The iPhone's camera doesn't watch your hand, and nothing can be grabbed from its screen. No real iPhone or iPad has tried it yet: [how it works](../iphone.md).

### Which phones work?

Android 11 or newer with a 64-bit ARM processor. It was built with one Galaxy S26. Others are little tested, so please [tell us](https://github.com/Lakshay-bleh/Athena/issues/new/choose) how yours does.

### Which browsers work?

Chrome is the one that is tested. Chromium, Brave, Edge and Vivaldi can use the same add-on; the installer sets them up, but Brave, Edge and Vivaldi were not tried. Firefox tells its page's address once you [switch that on](../../README.md#set-it-up). To close the thrown tab and find the exact chat it needs the add-on too, and forgets it when it closes.

### My browser is a Snap or a Flatpak

Such a browser lives in a box: it can't start programs of your laptop or look into most folders. Athena doesn't ask you to open the box. Start the browser once, then run `./install.sh` again: it puts a copy of the add-on's helper inside the browser's own folder, and the helper runs in the box like the browser itself. Then load the add-on [as usual](../../README.md#set-it-up). Ubuntu's Firefox is the exception: the desktop starts the helper outside for it, after asking you once.

| | Without the add-on | With the add-on |
|---|---|---|
| The page's address, and the second of a YouTube video | yes | yes |
| The place on the page | only words you marked | yes |
| Only the thrown tab closes; the exact chat | no | yes |
| The add-on's button "Throw all tabs" | | no, the box forbids it: pick the tabs and press the shortcut |

- A page from the phone opens in the browser that you chose as the standard one, also when that is a Snap or Flatpak.
- A PDF from the phone opens at its first page in a Flatpak browser, because that may only read a file the desktop hands over.
- A Snap can't look into hidden folders. If Athena's folder is in one, such as `~/.local`, move it before you choose "Load unpacked", and run `./install.sh` again.
- If you chose a Flatpak Firefox, whether it starts helpers in its box depends on its version. If the thrown tab stays open, that is why; the address still goes over.

Tried for real: the Snap of Chromium. The Snaps of Brave and Vivaldi and all Flatpaks were only tested with made-up folders, so please [tell us](https://github.com/Lakshay-bleh/Athena/issues/new/choose) how yours does.

### Do I need a special camera?

No. An ordinary webcam is enough, or [an old phone](old-phone-camera.md). Webcams are still little tested. You can also do without: see [Without a hand](usage.md#without-a-hand).

## Privacy and safety

### Is the camera always on?

No. It runs only after you press a shortcut, and stops when the throw or hand control ends. Using the phone as a webcam, and capturing a page, you start yourself. You hear or see it each time. The camera for a page on paper runs only while you have it open.

### Are pictures of me saved or sent?

No. Hands are found on your own laptop and phone, in memory. What travels is the shape of the hand and where it is, as a few numbers. If an [old phone](old-phone-camera.md) is the laptop's camera, its picture goes over your own Wi-Fi to the laptop. The same is true when you use the phone as a webcam.

### Does anything go to the internet?

There is no Athena server and no account. But to open the same thing, the laptop may look something up:

- A video's title and channel on YouTube, to find the exact video.
- A song's title on JioSaavn, to find the exact song.
- An app's own website, to see whether the app belongs to it.
- Once a day GitHub, to see whether there is a new version. "Look for updates" in the settings turns this off.
- Whatever your browser opens in the end.

Handwriting is read on your laptop.

### Can someone in my Wi-Fi listen?

Not what you throw. What the two devices say to each other is encrypted, with a new key for each throw. The key reaches the phone over a line that is already encrypted. The details are in [Protocol](protocol.md).

### Why does the phone app want so many permissions?

Each is for one thing. The [tutorial](tutorial.md#step-5-install-the-phone-app) lists them. The strongest is accessibility: with it the app can read what is on the screen. It does so only after the shortcut. Leave it off if you only throw to the phone.

### What about my bank and my passwords?

Only the name of such an app is used, never its screen. This needs the app to be in the list, or to be recognised as private. See [Private apps](usage.md#private-apps).

### Is it safe?

The code is open, so anyone can check it. It is young and has had no outside security review. If you find a hole, please [report it privately](../../SECURITY.md).

### Can a throw lose my file?

Athena sends a copy. It never moves or deletes files. A window closes only after the phone said that it opened the thing. If you didn't mean it, you can undo a throw for 10 seconds.

## Everyday use

### Does it drain the battery?

Between throws, no camera and no hand finding runs. The phone app waits for a call from the laptop. During a throw both cameras and processors work hard, for a few seconds. Nobody has measured it yet.

### Do I need KDE Connect?

No. Athena has its own connection: the phone scans a code once, and the two know each other. Only the phone app from release 0.2.0 or older still needs KDE Connect.

### Do both devices need the same Wi-Fi?

They must be in the same network, because they talk to each other directly. That can be any Wi-Fi, or the hotspot of the phone or the laptop. Some guest networks keep devices apart; then use a hotspot.

### Can I throw to a second laptop or a tablet?

Yes to a [second computer](../computers.md) with Athena: you choose it with your hand. It was tried with two copies on one computer, not yet between two real ones. Several phones can be connected to a laptop, but it throws to one at a time. An Android tablet should work like a phone; it was not tried.

### Why does it look at my face?

To know which screen you mean. A face that looks straight at the camera makes that screen a little more likely. It doesn't recognise who you are.

### I can't make a fist. Can I still use it?

Yes. Choose the pinch, or the keys, in the [settings window](settings.md#the-settings-window).

### How do I turn it off?

On GNOME, `gnome-extensions disable grab-throw@local`. To take it off completely, see [Remove Athena](settings.md#remove-athena).

## The project

### What does it cost?

Nothing. It is free software under the [MIT licence](../../LICENSE), by Lakshay Jain.

### Is it finished?

No. It is an early version. [Fix a problem](fix.md) helps when something goes wrong, and the [changelog](../../CHANGELOG.md) says what was not tested yet.

### How can I help?

Say what broke, add an app, or fix something. [Your first change](first-change.md) shows every step.
