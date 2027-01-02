# Fix a problem

After this page you can find out why a throw failed, and set it right.

In the messages below, "your phone" and "the webcam" stand for the names you chose in the [settings](settings.md).

## Start here: Check & fix

Open **Athena** in the laptop's app list, then **Check & fix**. Or run this in a terminal:

```sh
athena check
```

It looks at the laptop, the camera and the phone, repairs what it can, and tells you what only you can do. It takes from a few seconds to a minute. It never touches your files or windows.

**You should see** "Having a look…" and then a list, with "Everything works" above it when nothing is wrong.

After a throw that failed, the same check runs by itself. It speaks up only when it repaired something or needs you.

> [!NOTE]
> With the phone app from release 0.2.0 the list always has "Athena on your phone didn't answer. Open it there once", because that app can't answer this question. You can ignore the line if throws work.

| It says | What to do |
|---|---|
| "Ended a throw that was stuck" | Nothing. Throw again. |
| "Started the window helper again", "Started Athena's helpers again" | Nothing. Throw again. |
| "Run install.sh on the laptop once more: its window helper doesn't start" | On other desktops than GNOME. Run `./install.sh` in the Athena folder. |
| "Log out of the laptop and back in once: its window helper doesn't start" | Do that. If it stays, see [Nothing happens](#nothing-happens-after-the-shortcut). |
| "Run install.sh on the laptop once more: a helper doesn't start" | Run `./install.sh` in the Athena folder |
| "The laptop's sound is off, so you won't hear the beep" | Turn the sound up, or switch "Sounds" off to get signs |
| "Open chrome://extensions on the laptop and switch Athena's add-on on" | Do that. The add-on is named "Grab and Throw". |
| Something about the camera | See [The camera](#the-camera) |
| "Choose a camera in Athena's settings" | No camera is chosen |
| "Choose your phone in Athena's settings" | No phone is chosen |
| "Can't reach your phone. See that it is on and on the same Wi-Fi or hotspot, and open Athena there once" | Do that |
| "The laptop's webcam driver isn't loaded. It needs your password, see the README" | Run `sudo athena/data/webcam-driver.sh`. Only for an [old phone as the camera](old-phone-camera.md). |
| "Tap “Calls on the laptop” in Athena on your phone once, so that calls can move here" | Only a tip. See [Calls](usage.md#calls). |
| "This laptop has no Bluetooth, which calls need to move here" | Only for calls |

## By symptom

### Nothing happens after the shortcut

| Cause | Check | Fix |
|---|---|---|
| The desktop part isn't running | On GNOME, `gnome-extensions info grab-throw@local` should say `State: ACTIVE` | `gnome-extensions enable grab-throw@local`, or log out and in once. On other desktops, `athena desk check` says what is missing. |
| The folder was moved | `cat ~/.config/grab-throw/folder` should show where Athena is | Run `./install.sh` in the new place |
| Another program uses the shortcut | Press it in different apps | Choose another: in the settings window on GNOME, [in a file](../desktops.md#what-is-different-from-gnome) elsewhere. On Plasma it is Super+Shift+G. |
| You turned the sounds off | You should see a small sign | |

You can also start a throw by hand, in the Athena folder, and see what it prints. It then doesn't know which window is in front, so use this only to look for errors:

```sh
.venv/bin/python athena throw.py < /dev/null
```

### I hear the sound, but my hand isn't seen

- Come closer. About an arm's length is best.
- Turn on a lamp. Light from behind you is bad, light from the front is good.
- Open your hand flat first, with the fingers apart. A fist alone starts nothing.
- Look at the camera's picture in another app, such as Camera or Cheese. Is it the right camera? Close that app again.

### The window doesn't go to the phone

- Did you grab with one hand and let go with the other? Then you see "That isn't the hand that grabbed it". Use the same hand, or bump fists to hand it over.
- The phone must see your hand. Stand it up so that its front camera looks at you.
- Turn your palm and face to the phone.
- Another app may be using the phone's camera. Then carry your fist out of the laptop camera's picture instead.

### The wrong window or tab was thrown

Athena takes [the first thing that fits](usage.md#from-the-laptop-to-the-phone). Files that are still selected, and things you copied in the last 20 seconds, come before the window in front.

### The page opened, but the tab stayed

The Chrome add-on didn't answer in time, or the page changed its address meanwhile. Look at `chrome://extensions`. The tab stays on purpose when Athena isn't sure it is the one you threw.

### It arrived as a picture

The phone has no app for that window, or Athena couldn't tell what it shows. If the app exists on both sides, [add it to the list](first-change.md).

### A file is slow or stops

Move closer to the router. Large files go on as long as something moves, and stop after a minute of silence.

### "Send to laptop" doesn't work

| Message on the phone | Fix |
|---|---|
| "Press Super+G on the laptop once, so that the two know each other. Then send again." | Do that, and let the phone show up once |
| "The laptop doesn't know this phone any more. Press Super+G there once, then send again." | The same |
| "The laptop didn't answer. It must be on and on the same Wi-Fi." | Wake the laptop. A firewall may also block the port: it is the number in `~/.config/grab-throw/door.json`. |
| "The camera didn't start. Close other camera apps and try again." | Close them |

On the laptop, see whether it waits for the phone:

```sh
systemctl --user status athena-door.socket
```

**You should see** `active (listening)`.

## Messages

### The camera

| Message | Cause and fix |
|---|---|
| "There is no camera here. Plug in a webcam, or use an old phone as one" | No camera was found. `athena cameras` lists what is there. |
| "The camera you chose isn't plugged in. Plug it in, or choose another" | Plug it in, or choose "Any webcam" in the settings window |
| "The camera is in use by “Zoom”. End it there and try again" | The name is that of the other program. Close it. |
| "This account isn't allowed to use the camera. …" | Do what the message says, then log in again |
| "The camera gives no picture. …" | The rest of the message says what to try: another program, a switch or key, or the cable |
| "The camera's picture is black. Is its cover closed, or is it switched off with a key?" | Open the cover, or press the camera key |
| "There is only an infrared camera here, for unlocking with the face. Plug in a webcam" | This camera can't see your hand |
| "This laptop's camera only works through PipeWire and libcamera, and they don't offer it. …" | See [Cameras](../cameras.md) |
| "This camera needs GStreamer. …" | Run the command in the message |
| "The network camera doesn't answer. …", "The network camera answers but gives no picture. …" | Check its address in the settings file |
| "The webcam stopped. Press Win+G again." | The picture broke off. Check the cable. |
| "Webcam driver is not loaded" | Run `sudo athena/data/webcam-driver.sh`. If you have a webcam and see this, `camera` is missing in the settings. |
| "Can't reach the camera phone. Turn on its Wireless debugging once." | The old phone restarted or changed networks |
| "The camera of the camera phone is restarting. Wait for the beep." | Wait up to 45 seconds |
| "The camera of the camera phone is stuck. Restart the camera phone, then turn on its Wireless debugging." | Do that |

### Your hand

| Message | Cause and fix |
|---|---|
| "I couldn't see your hand. Hold it up in front of the webcam or your phone, about an arm's length away." | No hand in ten seconds. See [above](#i-hear-the-sound-but-my-hand-isnt-seen). |
| "I saw your hand, but not open. Show an open palm first, then make a fist." | The open palm comes first |
| "I saw your open hand, but no fist after it. Close your hand fully." | All four fingers must be closed |

### What you throw

| Message | Cause and fix |
|---|---|
| "Nothing to throw" | No window is in front, and nothing is selected or copied |
| "This is a step of a booking or payment, so it stays on the laptop." | On purpose |
| "This note is locked, so it stays on the laptop." | On purpose |
| "This is a private window, so it stays on the laptop." | On purpose |
| "This app keeps your passwords, so it stays on the laptop." | On purpose |
| "31 files is too many at once (most: 30). Put them in a folder and throw the folder." | The number is yours |
| "Couldn't read every selected file. Press Ctrl+C on them, then Win+G." | The Files window didn't answer |
| "Some of these files are gone by now. Select them again." | They were moved or deleted |
| "The file is not there any more, so nothing was sent." | The same |
| "The laptop may not read all of it, so nothing was sent." | You don't have the right to read a file in it |
| "The laptop's disk is full, so nothing was sent." | Make room. A folder is packed first, which needs space. |
| "Sent as a picture" | Not a fault. The phone has no app for this window. |
| "Not all of it moved" | The lines below say what stayed, such as changes you hadn't saved |

### Reaching the phone

| Message | Cause and fix |
|---|---|
| "Your phone is locked. Unlock it, then grab again." | Unlock it |
| "Your phone didn't answer. Unlock it and check its Wi-Fi." | Unlock it. Open Athena there: are all its permissions on? Android may have put the app to sleep; allow it to run in the background. |
| "Allow the camera in the Athena app on your phone." | Open Athena there and tap "See your hand" |
| "Your phone is showing something that lets nothing else in front. Go to its home screen, then grab again." | Do that |
| "Your phone let go of it, so it is back here." | The phone was locked, or another app came in front |
| "Waiting for your phone" | It isn't there now. What you threw [lands when it is back](usage.md#when-the-phone-is-away). |
| "Your phone took too long." | It got everything but didn't say that it opened. Throw again. |
| "Your phone could not open it." | See the messages of the phone below |
| "The laptop has no connection to your phone. Check that both are on the same Wi-Fi." | Guest networks often keep devices apart. If both are on the same one, open Athena on the phone once |
| "Your phone's Wi-Fi kept cutting out, so the file didn't arrive. Move closer to the router and throw again." | Do that |

On the phone itself:

| Message | Cause and fix |
|---|---|
| "No app on this phone opens this. It is saved in Downloads." | Install an app for that kind of file. The file is in `Downloads/Athena`. |
| "This phone doesn't have this app." | It isn't installed |
| "This phone could not open it." | An unexpected fault. Please [report it](#report-a-bug). |

### Fetching from the phone

| Message | Cause and fix |
|---|---|
| "Turn on step 4 in the Athena app on your phone, so it can see its own screen." | Step 4 is the accessibility switch, "Grab from this screen" in the newer app. See [the tutorial](tutorial.md#step-5-install-the-phone-app). |
| "Your phone can't see its own screen. In the Athena app there, turn step 4 off and on." | Android stopped it. Off and on again helps. |
| "Your phone couldn't see what is open there. Try again." | Try again |
| "Only the home screen is open on your phone. Open what you want to bring, then grab it." | Open something |
| "PhonePe keeps this screen private, and there is nothing like it on the laptop. It stays on your phone." | On purpose. The name is that of your app. |
| "Athena may not look for files on your phone yet. Open Athena there and tap "Find the PDF you're reading", then throw it again." | Do that |
| "The file did not come through, so it is still on your phone. Try again." | The Wi-Fi broke off |
| "Take the picture of the page on your phone first, then throw it." | The page camera is open, but no picture was taken |
| "Your phone is still reading the page. Throw it again in a moment." | Wait a second or two |
| "Meet isn't showing the meeting's code, so the call stays on your phone. …" | Tap the meeting's name in Meet, then grab again |
| "The laptop could not open it." | The laptop has no program for it |

### Calls

| Message | Cause and fix |
|---|---|
| "Set calls up once: in Athena on your phone, tap “Calls on the laptop”. This call goes on at your phone." | Do that. See [Calls](usage.md#calls). |
| "The laptop can't reach your phone over Bluetooth. See that Bluetooth is on there." | Switch it on |
| "Your phone has forgotten this laptop. …" | Tap "Calls on the laptop" once more |
| "Switch Bluetooth on on the laptop." | Do that |

### The laptop itself

| Message | Cause and fix |
|---|---|
| "Log out of the laptop and back in once, then this works." | The desktop part isn't running, or an older one still is |
| "The window could not be lifted, so it stays here. Try again." | The same, if it happens every time |
| "Something went wrong, so it stays here. Try again." | A fault in Athena. The [diary](#the-diary) says which. Please [report it](#report-a-bug). |
| "This looks like handwriting, so you got the picture…" | No model that reads handwriting. See [Handwriting](paper.md#handwriting). |

## Look deeper

### The diary

Athena writes one line for each thing that happens:

```sh
tail -n 20 ~/.cache/grab-throw/diary.log
```

It never holds page titles, links or file names. It keeps the last 300 lines. Useful words in it:

| Word | Meaning |
|---|---|
| `ready` | The sound was played. `laptop` and `phone` are the seconds until each camera saw. |
| `no throw` | Nobody made a fist. `pictures` counts what was seen: none, open, fist, between. |
| `carried` | A window was in the hand. `at` is where it ended, `told` what the phone's camera saw on the way. |
| `by key` | A throw without a hand |
| `nothing to throw` | What was in front when nothing fitted |
| `crash` | A fault in the code |
| `check` | What "Check & fix" found |
| `end` | How it ended: `opened`, `back`, `cancelled`, or the message you saw |

### Other logs

```sh
# the desktop part
journalctl --user -b -g grab-throw

# pages that came with "Send to laptop"
journalctl --user -b -u athena-door.service

# the phone app, over a cable with USB debugging on
adb logcat -s GrabCatch
```

> [!WARNING]
> The phone's log can hold more than the diary. Read it before you share it.

## Report a bug

1. Throw once more, so the diary has fresh lines.
2. Open a [new issue](https://github.com/Lakshay-bleh/Athena/issues/new/choose) and choose "Something doesn't work".
3. Say what you did, what you expected and what happened.
4. Say which laptop, phone and camera you have, with their versions.
5. Paste the last lines of the diary. Look through them first.

A hole in the security is different: please [report it privately](../../SECURITY.md).
