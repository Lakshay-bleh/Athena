# Contributing to Athena

Thanks for helping. Bug reports, fixes, new devices and better docs are all welcome.

## Before you start

- **No code?** [Try Athena on your own devices](https://github.com/Lakshay-bleh/Athena/labels/no%20code%20needed) and tell us what happened.
- **Small fix?** Open a pull request straight away.
- **Bigger change?** Open an issue first, so we can agree on the shape before you spend time on it.
- **Looking for something?** Try the [good first issues](https://github.com/Lakshay-bleh/Athena/labels/good%20first%20issue).

## Set up

Follow the setup steps in the [README](README.md#set-it-up). You can run the tests without a phone, a camera or GNOME:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest tests.test_judge
```

After changing `shell-ext/`, run `./shell-ext/update.sh` to reload it without logging out.

## What a good pull request looks like

- It does one thing, and the description says what a person will notice.
- Python code is laid out with [Ruff](https://docs.astral.sh/ruff/): `ruff format`. The settings are in `pyproject.toml`.
- Parts are imported from the package: `from athena import carry`. One that runs as a program of its own is started as `python3 athena post.py FILE`, see `athena/__main__.py`.
- The tests pass: `python -m unittest` runs them all. A change to how Athena decides who holds the window comes with a test in `tests/test_judge.py`.
- `athena/hand.py` and `phone-app/.../Hand.java` judge hands with the same rules. Change both together. A test compares their answers on `tests/hands-test/hands.json` when Java is installed.
- `athena/whose.py` decides whose hand it is, for both cameras; the phone only tells what it sees. `python tests/hands-test/throws.py 200` plays made-up throws and counts wrong drops and wrong refusals. Its hands are guesses, so it finds mistakes in the rules, not how good a real camera is.
- `phone-app/.../Page.java` decides what one thing a phone screen is about. It has no rules for single apps. If it gets a screen wrong, add that screen to `tests/screen-test/screens` without anything private in it, then change the general rule. A debug build writes each screen it reads to the phone's log, under `GrabPage`.
- If it touches the camera, the hand or the animation, say which devices you tried it on.
- Changes people will notice are added to `CHANGELOG.md` under "Unreleased".
- A change people will notice also updates its page in `docs/guide/`, which is what the website shows.

## Rules that don't bend

- The cameras run only after the shortcut, and stop at the end of the throw.
- Camera pictures are never saved or sent anywhere.
- Your own device addresses, ids and signing keys stay out of the repository. They belong in `~/.config/grab-throw/config.json`.

By contributing, you agree that your work is released under the [MIT licence](LICENSE), and to follow the [code of conduct](CODE_OF_CONDUCT.md).
