# What goes along from which program

A throw takes the real thing: the file, the folder, the page, the note. Where only a picture or only the program can go, it says so here, and Athena says so after the throw.

**How far this is proven.** The rules were tested on made-up windows and made-up answers of the programs. Of the changes on this page none has been tried in the real program yet. The Mac and Windows tables were written from the makers' descriptions; no Mac and no Windows computer was at hand.

The phone goes to the right page of a PDF by itself. Any other file opens there at its beginning, so Athena tells you the page, slide, sheet or line you were at.

## Linux

| Program | What goes along | What doesn't |
|---|---|---|
| Chrome, Edge, Brave, Vivaldi, Chromium with the add-on | the page, at the words you marked or were reading, or at the second of a video | private windows stay |
| Firefox | the page; with the add-on also the place on it, without it only words you marked | private windows stay |
| Other browsers without the add-on | the page, at words you marked | where you had scrolled to |
| Files (Nautilus) | the picked files, or the open folder | a disk, your home folder, very large folders |
| Nemo, Caja, Thunar, Dolphin, PCManFM | the same. These don't say which folder is open, so Athena takes the one that holds everything the window shows | when two folders fit, nothing goes and you are asked to press Ctrl+C. Dolphin may show its files only to programs like Athena while KDE's screen reader support is on; otherwise a picture goes |
| VS Code, VSCodium, Cursor | the open file, also with changes that aren't saved; the line, as the editor last noted it (up to a minute old) | the folder or workspace is never sent |
| LibreOffice Writer, Calc, Impress | the file; the page, sheet or slide is told | changes that aren't saved |
| Text editors | the file, or the text on the screen when it isn't saved; the line is told | |
| GIMP, Krita, Inkscape | the open file | changes that aren't saved; Athena says so |
| Evince, Papers, Okular and others | the PDF at its page. When the program doesn't tell the page, it is found from the picture | see "Thick PDFs" |
| Thunderbird | the text of the open mail | the mail itself, attachments |
| Obsidian | the same note, when the phone has the vault | |
| Slack, Discord, Teams | the same chat, by its own address | without an address only the app opens |
| WhatsApp, Telegram and Signal programs | the app | which chat it was. A name in the title can belong to two people, so it isn't used |

## Mac

Not tried on a Mac. Word, Notes and the others answer only when you allow it: open them, then choose *Ask open programs* in Athena's menu. Without that the file still goes, but not the page.

| Program | What goes along | What doesn't |
|---|---|---|
| Safari, Chrome, Edge, Brave, Firefox | the page, at words you marked | Safari doesn't say whether a window is private |
| Finder | the picked files, or the open folder | |
| Preview | the file, and its page when the title of the window tells it in English | the page in other languages |
| Notes | the text of the picked note | pictures in it; a locked note stays |
| Mail | the text of the picked mail | attachments |
| Word, PowerPoint, Keynote | the file; the page or slide is told | changes that aren't saved |
| Excel, Numbers | the file; the name of the sheet is told | changes that aren't saved |
| Pages | the file | the page |
| VS Code, VSCodium | the open file, also with changes that aren't saved; the line, as last noted | |
| Photoshop | the open file | changes that aren't saved |
| Slack, Discord, Teams | the same chat, by its own address | |
| WhatsApp, Telegram, Signal, Messages | the app, where the phone has it | which chat it was |

## Windows

Not tried on Windows.

| Program | What goes along | What doesn't |
|---|---|---|
| Edge, Chrome, Firefox | the page, at words you marked | private windows stay |
| File Explorer | the picked files, or the open folder | |
| Word, PowerPoint, Excel | the file; the page, slide or sheet is told. A file on a company's SharePoint goes as its address | changes that aren't saved; a file that is only in a private OneDrive and not on this computer |
| OneNote | the address of the page | a notebook that is only on this computer goes as text |
| Outlook | the subject and the text the window shows | attachments |
| Photos | the picture | |
| VS Code, VSCodium | the open file, also with changes that aren't saved; the line, as last noted | |
| Photoshop | the open file | changes that aren't saved |
| Adobe Reader | the file | its page, unless the tools under "Thick PDFs" are installed |
| Slack, Discord, Teams | the same chat, by its own address | |
| WhatsApp, Telegram, Signal | the app | which chat it was |

## From the phone to the computer

- A page opens in a new window of your own browser. On Linux an app's website, and a mail you had begun, open in Chrome.
- A file opens in the program you have chosen for its kind. Code, and anything a computer could run, is only shown in its folder.
- On Linux a PDF opens at its page in Evince, Papers, Atril, Xreader, Okular and in browsers. On the Mac and on Windows it opens at the beginning.
- LibreOffice goes to the words you were reading, when the phone could tell them.

## Thick PDFs

When the viewer doesn't tell the page, Athena looks for the words on the phone's screen in the text of the PDF. Without them it compares how long the words of each line are, and then the pictures of the few pages that fit. In a made-up book of 400 pages this took about one and a half seconds on one laptop. It needs `pdftotext` and `pdftoppm` (poppler). When a page is enlarged beyond the edges of the screen, only the words help. Two equal pages are never guessed; then the file opens at its beginning.

## Where the makers describe it

[Word](https://learn.microsoft.com/en-us/office/vba/api/word.wdinformation), [PowerPoint](https://learn.microsoft.com/en-us/office/vba/api/powerpoint.slide.slideindex), [Outlook](https://learn.microsoft.com/en-us/office/vba/api/outlook.olobjectclass), [OneNote](https://learn.microsoft.com/en-us/office/client-developer/onenote/application-interface-onenote), [Keynote](https://iworkautomation.com/keynote/document.html), [Numbers](https://iworkautomation.com/numbers/document.html), [Electron](https://www.electronjs.org/docs/latest/tutorial/accessibility). Notes, Mail, Photoshop and Office on the Mac: their own dictionaries, in Script Editor under *File, Open Dictionary*.
