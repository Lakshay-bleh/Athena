#!/bin/sh
# Sets up the laptop side for you. Safe to run again. Only missing packages need your password.
#   ./install.sh            sets up      ./install.sh --check    only says what this computer has and lacks
#   ./install.sh --remove   takes everything out again, but not your notes, settings and files
set -e
cd "$(dirname "$0")"; here=$(pwd -P)
conf_home="${XDG_CONFIG_HOME:-$HOME/.config}"; data_home="${XDG_DATA_HOME:-$HOME/.local/share}"

if [ "${1:-}" = --remove ]; then . "$here/athena/desks/remove.sh"; exit; fi

. "$here/athena/desks/setup.sh"
echo "${PRETTY_NAME:-Linux}, ${XDG_CURRENT_DESKTOP:-no desktop}"
if [ -n "$no" ]; then echo "$no"; exit 1; fi
/usr/bin/python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Athena needs Python 3.12 or newer."; exit 1; }
[ "$(uname -m)" = x86_64 ] || [ "$(uname -m)" = aarch64 ] || { echo "The hand tracking exists only for 64-bit Intel, AMD and ARM."; exit 1; }
look
if [ "${1:-}" = --check ]; then [ -z "$lack" ] && echo "Everything is there." || echo "Missing:$lack"; exit; fi
if [ -n "$lack" ]; then
  fetch || exit 1
  look; [ -z "$lack" ] || { echo "Still not there:$lack"; exit 1; }
fi

[ -x .venv/bin/pip ] || /usr/bin/python3 -m venv .venv
cmp -s requirements.txt .venv/requirements.txt || { .venv/bin/pip install -q -r requirements.txt && cp requirements.txt .venv/; }   # an update that needs nothing new asks nobody

