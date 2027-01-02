# Code tour

After this page you can follow one throw through the code, and you know which file to open for what.

You don't need to read everything. Read the first part once, then use the tables to look things up.

## The parts

| Part | Language | Runs |
|---|---|---|
| Laptop programs, the `.py` files in `athena/` | Python 3.12 or newer | Only during a throw, or when asked |
| `shell-ext/` | JavaScript, inside GNOME | Always. It owns the shortcut and draws the floating window. |
| `athena/desks/` | Python | The same for Plasma, Cinnamon, XFCE, Sway and Hyprland |
| `athena/windows/`, `athena/mac/`, `athena/laptop/` | Python | The same for Windows and the Mac. `athena/laptop/` is what those two share. Only tried on stand-ins. |
| `iphone/` and `iphone.py` | JavaScript and Python | A page for Safari |
| `chrome-addon/` and `host.py` | JavaScript and Python | While Chrome runs. Sleeps until asked. |
| `phone-app/` | Java | Its services wait for a call. The camera only runs in a throw. |
| `redmi-wake/` | Java | Only on an [old phone used as the camera](old-phone-camera.md) |

The laptop programs are in the folder `athena/`, and their tests are in `tests/`. This page names a program without its folder: `throw.py` is `athena/throw.py`. Files with the same names at the top of the repository only point there, for installations from before the move. `athena --help` lists the parts you can start yourself.

Some names in the code are older than the project's name. `grab-throw` is Athena. `S26` is the phone you throw to. `Redmi` is the phone used as the camera.

## The life of one throw

We follow a web page from Chrome to the phone.

```mermaid
flowchart TD
  A["Super+G<br/>start.js: _press"] --> B["throw.py: main"]
  B --> C["Camera<br/>open_camera, eyes.Newest"]
  B --> D["Call the phone<br/>carry.Phone, door.ring"]
  B --> E["What is in front?<br/>pick.choices"]
  D --> F["Opener.answer<br/>Catch opens"]
  C --> G["Find the hand<br/>eyes.Eyes.look, classify"]
  F --> H["Find the hand<br/>Sight, Hand.of"]
  H -- see --> I
  G --> I["Who may grab?<br/>carry.Judge.grab"]
  I --> J["Window lifts off<br/>carry.Carry, card.js: grab"]
  E --> J
  J --> K["Who holds it?<br/>Held.hand, Judge.owner"]
  K --> L["Phone shows it<br/>CardView.enter"]
  L --> M["Hand opens<br/>Carry.land_phone"]
  M --> N["Catch.openNow<br/>Links.open"]
  N -- opened --> O["Carry.opened<br/>the tab closes"]
```

### 1. The key press

GNOME calls `_press()` in `shell-ext/start.js`. It starts `throw.py` and tells it, in up to three JSON lines, what is in front: the window's class and title (`_front`), the clipboard (`_copied`), and a picture of the window (`_shot`).

If a throw is already running, `cancel_other()` in `throw.py` stops it. That is how the second press cancels.

### 2. Everything starts at once

`main()` in `throw.py` does several things side by side, so that you wait as little as possible:

- `open_camera()` opens the webcam. For a camera phone, `start_camera()` runs scrcpy first.
- `carry.Phone` opens a port, makes a key for this throw and calls the phone. `door.ring()` calls it directly. If that isn't heard, `where.py` looks for the phone at other addresses. Only for an app from before all this, `old_way.py` calls through KDE Connect.
- `pick.choices()` works out what to throw, in its own thread.
- The hand models load.

When the camera sees, and the phone's too if it doesn't take long, `sound("on")` plays.

### 3. What is in front

`pick.choices()` returns a list, best first. For Chrome it asks the add-on: `chrome_tabs()` in `pick.py`, through `host.py`, to `tabs()` in `worker.js`. `page()` makes an item of it: the address, the title and the second in a video.

For other apps, `front.py` asks the window through the accessibility interface, the same one that screen readers use. `selected.py` asks Files what is selected. Both run as separate programs, because they need the system's Python.

### 4. The phone wakes up

On the phone, `Line.java` hears the direct call, which ends in `Opener.answer()`. `Grabber.look()` notes what the phone is showing, in case you grab there. Then `Catch` opens: a see-through screen. It connects to the laptop with `Wire.reach()`, starts the front camera, and sends each hand it finds as a `see` message.

### 5. The grab

For each camera picture, `Eyes.look()` finds the hand and `classify()` names its shape. `Gesture` waits for an open hand and then a fist. `Judge.grab()` decides whether the hand is really at the laptop. How this works is in [Hand tracking](hand-tracking.md).

If the phone's camera sees the fist better, the throw goes the other way, and `carry.Bring` takes over instead of `carry.Carry`.

