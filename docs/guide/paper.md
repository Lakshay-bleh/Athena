# Pages on paper

After this page you can put a page of paper on your laptop as text, and turn many pages into a booklet.

This needs the newer phone app. The one in release 0.2.0 doesn't have it. See [step 5 of the tutorial](tutorial.md#step-5-install-the-phone-app).

## Capture a page

1. Open the camera for it, in one of three ways:
   - Tap **Snap a page** in the Athena app.
   - Hold Athena's icon and choose **Capture a page**.
   - Add the tile **Capture a page** to the quick settings (the panel you pull down from the top).
2. Hold the phone over the page and tap **Take it**. Keep still while it says "Hold still".
3. The phone reads the printed text by itself. No internet is used.

Now you can choose:

| Button | What it does |
|---|---|
| **To my notebook** | The page goes into a [booklet](#booklets) on the laptop, and the camera comes back for the next one |
| **To the laptop** | The pages go into the document, mail, chat or folder that is in front on the laptop. If it takes none, they open. A copy is always in `~/Downloads/Athena`. |
| **One more page** | Adds a page before you send |
| **Again** | Take the picture once more |
| **Picture** / **Text** | Send the whole page as a picture, or as text |
| **New booklet** | The next page starts another booklet |
| **Light** | Turns the phone's lamp on or off |
| **Front camera** / **Back camera** | Changes the camera |

Tap a paragraph to leave it out. Flick the page upwards to send it as a paper plane: it leaves the phone at the top and unfolds on the laptop.

> [!NOTE]
> Both work without the shortcut. The phone must know the laptop first: press **Super+G** once and let the phone answer. If you see "Press Super+G on the laptop once, so that the two know each other. Then send again.", do just that.

## Throw a page instead

You can also throw a captured page like any other screen: press **Super+G**, make a fist at the phone, open your hand at the laptop. Then you get one document, not a booklet:

- Printed text goes to `~/Documents/Athena` as an `.odt` file, with the drawings in their places. LibreOffice opens it.
- A drawing, a photo or a page sent as a picture goes to `~/Pictures/Athena`, made straight.

## Booklets

Pages you send one after the other become one booklet. It opens after the first page and grows with each new one. On the phone, 15 minutes without a page start a new booklet; **New booklet** starts one at once.

All of them are on a shelf: open **Athena Notes** in the laptop's app list. Or run this in the Athena folder:

```sh
/usr/bin/python3 booklet.py
```

Each booklet is a folder in `~/Athena/Notes`. In it you find the pages as `01.jpg`, `02.jpg` and so on, a PDF, and a text document once the pages were read.

The book is drawn with GTK 4.14, libadwaita and OpenGL ES 3. `install.sh` gets what is missing.

If the book can't open, the PDF opens instead.

### Keys in a booklet

| Key | What it does |
|---|---|
| `Right`, `Down`, `Page Down`, `Space` | Next pages |
| `Left`, `Up`, `Page Up`, `Backspace` | Pages before |
| `Home` | The cover |
| `End` | The last page |
| `F` or `F11` | Full screen, and back |
| `+` or `=` | Larger |
| `-` | Smaller |
| `0` | Normal size |
| `Up`, `Down` while larger | Move over the page |
| `C` | Cute notes, or your own page again |
| `O` | The photo as it was taken, with its shadows |
| `Esc` | Normal size first, then out of full screen |
| `Ctrl+W` or `Ctrl+Q` | Close |

With the mouse or touchpad: click a side of the book, turn the wheel, or drag a corner to turn. Hold `Ctrl` and turn the wheel, or pinch, to zoom. Drag to move while it is larger.

The buttons at the top do the same: all your notes, cute notes, open as PDF, full screen, larger and smaller.

Shadows on the paper are evened out on the screen only. The saved photos keep them.

## Handwriting

The phone reads print, not handwriting. Handwritten pages are read on the laptop by a model, a program that has learned to read pictures. It runs in [Ollama](https://ollama.com), on your own machine.

1. Install Ollama from its website.
2. Get a model that can see pictures:

   ```sh
   ollama pull qwen3.5:4b
   ```

3. Check that it is there:

   ```sh
   ollama list
   ```

   **You should see** `qwen3.5:4b` in the list.

That is all. Athena finds the model by itself. To name another one, set [`reader`](settings.md#every-key-of-configjson).

The laptop starts to read as soon as a handwritten page has arrived. It takes about two minutes a page on a small graphics card, longer without one. It pauses while you throw something. When a minute has passed without a new page and all are read, the text document is written.

Good to know:

- It reads Latin letters only.
- Numbers can be misread. The photo is always kept, so compare.
- Drawings are cut out and stay pictures.
- It has not been tried with pages from a real camera yet, only with test pages.
- Without a model you get the picture: "This looks like handwriting, so you got the picture…"

## Cute notes

Click **Cute notes** in the booklet, or press `C`. Your handwritten pages are shown again in a round, tidy hand, with your own drawings and formulas in place. Lines the laptop isn't sure about stay as you wrote them. Click **My own page** to go back.

This also needs a model that reads handwriting. A second, simpler version is made as well: your own writing on clean paper, without squares and shadows. Both are in the booklet's folder, under `Cute` and `Clean`, each with its own PDF.
