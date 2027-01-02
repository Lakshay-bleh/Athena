#!/bin/sh
# Sets up the laptop side for you. Safe to run again. Only missing packages need your password.
#   ./install.sh            sets up      ./install.sh --check    only says what this computer has and lacks
#   ./install.sh --remove   takes everything out again, but not your notes, settings and files
set -e
case "${1:-}" in
  ''|--check|--remove) ;;
  *) sed -n '2,4s/^# //p' "$0"; case "$1" in -h|--help) exit 0 ;; *) exit 2 ;; esac ;;   # a typing mistake installs nothing
esac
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

why=$(.venv/bin/python -c 'import cv2, mediapipe' 2>&1) || { echo "The hand can't be found on this computer, so nothing was set up:"; echo "$why" | tail -n 1; exit 1; }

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

# Firefox and the browsers made from it look in folders of their own. As a Snap, Firefox has the desktop look in the usual one
for b in .mozilla/native-messaging-hosts:.mozilla .librewolf/native-messaging-hosts:.librewolf .mozilla/native-messaging-hosts:snap/firefox; do
  [ -d "$HOME/${b#*:}" ] || continue
  mkdir -p "$HOME/${b%:*}"
  cat > "$HOME/${b%:*}/in.grabthrow.host.json" <<J
{"name": "in.grabthrow.host", "description": "Athena", "path": "$here/athena/host.py", "type": "stdio",
 "allowed_extensions": ["grab-throw@athena"]}
J
done

/usr/bin/python3 "$here/athena" boxed.py setup || true   # Chromium, Brave and others as a Snap or Flatpak

fonts="$data_home/fonts"; mkdir -p "$fonts" && cp phone-app/app/src/main/res/font/patrick_hand.ttf "$fonts/PatrickHand.ttf"
. "$here/athena/desks/entries.sh"
write_entry
clear_old_entries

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

# the first time, the code for the phone comes by itself; later it is in Athena, under Connect a device
if ! grep -qs '"phone": "[0-9a-f]' "$settings/door.json" "$settings/config.json" && [ ! -s "$HOME/.cache/grab-throw/phone-line" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  setsid /usr/bin/python3 "$here/athena" scan >/dev/null 2>&1 </dev/null &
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
echo "The phone is set up with the code on the screen. Later it is in Athena, under Connect a device."
