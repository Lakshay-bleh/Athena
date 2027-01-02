# Adding an app

Athena knows apps from one list: [`phone-app/app/src/main/assets/apps.json`](../phone-app/app/src/main/assets/apps.json). The laptop and the phone both read it. An app that isn't in the list still works if it has the same name on both sides; the list makes links open in the right app, and lets the laptop search the app's website for what you were looking at.

```json
{"name": "Telegram", "android": ["org.telegram.messenger"], "sites": ["web.telegram.org"], "laptop": ["telegram"], "web": "https://web.telegram.org/", "open": "app"}
{"name": "Flipkart", "android": ["com.flipkart.android"], "sites": ["flipkart.com"], "find": "https://www.flipkart.com/search?q=%s"}
```

| Field | Meaning |
|---|---|
| `name` | The app's name |
| `android` | Its Android package names, best first. It is the `id=` in the app's Play Store address. |
| `sites` | Its websites, without `https://`. A path is allowed: `docs.google.com/document` |
| `find` | The website's own search address, with `%s` where the words go. After a dash in the path (`/q-%s`) the words are joined with dashes. It is how a product, post, article, place or song opens on the laptop. Leave it out for chat apps: they open the app. |
| `exact` | `true` for shops and music: only the very product or song opens. `find` is then used only for what was typed into the app's own search box, never for a title. When the thing's address isn't known, the front page opens. |
| `route` | Like `find`, for the way to a place. Used while the phone is navigating. |
| `laptop` | Part of its window class on Linux, in small letters |
| `stays` | `true` when the phone's app of this kind shows something else, like a calculator or the settings. The laptop's window then stays open after a throw. |
| `web` | Its website, when that is the same thing as the app. The laptop opens it if the app isn't installed there. Leave it out for apps like Instagram, where the front page is not what you were looking at: then the front page opens with the picture one click away. |
| `chat` | For chat apps with a website: the address where its chats are. The chat that is open is then opened on the other side too. The address also has to be in `host_permissions` of `chrome-addon/manifest.json`, unless the page's address already says which chat it is: then `links` is enough. |
| `open` | `"app"` if the app shows a blank or wrong page for its website's address, so the app itself opens instead |
| `links` | Website addresses the phone app only understands in its own words, such as one chat: `[pattern, address for the app]`, with `$1` for the part in brackets |
| `window` | For a laptop app without a website: `[pattern of its window's title, address for the app]`. `$1` and `$2` are filled in from the title, such as the note and the vault in Obsidian. The phone needs the same address under `links`. |
| `install` | Its official package for Linux: `{"snap": "...", "flatpak": "..."}`. The laptop offers it when the app is missing. Only packages from the app's own maker or the store's verified team. |
| `private` | `true` for banks, payments, identity and passwords: only the app or its front page opens, and no picture is kept or offered. No `find`. |
| `rest` | `true` for banks, payments and identity apps, which may refuse to open while Athena can read the screen. The phone app then [rests](guide/usage.md#while-you-pay). |
| `picture` | `true` when a picture of the screen says more than the website's front page, as with photos |
| `books` | `true` for trips and tickets: a step of booking or paying stays on the device it is on, and no picture of it is kept |
| `hides` | `true` for chat apps that tell no other app which chat is open: the app opens, and Athena says so |
| `store` | `false` when the app isn't in the Play Store |
| `local` | `true` when the laptop's own app of this kind shows something else, like the camera |

Every field except `name` and `android` can be left out. A site that is part of another entry's site goes before it (`studio.youtube.com` before `youtube.com`).

Add an app here when many people have it. The list is public, so it shouldn't show what one person has installed. Everything else goes into your own list.

## Your own apps

A small shop, a club, your company's app, or one you would rather not name in public: put it into `~/.config/grab-throw/apps.json` on the laptop. The file has the same form as the public list, `[{...}, {...}]`, and never leaves your laptop.

```json
[{"name": "Chess club", "android": ["org.example.club"], "sites": ["club.example.org"]}]
```

An entry for an app that is already in the public list changes only the fields it names. An entry that is wrong is left out, and a line says why; without the file, nothing changes. A change counts from the next throw.

The phone doesn't read this file. `private` in it makes the laptop open only the app or its front page and keep no picture, but the picture still comes over from the phone. So apps for money, identity and passwords belong in the public list, whoever has them.

## Apps that need no entry

- **An installed web page**, or an app that is only a wrapped website, carries its own address. The phone reads it there and sends it along with a throw. Chrome draws these pages itself, so the phone knows which one is open only if the window has the page's name.
- **An app whose website names it.** Android has a public file for this, `/.well-known/assetlinks.json`. The laptop asks only the domain the package is named after (`com.example.shop`: `example.com` and `www.example.com`) when you throw the app for the first time.

`python3 athena bring.py sites` asks that for all your apps at once, so the first throw is quicker. Each website gets the same request for its own file and hears nothing about your other apps. Your network's name server does see all those names within a minute, so Athena never does this by itself, and it leaves out apps that sound like money, health, faith or love.

## What the laptop opens

The first of these it can do:

1. The page's own address, from the browser or a link on the screen.
2. The meeting with the same code.
3. The exact thing in an app it knows well: YouTube, Spotify, JioSaavn, a route on Google Maps, a Gmail subject, a Google document's name.
4. What is playing in that app, searched on the app's website. Not for apps with `exact`.
5. The title on the screen, searched with `find`. Not for apps with `exact`.
6. What you typed in the app's search box, searched with `find`.
7. The app on the laptop, or the website that is the app. For an installed web page, the address it starts with.
8. The website's front page, with the picture and a web search one click away.
9. The picture.

A private screen or a `private` app skips 1 to 6. For an app that isn't in the list, the front page opens only if the website itself names the package in `/.well-known/assetlinks.json`; no address is guessed.

## Checking

```sh
python3 athena check_apps.py                  # the list, no network
python3 athena check_apps.py online Flipkart  # also asks the search address and the Play Store page of each package
python -m unittest tests.test_judge
python3 athena bring.py coverage              # what each app on your phone reaches
python3 athena bring.py sites                 # asks websites which of your other apps are theirs, see above
```

`coverage` reads `~/.cache/grab-throw/phone-apps.json` (`[{"package": "...", "label": "..."}]`), or the file you name. The levels are `exact`, `search`, `own app`, `front page`, `picture only` and `stays on the phone` (a private app without a website: nothing is sent but its name).

## Checking a search address

Open it with a harmless query and see that results for those words come back, not the front page. Where that can't be seen without signing in or because the site turns robots away, use an address the site itself documents (its search form or `opensearch.xml`), and say which in your change.

These were not seen showing results when added (December 2026):

- Behind a sign-in, which keeps the words: Gmail, Google Calendar, Keep, Photos, Docs, Sheets, Slides, Drive, Contacts, Instagram, Facebook, X, LinkedIn, Pinterest, Dropbox, Netflix, Kindle.
- Behind a sign-in: the SmartThings, Google Ads and Google Cloud consoles (front pages only).
- Taken from the site's search form or `opensearch.xml`: IMDb, Goodreads, Vimeo, IKEA, BigBasket, Tata CLiQ, Spotify.
- The site turns robots away, and the address is the one in DuckDuckGo's public list of site searches: Reddit, Quora, eBay, Etsy, Udemy, TikTok, Tripadvisor, The New York Times, The Times of India, Letterboxd, Booking.com, Crunchyroll, AliExpress, Trello, Bluesky, Yahoo Mail, Walmart, Target, PlayStation.
- Behind a sign-in, taken from the site's own public source (ProtonMail/WebClients, `mailboxUrl.ts`): Proton Mail.

### The whole list, asked on 31 December 2026

Every Play Store page (`gl=IN`, or another country when the app isn't offered there) and the websites were asked with plain requests, without signing in. A site that turned them away was not asked again.

| | Entries |
|---|---|
| In the list | 562 |
| Play Store page seen for at least one of the packages | 545 |
| Not in the Play Store (`"store": false`) | 11 |
| No Play Store page seen | 6 |
| Website answered | 440 |
| Website turned robots away or didn't answer | 82 |
| No website in the entry | 41 |
| With a search address | 159 |
| … results seen in the page | 47 |
| … the address the site itself names (`opensearch.xml`, search form, `SearchAction`) | 45 |
| … not checkable: behind a sign-in | 13 |
| … not checkable: robots turned away, or no answer | 21 |
| … not confirmed: the page is built by script, so the results can't be seen this way | 33 |

No Play Store page: Google Play itself, Fi Money, bob World, Epic Games, Microsoft Copilot and JioCinema. They stay, because phones that have them still report these packages (the bank's own page still links bob World's). A page seen shows that the package exists and who publishes it, not that a link opens in the app.

New entries got a search address only where the results were seen or the site names the address itself. "Seen" means the words came up many times in the page's text, far more than on the front page.

[docs/depth.md](depth.md) says for each big app how much goes along in each direction.

For these no search address could be confirmed, so only the front page opens: Nykaa Fashion, SHEIN India, Bewakoof, H&M, Uber Eats, DoorDash, Instamart, LeetCode, Codecademy, Roblox, Epic Games, Samsung Shop.
