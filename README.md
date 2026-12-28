# Grab and Throw

Grab a window with your hand, carry it through the air to another screen, and open your hand to drop it there. It works from a Linux laptop to an Android phone and back.

1. Press **Super+G** and wait for the beep.
2. Show an open palm to either screen, then make a fist. The window shrinks into your hand and follows it.
3. Carry it to the other screen and open your hand. It opens there: the same web page, the same second of the video, the file itself, or the matching app. A picture of the screen is only the last resort.

Open your hand where you started and it goes back.

## How it works

| Part | What it does |
|---|---|
| `throw.py` | One throw from start to end on the laptop |
| `eyes.py`, `hand.py` | Find the hand and turn its path into smooth movement |
| `carry.py` | Holds the window, talks to the phone, decides which screen the hand is facing |
| `pick.py`, `front.py` | Work out what is in front on the laptop |
| `bring.py` | Finds the thing the phone was showing and opens it on the laptop |
| `shell-ext/` | GNOME Shell extension that draws the floating window |
| `chrome-addon/`, `host.py` | Tell the laptop which tab is open; lift out and close the thrown one |
| `phone-app/` | The Android app: camera, floating card, opening and grabbing |
| `redmi.py`, `redmi-wake/`, `ready.py` | A second Android phone used as the laptop's wireless camera |

Both cameras watch only after the shortcut and stop at the end. No video is saved or sent. The laptop and the phone talk directly over the local Wi-Fi, encrypted with a new key for each throw.

## Needs

- Ubuntu 24.04 with GNOME 46 on Wayland, Python 3.12, KDE Connect, `adb`, scrcpy, and v4l2loopback at `/dev/video10` (`webcam-driver.sh`)
- An Android 11+ phone, paired in KDE Connect
- A camera at `/dev/video10`. Here it is an old Android phone through scrcpy.

## Setup

```sh
git clone https://github.com/Lakshay-bleh/grab-throw ~/code/grab-throw && cd ~/code/grab-throw
python3 -m venv .venv && .venv/bin/pip install mediapipe opencv-contrib-python cryptography numpy
```

Put your own devices in `~/.config/grab-throw/config.json` (the format is in `own.py`). Install `shell-ext/` as `grab-throw@local`, load `chrome-addon/` in Chrome with `host.py` as the native host `in.grabthrow.host`, and build the phone app with `gradle :app:assembleRelease` in `phone-app/`.

Tests: `.venv/bin/python -m unittest test_judge`

This is an early version built around one desk; expect rough edges. The hand and face models are Google's MediaPipe models.
