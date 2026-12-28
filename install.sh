#!/bin/sh
# Sets up the laptop side for the current user. No sudo, safe to run again.
set -e
cd "$(dirname "$0")"; here=$(pwd -P)
[ "$here" = "$(cd "$HOME" && pwd -P)/code/grab-throw" ] || { echo "Athena must live in ~/code/grab-throw (the shortcut looks for it there)."; exit 1; }

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

ext="$HOME/.local/share/gnome-shell/extensions/grab-throw@local"
mkdir -p "$ext/schemas"
cp shell-ext/*.js shell-ext/metadata.json "$ext/"
cp shell-ext/schemas/*.xml "$ext/schemas/"
glib-compile-schemas "$ext/schemas"

for b in google-chrome chromium; do
  [ -d "$HOME/.config/$b" ] || continue
  mkdir -p "$HOME/.config/$b/NativeMessagingHosts"
  cat > "$HOME/.config/$b/NativeMessagingHosts/in.grabthrow.host.json" <<J
{"name": "in.grabthrow.host", "description": "Athena", "path": "$here/host.py", "type": "stdio",
 "allowed_origins": ["chrome-extension://gijkipkbeieijmnijkgiompmekbjgidg/"]}
J
done

conf="$HOME/.config/grab-throw/config.json"
if [ ! -e "$conf" ]; then
  mkdir -p "$(dirname "$conf")"
  cat > "$conf" <<'J'
{"phone": "", "camera_ip": "", "camera_mac": "", "home": "192.168.1.", "scrcpy": "/usr/bin/scrcpy"}
J
  chmod 600 "$conf"; echo "Fill in your devices: $conf"
fi
echo "Done. Log out and in once, then run: gnome-extensions enable grab-throw@local"
