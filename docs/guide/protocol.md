# Protocol

After this page you know every message the laptop, the phone and Chrome send each other, well enough to write another client.

All addresses, keys and ids on this page are made up.

## Overview

These are the main connections:

| Name | Who listens | When | Used for |
|---|---|---|---|
| The throw line | Laptop, on a new port each time | From the shortcut to the landing | Hands, pictures, files, everything in a throw |
| The phone's line | Phone, on a port it keeps | While the app's accessibility service is on | The call "a throw begins", and what the laptop asks or sends between throws |
| The door | Laptop, on a port chosen at setup | Always, by systemd | Everything the phone starts: pages, files, a throw, calls |
| Native messaging | Chrome starts `host.py` | While Chrome runs | Asking for tabs, closing one |

```mermaid
sequenceDiagram
  participant L as Laptop
  participant K as KDE Connect
  participant P as Phone
  L->>P: phone's line: "GT1 address port key"
  Note over L,K: only for apps from before the phone's line
  L->>K: ping with the same text
  K->>P: notification
  P->>L: connects to the throw line
  P->>L: ready
  L->>P: hello
  P->>L: looking, see, see, see …
  L->>P: item, picture, files, all
  L->>P: hold
  L->>P: open
  P->>L: opened
```

## What KDE Connect does

- **Pairing.** You trust the phone once, there.
- **Finding the phone.** For such an app, the laptop can read the phone's address from KDE Connect's own open connection.
- **The call, for older apps.** An app that isn't reached on the phone's line, such as the one in release 0.2.0 before its first throw, is called with a KDE Connect ping.
- **Files between throws, for older apps.** They go over KDE Connect itself.

For a newer app none of this is used. The laptop keeps the phone's last address and looks for it in the network they share: `where.py`.

Everything else goes over Athena's own lines.

## The invitation

A throw starts with one line of text:

```text
GT1 192.168.1.20 41234 c29tZS1tYWRlLXVwLWtleS1vZi0zMi1ieXRlcy4uLi4=
```

| Part | Meaning |
|---|---|
| `GT1` | Name and version of this protocol |
| Address and port | Where the laptop waits, for 12 seconds |
| Key | 32 random bytes in URL-safe base64. Used for this throw only. |
| ` K` at the end, optional | A throw without a hand. The phone leaves its camera off. |

The phone connects to that address. It keeps trying for five seconds if the Wi-Fi is just waking up. A stranger who knocks on the port fails at the first message and is dropped.

## Frames

A frame is one sealed message. All of Athena's own lines use the same form:

```text
length    4 bytes, big-endian: how long the rest is
sealed    AES-256-GCM of: kind (1 byte) + body
```

AES-GCM is a cipher that hides a message and also shows if it was changed. It needs a number that is never used twice, the nonce. Here it is 12 bytes: 4 for the side (0 is the laptop, 1 the phone) and 8 for a counter that starts at 0. It is not sent, because both sides count. So a frame that is repeated, missing or out of order doesn't open, and the line ends.

| Kind | Body |
|---|---|
| 0 | A JSON message, in UTF-8. `t` says which. |
| 1 | A picture, JPEG |
| 2 | A part of a file, up to 256 KiB from the laptop |

The laptop accepts frames up to 8 MiB, the phone up to 2 MiB.

The code is `Phone` in `carry.py` and `Wire` in `Wire.java`.

## The throw line: phone to laptop

The phone speaks first.

