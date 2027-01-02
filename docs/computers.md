# Connect a device

Every phone and computer with Athena has "Connect a device", in the same place whether something is connected already or not. On a Linux laptop it is a page in the Athena window, or `athena scan`. On Windows it is in the menu beside the clock, on a Mac in the menu bar. In the phone app it stands at the top of each of the four pages. It has two halves:

- **Show my code.** The other device scans it.
- **Scan a code.** The other device shows it.

It doesn't matter which device does which. Both have to be on the same Wi-Fi. Below the two halves stands what is connected, whether it answers now, and "Remove" for each.

A laptop without a good camera needs none: under the picture on the phone stand 24 letters and numbers. Type them on the laptop and press Connect. Another computer takes the letters under the laptop's picture the same way.

## What connects with what

| | Phone | Linux, Windows or Mac | TV |
|---|---|---|---|
| **Phone** | yes, as many as you like | yes, from either side | the phone scans the TV |
| **Linux, Windows or Mac** | yes, from either side | yes, as many as you like | through the phone |

iPhones and iPads have [a page of their own](iphone.md).

Windows and Mac use the same code for this as Linux. Their page was tried on stand-ins only, not on a real Windows computer or Mac yet. If the camera there doesn't read a code, type the letters. A phone that was connected before an update stays connected.

Three limits remain:

- **A laptop throws to one phone at a time.** The same is true for calls, notifications, the shared clipboard and the phone's screen. Other connected phones can send files, links, text and pages to it. "Throw to this one" changes which phone it is, and the one before stays connected. "Allow the phone's screen" belongs to the phone it was done with; do it again after a change.
- **A phone works with one laptop at a time.** The others stay in its list, and a tap changes to one of them.
- **Removing is done on both sides.** The side that removed the other doesn't let it in any more, but the other still shows it in its list.

A phone with app 3.26 or older can scan a laptop's code as before. For the laptop to read the phone's code, the phone needs the newer app.

## Throw from computer to computer

Two computers can throw to each other, with or without a phone. Linux, Windows and Mac speak the same line. So far it was tried with two copies of the Linux side on one computer, not between two real ones.

- **By hand:** grab as always. After half a second the names of your computers stand below the card. Move the hand left or right to choose, and open it. "Stay here" puts it back. The last choice is marked the next time. When the phone's camera sees the hand better, the phone gets it, as before.
- **Without a hand:** the shortcut for that goes to the computer that got the last throw. Without a phone, a computer that has no camera does the same with the usual shortcut.

Links with their place, tabs, text, files and folders go over. A program that only runs here goes as a picture and stays open. Calls can't move between computers.

The other computer asks before it lets something in, until you choose "Always" there. It closes here only after it has opened there. If the line breaks, it is tried again for some seconds, and half a file is never left behind. If the other one is asleep, off or locked, the throw waits for up to a day.

"Recent throws" names the computer. Undo works from both sides where the desktop has the Undo button, and that is only GNOME for now.

`athena computers list` shows the computers. `always NAME`, `ask NAME` and `forget NAME` change one.

## How it is kept safe

Nobody gets in without something done on both sides: one shows a code, the other reads it. A connection made that way stays, also through updates, until you remove it.

**The picture** holds the addresses at home, a port, what kind of device it is, and a secret. On a laptop the secret is 256 random bits.

**The letters** hold the first address, the port, 64 random bits, and one byte that finds a typing mistake. They are as long as they are for a reason. A code of six digits would be quick to type, but somebody who records the Wi-Fi could try all million of them at home. That can only be prevented with a password-authenticated key exchange, which the library Athena uses doesn't have, and Athena doesn't invent one. 64 random bits can't be tried out, and each try is made slow besides: with scrypt for a laptop's code, and with PBKDF2 (100,000 rounds of HMAC-SHA256) for a phone's, because Android has no scrypt. A phone's picture holds the same stretched secret as its letters.

**A code ends** when it was used once, after five minutes, after a few wrong tries, and when its page is left. The secret is never written to a log or a notification.

**After that** the code is worth nothing. Each pair has a key of its own, every visit makes a new key out of it with HMAC-SHA256, and every message is sealed with AES-GCM. A second phone never learns the first one's key. Another computer can only bring something, ask whether this one is awake, and undo what it has just thrown. It can't read notes, files or the clipboard.
