# Using Athena

After this page you know every way to start, carry, drop and cancel, and what each thing becomes on the other side.

If you have not set it up yet, start with [Your first throw](tutorial.md).

## The three moves

1. **Start.** Press **Super+G** and wait for the rising sound.
2. **Grab.** Show an open palm to the screen you want to take from. Then make a fist.
3. **Let go.** Carry the fist to the other screen and open your hand.

You can take your time. When no camera sees your hand, the window waits: 12 seconds while it is on the laptop, 90 seconds while it is on the phone, so you can walk to another room. One throw can last a little over three minutes.

You have 10 seconds after the sound to show your hand. After that the camera goes off again.

### Which screen

Both cameras look for your hand. The window belongs to the screen your hand is facing. Turn your palm and your face to the screen you mean. How this is decided is in [Hand tracking](hand-tracking.md).

### Cancel

- Open your hand at the screen you took it from. The window goes back.
- Or press **Super+G** again, at any moment.

If something fails on the way, the window also goes back. Files on the laptop are never moved or deleted.

## Ways to grab

Change this in the [settings window](settings.md#the-settings-window).

| Way | How | Good to know |
|---|---|---|
| Fist | Open palm, then close all fingers | The normal way |
| Pinch | Thumb and first finger together grab, apart lets go | For hands that can't close fully. Not tried by a real hand yet. |
| Keys | One key press does the whole throw | No hand and no camera |

### Without a hand

In the settings window, under "Without a hand", choose a shortcut for **Throw to the phone** and one for **Fetch from the phone**. Neither is set at first. One press does the whole throw. No camera is used, on either device. The phone app must be 3.3 or newer, so the one in release 0.2.0 is too old.

### Starting from the phone

> [!NOTE]
> The laptop is ready for this, but it needs phone app 3.12: pressing both volume buttons together, or "Throw" among the quick settings. That app version is not in the source or in a release yet. Until then, start on the laptop.

## From the laptop to the phone

Athena sends the first of these that fits:

1. Files you selected in Files.
2. Something you copied in the last 20 seconds.
3. What is in the window in front.
4. A tab that is playing sound, or a song that is playing.
5. A picture of the window.
6. Something you copied earlier.

| On the laptop | On the phone | What happens on the laptop |
|---|---|---|
| A web page | The same page, in the site's own app or the browser | That one tab closes |
| A YouTube video | The same video at the same second | The tab closes |
| Selected files | Saved in `Downloads/Athena`; the first one opens | Nothing. Files stay. |
| A folder | A zip file | Nothing |
| An open PDF or document | The file, a PDF at the page you were on | The window closes, unless something isn't saved or other tabs are open |
| A video or song file in a player | The file, from the same second | The player closes, or stays open and pauses |
| An app the list knows on both sides | The phone's app | The window closes |
| Another app that the phone has under the same name | The phone's app | The window stays |
| Text in an editor or a terminal, a mail in Thunderbird | A text file | The window stays |
| Copied text | Copied on the phone, ready to paste | Nothing |
| Any other app | A picture of the window | The window stays |

If a window still asks something before it closes, such as whether to save, it does so as always.

If the phone doesn't have the app for a page, it asks: install it, open the website, or not now. Nothing is installed without a tap.

### Files and folders

- Select up to 30 files. For more, put them in a folder and throw the folder.
- A folder you selected can be up to 2 GB. A folder that is only open in Files, with nothing selected, up to 200 MB and 500 files.
- Files on a USB stick or a network folder work too.
- A small window with a bar shows how far a big file is. You can lower your hand; it goes on as long as the file keeps moving.

### PDFs

A PDF opens in Athena's own small reader on the phone, at the page you were on. One tap hands it to your usual PDF app.

### Videos and music

A link to YouTube carries the second you were at. A video or song file opens in Athena's own small player when you were more than 5 seconds in, because many players on phones begin at the start.

### Chats

Telegram chats with a public name, WhatsApp chats opened by number, and Slack channels should open as the same chat. This was not tested with the real apps. Other chats open the app.

## From the phone to the laptop

The phone tells the laptop what is open, and the laptop opens the best thing it can:

1. The page's own address.
2. The meeting with the same code.
3. The exact thing in an app it knows well, such as YouTube or Spotify.
4. What is playing, searched on the app's website.
5. The title on the screen, searched on the app's website.
6. What you typed in the app's search box.
7. The same app on the laptop, or the website that is the app.
8. The website's front page, with a picture of the phone's screen one click away.
9. The picture.

Pages open in a new browser window. If the laptop doesn't have the app, Athena may offer to install it. Nothing is installed without your click.

A PDF or document in a viewer on the phone arrives as the file itself, in `~/Downloads/Athena`. A PDF opens at your page. The phone needs "Find the PDF you're reading" switched on for this. Files that are not documents or pictures are only shown in their folder, never opened.

After it has landed, the phone goes back to its home screen. If you [allowed calls](#calls), the thrown app is closed there instead.

Which app reaches how far is in one list: [Apps](../apps.md).

## Send without a throw

The home screen of the newer phone app has buttons for this. **Snap a page** takes a picture of [a page on paper](paper.md). **Send a file**, **Send photos** and **Send what I copied** hand it to KDE Connect, which does the sending.

## Calls

A meeting that others can join by a link or a code, such as Google Meet, opens on the laptop by its address. Zoom, Teams and Webex should work the same way but have not been tried.

Any other call inside an app can move as it is: the same call, with its sound, the laptop's microphone, and its screen in a window. Nobody has to answer again. Close that window and the call goes back to the phone. Your picture still comes from the phone's camera. Ordinary phone calls stay on the phone.

> [!NOTE]
> Moving a call needs phone app 3.13, which is not in the source or in a release yet. With today's app the call stays on the phone. The steps below are still useful: they let Athena close what you threw.

### Allow it once: Wireless debugging

Wireless debugging is Android's own way for a computer to work with the phone. You allow it for this laptop with a picture code. 
1. On the laptop, install what this needs:

   ```sh
   sudo apt install adb python3-opencv
   ```

2. In the Athena folder, open the window with the picture code. It says "Let calls move here". It also opens by itself the first time you throw a call.

   ```sh
   /usr/bin/python3 direct.py pair
   ```

3. On the phone, turn on Developer options: Settings, About phone, tap "Build number" seven times. On some phones it is under "Software information".
4. Open Settings, Developer options, **Wireless debugging**, and turn it on.
5. Tap **Pair device with QR code** and hold the phone in front of the picture code.

**You should see** "Ready!" in the window. If it says "That didn't work", try again with both devices on the same Wi-Fi.

Android turns Wireless debugging off after a restart. Then calls stay on the phone until you turn it on again.

> [!WARNING]
> Wireless debugging gives a paired computer wide access to the phone. Pair only your own laptop. To take it back, open Wireless debugging on the phone and forget the laptop.

## What the sounds mean

| Sound | Meaning |
|---|---|
| Two rising notes | The camera is on. Show your hand. |
| One short high note | Your open hand was seen. Make a fist. |
| Two falling notes | The camera is off |
| A low buzz, with a message | It didn't work. The message says why. |
| Paper rustling | A page turns in a [booklet](paper.md#booklets) |

With "Sounds" off, a small sign on the screen says the same: "Starting the camera", "Show your open hand", "I see your hand". The camera is never on without a sound or a sign.

## In a dark room

A camera phone turns on its flash. The other phone shows a bright frame. A webcam has no light, so switch on a lamp. You can turn this off with "Light in the dark". It has not been tried in a really dark room.

## During a video call

If another app on the phone is using its camera, only the laptop's camera watches. To send, carry your fist out of the laptop camera's picture, and it lands on the phone. To fetch, bring a fist to the laptop. A sign tells you when this is the case.

## Private apps

- Banks, payments, sign-in codes and passwords: from the phone, only the app's name is sent, never its screen. The laptop opens the app or its website's front page, or nothing.
- From a password manager on the laptop, nothing on the screen is sent. If the list knows the same app on the phone, that app opens there. Otherwise you see "This app keeps your passwords, so it stays on the laptop."
- Private browser windows stay too: "This is a private window, so it stays on the laptop."

The public list marks these apps. If yours is missing, please [add it](first-change.md).