| `t` | Meaning | Example |
|---|---|---|
| `ready` | The screen is up. `line` is the port of the phone's line. `tells` means it says when its camera sees. | `{"t": "ready", "tells": 1, "line": 40123}` |
| `locked`, `nocamera` | The same, but locked, or without the right to use the camera | `{"t": "locked", "tells": 1, "line": 40123}` |
| `looking` | Its camera sees now | `{"t": "looking"}` |
| `blindfold` | Another app has the camera | `{"t": "blindfold"}` |
| `dark` | The room is dark | `{"t": "dark"}` |
| `see` | A hand. `score` is explained in [Hand tracking](hand-tracking.md#which-screen-the-score); `x` is its place, 0 to 1. Newer apps add `y`, `size`, `side`, `sure`, `k`, `tall`, `near`, and `more` for other hands, so that the laptop can tell [whose hand](hand-tracking.md#whose-hand) it is. | `{"t": "see", "shape": "fist", "score": 0.21, "x": 0.48}` |
| `apps` | Which apps the phone has, at most once a day | `{"t": "apps", "list": [{"package": "org.example.club", "label": "Club"}]}` |
| `opened` | It opened. `how` is `itself`, or `missing` when the phone asks you what to do instead. | `{"t": "opened", "how": "itself"}` |
| `failed` | It didn't open | `{"t": "failed", "why": "This phone could not open it."}` |
| `left` | The phone's screen for the throw is gone | `{"t": "left"}` |
| `pace` | For the diary: how fast the phone found hands | `{"t": "pace", "looks": 28, "look": 24, "card": 90}` |

When something is grabbed at the phone:

| `t` | Meaning | Example |
|---|---|---|
| (kind 1) | The picture of the screen | |
| `what` | What is open there, see below | |
| (kind 2) | The parts of a file, if there is one | |
| `endfile` | That was all of the file | `{"t": "endfile"}` |
| `nofile` | The file couldn't be read | `{"t": "nofile"}` |
| `blind` | The accessibility service is off | `{"t": "blind", "why": "This screen can't be copied."}` |
| `asleep` | It is on, but Android gives it nothing | `{"t": "asleep", "why": "This screen can't be copied."}` |

### What is open

`what` has only the fields the phone is sure of:

```json
{"t": "what", "app": "org.example.videos", "label": "Videos", "title": "How tides work",
 "media": {"app": "org.example.videos", "title": "How tides work", "artist": "Sea School", "at": 83, "long": 600}}
```

| Field | Meaning |
|---|---|
| `app`, `label` | Package and name of the app |
| `title`, `name`, `window`, `subject` | What the screen is about |
| `url`, `link` | An address on the screen |
| `search` | What was typed in the search box |
| `media` | What is playing: `app`, `title`, `artist`, `id`, `uri`, and `at` and `long` in seconds |
| `home` | `true` when only the home screen is open |
| `call`, `meeting` | A call is on, and its code if others can join |
| `route` | `true` while navigating |
| `private` | `true` for banks and passwords. Then only `app` and `label` are sent. |
| `site` | Where an installed web page starts |
| `file`, `size`, `page` | A file follows: name, bytes, and the page you were on |
| `lost` | A document is open, but its file wasn't found (`gone`), or the app may not look for it (`ask`) |
| `paper` | From "Capture a page": `none`, `reading`, `text` or `picture`. Then also `text`, `sure`, `boxes` and `texts`. |

## The throw line: laptop to phone

| `t` | Meaning | Example |
|---|---|---|
| `hello` | The answer to the first word: how you grab, whether light is allowed, and the [door](#the-door). `whose`, `teach` and the version of a newer app may follow. | `{"t": "hello", "grab": "fist", "light": true, "door": {"key": "00ff…", "port": 45678, "name": "laptop.local"}}` |
| `item` | What is being thrown, see below | |
| (kind 1) | Its picture, for the floating window | |
| `file` | A file begins | `{"t": "file", "name": "notes.pdf"}` |
| `endfile` | It ends | `{"t": "endfile"}` |
| `all` | Everything is there | `{"t": "all"}` |
| `hold` | The window is on the phone now. `side` is where it comes in. | `{"t": "hold", "side": "right"}` |
| `drop` | It is on the laptop again | `{"t": "drop", "side": "right"}` |
| `open` | The hand opened. Open it. | `{"t": "open"}` |
| `grab` | The phone's own screen was grabbed. Tell what it is. | `{"t": "grab"}` |
| `landed` | It opened on the laptop | `{"t": "landed"}` |
| `stay` | It stays on the phone | `{"t": "stay"}` |
| `cancel` | The throw is over | `{"t": "cancel"}` |
| `callscreen` | A call's screen moves | `{"t": "callscreen"}` |

A message the phone doesn't know is skipped.

### The item

```json
{"t": "item", "judge": 1, "send": "link", "label": "Paper plane", "size": 0, "at": 0, "page": 0,
 "url": "https://en.wikipedia.org/wiki/Paper_plane", "title": "Paper plane - Wikipedia"}
```

| `send` | Extra fields |
|---|---|
| `link` | `url`, `title` |
| `files` | None. The files follow. |
| `app` | `app` (package names with a space between), `name`, `store` |
| `text` | `text` |
| `tabs` | The pages. Only to an app that said `many` in `ready`. |

`size` is all bytes that follow, `at` the second in a video, `page` the page in a PDF. `judge` tells the app that the laptop decides about the hand.

## The phone's line

The phone listens on a port that it told in `ready`. It lets the laptop start a throw without waiting for a notification.

1. The phone sends 16 random bytes. The laptop sends 16 random bytes and its first frame.
2. Both make the key for this visit: HMAC-SHA256 with the door's key, over `athena line`, the phone's bytes and the laptop's bytes.
3. The laptop sends the invitation. The phone answers twice.

| Direction | Message |
|---|---|
| Laptop | `{"call": "GT1 192.168.1.20 41234 c29t…"}` |
| Phone, at once | `{"t": "heard"}` |
| Phone, within 3 seconds | `{"t": "up"}`, or `{"t": "covered"}` when something there lets no other screen in front |

If the laptop hears nothing for 0.6 seconds, it calls again and looks for the phone at other addresses, up to 10 seconds. The phone starts only once for the same text.

"Check & fix" also asks `{"ask": "health"}` here and expects `{"t": "health", "steps": [{"state": "ok", "text": "…"}]}`.

Other things the laptop asks here, each with `ask`: `awake` (may a waiting throw land?), `post` (files, a link or text follow), `call`, `keys` (keyboard and mouse), `straight` (Wireless debugging), and short ones such as `ring`, `clip`, `battery` and `media`. They are in `Line.java` and `Together.java`.

Paired phones call each other on this line too. Each pair has its own key.

## The door

The door is how a page gets to the laptop without the shortcut. `install.sh` picks a free port and makes a key. systemd, the program that starts services on Linux, holds the port and starts `door.py` when somebody knocks. It ends after 60 quiet seconds.

The phone learns key, port and name from `hello`. It tries the last address first, then the name.

1. The laptop sends 16 random bytes, then the phone does.
2. The key for this visit: HMAC-SHA256 with the door's key, over `athena door`, the laptop's bytes and the phone's bytes.
3. The phone sends frames of the same form as above.

| Direction | Message |
|---|---|
| Phone, optional | `{"t": "plane", "picture": "(JPEG in base64)", "book": "0123456789abcdef", "page": 2, "speed": 1.4, "side": 0.1, "in": 250}`: a small picture for the paper plane |
| Phone | `{"t": "sheet", "book": "0123456789abcdef", "page": 2, "paper": "text", "text": "Dear reader", "sure": 0.94, "boxes": [[0.1, 0.1, 0.9, 0.2]], "texts": [[0.1, 0.1, 0.9, 0.2]]}` |
| Phone | A kind 1 frame: the photo |
| Laptop | `{"t": "kept", "pages": 2}`, or `{"t": "failed", "why": "The laptop's disk is full."}` |

`book` is 16 hexadecimal digits that the phone makes up for each booklet. `boxes` and `texts` say where the paragraphs and the text pieces are: left, top, right, bottom, from 0 to 1.

Two messages that start something:

| Phone asks | Laptop answers |
|---|---|
| `{"t": "check"}` | One `{"t": "step", "device": "laptop", "state": "ok", "text": "…"}` for each finding, then `{"t": "done", "whole": true}` |
| `{"t": "throw"}` | `{"t": "begun", "ok": true, "why": ""}` |

A newer app also sends `later` (a throw that waited), `scan` (pages for the window in front), `post` (files, a link or text), `webcam`, `headset` (setting up calls), `edit` (a page of a notebook), `app` (a newer phone app, please), and what `asone.py` answers, such as the clipboard. `visit()` in `door.py` is the list. The program serves at most 8 visitors at once.

## Timeouts

| What | How long |
|---|---|
| The laptop waits for the phone to connect | 12 s |
| Throw line: Wi-Fi that went away is noticed | About 11 s |
| The phone must say `opened` after it got everything | 8 s |
| A file may stand still | 60 s from the laptop, 15 s from the phone |
| One throw, from the first sound | 260 s; the phone gives up after 240 s |
| Door: first message, later messages | 6 s, 20 s |
| Door: the phone waits to connect, and for an answer | 2.5 s, 25 s |

## Chrome

The add-on in `chrome-addon/` and the laptop talk over [native messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging), Chrome's own way for an add-on to speak with a program. Chrome starts `host.py`, which waits on a local socket, `chrome-<number>.sock`. `pick.py` asks there.

Each message is 4 bytes of length, in the computer's own byte order, and JSON.

| Laptop asks | Add-on answers |
|---|---|
| `"tabs"` | A list of tabs that are in front or playing. Never private ones. |
| `{"do": "lift", "id": 12}` | Shows the tab beside it while the page is carried: `{"ok": true}` |
| `{"do": "back", "id": 12}` | Shows it again: `{"ok": true}` |
| `{"do": "close", "id": 12, "url": "https://example.com/"}` | Closes it, but only if it still has that address: `{"ok": true}` |
| `{"do": "open", "url": "https://example.com/"}` | Opens a tab: `{"ok": true}` |
| `{"do": "spot", "id": 12, "url": "…"}` | The exact place on that page: `{"ok": true, "spot": …}` |
| `chat`, `join`, `write` | Finds a chat, joins a WhatsApp call, puts a draft back: `{"ok": true, "state": …}` |

A tab looks like this:

```json
{"id": 12, "url": "https://example.com/", "title": "Example", "active": true, "audible": false,
 "focused": true, "alone": false, "width": 1200, "height": 700, "windowWidth": 1200, "windowHeight": 820}
```

`alone` means that it is the only tab in its window. If the add-on doesn't answer in 2.5 seconds, Athena goes on without it. When the link breaks, the add-on tries again by itself, at least every 30 seconds.

A browser in a Snap or Flatpak gets its own copy of `host.py`, which runs in the browser's box. Its socket lies in the folder that the box shares with the desktop: `snap.NAME/grab-throw/` or `app/ID/grab-throw/` in `$XDG_RUNTIME_DIR`. Athena asks there only for the browsers listed in `boxed.py`. The helper can't reach `card.sock` from inside, so the add-on's button does nothing there. Firefox as a Snap has the desktop's WebExtensions portal start `host.py` outside.

## The floating window

`throw.py` and the desktop part (the GNOME extension, or `desks/`) talk over another local socket, `card.sock`: one JSON message a line. `carry.py` sends them through its class `Card`.

| Message | Meaning |
|---|---|
| `{"do": "hello"}` | Is somebody there? |
| `{"do": "grab", "x": 0.5, "y": 0.4}` | The window in front lifts off |
| `{"do": "move", "x": 0.6, "y": 0.4}` | It follows the hand. No answer. |
| `{"do": "off", "side": "right"}` | It flies off the screen |
| `{"do": "on"}` | It comes back into view |
| `{"do": "rest", "side": "right"}` | It waits at the edge while no camera sees the hand |
| `{"do": "names", "names": ["Desk"], "on": 0}` | The names of other computers below it |
| `{"do": "back"}` | It returns to its place |
| `{"do": "land"}` | It grows, because the thing opens here |
| `{"do": "close", "window": true}` | The thrown window closes |
| `{"do": "gone"}` | The floating window fades |
| `{"do": "sign", "text": "Show your open hand"}` | A small sign |
| `{"do": "press"}` | The same as pressing the shortcut |

If the program that asked dies, the desktop part puts the window back by itself.
