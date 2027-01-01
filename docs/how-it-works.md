# How Athena works

This page follows one throw from the key press to the landing. It is for somebody who wants to change the code and doesn't know it yet. Parts are called by their name: `carry` is the Python module of that name, `Catch` the Java class in the phone app.

Three ideas explain most of it:

1. **Nothing watches until you ask.** The shortcut starts a program, and when the throw is over the program ends. The cameras run only in between.
2. **One judge.** Both devices see your hand, but only the laptop decides which screen it means. The phone says what it sees and does what it is told.
3. **Nothing leaves before it has arrived.** The laptop closes the page only after the phone said that it opened there.

Some old names are still in the code. `grab-throw` is Athena, `S26` is the phone, `Redmi` is an old phone used as the laptop's camera.

## One throw

This is a web page on its way from a laptop with GNOME to a phone.

```mermaid
sequenceDiagram
  participant D as Desktop part
  participant T as throw
  participant P as Phone app
  D->>T: key pressed, and what is in front
  par at the same time
    T->>T: start the camera, load the hand finder
  and
    T->>T: work out what to send
  and
    T->>P: call: an address and a key
  end
  P->>T: ready, and my camera sees
  T->>D: sound: show your hand
  T->>D: open hand, then a fist: lift the window
  T->>P: the page, its picture, any files
  P->>T: I see the hand (many times a second)
  T->>P: the hand is yours now: show the card
  T->>P: the hand opened: open it
  P->>T: opened
  T->>D: close the tab
```

**The key.** The desktop part owns the shortcut. On GNOME it is an extension in JavaScript; for other desktops it is the `desks` helper. It starts `throw` and hands over what is in front: which window, what was copied, and a picture of the window. A second press stops the throw that is running.

**Everything at once.** `throw` opens the camera, calls the phone, loads the hand finder and looks for what to send, all side by side. When the laptop's camera sees you hear the sound. The phone's camera is waited for only briefly.

**What to send.** `pick` makes a list, best first:

1. files selected in the file manager
2. something copied in the last 20 seconds
3. what the window in front shows: the page, the file, the song, the same app on the phone
4. a picture of that window
5. a tab or a song that is playing
6. something copied earlier

It asks the browser add-on for the address of a page, and `front` asks other windows through the accessibility interface that screen readers use. Private windows and password managers stay where they are.

**The grab.** Each camera picture goes to `eyes`, which finds the hand, and to `classify`, which names its shape. An open hand and then a fist is a grab. From now on the real window is hidden and a small card hangs from your hand. The page, its picture and its files already travel to the phone, so they are mostly there before your hand is.

**The carry.** For every picture the judge decides who has the card. When that changes, it flies off one screen and comes in on the other. It is never on both.

**The landing.** You open your hand at the phone. The laptop says `open`, the phone waits until everything has arrived, opens it, and says `opened`. Only then the laptop closes the tab, and only if the tab still shows the same address. Files are copied. They are never moved or deleted.

**The other way** is the same with the roles changed. The phone sends a picture of its screen and what it knows about it: the app, the title, an address, what is playing. `bring` looks for the same thing on the laptop while you carry it, from the exact address down to a plain picture, and opens it when your hand opens there.

## Which screen the hand means

Both cameras can see the same hand, so each gives it a score:

```text
score = size × middle × (0.3 + 0.7 × facing²) × (0.85 + 0.3 × face)
```

| Part | It is high when |
|---|---|
| size | the hand is near |
| middle | it is in the middle of the picture |
| facing | the palm or the back of the hand looks straight at the camera |
| face | your face looks at this camera too |

A phone in front of you sees a larger hand than a webcam at the edge of the desk. So each score is divided by what that camera usually gives. This usual value is learned, a little at every grab.

Then `Judge`, in `carry`, compares:

```mermaid
flowchart TD
  A[A new picture from either camera] --> B{Who sees the hand?}
  B -- only one --> C[That screen gets it,<br/>sooner if it sees well]
  B -- both --> D{Is a hand open?}
  D -- yes --> E[Nothing changes:<br/>you are letting go]
  D -- no, a fist --> F{Is the other score<br/>1.15 times higher<br/>for 0.08 seconds?}
  F -- yes --> G[The card changes screens]
  F -- no --> E2[It stays]
  B -- nobody --> H[It waits: 12 s on the laptop,<br/>90 s on the phone]
```

The margin and the short wait keep the card from jumping back and forth. An open hand never moves it while both cameras see, because it would otherwise jump just as you let go.

To let go, the hand must be open for 0.2 seconds after a clear fist, or 0.45 seconds without one. A fist that moves very fast is a blur and can look open, so it doesn't count.

`whose` adds one more rule: only the hand that grabbed may put the thing down, or a hand it was given to with a fist bump. It goes by left or right, by the path of the hand and by when it closed. This is a safeguard against a second hand in the picture. It doesn't prove who somebody is.

Other computers and TVs have no camera in the throw. Their names appear in a row below the card, and moving the hand sideways picks one (`aim`).

Between two phones no laptop is needed. There the phone that starts is the judge, with the same rules in Java.

## The encrypted line

Athena has no server. The devices talk directly, over the network they share.

### Keys

| Key | Made | Kept | Used for |
|---|---|---|---|
| The code's secret | New for each code on the laptop's screen | Until the code is used or its window closes | Handing the pairing key to the phone |
| The pairing key | When the laptop is set up | On both devices | Proving who calls, and making visit keys |
| A visit key | From the pairing key and 32 random bytes, 16 from each side | For one connection | The short call to the phone, and the phone's visits to the laptop |
| The throw key | 32 random bytes for each throw | Until the throw ends | Everything in the throw |

