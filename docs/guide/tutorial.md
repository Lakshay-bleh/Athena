# Your first throw

After this page you can grab a web page on your laptop, drop it on your phone, and bring one back.

Go through the steps in order. Each step ends with what you should see. If you see something else, read "If this didn't happen" before you go on.

> [!NOTE]
> Athena is an early version. It was built on one desk, and ordinary webcams are little tested. If a step fails and this page doesn't help, please [report it](fix.md#report-a-bug).

## What you need

| You need | Why |
|---|---|
| A laptop with Ubuntu 24.04, GNOME 46 on Wayland and Python 3.12 | GNOME is the desktop. Wayland is the part that draws windows. Athena is made for these versions. |
| Google Chrome | A small add-on tells Athena which tab is open |
| A webcam | It sees your hand. An [old Android phone](old-phone-camera.md) works too. |
| An Android 11 or newer phone with a 64-bit ARM processor | Most phones of the last years have one |
| Both on the same Wi-Fi | They talk to each other directly |

## Step 1: Check the laptop

Open a terminal (press `Super`, the Windows key, and type "terminal"). Run each line:

```sh
lsb_release -ds
gnome-shell --version
echo $XDG_SESSION_TYPE
python3 --version
ls /dev/video*
```

**You should see** something like this:

```text
Ubuntu 24.04.3 LTS
GNOME Shell 46.0
wayland
Python 3.12.3
/dev/video0  /dev/video1
```

The last number of a version may differ. A webcam often shows up as two names. The first one is usually the right one.

**If this didn't happen**

- `x11` instead of `wayland`: log out. On the login screen click your name, then the gear in the corner, and choose "Ubuntu". Log in again.
- `No such file or directory` for `/dev/video*`: the laptop finds no camera. Plug one in, or use an [old phone](old-phone-camera.md).
- Another GNOME version: the desktop part is made for GNOME 46 and will not load.

## Step 2: Pair the phone in KDE Connect

