# Settings

After this page you can change how Athena works, and you know every file it keeps.

## The settings window

This window is GNOME's. On other desktops, change [config.json](#every-key-of-configjson) by hand and the shortcuts in [`desk.json`](../desktops.md#what-is-different-from-gnome).

```sh
gnome-extensions prefs grab-throw@local
```

| Group | Setting | What it does |
|---|---|---|
| Phone | Throw to | Your phone's name, or "No phone yet". It only shows it; you connect one in Athena's window. |
| Phone | Its name in messages | Such as "the Pixel" |
| Phone | One clipboard | What you copy on one can be pasted on the other. Off at first. |
| Phone | Lock when my phone leaves | Locks the laptop when the phone goes away. Off at first. |
| Phone | Phone as touchpad and keyboard | Off at first |
| Camera | Watch with | "Any webcam", one by name, or "Another phone" |
| Camera | Turn its picture, It shows me like a mirror | For a camera that is upside down, on its side or mirrored |
| Camera | The camera phone's address, Its Wi-Fi MAC address, Its name in messages | Only for [an old phone as the camera](old-phone-camera.md) |
| Start and sound | Shortcut | Starts a throw. Press it again to cancel. `Super+G` at first. |
| Start and sound | Grab with | A fist or a pinch |
| Start and sound | Sounds | Off shows a small sign on the screen instead |
| Start and sound | Light in the dark | Flash and bright screen in a dark room |
| Start and sound | Look for updates | Asks GitHub once a day |
| Without a hand | Throw to the phone, Fetch from the phone | One key press for the whole throw. Not set at first. |
| Hand control | Shortcut, My own signs | `Super+J` at first. Signs of your own. |
| This keyboard and mouse on the phone | Shortcut | `Super+K` at first |
| The phone's screen here | Shortcut | `Super+Shift+M` at first |
| Whose hand | Only the hand that grabbed can put it down | On at first. A hand can also get it with a fist bump. |

A shortcut needs `Super`, `Ctrl` or `Alt` in it, or an F key. Press `Esc` to leave it as it was.

A change counts from the next throw.

The shortcuts are kept by GNOME. You can also set them in a terminal:

```sh
gsettings --schemadir ~/.local/share/gnome-shell/extensions/grab-throw@local/schemas \
  set org.gnome.shell.extensions.grab-throw grab-throw-start "['<Super>g']"
```

The others are `grab-throw-all` (every device, `Super+Shift+G`), `grab-throw-send`, `grab-throw-fetch`, `grab-throw-hands`, `grab-throw-keys`, `grab-throw-mirror` and `grab-throw-undo` (`Super+Z`).

## Every key of config.json

Everything else is in `~/.config/grab-throw/config.json`. It is JSON: names and values in double quotes, with commas between them. The window writes this file. You can edit it by hand too.

```json
{
  "phone": "your phone's id",
  "phone_name": "the Pixel",
  "camera": "auto",
  "grab": "fist",
  "sounds": true,
  "light": true
}
```

Every key can be left out.

| Key | Meaning | When left out |
|---|---|---|
| `phone` | The phone's id. It is written when the phone scans the code. | Nothing can be thrown |
| `phone_name` | What messages call the phone | `your phone` |
| `camera` | `"auto"` takes the best webcam. Or one of them, such as `/dev/video0`, or the address of a network camera: see [Cameras](../cameras.md). | A second phone is the camera. `install.sh` writes `"auto"`. |
| `camera_turn` | `90`, `180` or `270` turns its picture | Not turned |
| `camera_zoom` | From `1` to `3`, makes the picture larger | `1` |
| `mirrored` | `true` if the camera shows you like a mirror | It doesn't |
| `same_hand` | `false` lets any hand put the window down | Only the hand that grabbed, or got it |
| `updates` | `false` never asks for a new version | Once a day |
| `one_clipboard`, `lock_when_away`, `phone_mouse` | `true` switches them on. Use the window for the first two: it also tells the phone. | Off |
| `camera_name` | What messages call the camera | `the webcam`, or `the camera phone` without `camera` |
| `grab` | `"pinch"` grabs with thumb and finger | A fist |
| `sounds` | `false` shows signs instead of sounds | Sounds are on |
| `light` | `false` never uses the flash or a bright screen | Light is on |
| `reader` | The Ollama model that reads [handwriting](paper.md#handwriting), such as `"qwen3.5:4b"` | The best one found by itself |
| `camera_ip` | The camera phone's Wi-Fi address | No camera phone |
| `camera_mac` | The camera phone's hardware address, in small letters. It finds the phone again when its address changes. | It can't be found again |
| `home` | How your home network's addresses begin, such as `"192.168.1."` | `ready.py` doesn't look after the camera phone, because it thinks you are away |
| `scrcpy` | Where scrcpy is | `/usr/bin/scrcpy` |

If the file has a mistake in it, Athena behaves as if it were empty. The settings window then says "The settings file has a mistake in it". To check it yourself:

```sh
python3 -m json.tool ~/.config/grab-throw/config.json
```

Most of these keys are read in one place, `own.py`.

### Other places for the files

For tests, two variables point to other files: `ATHENA_CONFIG` for `config.json` and `ATHENA_APPS` for your own app list.

## Your own apps

Athena knows apps from a public list. For an app that doesn't belong there, such as your company's, write `~/.config/grab-throw/apps.json`:

```json
[{"name": "Chess club", "android": ["org.example.club"], "sites": ["club.example.org"]}]
```

- An entry for an app that is already in the public list changes only the fields it names.
- A wrong entry is left out. To see why, run `python3 athena bring.py coverage` in the Athena folder. It also shows how far each app of your phone reaches, once the phone has told the laptop its apps.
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
| `door.json` | The key that phone and laptop share, and the port for the phone. Keep it to yourself: who has this key can pretend to be your phone. |
| `computers.json`, `me` | Other computers and their keys, and this computer's own number |
| `iphone.json` | The same for an iPhone or iPad |
| `headset.json` | That calls were set up |
| `my-hand.json` | Your own limits for open and fist, if you taught them |
| `desk.json` | Shortcuts on other desktops than GNOME |

`~/.local/share/athena` holds the list of recent throws and what still [waits for the phone](usage.md#when-the-phone-is-away).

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
| `phone-line`, `phone-at`, `phone-places` | The port where the phone app listens, and where the phone was last found |
| `fingers.log` | The last 10 throws as numbers, without pictures |
| `update.json` | When it last asked for a new version |
| `direct` | That Wireless debugging was allowed |
| `told` | What "Check & fix" asked you last |
| `early` | When a throw was last given up before the sound |
| `reading` | How long the last page took to read |
| `redmi-ip` | Where the camera phone was last found |
| `books/` | Pages of open booklets, cleared after a week |

Pictures of the window that is thrown are kept in memory only, in `$XDG_RUNTIME_DIR/grab-throw/`. They are gone after the throw. A picture that was sent stays 3 minutes, so it can be sent again. Pictures of your hand are never saved anywhere.

## Remove Athena

```sh
./install.sh --remove
```

Run it in the Athena folder. It takes out the shortcut, the helpers and Athena in the app list. Your notes, settings and files stay. Then remove the add-on in `chrome://extensions`, the phone app, and the folders listed above if you want nothing left.
