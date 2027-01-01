# Security

Athena uses cameras, reads what is in front on your screen, and passes things between devices, so security reports matter.

**Please don't open a public issue for a security problem.** Report it privately through [GitHub's private reporting form](https://github.com/Lakshay-bleh/Athena/security/advisories/new). Include what an attacker could do and how to reproduce it.

This is a small project run by one person. I'll reply as soon as I can, tell you what I find, and credit you in the fix unless you'd rather not be named.

Only the latest version on `main` gets fixes.

## What Athena is meant to guarantee

- For a throw, the laptop's and the phone's own cameras are on only between the shortcut and the end of the throw. Their pictures are looked at on the device that took them, and are never saved or sent.
- "Use as webcam" sends the phone's picture and sound to your laptop, because you asked for it, over the encrypted line below. Nothing is saved.
- An old phone set up as the laptop's camera sends its picture over your own Wi-Fi through scrcpy and adb. Athena doesn't encrypt that picture, and the phone can stay on between throws. It also keeps adb's port 5555 open on that phone. Use it only on a network you trust. When you no longer need it, switch wireless debugging off and restart the phone.
- The line between laptop and phone is encrypted with AES-GCM, using a new key for each throw.
- Athena notes nothing by which a person could be recognised: only left or right, where a hand was and when, in memory for one throw. What "Teach my hand" keeps are two numbers in a file only you can read.
- Nothing goes through a server of ours. There isn't one.

A way to break any of these is a security bug.

Not on that list: by default only the hand that grabbed can put it down, or one it was given to with a fist bump. This is a safeguard, not a lock: a camera can't prove whose hand it sees, and somebody who uses the same side, left or right, can pass. For a real check switch on "Ask for my fingerprint each time".
