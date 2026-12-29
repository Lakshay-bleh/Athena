# Settings

After this page you can change how Athena works, and you know every file it keeps.

## The settings window

```sh
gnome-extensions prefs grab-throw@local
```

| Group | Setting | What it does |
|---|---|---|
| Phone | Throw to | Your phone, from the ones paired in KDE Connect |
| Phone | Its name in messages | Such as "the Pixel" |
| Camera | Watch with | Your webcam, or "Another phone" |
| Camera | The camera phone's address, Its Wi-Fi MAC address, Its name in messages | Only for [an old phone as the camera](old-phone-camera.md) |
| Start and sound | Shortcut | Starts a throw. Press it again to cancel. `Super+G` at first. |
| Start and sound | Grab with | A fist or a pinch |
| Start and sound | Sounds | Off shows a small sign on the screen instead |
| Start and sound | Light in the dark | Flash and bright screen in a dark room |
| Without a hand | Throw to the phone, Fetch from the phone | One key press for the whole throw. Not set at first. |

A shortcut needs `Super`, `Ctrl` or `Alt` in it, or an F key. Press `Esc` to leave it as it was.

A change counts from the next throw.

The three shortcuts are kept by GNOME. You can also set them in a terminal:

```sh
gsettings --schemadir ~/.local/share/gnome-shell/extensions/grab-throw@local/schemas \
  set org.gnome.shell.extensions.grab-throw grab-throw-start "['<Super>g']"
```

The other two are `grab-throw-send` and `grab-throw-fetch`.

## Every key of config.json

Everything else is in `~/.config/grab-throw/config.json`. It is JSON: names and values in double quotes, with commas between them. The window writes this file. You can edit it by hand too.

```json
{
  "phone": "your phone's id",
  "phone_name": "the Pixel",
  "camera": "/dev/video0",
  "grab": "fist",
  "sounds": true,
  "light": true
}
```

Every key can be left out.

| Key | Meaning | When left out |
|---|---|---|
| `phone` | The phone's id in KDE Connect. `kdeconnect-cli --list-devices --id-name-only` shows it. | Nothing can be thrown |
| `phone_name` | What messages call the phone | `your phone` |
| `camera` | The webcam, such as `/dev/video0`. The address of a camera stream that OpenCV can open is passed on too, but that is not tested. | A second phone is the camera. `install.sh` writes `/dev/video0`. |
| `camera_name` | What messages call the camera | `the webcam`, or `the camera phone` without `camera` |
| `grab` | `"pinch"` grabs with thumb and finger | A fist |
| `sounds` | `false` shows signs instead of sounds | Sounds are on |
| `light` | `false` never uses the flash or a bright screen | Light is on |
| `reader` | The Ollama model that reads [handwriting](paper.md#handwriting), such as `"qwen3.5:4b"` | The best one found by itself |
| `camera_ip` | The camera phone's Wi-Fi address | No camera phone |
| `camera_mac` | The camera phone's hardware address, in small letters. It finds the phone again when its address changes. | It can't be found again |
| `home` | How your home network's addresses begin, such as `"192.168.1."` | `ready.py` does nothing, because it thinks you are away |
| `scrcpy` | Where scrcpy is | `/usr/bin/scrcpy` |

If the file has a mistake in it, Athena behaves as if it were empty. The settings window then says "The settings file has a mistake in it". To check it yourself:

```sh
python3 -m json.tool ~/.config/grab-throw/config.json
```

These keys are read in one place, [`own.py`](../../own.py).

### Other places for the files

For tests, two variables point to other files: `ATHENA_CONFIG` for `config.json` and `ATHENA_APPS` for your own app list.

## Your own apps

Athena knows apps from a public list. For an app that doesn't belong there, such as your company's, write `~/.config/grab-throw/apps.json`:

```json
[{"name": "Chess club", "android": ["org.example.club"], "sites": ["club.example.org"]}]
```

- An entry for an app that is already in the public list changes only the fields it names.
- A wrong entry is left out. To see why, run `python3 bring.py coverage` in the Athena folder. It also shows how far each app of your phone reaches, once the phone has told the laptop its apps.
- The file stays on the laptop. The phone doesn't read it.

All fields are explained in [Adding an app](../apps.md). An app that many people have belongs in the public list: [here is how](first-change.md).

## Files Athena keeps

### Things you made

| Where | What |
|---|---|
| `~/Downloads/Athena` | Files that came from the phone |
| `~/Documents/Athena` | Text of single pages from paper |
| `~/Pictures/Athena` | Pictures of the phone's screen and of single pages |
| `~/Athena/Notes` | Booklets |
| `Downloads/Athena` on the phone | Files that came from the laptop |

Athena never deletes these.

### Settings and keys

| In `~/.config/grab-throw/` | What |
|---|---|
| `config.json` | The settings above |
| `apps.json` | Your own apps, if you made it |
| `folder` | Where Athena is installed |
| `door.json` | The key and port for "Send to laptop". Keep it to yourself. |

`~/.config/systemd/user/` also holds `athena-door.socket` and `athena-door.service`, which wait for pages from the phone.

### Notes to itself

These are in `~/.cache/grab-throw/`. You can delete them; Athena then learns or asks again.

| File | What |
|---|---|
| `diary.log` | What happened in the last throws, for [finding faults](fix.md#the-diary). No titles, links or file names. |
| `levels.json` | How well each camera usually sees your hand |
| `s26-side` | On which side of the laptop the phone stands |
| `night` | When the room was last dark |
| `phone-apps.json` | Which apps the phone has |
| `sites.json` | Which websites belong to which of your apps |
| `offered.json` | Apps you didn't want to install |
| `phone-line` | The port where the phone app listens |
| `direct` | That Wireless debugging was allowed |
| `told` | What "Check & fix" asked you last |
| `early` | When a throw was last given up before the sound |
| `reading` | How long the last page took to read |
| `redmi-ip` | Where the camera phone was last found |
| `books/` | Pages of open booklets, cleared after a week |

Pictures of the window that is thrown are kept in memory only, in `$XDG_RUNTIME_DIR/grab-throw/`. They are gone after the throw. A picture that was sent stays 3 minutes, so it can be sent again. Pictures of your hand are never saved anywhere.

## Remove Athena

```sh
gnome-extensions uninstall grab-throw@local
systemctl --user disable --now athena-door.socket
```

Then delete the Athena folder, the add-on in `chrome://extensions`, the phone app, and the folders listed above if you want nothing left. The two entries in the app list are `in.grabthrow.Book.desktop` and `in.grabthrow.Check.desktop` in `~/.local/share/applications`.