### 6. The window in the hand

`carry.Carry` sends `grab` to the extension over a local socket. `grab()` in `card.js` hides the real window and shows its picture, hanging from your hand. For a tab with neighbours, only the page comes along.

At the same time `Phone.give()` starts to send the page, its picture and any files to the phone. So they are usually there before your hand is.

### 7. From screen to screen

For each picture, `Held.hand()` in `carry.py` takes both cameras' finds and asks `Judge.owner()` who has the window. `whose.py` has checked before that it is still the same hand. When the owner changes from laptop to phone, the card flies off (`off`) and the phone gets `hold`. `CardView` then draws it there.

### 8. The hand opens

`Judge.opened()` says when an open hand counts. Then `Carry.land_phone()` sends `open`. On the phone, `openHand()` waits until everything has arrived, and `openNow()` opens it. `Links.open()` finds the right app for an address.

### 9. The end

The phone answers `opened`. Only now `Carry.opened()` closes the tab: `pick.close_tab()`, back through the add-on. If the phone says `failed`, or nothing for 8 seconds, `Carry.back()` puts the window back.

`clean()` removes the pictures, `note()` writes the [diary](fix.md#the-diary). If something went wrong, `heal.begin()` starts a check.

### The other way

From phone to laptop, the first five steps are the same. Then:

1. `Bring` asks the phone with `grab`. `lift()` and `give()` in `Catch.java` send the picture and what `Grabber` found: the app, the title, the address. `Page.java` decides which text on the screen is the title.
2. `find()` in `bring.py` looks for the same thing on the laptop, while you carry.
3. When you open your hand, `Bring.land_laptop()` calls `show()` in `bring.py`. A file goes through `parcel.py` first.
4. The phone gets `landed` and goes to its home screen.

### By key

`throw.py send` and `throw.py fetch` go through `by_key()` and `Held.by_itself()`. It is the same carry, without the camera and the judge.

## Laptop

### The throw

| File | What it does | Look at |
|---|---|---|
| `throw.py` | One throw from start to end | `main`, `classify`, `Gesture`, `by_key`, `problem`, `note` |
| `carry.py` | The window in the hand, the line to the phone, the judge | `Phone`, `Judge`, `Held`, `Carry`, `Bring`, `Card` |
| `eyes.py` | Finds the hand in a picture, also a dark or small one | `Eyes`, `Moving`, `Newest`, `too_dark` |
| `whose.py` | Whether it is the hand that grabbed, and the fist bump | |
| `teach.py` | Learns your own limits for open and fist | |
| `lens.py` | Finds and opens the webcam | `trouble`, `why` |
| `aim.py` | Choosing another computer below the window | |
| `hand.py` | How directly a hand faces the camera, and its smooth path | `score`, `Smooth`, `Follow`, `Real` |
| `own.py` | Reads the settings, puts names into messages | `words` |
| `later.py` | Keeps a throw for a phone that is away | `can`, `put` |
| `undo.py` | Takes the last throw back | |
| `diary.py`, `recent.py` | What happened, for finding faults; the last throws, for looking one up | |

### What to send, what to open

| File | What it does | Look at |
|---|---|---|
| `pick.py` | Decides what is thrown from the laptop. Reads the list of apps. | `choices`, `from_app`, `page`, `selected_item`, `chrome_tabs`, `close_tab` |
| `front.py` | Asks the window in front for its address, file or text | `look`, `share`, `main` |
| `selected.py` | Asks Files what is selected | `main`, `scan` |
| `bring.py` | Finds and opens what the phone was showing | `find`, `show`, `ask_later`, `coverage`, `sites` |
| `parcel.py` | A file on its way from the phone | `Parcel`, `safe`, `order` |
| `bundle.py` | Several files, or a folder, in one throw | |
| `programs.py` | What programs say about the place you are at in a file | |
| `spot.py`, `leaf.py` | The exact place: the second, the words, the page of a PDF | |
| `chat.py`, `box.py` | The same chat; whether you are typing in a box | |

### The way to other devices

| File | What it does | Look at |
|---|---|---|
| `home.py`, `frame.py` | Athena's one window, and what a page in it is | `PAGES`, `missing`, `Page` |
| `meet.py` | The page with the code | |
| `where.py`, `phone.py` | Where the phone is now | `find`, `address` |
| `post.py`, `scan.py`, `news.py` | What comes and goes between throws: files, pages, notifications | |
| `asone.py`, `remote.py`, `webcam.py` | One clipboard, finding each other, the laptop from the phone, the phone as webcam | |
| `mates.py` | Other computers | |
| `old_way.py` | KDE Connect, for phone apps from before all this | `send`, `follow` |

### Paper

| File | What it does | Look at |
|---|---|---|
| `door.py` | Takes pages from the phone without the shortcut | `setup`, `serve`, `visit`, `ring` |
| `page.py` | Makes a photo of a page straight, reads handwriting, writes documents | `flat`, `figures`, `reader`, `read`, `document` |
| `book.py` | Collects pages into a booklet | `add`, `pdf`, `read`, `finish` |
| `neat.py` | Clean and cute notes | `clean`, `layout`, `read`, `cute` |
| `booklet.py` | The open book on the screen | `app`, `Draw`, `bend`, `main` |
| `shelf.py` | All booklets on one shelf | `booklets`, `window` |

### Hand control

| File | What it does | Look at |
|---|---|---|
| `control.py`, `signs.py`, `mine.py` | Hand control, what each sign means, and your own signs | |
| `keys.py`, `keyed.py`, `locked.py` | This keyboard and mouse on the phone | |
| `mirror.py` | The phone's screen in a window | |

### Calls and care

| File | What it does | Look at |
|---|---|---|
| `headset.py`, `callcard.py` | A running call comes here over Bluetooth, and its window | |
| `talk.py` | A call that runs here goes on at the phone | |
| `update.py` | Looks for a new version | |
| `call.py` | The other way for a call, over Wireless debugging, when that is open | `move`, `Sound`, `Screen` |
| `direct.py` | Wireless debugging: pairing, and closing the thrown app | `window`, `serial`, `close` |
| `checkup.py` | "Check & fix" as a page in the window | `steps`, `summary` |
| `heal.py` | "Check & fix" | `check`, `DEVICES`, `begin` |
| `ready.py` | Keeps the phones connected | `main`, `link_redmi`, `camera_ok` |
| `redmi.py` | Wakes the camera phone and repairs its link | `wake`, `relink`, `unstick` |

### Setup and checks

| File | What it does |
|---|---|
| `install.sh` | Sets up the laptop side |
| `athena/data/webcam-driver.sh` | Loads the virtual webcam, for a camera phone |
| `athena/data/redmi-cam.sh` | Turns the camera phone into a webcam for meetings |
| `athena/data/no-direct-wifi.sh` | Refuses direct Wi-Fi links that die silently |
| `check_apps.py` | Checks the list of apps: `check`, `online` |
| `requirements.txt` | The Python libraries |
| `hand_landmarker.task`, `face.tflite` | The models for hand and face |
| `sounds/` | The sounds |

## GNOME extension

| File | What it does | Look at |
|---|---|---|
| `shell-ext/extension.js` | Loads the others fresh each time, so a new version needs no new login | `Loader` |
| `shell-ext/start.js` | Shortcuts, and what is in front | `_press`, `_front`, `_copied`, `_shot` |
| `shell-ext/card.js` | The floating window, the sign, the paper plane, the parcel | `Card`, `Plane`, `Parcel` |
| `shell-ext/keys.js`, `board.js`, `undo.js`, `away.js` | Keyboard for the phone, one clipboard, the Undo button, locking when the phone leaves | |
| `shell-ext/prefs.js` | The settings window | `fillPreferencesWindow`, `_shortcut` |
| `shell-ext/schemas/` | The shortcuts, as GNOME settings | |
| `shell-ext/update.sh` | Puts your changes in place without a new login | |

## Chrome add-on

| File | What it does | Look at |
|---|---|---|
| `chrome-addon/worker.js` | Tells which tabs are in front, shows a neighbour, closes the thrown one | `tabs`, `lift`, `putBack`, `close` |
| `chrome-addon/spot.js` | The exact place on the page you grab | |
| `chrome-addon/chats.js` and one file for each chat site | Which chat is open, and opening it again | |
| `chrome-addon/manifest.json` | Its name and rights | |
| `host.py` | Stands between Chrome and the laptop programs | `message`, `answer` |
| `boxed.py` | The same for browsers in a Snap or Flatpak | `setup`, `sockets`, `command` |

## Phone app

All in `phone-app/app/src/main/java/in/grabthrow/helper/`.

### The throw

| File | What it does | Look at |
|---|---|---|
| `Opener.java` | Starts the catch. Also hears the phone's notifications. | `answer` |
| `Line.java` | Hears the laptop's direct call | `start`, `answer` |
| `Catch.java` | The see-through screen of a throw: camera, line, opening | `listen`, `look`, `lift`, `give`, `openNow` |
| `Wire.java` | The encrypted line | `reach`, `send`, `read` |
| `Sight.java` | Finds the hands in the camera's picture | |
| `Hand.java` | The same hand rules as on the laptop | `of`, `score`, `Follow`, `Smooth` |
| `Warm.java` | Keeps the models loaded for a few minutes | `up`, `get`, `rest` |
| `CardView.java` | The floating window on the phone | `enter`, `hold`, `leave`, `open` |
| `Parcel.java` | The small window while a file is on its way | `draw` |

### What is on the screen, and opening things

| File | What it does | Look at |
|---|---|---|
| `Grabber.java` | The accessibility service: which app, its texts, a picture | `look`, `read`, `shoot` |
| `Page.java` | Picks the title, search or address from the texts on a screen | `judge`, `address` |
| `Shown.java` | Finds the file behind an open PDF | `find`, `match` |
| `Links.java` | Opens an address in the right app. Reads the list of apps. | `open`, `app`, `missing`, `closed` |
| `Film.java` | A small player that starts at a second | `onCreate` |
| `Pages.java` | A small PDF reader that starts at a page | `onCreate` |

### Two phones, a TV, calls

| File | What it does |
|---|---|
| `Pairing.java`, `Friends.java`, `Let.java` | The code, the paired phones, and who may throw here |
| `Between.java`, `Judge.java` | Leads a throw between two phones. The judge is the laptop's, in Java. |
| `Tv.java` | The receiving screen on a TV |
| `Headset.java`, `Talk.java`, `Voice.java` | Calls |
| `Later.java`, `Undo.java`, `Start.java` | Waiting throws, undo, and starting from the phone |
| `Arrived.java`, `Post.java`, `Posting.java`, `Share.java` | Files, links and text between throws |

### Paper and home

| File | What it does | Look at |
|---|---|---|
| `Main.java` | The home screen, in four pages | |
| `Setup.java`, `Brand.java` | What this phone still needs, and the switches each maker adds | `steps` |
| `Care.java` | The phone's part of "Check & fix" | `look` |
| `Capture.java` | Takes a picture of a page and reads its print | `take`, `read`, `send` |
| `Paper.java` | Puts the pieces of text in reading order | `order`, `text`, `corners` |
| `Plane.java` | Folds the page into a paper plane | `fly`, `comeBack` |
| `Door.java` | Sends a page to the laptop | `learn`, `bring` |
| `Tile.java` | "Capture a page" in the quick settings | `onStartListening` |
| `Face.java` | The drawn face | `onDraw` |

Beside the code: `assets/apps.json` is the list of apps, also read by the laptop. `phone-app/app/src/debug/` holds `Look.java`, which plays the laptop's part in test builds.

## Camera phone app

In `redmi-wake/app/src/main/java/in/grabthrow/wake/`.

| File | What it does |
|---|---|
| `Wake.java` | Turns the screen on for a while |
| `Keep.java` | Switches Wireless debugging on again when it went off |
| `Boot.java` | Starts `Keep` after a restart |

## Tests

| File | What it checks | Needs |
|---|---|---|
| `test_judge.py` | Almost everything: who holds the window, what is picked, what is opened, files, paper. With made-up hands, a stand-in card and a stand-in phone. | Python. Some parts need `javac`. |
| `test_heal.py` | "Check & fix" | Python |
| `test_home.py` | The window and its pages | Python |
| `test_direct.py` | Wireless debugging: pairing, closing the right app | Python |
| `tests/hands-test/` | Example hands. Laptop and phone must judge them alike. | `javac` |
| `tests/screen-test/` | 30 phone screens as text, and what `Page.java` should find on them. `PaperTest.java` checks reading order and is run by hand. | `javac` |
| `check_apps.py` | The list of apps | Python |
| The other `test_*.py` | One part each, named after it: `test_whose.py`, `test_lens.py`, `test_later.py` … | Python. Some need more, and say so. |
| `phone-app/app/src/test/` | Parts of the app that need no Android | Gradle |

```sh
.venv/bin/python -m unittest tests.test_judge tests.test_whose tests.test_heal tests.test_direct
```

For each pull request, GitHub runs only `test_judge`, and checks that `install.sh` and the add-on have no typing mistakes: `.github/workflows/tests.yml`.

## Try your change

| You changed | Do this |
|---|---|
| A `.py` file | Nothing. The next throw uses it. |
| `shell-ext/` | `./shell-ext/update.sh` |
| `athena/desks/` | Log out and in, or run `./install.sh` again |
| `chrome-addon/` | Click the round arrow on its card in `chrome://extensions` |
| `phone-app/` | Build and install it again: see [the tutorial](tutorial.md#step-5-install-the-phone-app) |
| `apps.json` | The laptop uses it at once. The phone needs a new build. |

Next: [Your first change](first-change.md), or [Protocol](protocol.md) for the messages between the parts.
