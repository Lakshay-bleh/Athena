# Your first throw

After this page you can grab a web page on your laptop, drop it on your phone, and bring one back.

Go through the steps in order. Each step ends with what you should see. If you see something else, read "If this didn't happen" before you go on.

> [!NOTE]
> Athena is an early version. It was built on one desk, and ordinary webcams are little tested. If a step fails and this page doesn't help, please [report it](fix.md#report-a-bug).

## What you need

| You need | Why |
|---|---|
| A laptop with Linux and Python 3.12 or newer | The desktop can be GNOME 46 to 51, Plasma 6, Cinnamon, XFCE, Sway or Hyprland |
| Google Chrome | A small add-on tells Athena which tab is open. [Other browsers](faq.md#which-browsers-work) work too. |
| A webcam | It sees your hand. An [old Android phone](old-phone-camera.md) works too. |
| An Android 11 or newer phone with a 64-bit ARM processor | Most phones of the last years have one |
| Both on the same Wi-Fi | They talk to each other directly |

> [!NOTE]
> The steps show Ubuntu 24.04 with GNOME 46, the one system that is used every day with a real phone. The installer knows the other desktops and says what is different there. Only the shortcut and the settings differ: see [Desktops](../desktops.md), which also says how far each one was tried. For Windows, a Mac or an iPhone, read [what works with it](faq.md#what-works-with-it) first.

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

Your numbers may differ. Python must be 3.12 or newer, and GNOME 46 to 51. A webcam often shows up as two names. The first one is usually the right one.

**If this didn't happen**

- `x11` instead of `wayland`: on GNOME, log out. On the login screen click your name, then the gear in the corner, and choose "Ubuntu". Log in again. On Cinnamon and XFCE it must be `x11`; on Plasma 6 both work.
- `No such file or directory` for `/dev/video*`: the laptop finds no camera. Plug one in, or use an [old phone](old-phone-camera.md).
- `gnome-shell: command not found`: you use another desktop. `echo $XDG_CURRENT_DESKTOP` says which one.
- GNOME 45 or older: it isn't supported.

## Step 2: Put both on the same Wi-Fi

Connect the laptop and the phone to the same Wi-Fi. Guest networks often keep devices apart, so use the normal one.

If your laptop has a firewall, let your phone reach it: Athena listens on a TCP port of its own, the number at `port` in `~/.config/grab-throw/door.json` once a phone is connected, and each throw uses one more port that changes.

## Step 3: Install the laptop side

Start Chrome once before this step, if you never did. The installer only sets up browsers that have been started.

```sh
sudo apt install git
git clone https://github.com/Lakshay-bleh/Athena
cd Athena
./install.sh
```

It looks for what is missing on your system, shows the command that installs it, and runs it. Your password is asked for only then. After that it downloads the hand-finding library, so it can take a few minutes. `./install.sh --check` only looks and changes nothing.

**You should see** at the end:

```text
Done. Log out and in once, then run: gnome-extensions enable grab-throw@local
The phone is set up with the code on the screen. Camera and shortcuts: gnome-extensions prefs grab-throw@local
```

On another desktop the last lines name your shortcut instead, and Sway and Hyprland show one line to add to their settings. Then skip the rest of this step.

On GNOME, log out of the laptop and log in again. Then:

```sh
gnome-extensions enable grab-throw@local
gnome-extensions info grab-throw@local
```

**You should see** a line with `State: ACTIVE`.

**If this didn't happen**

- `Still not there:` and some names: these packages could not be installed. Install them with your system's own tool, then run `./install.sh` again.
- `Athena needs Python 3.12 or newer.`: your system is too old.
- `GNOME 45 isn't supported. …`, or the same about another desktop: the message says what would work.
- `Extension "grab-throw@local" does not exist`: you have not logged out and in yet.
- `State: OUT OF DATE`: your GNOME is newer or older than 46 to 51.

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

For a browser from the Snap store look into `$XDG_RUNTIME_DIR/snap.chromium/grab-throw/`, for a Flatpak into `$XDG_RUNTIME_DIR/app/com.google.Chrome/grab-throw/`, with your browser's name.

**If this didn't happen**

- No `chrome-….sock`: wait half a minute, the add-on tries again by itself. Still nothing? Run `./install.sh` once more, because Chrome may not have been started before the first time. Then restart Chrome.
- No `card.sock`: go back to the end of step 3. On another desktop than GNOME, `athena desk check` says what is missing.

## Step 5: Install the phone app

There are two ways. Pick one.

**A. Ready-made.** On the phone, open the [releases page](https://github.com/Lakshay-bleh/Athena/releases) and download `athena.apk`. Open it. Android asks whether your browser may install apps; allow it.

**B. Built from the source.** This is the newest app. You need Gradle 9.3 or newer, Java 17 and the Android SDK.

```sh
cd phone-app
gradle :app:assembleRelease
adb install app/build/outputs/apk/release/app-release.apk
```

`adb` needs a cable and USB debugging. On Ubuntu, `sudo apt install adb` gets it.

> [!NOTE]
> The two apps can have different signatures. If Android refuses to replace one with the other, uninstall the old one first.

Open Athena on the phone. It lists what it still needs. Tap each line and allow it:

| It asks for | What it is for |
|---|---|
| Hear your notifications | To know when a call is on, and to show notifications on the laptop if you ask for that |
| Float on top | Shows the thrown window over other apps |
| See your hand | Finds your hand with the front camera |
| Grab from this screen | Knows what is open, so you can grab it |
| Find the PDF you're reading | Finds the real file behind a PDF on the screen |

Some phone makers add switches of their own, such as "Stay awake" or "Start by herself". The app lists them when your phone has them.

**You should see** the list get shorter with every switch. Connecting to the laptop comes in the next step.

**If this didn't happen**

- "Grab from this screen" is greyed out: Android protects this switch for apps from outside the store. Hold Athena's icon, tap ⓘ, then ⋮ at the top right, then **Allow restricted settings**. Then go to Accessibility, Installed apps, Athena, and turn it on.
- The app doesn't install: your phone may have a 32-bit processor, which isn't supported.

## Step 6: Connect the phone and choose your camera

On the laptop, open "Athena" from your apps, or run `athena`. Choose **Connect a device**. A picture code appears under "Show my code".

On the phone, open Athena, tap **Connect a device**, then **Scan a code**, and point it at the picture.

It works the other way round too: the phone shows its code, and the laptop scans it or takes the letters below it. More phones and computers are connected the same way, see [Connect a device](../computers.md).

**You should see** both devices say that they are connected. You do this only once.

A webcam is found by itself. To choose another one, run `gnome-extensions prefs grab-throw@local` on GNOME and pick it at "Watch with". On another desktop, `athena cameras` lists them.

**If this didn't happen**

- The phone can't reach the laptop: see [step 2](#step-2-put-both-on-the-same-wi-fi).
- The code ran out: each one works once and for five minutes. Scan the one that is on the screen now.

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
   **You see** the same page open in your browser on the laptop.

**If this didn't happen**

- "Turn on step 4 in the Athena app on your phone, so it can see its own screen.": step 4 is "Grab from this screen". See step 5 above.
- "Only the home screen is open on your phone. …": open something first.
- The laptop's own window was grabbed instead: hold your hand closer to the phone and further from the webcam.

## You did it

- See [everything Athena can do](usage.md).
- Rather press a key than make a fist? See [Without a hand](usage.md#without-a-hand).
- Something not right? [Fix a problem](fix.md).
- Want to change something? [Your first change](first-change.md).
