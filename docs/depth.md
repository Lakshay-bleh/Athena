# How much goes along, app by app

**None of these rows was tried with the real app.** They are checked with stand-ins only: made-up pages and screens in `test_depth.py`, `test_spot.py` and `SpotTest.java`. "The page" means that the address is handed to the app by name. Whether the app then really shows that page is up to the app. If it takes no such address, the app opens at its front, and the phone says so.

"By its name" means a search on the website for the title on the phone's screen, so you may see a list. A phone app that shows its address in a bar or a field of its own always gives the exact page.

| App | Laptop to phone | Phone to laptop | Tried with the real app |
|---|---|---|---|
| X, Reddit, LinkedIn, Facebook, Pinterest | the page | by its name | no |
| GitHub | the page | an issue or pull request whose number is in the bar; else by its name | no |
| Wikipedia | the page | the article by its name, in the English Wikipedia | no |
| Amazon | the product, with size and colour | the product when its ASIN is on the screen; else the front page | no |
| Myntra | the product | the product when its product code is on the screen; else the front page | no |
| Flipkart | the product, with its variant | the front page, or what you searched for | no |
| Meesho, IMDb | the page | by its name | no |
| Netflix, Prime Video, JioHotstar | the film's page; the second only if the app's player lets itself be moved | by its name; the second once it plays, if the browser's player lets itself be moved | no |
| Word, Excel, PowerPoint | a file on SharePoint by its own address, shared links and 1drv.ms links; not the address the editor shows on OneDrive | the file itself when it is on the phone; else the front page | no |
| OneNote | shared links | the front page | no |
| Notion, Figma, Canva | the page or design | the website, and a line that the place is missing | no |
| Google Docs, Sheets, Slides | the document | the document by its name, in Drive | no |
| Outlook | a mail that has its own address; else the app | the website, and a line that the mail is missing | no |
| Yahoo Mail | only the app | the mail by its subject | no |
| Proton Mail | a half-written mail as a draft in the app (needs the add-on's switch for all websites); an opened mail can't go along | the mail by its subject; not a draft | no |
| Zoho Mail | only the app | the website, and a line that the mail is missing | no |
| Google Maps | the way, with stops and way of travel | the same. In other languages than English without the way of travel, and with the start only if it looks like an address; else it begins where you are, and a line says so. While the phone is already showing the way, the destination is read only in English | no |
| Uber, Ola | the page; Uber's and Ola's own links with a destination open in the app | the website only, see below | no |
| Rapido | the page | the front page | no |
| Swiggy, Zomato, Blinkit, Zepto, BigBasket | the shop or product, where the website has an address for it | by its name | no |
| Zoom | the meeting, also from its page in the browser | the meeting, when its number or invitation is on the screen; the passcode only with the invitation | no |
| Teams | the meeting by its invitation; not once the browser shows only the call | the meeting, when the invitation is on the screen | no |
| Webex | the meeting by its invitation | the meeting, when the invitation is on the screen | no |
| Google Meet | the meeting | the meeting, by its code | no |
| MakeMyTrip, redBus, BookMyShow, IRCTC | the page; steps of booking and paying stay | the front page; steps of booking and paying stay | no |
| Airbnb | the page; steps of booking and paying stay | by its name; steps of booking and paying stay | no |
| Google Classroom | the class or task | the website, and a line that the place is missing | no |
| Coursera, Udemy | the course | by its name | no |
| Physics Wallah, LeetCode | the page | the front page | no |
| Signal | the app, and a line that the chat can't go along | the same, if Signal is on the laptop; else a picture and an offer to install it | no |
| Snapchat | the app, and a line that the chat can't go along | the website, and the same line | no |
| Games | the game, if the phone has it; Chess.com and Lichess also the page | the same game on the laptop if it is there; else its website or a picture | no |
| Banks, payments, passwords, identity | only the app, on purpose | only the app, on purpose | no |

## What is left out, and why

- **A destination in Uber or Ola from the phone.** Their documented links ([Uber](https://developer.uber.com/docs/riders/ride-requests/tutorials/deep-links/introduction), [Ola](https://developers.olacabs.com/docs/deep-linking)) show the destination with its coordinates. The phone's screen shows only a name. For Rapido no such link was found.
- **The second on Netflix, Prime Video and JioHotstar in the address.** No documented way was found, so Athena only asks the player.
- **Searching for a mail in Outlook and Zoho, and for a file in Microsoft 365, Notion, Figma and Canva.** No search address could be confirmed.
- **Drafts in Outlook, Yahoo and Zoho.** How their pages are built is not public and could not be looked at without signing in.
- **A list instead of the product** on Amazon, Flipkart and Myntra: with `exact` in `apps.json` a similar product is never shown in place of yours.

## Booking and paying

On the laptop these steps are known by the address, on the phone by a field for a card or UPI, and in apps for trips also by words like "Traveller details". Those words are English. In another language, a step without a card field may not be recognised on the phone.

Sources for the addresses: each site's own `/.well-known/assetlinks.json`, which names its app; [Office on Android](https://learn.microsoft.com/en-us/office/client-developer/integration/integrate-with-office-from-android-applications); the public source of [Proton Mail](https://github.com/ProtonMail/WebClients).