settings="$conf_home/grab-throw"
ext="$HOME/.local/share/gnome-shell/extensions/grab-throw@local"
mkdir -p "$settings"
printf '%s\n' "$here" > "$settings/folder"   # where the shortcut looks
if [ "$desk" = gnome ]; then
  mkdir -p "$ext/schemas"
  cp shell-ext/*.js shell-ext/metadata.json "$ext/"
  cp shell-ext/schemas/*.xml "$ext/schemas/"
  glib-compile-schemas "$ext/schemas"
fi

for b in google-chrome chromium BraveSoftware/Brave-Browser microsoft-edge vivaldi; do
  [ -d "$HOME/.config/$b" ] || continue
  mkdir -p "$HOME/.config/$b/NativeMessagingHosts"
  cat > "$HOME/.config/$b/NativeMessagingHosts/in.grabthrow.host.json" <<J
{"name": "in.grabthrow.host", "description": "Athena", "path": "$here/athena/host.py", "type": "stdio",
 "allowed_origins": ["chrome-extension://gijkipkbeieijmnijkgiompmekbjgidg/"]}
J
done

# Firefox and the browsers made from it look in folders of their own
for b in .mozilla/native-messaging-hosts:.mozilla .librewolf/native-messaging-hosts:.librewolf .mozilla/native-messaging-hosts:snap/firefox; do
  [ -d "$HOME/${b#*:}" ] || continue
  mkdir -p "$HOME/${b%:*}"
  cat > "$HOME/${b%:*}/in.grabthrow.host.json" <<J
{"name": "in.grabthrow.host", "description": "Athena", "path": "$here/athena/host.py", "type": "stdio",
 "allowed_extensions": ["grab-throw@athena"]}
J
done

apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$apps"
fonts="${XDG_DATA_HOME:-$HOME/.local/share}/fonts"; mkdir -p "$fonts" && cp phone-app/app/src/main/res/font/patrick_hand.ttf "$fonts/PatrickHand.ttf"
cat > "$apps/in.grabthrow.Book.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena Notes
Comment=All pages you captured: your own and written again
Exec=/usr/bin/python3 "$here/athena" notes
Icon=$here/docs/booklet.svg
Categories=Office;Viewer;
J

# the notes also stand on the desktop, where everybody looks first
folder=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
if [ -d "$folder" ] && [ "$folder" != "$HOME" ]; then
  cp "$apps/in.grabthrow.Book.desktop" "$folder/Athena Notes.desktop"; chmod +x "$folder/Athena Notes.desktop"
  gio set "$folder/Athena Notes.desktop" metadata::trusted true 2>/dev/null || true
fi

cat > "$apps/in.grabthrow.Check.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Check & fix
Comment=Checks the laptop and both phones and repairs what it can
Exec=/usr/bin/python3 "$here/athena" check
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Recent.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Recent throws
Comment=What you threw, which way and when
Exec=/usr/bin/python3 "$here/athena" recent
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Meet.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Set up phone
Comment=One picture code, and the phone and this laptop know each other
Keywords=scan;scanner;qr;code;connect;pair;link;laptop;phone;
Exec=/usr/bin/python3 "$here/athena" setup
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.IPhone.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: iPhone or iPad
Comment=A page for Safari there, without an app
Exec=/usr/bin/python3 "$here/athena" iphone
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Pair.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Connect phone
Comment=Once, so that thrown apps close on the phone
Exec=/usr/bin/python3 "$here/athena" connect
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.News.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: My phone
Exec=/usr/bin/python3 "$here/athena" news.py
Icon=$here/docs/athena.svg
NoDisplay=true
J

cat > "$apps/in.grabthrow.Mine.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: My hand signs
Comment=Teach hand control a sign of your own
Exec=/usr/bin/python3 "$here/athena" signs
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Mirror.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Phone's screen
Comment=The phone's screen in a window here. Open it again to end it
Exec=/usr/bin/python3 "$here/athena" mirror
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Keys.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Type on the phone
Comment=This keyboard and mouse on the phone, until you hold Esc
Exec=/usr/bin/python3 "$here/athena" keys
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Find.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Find my phone
Comment=Rings your phone, also when it is silent
Exec=/usr/bin/python3 "$here/athena" find
Icon=$here/docs/athena.svg
Categories=Utility;
Keywords=ring;lost;where;
J

cat > "$apps/in.grabthrow.Phone.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Phone
Comment=Its battery, its music, files for it, and what it may start here
Exec=/usr/bin/python3 "$here/athena" phone
Icon=$here/docs/athena.svg
Categories=Utility;
Keywords=battery;music;send;files;commands;
J

# the command athena, for the terminal. Another program of that name stays as it is
order="$HOME/.local/bin/athena"
if [ -e "$order" ] && ! grep -qs 'put here by the install.sh of Athena' "$order"; then
  echo "$order is something else, so the command athena isn't there. This does the same: python3 \"$here/athena\""
else
  mkdir -p "$HOME/.local/bin"
  cat > "$order" <<J
#!/bin/sh
# put here by the install.sh of Athena
exec /usr/bin/python3 "$here/athena" "\$@"
J
  chmod 755 "$order"
  case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "The command athena is in ~/.local/bin, which your terminal doesn't look into yet. Logging in again is often enough." ;; esac
fi

conf="$settings/config.json"
if [ ! -e "$conf" ]; then
  mkdir -p "$(dirname "$conf")"
  cat > "$conf" <<'J'
{"camera": "auto"}
J
  chmod 600 "$conf"
fi
.venv/bin/python athena door.py setup 2>/dev/null || echo "The button \"Send to laptop\" on the phone will not work: it needs systemd."   # throwing works without it
.venv/bin/python athena update.py setup 2>/dev/null || true   # the daily look for a newer version

# the first time, the code for the phone comes by itself; later it is "Athena: Set up phone" among the apps
if ! grep -qs '"phone": "[0-9a-f]' "$settings/door.json" "$settings/config.json" && [ ! -s "$HOME/.cache/grab-throw/phone-line" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  setsid /usr/bin/python3 "$here/athena" setup >/dev/null 2>&1 </dev/null &
fi

if [ "$desk" = gnome ]; then
  echo "Done. Log out and in once, then run: gnome-extensions enable grab-throw@local"
  echo "The phone is set up with the code on the screen. Camera and shortcuts: gnome-extensions prefs grab-throw@local"
  exit
fi

start="/usr/bin/python3 \"$here/athena\" desk"
case $desk in
  sway) echo "Add this line to ~/.config/sway/config, so that Athena starts with Sway:"; echo "  exec $start" ;;
  hypr)
     if [ -e "$conf_home/hypr/hyprland.lua" ]; then
       echo "Add this line to ~/.config/hypr/hyprland.lua, so that Athena starts with Hyprland:"
       echo "  hl.on(\"hyprland.start\", function() hl.exec_cmd([[$start]]) end)"
     else
       echo "Add this line to ~/.config/hypr/hyprland.conf, so that Athena starts with Hyprland:"; echo "  exec-once = $start"
     fi ;;
  *) mkdir -p "$conf_home/autostart"
     cat > "$conf_home/autostart/in.grabthrow.Desk.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena
Comment=Hears the shortcut and draws the window in your hand
Exec=$start
Icon=$here/docs/athena.svg
NotShowIn=GNOME;
J
  ;;
esac
setsid /usr/bin/python3 "$here/athena" desk >/dev/null 2>&1 </dev/null &
n=0; sock="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/grab-throw/card.sock"
while [ ! -S "$sock" ] && [ $n -lt 50 ]; do sleep .1; n=$((n + 1)); done
[ -S "$sock" ] || { echo "The helper doesn't start. This says why:"; echo "  $start"; exit 1; }
keys=$(/usr/bin/python3 "$here/athena" desk keys)
echo "Done. The shortcut is $keys. Another one: write {\"throw\": \"<Super><Alt>g\"} into $settings/desk.json and log in again."
echo "The phone is set up with the code on the screen. Later it is \"Athena: Set up phone\" among the apps."
