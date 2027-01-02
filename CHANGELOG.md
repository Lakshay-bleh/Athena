# Changelog

Notable changes to Athena. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- With two people in front of the camera, a hand that was only half closed, held a mug or belonged to the other person could grab. Now it takes the hand that was open, with its finger tips down at the knuckles, and the eyes stay with the hand that closes. Measured on photos, two people put side by side: the right hand grabbed in 93 of 98 instead of 66, the other person's in none instead of 9. A hand that is half closed or holds a mug still passes for a fist in about 1 of 5, before it was 3 of 5.
- Fingers that flicker between open and closed are no grab any more.
- On the way to the phone, somebody else's open hand in front of the laptop no longer puts the window back within the first 2 seconds.

### Added

- The diary says how the phone's camera saw the hand (`told`), to find out why a throw came back.

## [0.3.0] - 2027-01-02

### Added

- "Connect a device" has two halves on the phone and on the laptop, always in reach: show my code, and scan a code. A connection can begin on either side. The laptop reads a code with its camera, or takes 24 typed letters. Needs the new phone app.
- More than one phone with a laptop, and more than one laptop with a phone. Throws and calls belong to one at a time, and a click changes which. [What connects with what](docs/computers.md).
- A list of everything that is connected, whether it answers, and "Remove" for each.
- Athena rests while you pay. Payment apps may refuse to open while another app can read the screen. When one comes to the front, Athena switches its Accessibility off, and Wireless debugging too if it was on, and comes back when the screen goes dark or when you tap its notification. Without the permission that "Allow the phone's screen" gives, it asks first, and you switch it on again yourself. Needs the phone app 3.29; tried with a stand-in for a payment app, not yet with a real one.
- Typing on the phone: when the phone's screen is open in a window, the frame lies exactly on its picture and moves along with it. On Plasma with Wayland it stays in the middle.
- A throw between phones works when the other phone's camera is taken or looks elsewhere: open your hand, and it goes there. When this phone's own camera is taken, it asks for a tap instead. "Looks with the back camera" is for a phone that stands with its back to you. Needs the phone app 3.29; not yet tried on two real phones.
- Athena's own face as the icon in the list of apps, instead of a squeezed picture from the README.
- One app instead of twelve entries: "Athena" opens a window with everything in it, and each part is a page there. install.sh takes the old entries away; going back to the version before brings them back.
- One command for the terminal, `athena`: alone it opens the window, and `athena scan`, `athena check`, `athena notes`, `athena cameras` and more. `athena --help` lists them. install.sh puts it into `~/.local/bin`, and `--remove` takes it out again.
- All Python code is one package, `athena/`, and the tests are in `tests/`. Other programs can use the hand tracking: `from athena import eyes, hand`. `pip install .` works too. An installation from before goes on working until its next update has run.
- Phone app 3.29: a new look, and a home in four pages (Throw, Laptop, Notes, Help) that fit a phone's screen without scrolling. It has everything marked below as needing a phone app between 3.9 and 3.25.
- 203 more apps are known by name, 562 in all. [How each was checked](docs/apps.md#the-whole-list-asked-on-31-december-2026).
- All Python code is laid out the usual way, one statement a line and at most 100 letters wide. Each file was compared with the one before: the same program, every remark kept.
- A description for app stores (AppStream), and the checks KDE runs: licences, JSON, XML and YAML. All four pass.
- Running install.sh while the phone was just talking to the laptop could leave nobody listening for it. "Check & fix" couldn't repair that either; now it does.
- Picture codes have the full white edge scanners expect. 299 of 300 random codes were read at the first look, 295 before.
- The hand finder is loaded in less than half the time, .3 instead of .7 seconds on the laptop it was measured on. With a webcam at the laptop a throw can start that much sooner; a camera phone on the Wi-Fi still needs its own 3 seconds.
- Grainy pictures, as cheap webcams make them in the evening, are smoothed before the hand is looked for. On photos with added noise an open hand was found in 96% instead of 74%, a fist in 97% instead of 72%.
- Webcams are found by themselves, whatever their size, shape or speed. Infrared cameras and entries without pictures are left out. Tested with stand-ins only; please report how yours does.
- `python3 lens.py` lists the cameras and chooses one, which is then found again when its number changes. The settings window has the same list.
- `camera_turn` for a camera that is upside down or on its side, `camera_zoom` for a very wide lens, and network cameras by their address. `mirrored` now also puts the movement right, not only left and right hands.
- Cameras of recent Intel laptops through PipeWire. Never tried on such a laptop.
- When a camera doesn't work, Athena says why: missing, in use and by which program, not allowed, or covered.
- "Ask my laptop" on the phone's touchpad: a tap on "Allow" on the laptop switches it on. "Athena: Phone" on the laptop has the same switch, and both have a new look. Needs the phone app 3.23.
- The phone app says when the laptop doesn't know it any more, and a tap there scans the code again. Needs the phone app 3.23.
- Only the hand that grabbed can put it down, or the one it was given to with a fist bump. Nobody is ever asked for a key or a fingerprint. A camera can't prove whose hand it is, so this is a safeguard and not a lock. Needs the phone app 3.22.
- Give it to someone else with a fist bump in front of either camera. It isn't recognised every time yet; then nothing changes.
- "Teach my hand": half a minute for each camera. Only numbers are kept, and you can delete them.
- A throw between phones can also go to a device whose camera isn't in it, such as the laptop or a TV: carry the thing for a moment, and their names stand below the card. Move the hand left or right to choose, and open it. The last choice is marked the next time.
- With more than one device, both volume buttons start at once with the device of the last time. The tile still asks which.
- Athena tells you once when there is a new version and updates with one tap. If the new one doesn't start, the old one comes back. It can be switched off.
- A newer phone app comes straight from your laptop; Android asks before installing. Needs the phone app 3.22.
- Tablets and unfolded phones use the whole screen, and nothing is lost when you turn or unfold them. Needs the phone app 3.22; not yet tried on a real one.
- Phone and laptop find each other on another Wi-Fi or on either one's hotspot, without pairing again. Needs the phone app 3.22.
- A WhatsApp group call or call link goes on in WhatsApp on the laptop and ends on the phone, with WhatsApp's own "Join here". WhatsApp must be open in Chrome. Not yet tried in a real group call. WhatsApp doesn't offer this for calls between two people; those still come over Bluetooth.
- The window of a moved call shows the other person's voice as a moving bar.
- Set up a phone with one picture code; the app then lists what Android still needs.
- Scan pages with the phone straight into the window that is open on the laptop.
- Super+K: the laptop's keyboard and mouse on the phone, never in passwords. Hold Esc to leave.
- Typing on the phone and its screen here now also exist for Plasma 6, Sway, Hyprland, X11 desktops, Windows and Mac. Not yet tried on a real one of these. They end when the computer locks.
- Two computers can throw to each other: links at their place, tabs, text, files and folders. Pair them by typing a short code; no camera is needed. The other one asks first, and a throw waits while it sleeps. Tried only with two copies on one computer.
- With another computer paired, its name stands below the card: move the hand left or right to choose where it goes. The last choice is remembered.
- Athena now brings files, links and copied text over her own line, both ways, and needs no other program for it. What stopped halfway goes on where it was. An older phone app still works the way it did. Not yet tried between a real phone and a laptop.
- "Send to your laptop" stands in the share menu of every phone app. Needs the newest phone app; not yet tried on a real phone.
- "Athena: Phone" on the laptop: the phone's battery and music, ringing it, and sending files. The phone has buttons for the laptop's music and volume. Not yet tried with a real phone.
- The phone as touchpad and keyboard for the laptop, on GNOME. It is off until you switch on "Phone as touchpad and keyboard" in Athena's settings, and a sign shows while it is in use. Not yet tried with a real phone.
- Commands the phone may start on the laptop. There are none until you write one down in "Athena: Phone"; the phone only hears its name. Not yet tried with a real phone.
- iPhone and iPad: the laptop gives them a small page, opened by scanning a code, without an app. Throws land there, and photos, files, links and text come back. Needs Linux. Not yet tried on a real iPhone or iPad. [How it works](docs/iphone.md)
- The phone as the laptop's webcam and microphone: tap "Use as webcam" there, or throw its camera app. Needs the newest phone app and Linux. Not yet tried with a real phone or in a real meeting. [What it needs](docs/webcam.md)
- More programs tell where you are: the page, slide, sheet or line in office and code files, picked files in more file managers, and marked words in any browser. What can't open at that place on the phone says where you were. Not yet tried in the real programs. [Program by program](docs/programs.md)
- The page of a thick PDF is found from the words on the phone's screen. Needs the newest phone app; not yet tried on a real one.
- Links from the phone open in your own standard browser, no longer always in Chrome.
- Teach hand control your own signs. They are kept only on the laptop, as numbers.
- A receiving screen for Android TV: videos, pictures, PDFs and web pages. Not yet tried on a real TV.
- A frame made with both hands, or Super+Shift+M, shows the phone's screen on the laptop. Needs scrcpy and Wireless debugging.
- Windows and Mac: the same throws with a tray or menu bar icon, the card and pairing by code. Tried only on a stand-in for these systems so far, not on a real one: see docs/windows.md and docs/mac.md.
- Songs and videos go on at the same second in more apps, long pages at the words you were reading or had marked, Google Maps with start, stops and way of travel, and shops with the chosen size and colour. A half-written mail or message comes along as a draft and is never sent for you. On websites other than chats this needs one switch in the add-on's options.
- Several files or a whole folder go in one throw, both ways.
- "Undo" for ten seconds after a throw, on both screens or with Super+Z: it goes back to where it was.
- Find my phone and find my laptop: the other one rings, also when it is silent.
- Off until you switch them on: notifications of the phone on the laptop, with reply; one clipboard for text; and locking the laptop when the phone has left.
- Discord, Slack, Teams and Messenger chats go from the laptop to the phone by their own address, and Google Messages both ways by the number. Where the exact chat can't be known, the app opens and says so. Messenger and Google Messages are no longer searched by name.
- Firefox: the page in front goes with its exact address, and the add-on can be loaded there too. Edge with a profile's name in its title is understood.
- A PDF opens at the page it was on, also when its viewer doesn't tell the page, such as Google Drive on the phone or Chrome on the laptop. The page is found from the picture of the screen.
- Check & fix finds Athena on the phone again when its port has changed.
- Text lands in the box you are typing in, never in a password box, and nothing is sent. Several picked tabs go together, and the add-on's button throws all of a window. Todoist and Obsidian open at the exact place.
- A throw to a phone that is asleep or away waits and lands when it is back. It can be taken back in Recent throws. Needs the phone app 3.21.
- Super+Shift+G throws to every paired device. Each phone asks its owner first, unless they chose "Always". Needs the phone app 3.21.
- Hand control with Super+J: point right or left for the next or last slide, up or down for the volume, two fingers to scroll or take a screenshot, a thumb up to play or pause. It ends by itself after 45 seconds without a hand.
- The laptop side runs on GNOME 46 to 51, Plasma 6, Cinnamon, XFCE, Sway and Hyprland. `install.sh --check` says what is missing, `install.sh --remove` takes it out again. [What works where](docs/desktops.md).
- When the hand leaves the picture, the card drifts to that edge and waits there, half out of sight, until the hand is back. When nobody holds it any more it flies home. Three dots show that the other side is slow. On the phone from version 3.20.
- A running call in WhatsApp, Telegram or Instagram moves to the laptop over Bluetooth, without Wireless debugging and without a code. Pair once with "Calls on the laptop" in the phone app; the same button tries it without a call. A small window has the name, the picture, mute and hang up, and closing it gives the call back to the phone. Needs the phone app 3.19.
- A call that runs on the laptop goes on at the phone, over Athena's own line. Needs the phone app 3.19.
- What was copied on the phone a moment ago is thrown instead of the app: text, a link, a picture or a file. The phone says so before the grab, and "App instead" takes the app. Needs the phone app 3.19.
- Recent throws: what went where and when, on the laptop and on the phone. The list stays on each device; private pages, codes and what was copied are never in it.
- Instagram and Telegram chats open by their own name or number where the page shows it.
- Phone app 3.19: phone to phone, a notebook as a PDF, and a setup that shows only what this phone still needs, for every maker.
- Capture a page: hold the app icon, or add the tile to the quick settings. The back camera takes a picture of a page on paper, the phone reads its printed text, and you throw it to the laptop like any other screen. Text arrives as a document in `Documents/Athena` with the page's drawings in their places; a drawing or a photo as a picture
- "Send to laptop" next to "Again": a captured page goes to the laptop without the shortcut. The camera comes straight back for the next page.
- Check & fix: after a throw that failed, Athena looks at the laptop, the camera and the phone by itself, repairs what it can and says only what needs you. Also among the laptop's apps, and as a button in the phone app from version 3.12.
- A throw can start on the phone (version 3.12): press both volume buttons together, or "Throw" among the quick settings.
- A camera phone that was left on as a webcam and has frozen is started afresh, so the shortcut no longer waits in silence.
- Chats also go along from WhatsApp installed as an app of its own, whose window has another name than its page.
- The sound of a moved call catches up after a hiccup of the Wi-Fi, instead of staying late. Needs the phone app 3.18.
- Calls can move from Samsung phones. Needs the phone app 3.17.
- The diary says whether a chat or a call went along, and why not; never which one.
- WhatsApp chats open by their own number on both sides, never by a search. Chats with the same name are told apart by their messages.
- Notebooks can be changed on both sides: draw with a pen, marker and eraser, undo and redo, save on the page or as a new one, rename, add empty pages, begin a new notebook, delete. The laptop and the phone always show the same; a deleted notebook lies in the laptop's trash. Changes made without the laptop are sent later. Needs the phone app 3.16.
- The line to the phone comes back by itself after the phone slept.
- The phone is connected once, from "Athena: Connect phone" in the laptop's app menu, and stays connected until you remove the laptop on the phone. Android no longer forgets it after a week without use.
- A thrown chat opens as the same chat on the other side, in both directions: WhatsApp, Telegram, Instagram, Messenger and Google Messages. Two people with the same name are told apart by fingerprints of the messages on the screen. Needs the phone app 3.15.
- Notebooks are easy to find again: "Athena Notes" stands on the laptop's desktop, and the phone app (3.14) has "My notebooks", with pages to turn, the cute version one tap away, and everything kept there for when the laptop is off. An open notebook thrown to the phone opens there as a notebook, not as a PDF.
- A running call moves to the laptop as it is: the same call, with its sound, the laptop's microphone and its own screen in a window, from any app that makes calls. Nobody has to answer again. Closing the window gives it back to the phone. Needs Wireless debugging on the phone, allowed once with a picture code, and phone app 3.13. Tried on a test phone (Android 16). Your picture still comes from the phone's camera.
- What was thrown from the phone is closed there instead of only put away, once calls are allowed.
- Works during calls and films: the laptop calls the phone directly instead of through a notification, and Athena no longer needs "appear on top" for that. A video call keeps its camera; the laptop's camera then does the watching alone.
- The window follows the hand with about a third less delay, and reading notes stops while something is thrown.
- The small pink window with the bar shows on the laptop too while a file is on its way.
- Paper plane: a page sent with "Send to laptop" folds into a paper plane on the phone, flies off its top edge, crosses the laptop's screen and unfolds in the open booklet. Flick the page upwards to throw it yourself; the flight follows the speed and direction. If the laptop doesn't answer, the plane comes back with the page. With animations switched off on either device nothing flies there and the page is simply sent. Needs the new phone app and the updated desktop add-on; with an older one the page arrives as before.
- Booklets: pages sent one after the other become one booklet, in order, in `Athena/Notes` in your home folder. It opens after the first page and grows with every other one. "New booklet" on the phone starts another.
- Booklets open as a book with left and right pages that bend and turn over. Turn with the arrow keys, the wheel, a swipe, a click on a side, or by dragging a corner. `F` is full screen, `+` and `-` make it larger, `Home` and `End` go to the cover and the last page. Shadows on photos of paper are evened out on the screen only; `O` shows the photo as it was taken. The PDF is still in the folder, and opens instead if the book can't (it needs GTK 4.14 and OpenGL ES 3).
- Cute notes: a button in the booklet (or `C`) shows your handwritten pages written again in a round hand, with your own drawings and formulas in their place. Click again for your own page. Lines the laptop is not sure about stay as you wrote them.
- Athena Notes, in the app list, shows all booklets on a shelf.
- A new home screen for the phone app: capture a page, send files, photos or copied text, open KDE Connect, and see whether the laptop is there. The app has an icon.
- A small window with a progress bar while a file is on its way to the phone.
- A PDF or document open in a viewer on the phone (Google Drive, Files, a PDF app) comes to the laptop as the file itself, into `Downloads/Athena`, and a PDF opens at the page you were reading. The app finds it by its name, or by comparing recent PDFs with the screen when it was saved under another name. This needs "All files access"; the search runs on the phone, only after the shortcut.
- Handwriting: the phone can only read print, so handwritten pages are read on the laptop by a model that runs there ([Ollama](https://ollama.com) with a model that sees pictures, such as `qwen3.5:4b`). About two minutes a page on a small graphics card. Drawings are cut out and stay pictures. Numbers can still be misread, so the photo is always at the end of the document made straight, in `Pictures/Athena`. Leave out paragraphs with a tap, or send the whole page as a picture. (Latin letters only; not tried with a real camera yet.)
- Throw and fetch with one key press, without a hand and without any camera. Choose the two shortcuts in the settings window. The phone app must be 3.3 or newer.
- Grab with a pinch instead of a fist, for hands that can't close fully (not tried by a real hand yet).
- A settings window for the phone, the camera, the shortcut and the sounds: `gnome-extensions prefs grab-throw@local`.
- With the sounds off, a small sign on the screen shows that the camera is on.
- If the app isn't on the other device, Athena offers to install it. Nothing is installed without a tap.
- Phone apps that have a website open it on the laptop, with the picture one click away.
- 72 more known apps, 166 in all.
- 110 more known apps after that: shops, food, travel, games, tools, and many more banks, trading, payment and password apps marked `private`. Word, Excel, PowerPoint and SmartThings open their websites.
- Your own apps: a list in `~/.config/grab-throw/apps.json` for apps that don't belong in the public one. See [docs/apps.md](docs/apps.md).
- An installed web page on the phone opens its website on the laptop, without an entry in any list. (Tried with stand-in apps; not yet with a page installed by Chrome.)
- `python bring.py sites` asks websites, once, which of your remaining apps are theirs. It runs only when you start it.
- A PDF opens on the phone at the page you were on, in a small reader of Athena's own.
- A video or song file continues at the same second on the phone.
- Telegram chats with a public name, WhatsApp chats opened by number, and Slack channels open as the same chat (not tested with the real apps yet).
- Files on a USB stick or a network folder can be thrown, and so can a single file open in VS Code.
- Athena and the desktop go before background jobs while something is in your hand.
- The phone app says what is open in any app, not only in the ones it knows: the product, article, place, podcast or chat, what you searched for, the page's address, and whether a map is showing the way. When it isn't sure, it says nothing.
- Browsers the app doesn't know by name tell their address too.
- Apps for banking, payments, identity and passwords, marked `private` in `apps.json`, never send their screen: the laptop hears only which app it is.
- Once a day the phone tells the laptop which apps it has. The list stays in one file on the laptop.
- Light in a dark room: the camera phone turns its flash on, and the other phone shows a bright frame at full brightness, because its front camera has no flash. "Light in the dark" in the settings turns it off. An ordinary webcam has no light. (Not tried in a really dark room yet.)
- A phone app that isn't on the laptop opens its website, and where the website has one, its search for the very thing that was open.

- A folder open in Files, with nothing selected, goes as a zip (up to 200 MB). A mail open in Thunderbird goes as text.
- Every browser that tells its page, such as Chromium from the Snap store, works like Firefox: one tab goes and only that tab closes.

### Changed

- A second phone no longer takes the place of the first. Existing connections stay as they are.
- A code ends after five minutes, one use, or a few wrong tries.

### Fixed

- GNOME 51: hand control, the phone as touchpad and typing on the phone work again.
- On a freshly installed Linux, install.sh finds the two libraries OpenCV needs, fetches the package list first on Debian and Ubuntu, and says so when the hand finding can't load.
- On the phone, mobile data with the same addresses as the Wi-Fi no longer keeps it from reaching the laptop.
- `install.sh --help` says what it can do. Until now that, and every mistyped option, installed Athena.
- Files sent to the phone without a hand could fail at once, and the laptop then said that the phone hadn't answered. The phone asked for the length of a file that wasn't written yet. Now it also says what went wrong, and so does the laptop. Needs the phone app 3.28.
- "Check & fix" sends a small file to the phone and one back, instead of only looking whether the phone is there. Both are thrown away again.
- Searching OLX for more than one word opens the results. Threads, Zoom, OneNote, Cricinfo, NotebookLM and Copilot are known at their new addresses.
- When the camera that watches the hand loses its connection in the middle of a throw, Athena gets it back by itself, and what is in the hand stays there meanwhile. Before, the throw ended.
- A second hand is looked at twice, close up, before it may let go. Arms and necks are no longer taken for one, and a real hand that can't be told left from right now counts.
- A fist bump is also noticed by its movement when the second fist is too blurred to be found.
- A second hand that comes to the one that has something, and opens there, lets go of it, also when the fist bump itself was not seen. Nobody is told to make a fist again.
- A hand that opens just before a camera finds it counts, once the hand that grabbed is in no picture any more.
- A throw is one movement again: no Enter on the laptop and no fingerprint on the phone when Athena isn't sure whose hand it is.
- Fist bumps on the laptop's camera. Two fists that touch look like one hand to the finder; now one follows the carrying hand in every picture while another looks for the second hand with the first painted over. With cut-out photos 51 of 60 bumps are seen instead of none.
- What you carry no longer stutters or jumps to the other hand when a second one comes close.
- A hand that waits with something in it no longer counts as one that was put down.
- The phone as webcam was slow: 2 pictures a second, each 1.6 seconds old. The laptop's part now gives up to 60 a second, 17 thousandths of a second old, and an app that asks for a missing size no longer ends the camera. With the phone app 3.23 the phone sends 60 a second where its camera can.
- Running the tests can no longer replace the pairing with your phone.
- The shortcut works again: it ended as soon as the camera was ready.
- A quick throw no longer gets stuck in the hand: a hand that jumps between two pictures of the camera is still the same one, and one that has just arrived may wait before it opens.
- The phone follows the hand that is held up, not one that rests in its picture. Needs the phone app 3.22.
- The laptop finds a fist sooner and follows the hand that is held up, not one that hangs down or rests. Measured on photos of people it had not seen, at desk distance: right within half a second for 739 of 744, and none of the five misses took a fist for an open hand or the other way round.
- Opening your hand counts at the right screen: a hand or a thing that keeps still in the laptop's picture no longer takes over what the phone holds.
- A call waits up to 18 seconds for the phone's Bluetooth and then comes over by itself, instead of giving up at once. With the phone app 3.22 the phone offers to switch it on.
- Videos and music on the phone no longer stop when something is thrown or the tests run. KDE Connect shows them on the laptop as players, and "pause the music" reached them too.
- A moved call's window no longer vanishes when the phone's Bluetooth goes off. It says where the call is, and the call comes back by itself when Bluetooth does, or with one button.
- The laptop no longer switches Wireless debugging on at the phone again and again while nothing is thrown. It could interrupt music and videos there.
- A page sent while the one before was still on its way, from a reopened capture screen, could replace that page in the booklet.
- The text document of a booklet has no more nearly empty sheets: a page that couldn't be read is there as a picture. Pages with two drawings next to each other are read, a failed page is tried again, and the document only opens by itself when every page was read.
- The screen your hand is really at is grabbed. The laptop could take its own window because its camera saw the hand first, though the hand was in front of the phone. A hand that both cameras see about as well, or that is far away, may wait up to 0.4 seconds.
- The camera phone's flash also comes on when only the other phone finds the room dark (needs the next phone app). If that is known too late, the next throw starts with the light. A flash that failed is left alone for 20 minutes.
- The window stays closer to your hand. While you carry something, the laptop looks for one hand instead of two, which takes half the time.
- The diary says how bright the room looked, how well each camera saw the hand at the grab, and how quick both devices were.
- A web page closes on the laptop after a throw also when Chrome is slow to answer. A late answer used to pass for the answer to the next question, so the page sometimes stayed open on both screens.
- An installed web app, such as WhatsApp Web, closes its window after a throw also when its title has changed.
- A call in any app stays on the phone and a message says so, unless the app shows a meeting that others can join, as in Meet, Zoom, Teams or Webex (Zoom, Teams and Webex not tried with the real apps yet).
- With a question of the system or the share sheet on the screen, the app behind it is meant.
- YouTube: a video grabbed while it was still starting opened only the front page. Now the phone waits a moment for the title.
- YouTube: a copy of the same video from another channel could open. The channel must match now; otherwise the search results open. YouTube is asked in three ways at once, because one search in five leaves the original out.
- When the Wi-Fi drops just as a throw begins, the phone tries again for five seconds.
- With two apps side by side, only the one you used last is grabbed, and only its part of the screen is in the picture. If that part is private, nothing of it is sent.
- Private, incognito and guest windows stay on the laptop: no address and no picture leaves it, also when a normal window shows the same page.
- Password apps on the laptop never send a picture, a text or their file.
- The file that is really open goes, not another one with the same name. When Athena can't tell which it is, you get a picture.
- Changes you have not saved: the text on the screen goes from text editors and VS Code, and the editor stays open. Where it can't be read, a message says the phone got the saved file.
- A window with a dialog in front, such as Print, is thrown itself.
- Apps that show something else on the phone, like the calculator or the settings, stay open on the laptop.
- A file that is gone or can't be read, a full disk or a folder that is too big: the window comes back at once with the reason.
- A video or a call on the phone no longer shrinks into a mini window when you grab it. If it is already in one, that is what you grab, not the home screen behind it.
- A Google Meet call opens the same meeting on the laptop, when Meet shows its code. Otherwise the call stays on the phone and a message says so.
- An empty home screen is not sent as a picture any more.
- Wi-Fi that drops in the middle of a throw is noticed after 11 seconds.
- Browser tabs reach the phone again. Since the change that opens PDFs at the same page, only a blank card arrived and nothing opened.
- When something can't be sent, or the phone doesn't answer for 8 seconds, the window comes back and says so.
- Firefox: one tab goes to the phone as its page, and only that tab closes. It used to go as a picture, or Chrome's page could go in its place. Firefox tells its page when the desktop's accessibility setting is on; otherwise Athena looks in the history.
- The tab also closes when you threw it from the overview.
- A dark or blurred fist is found a little sooner.
- A tab whose page keeps changing its own address, such as a map, closes on the laptop too. It used to stay on both screens.
- Apps that are still starting are recognised. Chrome, Maps, Gmail and others sometimes came as a picture.
- The phone never waits more than half a second for an app that is slow to start.
- When Android has lost its line to the phone app, the message says how to fix it.
- A private screen, such as a sign-in or an incognito tab, shows only the app's icon. Nothing on it is sent; the app opens on the laptop if there is one.
- Gmail opens Gmail on the laptop, not another mail program. The phone's Settings open the laptop's.
- On tablets and open foldables the card keeps its shape and size. It used to be stretched and far too big.
- With several monitors, the window stays on its own screen while you carry it. It used to jump to the main one.
- The card on the phone shows the app's name instead of plain white when there is no picture.
- Grabbing from the phone works on phones that refuse the first picture of the screen.
- The window follows the hand smoothly on a busy laptop or on battery. It used to follow where the hand was up to 0.7 seconds ago.
- The real window lifts off even when the desktop can't take its picture or read the clipboard. It used to turn into a plain white card.

## [0.2.0] - 2026-12-29

### Added

- An ordinary webcam works as the laptop's camera, so no second phone is needed. Set `camera` in `config.json`.
- The Android app is attached to the release, ready to install.
- Pressing Super+G again cancels a throw at any moment, even if it hangs.
- One list of 94 known apps for the laptop and the phone, and a [guide for adding more](docs/apps.md).
- Athena can live in any folder, and messages use your devices' own names.
- A build file for the camera phone's app.
- The installer also sets up Brave, Edge and Vivaldi (not tested yet).

### Fixed

- Installed web apps, such as WhatsApp Web, lift off as their real window instead of a white card, and open the phone's own app.
- The beep waits until the phone's camera sees too.
- The window no longer stays on the phone when the hand is already at the laptop.
- An open hand that is held up always counts, and a fast-moving fist is no longer taken for an open hand.
- Still objects and a hand resting on the desk are no longer followed.
- Closed, dark or blurred fists are found sooner.

## [0.1.0] - 2026-12-29

First public version.

### Added

- Grab a window on the laptop with your hand, carry it to the phone and open it there.
- Grab what is on the phone and open it on the laptop.
- Web pages, videos at the same second, files, songs and matching apps open as themselves. A picture is the last resort.
- A floating window that follows the hand on both screens.
- Both cameras judge the hand together, so the window follows the screen you are facing.
- An encrypted line between laptop and phone, with a new key for each throw.
- `install.sh` for the laptop side.

[Unreleased]: https://github.com/Lakshay-bleh/Athena/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Lakshay-bleh/Athena/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Lakshay-bleh/Athena/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Lakshay-bleh/Athena/releases/tag/v0.1.0
