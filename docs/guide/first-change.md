# Your first change

After this page you have sent your first pull request to Athena, even if you have never sent one to any project.

A pull request is a proposal: "here is my change, please take it in." You make a copy of the project, change it, and ask. Nothing you do on this page can break Athena for others.

You need a computer with Linux or a Mac, Git, Python 3.12, and a free [GitHub](https://github.com) account. You need no phone, no camera and no GNOME.

As the example, we add an app to the list of apps Athena knows. It takes about half an hour, most of it for downloads.

## Step 1: Make your own copy

1. Open [github.com/Lakshay-bleh/Athena](https://github.com/Lakshay-bleh/Athena) and click **Fork**, then **Create fork**. Now you have a copy under your own name.
2. Bring it to your computer. Put your GitHub name in place of `YOUR-NAME`:

   ```sh
   git clone https://github.com/YOUR-NAME/Athena
   cd Athena
   ```

3. Make a branch. A branch keeps one change apart from everything else.

   ```sh
   git switch -c add-bandcamp
   ```

**You should see** `Switched to a new branch 'add-bandcamp'`.

## Step 2: Get the tests running

Tests are small programs that check whether Athena still does what it should.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest tests.test_judge
```

The first line makes a folder `.venv`, so that nothing is installed anywhere else.

**You should see** some lines of output, and at the end `OK`. A few tests may be skipped if you have no Java. That is fine.

**If this didn't happen**

- `ensurepip is not available`: on Ubuntu, run `sudo apt install python3-venv` and start this step again.
- `No matching distribution found for mediapipe`: your Python is too new or too old. Use Python 3.12.
- A test says `FAILED` before you changed anything: that is our fault. Please [open an issue](https://github.com/Lakshay-bleh/Athena/issues/new/choose).

## Step 3: Choose an app

Pick an app that many people have and that isn't in the list yet:

```sh
grep -i bandcamp phone-app/app/src/main/assets/apps.json
```

**You should see** nothing. That means it is not there.

The example uses Bandcamp, a music shop. If somebody added it before you, take another app. You need to find out three things:

| What | Where | Here |
|---|---|---|
| Its name for Android | The app's page on [play.google.com](https://play.google.com/store/apps). It is the part after `id=` in the address. | `com.bandcamp.android` |
| Its website | You know it | `bandcamp.com` |
| Its search address | Search for "blue shoes" on the website and look at the address | `https://bandcamp.com/search?q=blue%20shoes` |

In the search address, put `%s` where the words were.

## Step 4: Add the line

Open `phone-app/app/src/main/assets/apps.json` in any text editor. Each app is one line. Find the line for SoundCloud and add this one below it:

```json
{"name": "Bandcamp", "android": ["com.bandcamp.android"], "sites": ["bandcamp.com"], "find": "https://bandcamp.com/search?q=%s"},
```

Keep the comma at the end, and one space at the start like the other lines.

What it does: a Bandcamp page thrown from the laptop opens in the Bandcamp app. An album on the phone is searched on the website, so the laptop opens near the right place. All fields are in [Adding an app](../apps.md).

> [!TIP]
> Is it an app for money, identity or passwords? Then add `"private": true` and leave `find` out. Athena will never send its screen.

## Step 5: Check it

```sh
.venv/bin/python -m athena.check_apps
```

**You should see** a line that starts like this, with a number one higher than before:

```text
563 apps, all well.
```

Then ask the internet too, whether the search address and the store page are there:

```sh
.venv/bin/python -m athena.check_apps online Bandcamp
```

Read what it prints. Some websites turn programs away, so open the search address in your browser as well. You should see results for your words, not the front page.

Now the tests again:

```sh
.venv/bin/python -m unittest tests.test_judge
```

**If this didn't happen**

- `JSONDecodeError`: a comma or a quote is missing near the line it names.
- `a site is written without https:// or a slash at the end`: write `bandcamp.com` only.

## Step 6: Say what you changed

Look at your change first:

```sh
git diff
```

**You should see** one line with a `+` in front, and nothing else.

People will notice this change, so add a line to `CHANGELOG.md`, under "Unreleased" and "Added":

```markdown
- Bandcamp is now a known app.
```

Now save the change in Git. This is called a commit.

```sh
git add phone-app/app/src/main/assets/apps.json CHANGELOG.md
git commit -m "Add Bandcamp to the known apps"
git push -u origin add-bandcamp
```

If `git commit` asks who you are, tell it once and repeat the command. This name and address will be public. GitHub can give you [an address that hides your own](https://docs.github.com/en/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-email-preferences/setting-your-commit-email-address).

```sh
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

If `git push` asks for a password, GitHub wants a token and not your normal password. The easiest way is the [GitHub CLI](https://cli.github.com): install it, run `gh auth login`, and push again.

## Step 7: Open the pull request

1. Open your copy on GitHub. A yellow bar offers **Compare & pull request**. Click it.
2. The form asks two things. **What changes**: "Bandcamp pages open in the Bandcamp app, and albums on the phone are searched on bandcamp.com." **How you checked it**: "check_apps.py and test_judge pass. I opened the search address in a browser."
3. Tick the boxes that are true.
4. Click **Create pull request**.

**You should see** your pull request, and a check named "Tests" that starts to run. For a first contribution somebody may have to allow it, so it can wait a while.

## Step 8: What happens next

Somebody reads it. They may ask a question or suggest something. To change your pull request, edit the files on the same branch, commit, and push again. It updates by itself.

When it is merged, your change is part of Athena. Thank you.

For your next change, bring your copy up to date first:

```sh
git switch main
git pull https://github.com/Lakshay-bleh/Athena main
git switch -c my-next-change
```

## Where to change what

| I want to… | Look in |
|---|---|
| add an app, or correct one | `phone-app/app/src/main/assets/apps.json` |
| change when a hand counts as open or as a fist | `classify()` in `throw.py`, and `Hand.java`. Always both. |
| change which screen gets the window | `Judge` in `carry.py`, with a test in `test_judge.py` |
| find hands better in the dark or far away | `eyes.py` |
| make the window follow more smoothly | `Smooth` and `Follow` in `hand.py`, and `Hand.java` |
| change what the laptop picks to throw | `choices()` and `from_app()` in `pick.py` |
| read more from a laptop app's window | `front.py` |
| change what the laptop opens for something from the phone | `find()` in `bring.py` |
| understand a phone screen better | `Page.java`, with an example in `tests/screen-test/screens` |
| change how the phone opens something | `Links.java` and `openNow()` in `Catch.java` |
| change how the floating window looks on the laptop | `shell-ext/card.js` |
| change how it looks on the phone | `CardView.java` |
| change the settings window | `shell-ext/prefs.js` |
| add a setting | `own.py`, then `shell-ext/prefs.js` |
| change the phone app's home screen | `Main.java`; what it still needs is in `Setup.java` |
| change how a page on paper is read | `Capture.java` and `Paper.java` on the phone, `page.py` on the laptop |
| change the booklet | `booklet.py`; its shelf is in `shelf.py` |
| change cute notes | `neat.py` |
| add a check to "Check & fix" | `heal.py`, with a test in `test_heal.py` |
| decide whose hand may let go | `whose.py`, with a test in `test_whose.py` |
| support another desktop | a new file in `desks/`: see [Adding a desktop](../desktops.md#adding-a-desktop) |
| support another browser | `install.sh` and `pick.py` |
| change a sound | `sounds/` |
| improve these pages | `docs/guide/` |

The [code tour](code-tour.md) says what each file does. The rules for a good change are in [CONTRIBUTING.md](../../CONTRIBUTING.md).

## More to do

Look at the [good first issues](https://github.com/Lakshay-bleh/Athena/labels/good%20first%20issue). For a bigger change, open an issue first, so that nobody works for nothing. If you change the look or the camera part, you need the real devices. Say in the pull request which ones you used.
