# Adding an app

Athena knows apps from one list: [`phone-app/app/src/main/assets/apps.json`](../phone-app/app/src/main/assets/apps.json). The laptop and the phone both read it. An app that isn't in the list still works if it has the same name on both sides; the list makes links open in the right app.

```json
{"name": "Telegram", "android": ["org.telegram.messenger"], "sites": ["web.telegram.org"], "laptop": ["telegram"], "web": "https://web.telegram.org/", "open": "app"}
```

| Field | Meaning |
|---|---|
| `name` | The app's name |
| `android` | Its Android package names, best first. It is the `id=` in the app's Play Store address. |
| `sites` | Its websites, without `https://`. A path is allowed: `docs.google.com/document` |
| `laptop` | Part of its window class on Linux, in small letters |
| `stays` | `true` when the phone's app of this kind shows something else, like a calculator or the settings. The laptop's window then stays open after a throw. |
| `web` | Its website, when that is the same thing as the app. The laptop opens it if the app isn't installed there. Leave it out for apps like Instagram, where the front page is not what you were looking at: then the front page opens with the picture one click away. |
| `open` | `"app"` if the app shows a blank or wrong page for its website's address, so the app itself opens instead |

| `links` | Website addresses the phone app only understands in its own words, such as one chat: `[pattern, address for the app]`, with `$1` for the part in brackets |
| `install` | Its official package for Linux: `{"snap": "...", "flatpak": "..."}`. The laptop offers it when the app is missing. Only packages from the app's own maker or the store's verified team. |
| `picture` | `true` when a picture of the screen says more than the website's front page, as with photos |
| `store` | `false` when the app isn't in the Play Store |
| `local` | `true` when the laptop's own app of this kind shows something else, like the camera |

Every field except `name` and `android` can be left out. More specific sites go first. Check it with `python -m unittest test_judge`, and try a throw if you have the app.
