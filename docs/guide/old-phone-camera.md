# An old phone as the camera

After this page an old Android phone watches your hand instead of a webcam.

This is how Athena was first built. It takes more steps than a webcam. If you have a webcam, start with that.

## How it works

The old phone stands beside the laptop. When you press **Super+G**, a program named [scrcpy](https://github.com/Genymobile/scrcpy) opens the phone's camera over Wi-Fi and hands the picture to a virtual webcam, `/dev/video10`. Athena reads that webcam. After the throw the camera closes.

The two connect with `adb`, Android's tool for controlling a phone from a computer.

## What you need

- An old phone with Android 12 or newer. scrcpy needs that for the camera.
- Its place: standing beside the laptop, with the back camera looking at you.
- A charger, because it should always be on.
- The [normal setup](tutorial.md) up to step 6.

The commands were made for a Xiaomi Redmi. Other phones should work, but were not tried.

## Step 1: Install the programs

```sh
sudo apt install adb ffmpeg v4l2loopback-dkms
```

The scrcpy in Ubuntu 24.04 is version 1.25, which can't open a camera. Get version 2.2 or newer from [scrcpy's own page](https://github.com/Genymobile/scrcpy/blob/master/doc/linux.md) and note where you put it.

```sh
scrcpy --version
```

**You should see** `scrcpy 2.2` or a higher number.

## Step 2: Make the virtual webcam

In the Athena folder:

```sh
sudo athena/data/webcam-driver.sh
```

**You should see** `Webcam driver ready`. It is loaded again at every start of the laptop.

**If this didn't happen:** if it stops with an error from `modprobe`, the driver was not built or your laptop's Secure Boot refused it. Run `sudo apt install --reinstall v4l2loopback-dkms` and read what it prints.

## Step 3: Allow the laptop on the old phone

1. On the old phone, open Settings, About phone, and tap the build number seven times. Developer options appear.
2. In Developer options, turn on **USB debugging**. On a Xiaomi, turn on **USB debugging (Security settings)** too.
3. Connect the phone to the laptop with a cable and run:

   ```sh
   adb devices
   ```

4. The phone asks whether to allow this computer. Tick "Always allow" and accept.

**You should see** one line that ends in `device`, not `unauthorized`.

Now open the way over Wi-Fi. Athena uses port 5555:

```sh
adb tcpip 5555
```

## Step 4: Find its addresses

Still with the cable:

```sh
adb shell ip addr show wlan0
```

Look for two lines. They look like this:

```text
link/ether aa:bb:cc:dd:ee:ff
inet 192.168.1.50/24
```

The first is the hardware address, the second the Wi-Fi address without the `/24`. If your phone shows a random hardware address for each network, that is fine, as long as it keeps the same one at home.

Take out the cable and check:

```sh
adb connect 192.168.1.50:5555
adb -s 192.168.1.50:5555 shell echo hello
```

**You should see** `hello`.

## Step 5: Install the small wake app

A camera that opens while the screen sleeps can get stuck. The app in `redmi-wake/`, named "Grab Wake", turns the screen on first. You need Gradle 9.3 or newer, Java 17 and the Android SDK.

```sh
cd redmi-wake
gradle :app:assembleRelease
adb -s 192.168.1.50:5555 install app/build/outputs/apk/release/app-release.apk
cd ..
```

**You should see** `Success`.

It also switches Wireless debugging on again after a restart, once `ready.py` in step 7 has given it that right.

## Step 6: Tell Athena

On GNOME, open the settings window (`gnome-extensions prefs grab-throw@local`), choose "Another phone" at **Watch with**, and fill in the address, the hardware address and a name. On another desktop, write them into the file below.

Then add the last two by hand in `~/.config/grab-throw/config.json`. `install.sh` wrote `"camera": "auto"` there. Choosing "Another phone" takes it out; if it is still there, take it out yourself. It should look like this in the end, with your own values:

```json
{
  "phone": "your phone's id",
  "camera_ip": "192.168.1.50",
  "camera_mac": "aa:bb:cc:dd:ee:ff",
  "camera_name": "the old phone",
  "home": "192.168.1.",
  "scrcpy": "/usr/local/bin/scrcpy"
}
```

Write the hardware address in small letters. `home` is how all addresses in your home begin. Each key is explained in [Settings](settings.md#every-key-of-configjson).

## Step 7: Keep it connected

```sh
python3 athena ready.py
```

It connects both phones, looks through the camera once, and keeps them connected after sleep or a Wi-Fi drop. It runs until you stop it with `Ctrl+C`.

**You should see** a message like "The old phone and your phone are ready."

**If this didn't happen**

- "Not connected yet: … I'll keep trying.": the names in the message tell you which one is missing.
- Nothing at all: `home` doesn't match your network. See `ip -4 addr`.

To start it at every login, you can make a user service with the name `phones-ready`. `install.sh` doesn't do this for you. "Check & fix" looks for that name.

```ini
# ~/.config/systemd/user/phones-ready.service
[Unit]
Description=Keeps Athena's phones connected

[Service]
ExecStart=/usr/bin/python3 %h/Athena/athena ready.py
Restart=on-failure

[Install]
WantedBy=default.target
```

```sh
systemctl --user enable --now phones-ready
```

Change `%h/Athena` if your folder is somewhere else. `%h` means your home folder.

## Step 8: Try it

Press **Super+G**. The old phone's screen turns on and you hear the rising sound. Starting this camera takes longer than a webcam.

If it goes wrong, look up the message in [Fix a problem](fix.md#the-camera).

## Extras

- **Use it as a webcam in meetings.** `athena/data/redmi-cam.sh` turns the camera on. Run it again to turn it off. In your meeting, choose the camera named "Redmi". A throw works while it is on.
- **The phone often looks offline.** Some phones offer the laptop a direct Wi-Fi link that dies silently. `sudo athena/data/no-direct-wifi.sh` makes the laptop refuse such links. The script's first lines say how to undo it.

> [!WARNING]
> The camera's picture goes over your Wi-Fi through `adb` on port 5555, not over Athena's own encrypted line. With this port open, a computer in your Wi-Fi can ask the old phone for access. The phone asks you before it lets a new one in. Refuse what you don't know, and don't use this on a Wi-Fi you share with strangers.
