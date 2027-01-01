# Computer to computer

Two computers with Athena can throw to each other, with or without a phone. Linux, Windows and Mac speak the same line. So far it was tried with two copies of the Linux side on one computer, not between two real ones.

## Pair them

1. On the first one, open Athena > Connect a device > Android phone or computer. On Windows and the Mac: Settings, then Computers. A code of 24 letters and numbers stands there, in groups of four.
2. Open the same on the second one, type the code, press Connect.

Pasting the long text of the picture code works too. A code is good for one device, and only while its window is open. No camera is needed.

## Throw

- **By hand:** grab as always. After half a second the names of your computers stand below the card. Move the hand left or right to choose, and open it. "Stay here" puts it back. The last choice is marked the next time. When the phone's camera sees the hand better, the phone gets it, as before.
- **Without a hand:** the shortcut for that goes to the computer that got the last throw. Without a phone, a computer that has no camera does the same with the usual shortcut.

Links with their place, tabs, text, files and folders go over. A program that only runs here goes as a picture and stays open. Calls can't move between computers.

The other computer asks before it lets something in, until you choose "Always" there. It closes here only after it has opened there. If the line breaks, it is tried again for some seconds, and half a file is never left behind. If the other one is asleep, off or locked, the throw waits for up to a day.

"Recent throws" names the computer. Undo works from both sides where the desktop has the Undo button, and that is only GNOME for now.

`athena computers list` shows the computers. `always NAME`, `ask NAME` and `forget NAME` change one.

## How it is kept safe

Each pair has a key of its own, made while pairing. Every visit makes a new key out of it, and every message is sealed with AES-GCM. Another computer can only bring something, ask whether this one is awake, and undo what it has just thrown. It can't read notes, files or the clipboard. The typed code holds 64 random bits and is stretched with scrypt, because it is shorter than the picture's.