[KDE Connect](https://kdeconnect.kde.org/) links phones and computers. Athena uses it to find your phone.

On the laptop:

```sh
sudo apt install kdeconnect
```

On the phone, install KDE Connect from the Play Store or F-Droid and open it. Your laptop appears in its list. Tap it, choose the button to pair, and accept on the laptop.

Now check:

```sh
kdeconnect-cli --list-available
```

**You should see** your phone, with the words `(paired and reachable)`.

**If this didn't happen**

- The list is empty: see that both devices are on the same Wi-Fi. Guest networks often keep devices apart. Then run `kdeconnect-cli --refresh` and check again.
- The phone is there but not paired: run `kdeconnect-cli --list-devices` to see its id, then `kdeconnect-cli --pair -d THE_ID`, and accept on the phone.
- You use a firewall: allow ports 1714 to 1764, TCP and UDP. Athena itself also needs incoming TCP connections from your phone, on a port that changes with each throw.

## Step 3: Install the laptop side

Start Chrome once before this step, if you never did. The installer only sets up browsers that have been started.

```sh
sudo apt install git adb python3-venv python3-gi python3-gi-cairo python3-numpy gir1.2-atspi-2.0 libglib2.0-bin
git clone https://github.com/Lakshay-bleh/Athena
cd Athena
./install.sh
```

It downloads the hand-finding library, so it can take a few minutes. It needs no password. `python3-gi-cairo` and `python3-numpy` draw the [booklets](paper.md#booklets). `adb` is used to install an app you built yourself, for [calls](usage.md#calls), and for a camera phone.

**You should see** at the end:

```text
Done. Log out and in once, then run: gnome-extensions enable grab-throw@local
Pick your phone and camera with: gnome-extensions prefs grab-throw@local
```

Log out of the laptop and log in again. Then:

```sh
gnome-extensions enable grab-throw@local
gnome-extensions info grab-throw@local
```

**You should see** a line with `State: ACTIVE`.

**If this didn't happen**

- `ensurepip is not available`: `python3-venv` is missing. Run the `apt` line again, then `./install.sh`.
- `glib-compile-schemas: not found`: `libglib2.0-bin` is missing. Same cure.
- `Extension "grab-throw@local" does not exist`: you have not logged out and in yet.
- `State: OUT OF DATE`: your GNOME version is not 46.

> [!TIP]
> Did you move the folder later? Run `./install.sh` again from its new place. It is safe to run as often as you like.

## Step 4: Add the Chrome add-on

1. Open `chrome://extensions` in Chrome.
2. Turn on **Developer mode** at the top right.
3. Click **Load unpacked** and choose the `chrome-addon` folder inside `Athena`.

**You should see** a card named "Grab and Throw", switched on.

To check the link between Chrome and the laptop:

```sh
ls $XDG_RUNTIME_DIR/grab-throw/
```

**You should see** `card.sock` (the desktop part is there) and a name like `chrome-12345.sock` (Chrome is there).

**If this didn't happen**

- No `chrome-….sock`: wait half a minute, the add-on tries again by itself. Still nothing? Run `./install.sh` once more, because Chrome may not have been started before the first time. Then restart Chrome.
- No `card.sock`: go back to the end of step 3.

## Step 5: Install the phone app

There are two ways. Pick one.

**A. Ready-made.** On the phone, open the [releases page](https://github.com/Lakshay-bleh/Athena/releases) and download `athena.apk`. Open it. Android asks whether your browser may install apps; allow it.

**B. Built from the source.** This is the newest app. You need Gradle 9.3 or newer, Java 17 and the Android SDK.

```sh
cd phone-app
gradle :app:assembleRelease
adb install app/build/outputs/apk/release/app-release.apk
```

> [!NOTE]
> The app in release 0.2.0 (app version 3.2) is older than this guide. It can grab and catch, which is all this tutorial needs. Paper, key-only throws, continuing videos and the new home screen are only in the newer source. The two apps can have different signatures. If Android refuses to replace one with the other, uninstall the old one first.

Open Athena on the phone. It lists what it still needs. Tap each line and allow it:

| Newer app | App in release 0.2.0 | What it is for |
|---|---|---|
| Hear the laptop calling | 1. Notification access | Notices when the laptop starts a throw |
| Float on top | 2. Appear on top | Shows the thrown window over other apps |
| See your hand | 3. Camera | Finds your hand with the front camera |
| Grab from this screen | 4. Read this screen | Knows what is open, so you can grab it |
| Find the PDF you're reading | not there | Finds the real file behind a PDF on the screen |

**You should see** the list disappear when everything is on. The older app says "Ready. Press Win+G on the laptop, then grab on either screen." Win is the Super key.

**If this didn't happen**

- "Grab from this screen" is greyed out: Android protects this switch for apps from outside the store. Hold Athena's icon, tap ⓘ, then ⋮ at the top right, then **Allow restricted settings**. Then go to Accessibility, Installed apps, Athena ("Grab and Throw" in the older app), and turn it on.
- The app doesn't install: your phone may have a 32-bit processor, which isn't supported.

## Step 6: Choose your phone and camera

```sh
gnome-extensions prefs grab-throw@local
```

A window opens. Under **Phone**, choose your phone at "Throw to". Under **Camera**, choose your webcam at "Watch with". It saves by itself.

**You should see** both names in the lists. To be sure, look at the file it wrote:

```sh
cat ~/.config/grab-throw/config.json
```

```json
{"phone": "your phone's id", "camera": "/dev/video0"}
```

**If this didn't happen**

- "Install KDE Connect first" or "Pair it in KDE Connect, then open this window again": go back to step 2.
- "No phone yet": the phone isn't paired. Step 2 again.

## Step 7: Throw from the laptop to the phone

Sit so that the webcam sees your hand at about an arm's length. Put some light on it. Close other apps that use the camera. Unlock the phone, leave it on its home screen, and stand it up beside the laptop, so that its front camera can see your hand too.

1. In Chrome, open any article, for example one on [Wikipedia](https://en.wikipedia.org/wiki/Paper_plane).
2. Press **Super+G**.
   **You hear** a rising sound after a few seconds. The cameras are on. The first time takes longest.
3. Hold up an open palm to the laptop.
   **You hear** a short high note. Your hand was seen.
4. Close your hand to a fist.
   **You see** the window shrink and hang from your hand. It follows you.
5. Carry the fist over to the phone.
   **You see** the window leave the laptop and appear on the phone.
6. Open your hand.
   **You see** the article open on the phone, in the site's own app if you have it, otherwise in the browser. The tab on the laptop closes. **You hear** a falling sound when the laptop's camera goes off.

Changed your mind on the way? Open your hand at the laptop and the window goes back. Or press **Super+G** again: that cancels at any moment.

**If this didn't happen**

| What happened | What to do |
|---|---|
| Nothing at all after Super+G | Another program may use this shortcut. Choose another in the settings window. |
| A low buzz and a message | The message says what is wrong. Find it in [Fix a problem](fix.md#messages). |
| Rising sound, but no short note | The camera doesn't see your hand. Come closer, spread your fingers, turn on a lamp. |
| Short note, but the fist does nothing | Close all four fingers fully, and hold it for a moment. |
| The window doesn't go to the phone | Bring your fist right in front of the phone, palm side to it, and turn your face there too. |
| "Your phone didn't answer. Unlock it and check its Wi-Fi." | Unlock the phone. Open Athena there once and see that nothing is left on its list. |

## Step 8: Throw from the phone to the laptop

1. On the phone, open an article in its browser.
2. Press **Super+G** on the laptop and wait for the rising sound.
3. Show your open palm to the phone, then make a fist.
   **You see** the phone's screen shrink into your hand.
4. Carry the fist to the laptop and open your hand.
   **You see** the same page open in a new browser window on the laptop.

**If this didn't happen**

- "Turn on step 4 in the Athena app on your phone, so it can see its own screen.": step 4 is "Grab from this screen". See step 5 above.
- "Only the home screen is open on your phone. …": open something first.
- The laptop's own window was grabbed instead: hold your hand closer to the phone and further from the webcam.

## You did it

- See [everything Athena can do](usage.md).
- Rather press a key than make a fist? See [Without a hand](usage.md#without-a-hand).
- Something not right? [Fix a problem](fix.md).
- Want to change something? [Your first change](first-change.md).
