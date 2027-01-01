# Security

Athena uses cameras, reads what is in front on your screen, and passes things between devices, so security reports matter.

**Please don't open a public issue for a security problem.** Report it privately through [GitHub's private reporting form](https://github.com/Lakshay-bleh/Athena/security/advisories/new). Include what an attacker could do and how to reproduce it.

This is a small project run by one person. I'll reply as soon as I can, tell you what I find, and credit you in the fix unless you'd rather not be named.

Only the latest version on `main` gets fixes.

## What Athena is meant to guarantee

- Cameras are on only between the shortcut and the end of a throw.
- Camera pictures are never saved or sent over the network.
- The line between laptop and phone is encrypted with AES-GCM, using a new key for each throw.
- Athena notes nothing by which a person could be recognised: only left or right, where a hand was and when, in memory for one throw. What "Teach my hand" keeps are two numbers in a file only you can read.
- Nothing goes through a server of ours. There isn't one.

A way to break any of these is a security bug.

Not on that list: by default only the hand that grabbed can put it down, or one it was given to with a fist bump. This is a safeguard, not a lock: a camera can't prove whose hand it sees, and somebody who uses the same side, left or right, can pass. For a real check switch on "Ask for my fingerprint each time".
