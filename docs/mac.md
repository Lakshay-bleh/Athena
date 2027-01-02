# Athena on the Mac

For macOS 13 or later, on Apple's chips and on Intel. **Early: it has only been tried on a stand-in for the Mac, not on a Mac yet.**

## Install

1. Open the disk image for your Mac, *apple* or *intel*, and drag Athena into Applications. Start it from there.
2. The Mac doesn't know the program, because Apple hasn't checked it: System Settings, *Privacy & Security*, *Open Anyway*.
3. Athena shows what the Mac still has to allow. Press *Allow* at each line; a line goes away once it is done.
4. The page "Connect a device" appears. Scan its code with Athena on the phone, or type the letters the phone shows. Both have to be in the same network.

Then **Ctrl+Option+G**: open hand, fist, carry it to the phone, open. The same keys again cancel. The keys, the camera and starting at login are in the menu bar, under Settings.

| Allowed | What for |
|---|---|
| Accessibility | puts the window out of sight while it is in your hand, and closes it once the phone has it |
| Screen Recording | the picture on the card, and the names of windows |
| Camera | your hand, and a code when you connect a device |
| Browser and Finder | the page in front, the files you chose |
| Local Network | the way to the phone (macOS 15 and later) |

After an update the Mac may ask for these again, as long as Athena isn't signed by a developer Apple knows.

More phones and computers: **Connect a device** in the menu bar. It lists what is connected, and you choose there which phone throws go to. See [Connect a device](computers.md).

The Chrome add-on is in `Athena.app/Contents/Resources/chrome-addon`; it works in Chrome, Edge, Brave and Vivaldi: extensions page, *Developer mode*, *Load unpacked*.

To remove it: turn off starting at login, Quit in the menu bar, then drag Athena to the Trash.

## What is different here

- A Mac can't make another app's window see-through, so the window waits in the corner of the screen, with one point showing.
- A window that fills a screen of its own stays visible behind its card.
- Safari doesn't tell whether a window is private. Chrome and the like do, and then nothing is taken along.
- Music and video only go on at the same second from Spotify, Music and the browser with the add-on.
- Calls can't move.

## Type on the phone, and its screen here

Both are in the menu, and can have a shortcut under Settings.

- **Type on the phone** covers the screen and passes keys and mouse on. Hold Esc to leave. Cmd+Tab and other keys of the Mac stay with the system, and when they bring something else to the front, it ends. It never types into passwords.
- **Phone's screen** needs [scrcpy](https://github.com/Genymobile/scrcpy) and `adb`. Allow this computer once with `adb pair`, as [Android describes it](https://developer.android.com/tools/adb#wireless-android11-command-line), and switch Wireless debugging on when you want to use it.
- Both end when the computer locks or its screen sleeps.

Neither has been tried on a real Mac yet.

## From the source

    pip install -r requirements-mac.txt
    python -m mac

With Python 3.12. The permissions then belong to the terminal it is started from.

    python athena/mac/package/package.py icon
    pyinstaller mac/package/athena.spec
    python athena/mac/package/package.py 0.1.0

makes the disk image for the kind of Mac it runs on.

## Tests

    python -m unittest tests.test_mac
    ATHENA_SYSTEM=mac python -m athena.laptop.stage <photos> <pictures>    any computer: real hand detection and messages, windows that are only numbers
    python -m athena.laptop.proof <photos> <pictures> [Athena.app/Contents/MacOS/Athena]    a Mac only for tests: real windows, opened and closed

`<photos>` holds `fist.jpg` and `woman_hands.jpg` from `https://storage.googleapis.com/mediapipe-assets/`.

`mac/package/mac.yml` does all of it on GitHub's Macs, once it is in `.github/workflows`.
