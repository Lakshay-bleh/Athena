# Athena on Windows

For Windows 10 (2004 or later) and 11. **Early: it has only been tried on a stand-in for Windows, not on a Windows computer yet.**

## Install

1. Unzip `Athena-…-windows.zip` where it can stay and start `Athena.exe`.
2. Windows doesn't know the program, because it isn't signed: *More info*, *Run anyway*. The version from the Microsoft Store will not ask.
3. Windows Firewall asks once: allow Athena on private networks. The laptop and the phone have to be in the same network. If you said no, Settings of Windows, *Allow an app through firewall*.
4. The page "Connect a device" appears. Scan its code with Athena on the phone, or type the letters the phone shows.

Then **Ctrl+Alt+G**: open hand, fist, carry it to the phone, open. The same keys again cancel. The keys, the camera and starting with Windows are in Athena beside the clock, under Settings.

More phones and computers: **Connect a device** in the menu beside the clock. It lists what is connected, and you choose there which phone throws go to. See [Connect a device](computers.md).

The Chrome add-on is in the folder `chrome-addon`; it works in Chrome and Edge: extensions page, *Developer mode*, *Load unpacked*.

To remove it: Quit beside the clock, then delete the folder. Turn off starting with Windows first if you had chosen it.

## Type on the phone, and its screen here

Both are in the menu, and can have a shortcut under Settings.

- **Type on the phone** covers the screen and passes keys and mouse on. Hold Esc to leave. Alt+Tab, the Windows key and Ctrl+Alt+Del stay with the system, and when they bring something else to the front, it ends. It never types into passwords.
- **Phone's screen** needs [scrcpy](https://github.com/Genymobile/scrcpy) and `adb`. Allow this computer once with `adb pair`, as [Android describes it](https://developer.android.com/tools/adb#wireless-android11-command-line), and switch Wireless debugging on when you want to use it.
- Both end when the computer locks.

Neither has been tried on a real Windows computer yet.

## From the source

    pip install -r requirements-windows.txt
    python -m windows

`pyinstaller athena/windows/package/athena.spec` and `python athena/windows/package/package.py 0.1.0` make the zip and the package for the Store.

## Tests

    python -m unittest tests.test_windows
    python -m athena.laptop.stage <photos> <pictures>              any computer: real hand detection and messages, windows that are only numbers
    python -m athena.laptop.proof <photos> <pictures> [Athena.exe]   a Windows computer only for tests: real windows, opened and closed

`<photos>` holds `fist.jpg` and `woman_hands.jpg` from `https://storage.googleapis.com/mediapipe-assets/`.

`windows/package/windows.yml` does all of it on GitHub's Windows machine, once it is in `.github/workflows`.

## The Microsoft Store

The Store signs the package, so no certificate is needed.

1. Open a developer account in Partner Center and reserve the name.
2. Copy the three values under *Product identity* into `ATHENA_NAME`, `ATHENA_PUBLISHER` and `ATHENA_SHOWN`, and run `package.py` again. The version's last number stays 0.
3. Run the Windows App Certification Kit on the package.
4. The listing needs a description and at least one screenshot (PNG, 1366 × 768 or larger; four are better), an age rating, and a privacy policy, because the camera is used.
5. Say why the restricted capabilities are there:
   - `runFullTrust`: a desktop program that shows a card over other windows and closes the window that was thrown.
   - `unvirtualizedResources`: Chrome and Edge find the add-on's helper through their NativeMessagingHosts keys, and only those keys are written outside the package.
