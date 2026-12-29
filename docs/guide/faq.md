# Questions and answers

After this page you know whether Athena fits you, and what it does with your data.

## What works with it

### Does it work on KDE Plasma?

Not yet. The floating window is made for GNOME. Without it only a plain throw to the phone over KDE Connect is left, and there is no shortcut to start it. KDE Plasma is on the list of plans.

### Which Linux do I need?

Ubuntu 24.04 with GNOME 46 on Wayland and Python 3.12. Others may work if the versions are the same, but nobody has reported it. Newer GNOME versions don't load the desktop part yet.

### Does it work on Windows or a Mac?

No. Both are [open wishes](https://github.com/Lakshay-bleh/Athena/issues), and help is welcome.

### Does it work with an iPhone?

No. The phone side is an Android app.

### Which phones work?

Android 11 or newer with a 64-bit ARM processor. It was built with one Galaxy S26. Others are little tested, so please [tell us](https://github.com/Lakshay-bleh/Athena/issues/new/choose) how yours does.

### Which browsers work?

Chrome is the one that is tested. Chromium, Brave, Edge and Vivaldi can use the same add-on; the installer sets them up, but Brave, Edge and Vivaldi were not tried. Firefox works without an add-on: Athena asks the window for its address.

### Do I need a special camera?

No. An ordinary webcam is enough, or [an old phone](old-phone-camera.md). Webcams are still little tested. You can also do without: see [Without a hand](usage.md#without-a-hand).

## Privacy and safety

### Is the camera always on?

No. It runs only after you press the shortcut, and stops when the throw ends. You hear or see it each time. The camera for a page on paper runs only while you have it open.

### Are pictures of me saved or sent?

No. Hands are found on your own laptop and phone, in memory. What travels is the shape of the hand and where it is, as a few numbers.

### Does anything go to the internet?

There is no Athena server and no account. But to open the same thing, the laptop may look something up:

- A video's title and channel on YouTube, to find the exact video.
- An app's own website, to see whether the app belongs to it.
- Whatever your browser opens in the end.

Handwriting is read on your laptop. KDE Connect works inside your Wi-Fi.

### Can someone in my Wi-Fi listen?

What the two devices say to each other is encrypted, with a new key for each throw. The key reaches the phone over a line that is already encrypted. The details are in [Protocol](protocol.md).

### Why does the phone app want so many permissions?

Each is for one thing. The [tutorial](tutorial.md#step-5-install-the-phone-app) lists them. The strongest is accessibility: with it the app can read what is on the screen. It does so only after the shortcut. Leave it off if you only throw to the phone.

### What about my bank and my passwords?

Only the name of such an app is used, never its screen. This needs the app to be in the list, or to be recognised as private. See [Private apps](usage.md#private-apps).

### Is it safe?

The code is open, so anyone can check it. It is young and has had no outside security review. If you find a hole, please [report it privately](../../SECURITY.md).

### Can a throw lose my file?

Athena sends a copy. It never moves or deletes files. A window closes only after the phone said that it opened the thing.

## Everyday use

### Does it drain the battery?

Between throws, no camera and no hand finding runs. The phone app waits for a call from the laptop. During a throw both cameras and processors work hard, for a few seconds. Nobody has measured it yet.

### Why does it need KDE Connect?

It already knows how to pair devices and find them in your Wi-Fi. Athena uses it to find your phone's address and to call the phone the first time. The throw itself goes over Athena's own line. Doing without KDE Connect is planned.

### Do both devices need the same Wi-Fi?

Yes. They talk to each other directly.

### Can I throw to a second laptop or a tablet?

One laptop and one phone at a time. An Android tablet may work like a phone; it was not tried. Any device to any device is planned.

### Why does it look at my face?

To know which screen you mean. A face that looks straight at the camera makes that screen a little more likely. It doesn't recognise who you are.

### I can't make a fist. Can I still use it?

Yes. Choose the pinch, or the keys, in the [settings window](settings.md#the-settings-window).

### How do I turn it off?

`gnome-extensions disable grab-throw@local`. To take it off completely, see [Remove Athena](settings.md#remove-athena).

## The project

### What does it cost?

Nothing. It is free software under the [MIT licence](../../LICENSE), by Lakshay Jain.

### Is it finished?

No. It is an early version. [Fix a problem](fix.md) helps when something goes wrong, and the [changelog](../../CHANGELOG.md) says what was not tested yet.

### How can I help?

Say what broke, add an app, or fix something. [Your first change](first-change.md) shows every step.