```mermaid
flowchart LR
  Q[Code on the screen] -- hands over --> P[Pairing key]
  P -- "+ random bytes" --> V[Visit key]
  V -- protects the call that carries --> T[Throw key]
  T --> X[Hands, pictures, files]
```

So the throw key never travels in the open: the laptop calls the phone on a line that is already sealed with a visit key. Phone apps from before the code learn of a throw through a [KDE Connect](https://kdeconnect.kde.org/) ping instead, which has its own encryption.

Each pair has a key of its own. That goes for two phones and for two computers too.

### Messages

Each message is sealed with AES-256-GCM, which hides it and shows if it was changed. In front stands its length, in 4 bytes. Both sides count their messages, and the count goes into the seal without being sent. A message that is repeated, missing or changed doesn't open, and the connection ends. Someone who finds the open port but has no key fails at the first message.

Three kinds exist: a JSON message, a picture, and a piece of a file. `Phone` in `carry` and `Wire` in the app are the two ends.

Your camera's picture doesn't go over this line in a throw. What the phone sends about your hand is its shape, its place and its score, as numbers. Three features do send a camera picture, and only when you use them: a page on paper that you photograph, an old phone as the laptop's camera, and the phone as a webcam. The old phone's picture travels through scrcpy and `adb`, not over Athena's line.

### What it doesn't protect against

- Visit keys come from the pairing key alone. Somebody who recorded your network and later steals that key from a device could read what they recorded.
- A device that is taken over can read what is thrown to it.
- Nobody outside the project has reviewed this yet.

Found something? Please [report it privately](../SECURITY.md).

## What each part is for

### On the laptop

| Part | What it is for |
|---|---|
| `throw` | One throw from start to end |
| `eyes`, `hand` | Find the hand; score it and smooth its path |
| `lens` | Finds and opens the webcam |
| `carry` | The judge, the card in the hand, the line to the phone |
| `whose`, `aim` | Whose hand it is; which other computer it means |
| `pick`, `front`, `selected`, `programs` | What is in front, and what of it can go along |
| `bring`, `parcel` | Find and open what the phone was showing; take in its files |
| `spot` | The exact place in it: the second, the words, the route |
| `door` | Takes what the phone sends between throws |
| `meet`, `where` | Pair with the code; find the phone when its address changed |
| `mates` | Other computers |
| `later`, `undo` | Keep a throw for a phone that is away; take the last one back |
| `heal`, `diary` | Look for faults and repair them; note what happened |
| `control`, `signs`, `keys`, `mirror` | Hand control, and working with the phone from here |
| `page`, `book`, `booklet`, `shelf`, `neat` | Pages on paper, and the notebooks |
| `headset`, `call`, `talk` | Calls that change device |
| `own` | Reads the settings |

### On the desktop

| Part | What it is for |
|---|---|
| The GNOME extension | The shortcuts, what is in front, the card on the screen |
| `desks` | The same for Plasma, Cinnamon, XFCE, Sway and Hyprland |
| `windows`, `mac`, `laptop` | The same for Windows and the Mac; `laptop` is what those two share |
| `iphone` | A page for Safari, instead of an app |
| The browser add-on and `host` | Which tab is open, its place, and closing it |

### On the phone

| Part | What it is for |
|---|---|
| `Line` | Hears the laptop's call |
| `Catch` | The see-through screen of a throw: camera, card, opening |
| `Sight`, `Hand`, `Warm` | Find the hand, with the same rules as the laptop |
| `Wire`, `Door` | The sealed line; the way to the laptop between throws |
| `Grabber`, `Page`, `Shown` | What the phone is showing, its title, the file behind it |
| `Links` | Opens an address in the right app |
| `Pairing`, `Friends`, `Between`, `Judge` | Throws between two phones |
| `Setup`, `Care` | What the phone still needs, and looking after itself |

The list of known apps, `apps.json`, is one file that both sides read.

## When something fails

The rule is: the window goes back to where it was, and you hear why.

| What happens | What Athena does |
|---|---|
| No hand for 10 seconds | The camera goes off, and a message says what it saw |
| The camera stops giving pictures | Opens it again, up to three times |
| The phone isn't heard | Calls again for some seconds and looks for it at other addresses |
| The phone is away | A link, text or file can wait up to a day and land when it is back. Secrets, apps and calls don't wait |
| The phone can't open it, or says nothing for 8 seconds after it got everything | The window goes back |
| The connection breaks | The same. An unfinished file never takes the name of a finished one |
| The phone's camera is used by another app | Only the laptop watches. Carrying the fist out of its picture sends |
| The program itself crashes | The desktop part notices that the line to it closed, and puts the window back |
| Something hangs | A timer stops the camera after 260 seconds |
| It landed, but you didn't want it | Undo, for 10 seconds |

After a fault `heal` looks at the laptop and the phone, repairs what it can, and speaks up only if it repaired something or needs you. `diary` keeps the last 300 lines without titles, links or file names. It is the first place to look:

```sh
tail -n 20 ~/.cache/grab-throw/diary.log
```

## What has been tried, and what hasn't

Daily use is one desk: GNOME 46 on Ubuntu with one Galaxy S26. Other desktops were tried without a phone, each as far as [Desktops](desktops.md) says. [Windows](windows.md) and the [Mac](mac.md) were tried only on stand-ins, and no [iPhone](iphone.md) has opened the page yet. Not every app in the list was tried on both sides. If it behaves differently for you, [please say so](https://github.com/Lakshay-bleh/Athena/issues/new/choose).

Most of the rules on this page have a test with made-up hands, in `test_judge` and `test_whose`. You need no camera and no phone to run them:

```sh
.venv/bin/python -m unittest tests.test_judge tests.test_whose
```
