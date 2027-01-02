<p align="center">
  <img src="docs/athena.svg" alt="Animation: a hand grabs a window on a laptop, carries it across and drops it on a phone" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-1A1614?style=flat-square"></a>
  <a href="https://github.com/Lakshay-bleh/Athena/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/Lakshay-bleh/Athena?include_prereleases&style=flat-square&color=F4401F&label=release"></a>
  <a href="CONTRIBUTING.md"><img alt="Contributions welcome" src="https://img.shields.io/badge/contributions-welcome-2546E8?style=flat-square"></a>
</p>

Athena lets you pick up what's on one screen with your bare hand and put it down on another. It works from a Linux laptop to an Android phone, and back.

**[Try a throw in your browser](https://athena.escanor.in/?from=github#try)** · [Set it up](#set-it-up) · [Help without writing code](https://github.com/Lakshay-bleh/Athena/labels/no%20code%20needed)

1. Press **Super+G** and wait for the beep.
2. Show an open palm to either screen, then make a fist. The window shrinks into your hand and follows it.
3. Carry it to the other screen and open your hand.

What lands is the real thing: the same web page at the same place, the same second of the song or video, the route on the map, the file itself, or the matching app. A mail or message you were still writing goes along as a draft. It is never sent for you. A picture of the screen is only the last resort. Changed your mind? Open your hand where you started and it goes back. Pressing **Super+G** again cancels at any moment.

**Hand control.** Press **Super+J**, then point: right and left turn the slides, up and down change the volume. Two fingers up or down scroll, two fingers to the side take a screenshot, a thumb up plays or pauses. A small card shows what was understood. It ends with **Super+J**, after 45 seconds without a hand, or after four minutes, and the camera with it. Teach it a sign of your own with "Athena: My hand signs": show it for two seconds and choose what it does. Only numbers of its shape are kept, on your laptop.

**The phone's screen.** In hand control, make a frame with both hands, thumb and finger out like two corners. The phone's screen opens in a window, where you can click and type; the same sign closes it. **Super+Shift+M** does it without a hand. It needs `scrcpy`, "Athena: Connect phone" done once, and Wireless debugging on: Athena doesn't switch that on for this, and leaves the phone's sound alone.

**Another computer.** Two computers throw to each other too, once one has typed the short code of the other. [How it works](docs/computers.md)

**Type on the phone.** **Super+K** (on GNOME; [elsewhere](docs/desktops.md) you choose the keys) gives this keyboard and mouse to the phone: click to tap, turn the wheel to scroll, and type into the box you tapped. Both screens show it. Esc is "back" there; hold Esc, or press **Super+K** again, to have the keyboard back. It works only while the phone is unlocked, never in password fields or banking apps, ends after three minutes without use, and nothing you type is kept.

**Without a throw.** "Send to your laptop" is in every phone app's share menu, and "Athena: Phone" on the laptop sends files the other way. On GNOME the phone can be the laptop's touchpad and keyboard too; that is off until you switch it on in "Athena: Phone" there, or tap "Allow" when the phone asks.

**A TV.** The same app has a small receiving screen for Android TV. Open Athena there, scan its code from the phone app (Phone to phone, then Scan), and choose the TV when you throw. Videos, pictures, PDFs and web pages open on it, without a hand, while Athena is open there; **Super+Shift+G** reaches it from the laptop. The arrows turn pages, OK brings a PDF closer. Most TVs are 32-bit and need an app built with `gradle assembleRelease -Ptv`.

> [!NOTE]
> This is an early version, built around one desk: one laptop, one Galaxy S26 and an old Redmi phone as the laptop's camera. Ordinary webcams are newly supported and little tested. Expect rough edges, and please [say what broke](https://github.com/Lakshay-bleh/Athena/issues/new/choose).

## Private by design

- The cameras run only after a shortcut, and stop when the throw or hand control ends.
- Hands are found on your own devices. No picture of you or your hand is saved or sent.
- "Capture a page" is the one exception, and only when you open it: you take a picture of a page, the phone reads it by itself, and only what you throw or send goes to your laptop, over the same encrypted line. "To my notebook" works without the shortcut: pages sent one after the other become a booklet you turn with the arrow keys. "To the laptop" puts the pages straight into the document, mail, chat or folder that is in front there, as pictures or as a file; if it takes neither, they open, several as one PDF. A copy is always in Downloads/Athena. For both the laptop keeps one port open, which answers only the phone that has the key. Handwriting is read on the laptop itself, if [Ollama](https://ollama.com) runs there with a model that sees pictures (`ollama pull qwen3.5:4b`); without it, you get the picture.
- The laptop and the phone talk directly over your Wi-Fi, encrypted with a new key for each throw. There is no server and no account.
- Away from home it works the same: on another Wi-Fi, on the phone's hotspot or on the laptop's. They look for each other in the network they share, and nothing has to be paired again. Some guest networks, as in hotels, keep devices apart; then use a hotspot.
- To open the same thing, the laptop may look it up: a video's title on YouTube, a song's title on JioSaavn, or the website of an app that isn't in our list. Everything else is asked only when the page opens in your browser.
- The add-on reads only chat sites. Switch on "Go on at the same place on every page" in its options (right-click its button, Options) and it may read other pages too, but does so only for the page you grab: what plays, the words in the middle of the screen, and what you were writing in Gmail or a chat. A draft goes straight to your own other device. It is never stored, logged or put in an address, and never goes to somebody else's phone.
- Banks, payments, sign-in codes and passwords: only the app's name is used to open it. Version 3.2 of the phone app still sends the laptop a picture of the screen for the card in your hand, if the app allows screenshots. The next version sends no picture.
- The phone reads its screen only after the shortcut, and sends the name of what is open, never passwords or what you type in forms. Once a day it also tells your laptop which apps it has; the list stays in one file on the laptop.

## Set it up

New here? The [step-by-step tutorial](https://athena.escanor.in/docs/tutorial) shows what you should see after every step.

You need:

- Linux with Python 3.12 or newer and Chrome. Desktop: GNOME 46 to 51, Plasma 6, Cinnamon (Mint), XFCE, Sway or Hyprland. [What works where](docs/desktops.md), [what goes along from which program](docs/programs.md)
- An Android 11+ phone. The app that can be downloaded today also needs [KDE Connect](https://kdeconnect.kde.org/) on both; the next one won't
- A webcam. No webcam? An [old Android phone](#use-an-old-phone-as-the-camera) can be the camera

**1. The laptop**

```sh
git clone https://github.com/Lakshay-bleh/Athena
cd Athena && ./install.sh
```

It installs what is missing with your system's own package manager and shows the order first. `./install.sh --check` only looks, `./install.sh --remove` takes Athena out again and leaves your notes, settings and files alone. Any folder works; run it again if you move it. On GNOME, log out and in once, then run `gnome-extensions enable grab-throw@local`.

Once a day it asks GitHub whether there is a new release. If so, one quiet notice appears, and a tap on it updates: only forwards along the released history, and never when you changed something in the folder. If the new version doesn't start, the old one comes back by itself; `athena update back` does that by hand. "Look for updates" in the settings switches it off (`"updates": false`). When a newer phone app belongs to your version, the phone says so after the next throw. Tap there, and the laptop fetches it from the release and hands it over; the phone takes it only if it is signed with the same key as the one you have.

**2. Chrome.** Open `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and pick the `chrome-addon` folder. In Edge it is `edge://extensions`, in Brave `brave://extensions`; run `install.sh` again after installing one of them. As a Flatpak or snap, they can't run Athena's helper, and Athena reads the page's address from the window instead, which works without the add-on.

Firefox tells the address of its page once this is switched on, and Firefox started again: `gsettings set org.gnome.desktop.interface toolkit-accessibility true`. For the exact chat in WhatsApp, Telegram, Instagram, Teams or Google Messages, and to close the thrown tab, it needs the add-on too. Open `about:debugging#/runtime/this-firefox`, choose "Load Temporary Add-on", pick `chrome-addon/manifest.json`, and say yes if Ubuntu asks whether it may talk to Athena. Firefox forgets it when it closes; to keep it, the add-on has to be [signed by Mozilla](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/).

**3. The phone.** Download `athena.apk` from the [latest release](https://github.com/Lakshay-bleh/Athena/releases) and install it. Open it once and allow the camera. To grab things from the phone too, turn on its accessibility service.

**This app, 3.2, can't scan the laptop's code yet.** Close the window with the picture code, which waits for the next app, and connect the two like this:

1. Install KDE Connect on the laptop (`sudo apt install kdeconnect`, or your system's own way) and on the phone, and pair them there.
2. `kdeconnect-cli -a --id-only` shows the phone's id. Write it into `~/.config/grab-throw/config.json`:

```json
{"phone": "your phone's id", "camera": "auto"}
```

The next app needs neither: it scans the code once, and the two know each other.

To build it yourself instead, you need Gradle 9.3 or newer and the Android SDK: `cd phone-app && gradle :app:assembleRelease`.

**4. Your camera.** A webcam is found by itself. To choose another, on GNOME run `gnome-extensions prefs grab-throw@local` and pick it from the list; elsewhere `athena cameras` lists them. [Which cameras work, and one that is upside down](docs/cameras.md). The shortcut and the sounds can be changed there too. So can the way you grab: a fist, a pinch, or just a key press without any camera. It is all kept in `~/.config/grab-throw/config.json`.

```json
{"camera": "auto"}
```

### Use an old phone as the camera

This is how Athena was first built, with [scrcpy](https://github.com/Genymobile/scrcpy) and `adb` over Wi-Fi. Install `adb`, `ffmpeg`, scrcpy and `v4l2loopback-dkms`, then run `sudo athena/data/webcam-driver.sh`. In `config.json`, take out `camera` and add:

| Setting | What goes there |
|---|---|
| `camera_ip`, `camera_mac` | The camera phone's Wi-Fi address and hardware address |
| `home` | The start of your home network's addresses, such as `192.168.1.` |
| `scrcpy` | Where scrcpy is installed |
| `camera_name` | What messages call it, such as `the Redmi`. Optional. |

The camera phone also needs the small app in `redmi-wake/`, which wakes its screen before the camera opens. Build it like the main one: `cd redmi-wake && gradle :app:assembleRelease`. Run `python3 athena ready.py` to keep both phones connected.

## How it works

```mermaid
flowchart LR
  subgraph Laptop
    K[Super+G] --> P[What is in front?]
    C1[Camera] --> H1[Find the hand]
    H1 --> J{Which screen is<br/>the hand facing?}
    J --> W1[Floating window]
    P --> W1
  end
  subgraph Phone
    C2[Camera] --> H2[Find the hand]
    W2[Floating window] --> O[Open the real thing]
  end
  H2 -- encrypted --> J
  J -- encrypted --> W2
```

Both cameras see the hand, so one judge on the laptop compares them and gives the window to the screen the hand is facing.

The laptop's side is the Python package `athena/`. A file named here without a folder is in it. The few Python files beside this README only pass on what an older installation still asks there; [`athena/moved.py`](athena/moved.py) says which, and until when.

| Part | What it does |
|---|---|
| `throw.py` | One throw from start to end on the laptop |
| `eyes.py`, `hand.py` | Find the hand and turn its path into smooth movement |
| `lens.py` | Finds and opens the webcam: [which ones work](docs/cameras.md) |
| `mine.py` | Your own hand signs for hand control |
| `keys.py` | This keyboard and mouse on the phone |
| `keyed.py`, `locked.py` | What each key means there on desktops other than GNOME; whether this computer is locked |
| `mates.py`, `aim.py` | [Other computers](docs/computers.md): pairing, throwing, catching; and choosing one with the hand |
| `mirror.py` | The phone's screen in a window here, on and off |
| `control.py`, `signs.py` | Hand control: what one finger, two fingers or a thumb mean |
| `carry.py` | Holds the window, talks to the phone, decides which screen the hand is facing |
| `pick.py`, `front.py`, `selected.py` | Work out what is in front on the laptop |
| `bring.py` | Finds the thing the phone was showing and opens it on the laptop |
| `spot.py` | The exact place in it: the second, the words on the page, the route, the variant in a shop, a draft |
| `page.py`, `book.py` | Straighten a page on paper, read handwriting, make documents and booklets |
| `neat.py` | A page of notes, written again in a round hand |
| `scan.py` | Pages scanned on the phone go into the window in front |
| `shelf.py` | All booklets on one shelf |
| `recent.py` | The list of recent throws, kept only on this laptop, and its window |
| `booklet.py` | The open book on the screen: `athena notes [folder] [page]`. Without a folder, the shelf |
| `meet.py` | One picture code that makes the laptop and the phone know each other |
| `iphone.py`, `iphone/` | A page for Safari on an iPhone or iPad, without an app: [how it works](docs/iphone.md) |
| `webcam.py` | The phone as this laptop's webcam and microphone: [what it needs](docs/webcam.md) |
| `door.py` | Takes pages the phone sends without the shortcut |
| `shell-ext/` | GNOME Shell extension that draws the floating window |
| `athena/desks/` | The same for every other Linux desktop: a small program that hears the shortcut and draws the window |
| `headset.py`, `callcard.py` | Move a running call here: the laptop is the phone's Bluetooth headset, paired once with “Calls on the laptop” in the app. The second is the call's window |
| `call.py`, `direct.py` | The other way for a call, only while Wireless debugging is on, and closing what was thrown on the phone |
| `talk.py` | The other way: a call that runs on the laptop goes on at the phone |
| `leaf.py` | The page of a PDF somebody was on, found from the picture of the screen. Needs `pdftoppm` (package poppler-utils), else the file opens at its beginning |
| `heal.py` | Checks all devices after a fault, or when asked, and repairs them |
| `chrome-addon/`, `host.py` | Tell the laptop which tab is open; lift out and close the thrown one |
| `phone-app/` | The Android app: camera, floating window, opening and grabbing |
| `programs.py`, `selected.py`, `front.py` | What the program in front shows; [per program](docs/programs.md) |
| [`apps.json`](phone-app/app/src/main/assets/apps.json) | The apps Athena knows by name; [how to add yours](docs/apps.md) |
| `post.py` | Files, links and words both ways, which go on where they stopped |
| `old_way.py` | Only for a phone app from before that |
| `remote.py` | The phone's battery and music here; the phone as mouse, keyboard and music remote, and the commands it may start |
| `where.py` | Finds the phone again after the network has changed |
| `update.py` | Looks for a new release once a day and puts it in place when you tap |
| `redmi.py`, `redmi-wake/`, `ready.py` | Only for using an old phone as the laptop's camera |
| `__main__.py` | The command `athena`, and how the parts are started |
| `athena/laptop/`, `athena/windows/`, `athena/mac/` | What [Windows](docs/windows.md) and the [Mac](docs/mac.md) do their own way |
| `athena/data/` | The models that find a hand and a face, the sounds, the icons |
| `tests/` | `python -m unittest` runs them all |

## Where it's going

- Any device to any device

The [open issues](https://github.com/Lakshay-bleh/Athena/issues) have the details.

## Join in

Athena was built on one desk, so the most useful help right now is trying it on yours:

- **No code needed.** Try it with [your webcam](https://github.com/Lakshay-bleh/Athena/issues/11), [your phone](https://github.com/Lakshay-bleh/Athena/issues/12), or [your desktop](https://github.com/Lakshay-bleh/Athena/labels/no%20code%20needed), and say what happened. "It didn't find my hand" counts.
- **A first pull request.** [Add an app you use](https://github.com/Lakshay-bleh/Athena/issues/9) to a list. It can be done in the browser.
- **Code.** Pick a [good first issue](https://github.com/Lakshay-bleh/Athena/labels/good%20first%20issue) and read [CONTRIBUTING.md](CONTRIBUTING.md). The tests run without a phone or a camera:

```sh
.venv/bin/python -m unittest test_judge
```

Found a security problem? [Report it privately](SECURITY.md).

## Licence

[MIT](LICENSE) © Lakshay Jain. The hand and face models are Google's MediaPipe models, under Apache 2.0. See [THIRD_PARTY.md](THIRD_PARTY.md).
