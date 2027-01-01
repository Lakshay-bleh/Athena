# iPhone and iPad

There is no Athena app for the iPhone. Instead the laptop gives a small page to your home network, and Safari opens it. Other browsers can use it too.

**No iPhone or iPad has tried this yet.** The laptop's side and the page's script were tested on a computer, without a browser. If you try it, please [say what happened](https://github.com/Lakshay-bleh/Athena/issues).

## Set it up

1. On the laptop, open **Athena**, then **Connect a device** and **iPhone or iPad**.
2. Point the iPhone's camera at the code and open the page. You can also type the address and the code.
3. For an icon: on the page, open **Athena on the Home Screen**, tap **Get it ready**, then Share and **Add to Home Screen**. The icon's page has a memory of its own, so it may ask for the code shown there.

The laptop needs Linux with systemd. A firewall must let the port in the page's address through.

## From the laptop

Keep the page open. Throw as usual: carry the thing out of the laptop's camera picture and it appears on the page. With an Android phone linked as well, throws go to that one. [Another computer](computers.md) still gets it when you choose its name below the card. `python3 iphone.py send FILE` (or a link, or a text) always goes to the page.

Links have an Open button. They are the ordinary web addresses, so an app that is installed for them may open. Photos, PDFs and other files can be opened or saved, up to 300 MB each. What you haven't tapped away waits for a day.

Safari stops pages in the background. What you throw meanwhile lands when you come back, or stays on the laptop if the page isn't open.

## To the laptop

Choose photos or files, or paste a link or text, and tap **Throw**. Links open, text is copied, and files are kept in `Downloads/Athena`.

## Share from any app

Shortcuts can do this. On the page, open **Send from any app with Share** to see your address, name and key. Then build a shortcut with these actions, in this order:

1. In the shortcut's details, turn on **Show in Share Sheet**.
2. **Get Name** of *Shortcut Input*. Call the result `File`.
3. **Base64 Encode** *Shortcut Input*, with Line Breaks: None. Call it `Data`.
4. **Get Contents of URL**: your address followed by `/number`. Call it `Number`.
5. **Text**, five lines: your key, `Number`, `File`, `Data`, your key again. Nothing before or after them.
6. **Generate Hash** of that text, SHA256. Call it `Sign`.
7. **Get Contents of URL**: your address followed by `/share`. Method POST, Request Body JSON, with five text fields: `id` (your name from the page), `number`, `name` (`File`), `data`, `sign`.
8. **Show Notification** with the result.

It sends one thing at a time, up to about 45 MB. Apple describes [Get Contents of URL](https://support.apple.com/guide/shortcuts/apd58d46713f/ios) in its guide.

## No hand on the iPhone

Browsers give a page the camera [only over https](https://developer.mozilla.org/en-US/docs/Web/Security/Secure_Contexts/features_restricted_to_secure_contexts). On a home network that would mean making a certificate yourself and [trusting it fully](https://support.apple.com/102390) on the iPhone, and whoever got hold of its key could then pretend to be any website to you. That is too much for this. The laptop's camera watches the hand, and the iPhone has a button. An iPhone also lets no page see what another app shows, so nothing can be grabbed from its screen.

## How safe it is

- The code works once, for ten minutes, and is too long to guess. After ten wrong tries it ends.
- The page and the laptop then share a key. Everything between them is encrypted with a new key for each visit, and nothing recorded can be sent again.
- A shortcut can only sign, not encrypt. Nobody can send in your name, but someone recording your Wi-Fi could read what you share that way.
- Only devices on the laptop's own network get an answer, and the laptop never tells which files it has.
- The page itself comes without https. Someone who controls your Wi-Fi could give you a changed page. Use it only on a network you trust.
- **Remove** in the laptop's window ends a device's access at once.
- The port is open only while a device is paired, or while the window with the code is open. The program behind it starts when somebody knocks and ends after five quiet minutes.
