# Cameras

Plug a webcam in, or use the one in your laptop. With `"camera": "auto"`, which new installs have, Athena takes the camera that is there: a real webcam before a capture card, and that before a virtual one such as OBS's. Of several webcams it takes the built-in one, or, while the lid is closed, one that is plugged in.

To choose another, use the settings window on GNOME, or anywhere:

```sh
python3 lens.py          # lists the cameras, and says what is wrong when none works
python3 lens.py use 2    # that one from now on; "auto" is any webcam, "off" an old Android phone
```

The list asks only the driver. No camera is switched on for it. A chosen camera is kept by its own name, so it is found again when its number has changed. If it isn't plugged in, Athena says so and takes no other.

## Settings

They go into `~/.config/grab-throw/config.json`.

| Setting | What it does |
| --- | --- |
| `"camera"` | `"auto"`, a path such as `"/dev/video0"`, `"pipewire:NAME"`, or the address of a network camera, `"rtsp://..."` or `"http://..."` |
| `"camera_turn": 180` | For a camera that hangs upside down. 90 turns its picture to the right, 270 to the left |
| `"mirrored": true` | For a camera that shows you as a mirror does: writing you hold up is the wrong way round |
| `"camera_zoom": 1.5` | Looks only at the middle, for a very wide or fisheye lens in which your hand is small. Up to 3. The bending of a fisheye lens is not taken out |

The address of a network camera can hold a name and a password. Athena keeps it in this file, which only you can read, and leaves it out of messages, the diary and lists. Over `http` and plain `rtsp` the picture and the password cross your network unencrypted.

## What was tried

"Stand-in" means made-up answers in the driver's format, or a film. **None of this was tried with the real camera yet.** Please [tell us](https://github.com/Lakshay-bleh/Athena/issues/11) how yours does, also when it works.

| Camera | State |
| --- | --- |
| An old Android phone through scrcpy | Tried, on one Redmi |
| Webcams with 4:3, 16:9, square and upright pictures, 15 to 60 a second, MJPEG or YUYV | Tested with a stand-in |
| Infrared, depth and data entries that must not be taken | Tested with a stand-in |
| Several cameras, a number that changes, a chosen one that is gone | Tested with a stand-in |
| Upside down, mirrored, grey-only and 16-bit pictures | Tested with a stand-in |
| A camera in use, not allowed, missing, or covered | Tested with a stand-in |
| Network camera, motion JPEG over `http` | Tested with a stand-in on the same computer |
| Network camera over `rtsp` | Only that a missing one is reported. Should work, please report |
| Capture cards, OBS's virtual camera | Recognising them: tested with a stand-in. Their pictures should work, please report |
| Wide and fisheye lenses | Only the cutting out of the middle was tested. Should work, please report |
| Very dark rooms | An ordinary webcam has no light, so switch on a lamp. Not tried |
| Recent Intel laptops (IPU6), through PipeWire | Choosing it and reading pictures from GStreamer: tested with stand-ins, never on such a laptop. Please report |

## Recent Intel laptops

Their camera gives only the sensor's raw data at `/dev/video...`, often as dozens of entries, and no program can use those directly. libcamera makes pictures out of them and PipeWire hands these on; [Fedora describes it](https://fedoraproject.org/wiki/Changes/IPU6_Camera_support). Athena takes the camera from there when there is no ordinary webcam. It needs:

- a system on which other programs see the camera through PipeWire. On Fedora that is `pipewire-plugin-libcamera` and `libcamera-ipa`
- `pw-dump`, and `gst-launch-1.0` with PipeWire's part for GStreamer. On Ubuntu and Debian: `gstreamer1.0-tools`, `gstreamer1.0-plugins-base` and `gstreamer1.0-pipewire`

If your system shows the camera as an ordinary one instead, through `v4l2loopback`, it is in the list as a virtual camera.
