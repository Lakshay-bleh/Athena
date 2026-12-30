#!/bin/sh
# Sets up the laptop side for the current user. No sudo, safe to run again.
set -e
cd "$(dirname "$0")"; here=$(pwd -P)

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt

settings="${XDG_CONFIG_HOME:-$HOME/.config}/grab-throw"
ext="$HOME/.local/share/gnome-shell/extensions/grab-throw@local"
mkdir -p "$ext/schemas" "$settings"
printf '%s\n' "$here" > "$settings/folder"   # where the shortcut looks
cp shell-ext/*.js shell-ext/metadata.json "$ext/"
cp shell-ext/schemas/*.xml "$ext/schemas/"
glib-compile-schemas "$ext/schemas"

for b in google-chrome chromium BraveSoftware/Brave-Browser microsoft-edge vivaldi; do
  [ -d "$HOME/.config/$b" ] || continue
  mkdir -p "$HOME/.config/$b/NativeMessagingHosts"
  cat > "$HOME/.config/$b/NativeMessagingHosts/in.grabthrow.host.json" <<J
{"name": "in.grabthrow.host", "description": "Athena", "path": "$here/host.py", "type": "stdio",
 "allowed_origins": ["chrome-extension://gijkipkbeieijmnijkgiompmekbjgidg/"]}
J
done

apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$apps"
fonts="${XDG_DATA_HOME:-$HOME/.local/share}/fonts"; mkdir -p "$fonts" && cp phone-app/app/src/main/res/font/patrick_hand.ttf "$fonts/PatrickHand.ttf"
cat > "$apps/in.grabthrow.Book.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena Notes
Comment=All pages you captured: your own and written again
Exec=/usr/bin/python3 "$here/booklet.py"
Icon=$here/docs/booklet.svg
Categories=Office;Viewer;
J

# the notes also stand on the desktop, where everybody looks first
desk=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
if [ -d "$desk" ] && [ "$desk" != "$HOME" ]; then
  cp "$apps/in.grabthrow.Book.desktop" "$desk/Athena Notes.desktop"; chmod +x "$desk/Athena Notes.desktop"
  gio set "$desk/Athena Notes.desktop" metadata::trusted true 2>/dev/null || true
fi

cat > "$apps/in.grabthrow.Check.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Check & fix
Comment=Checks the laptop and both phones and repairs what it can
Exec="$here/.venv/bin/python" "$here/heal.py" --show
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Recent.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Recent throws
Comment=What you threw, which way and when
Exec=/usr/bin/python3 "$here/recent.py"
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.Pair.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Connect phone
Comment=Once, so that thrown apps close on the phone
Exec=/usr/bin/python3 "$here/direct.py" pair
Icon=$here/docs/athena.svg
Categories=Utility;
J

cat > "$apps/in.grabthrow.News.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: My phone
Exec=/usr/bin/python3 "$here/news.py"
Icon=$here/docs/athena.svg
NoDisplay=true
J

cat > "$apps/in.grabthrow.Find.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena: Find my phone
Comment=Rings your phone, also when it is silent
Exec="$here/.venv/bin/python" "$here/asone.py" find
Icon=$here/docs/athena.svg
Categories=Utility;
Keywords=ring;lost;where;
J

conf="$settings/config.json"
if [ ! -e "$conf" ]; then
  mkdir -p "$(dirname "$conf")"
  cat > "$conf" <<'J'
{"phone": "", "camera": "/dev/video0"}
J
  chmod 600 "$conf"
fi
.venv/bin/python door.py setup || echo "The button \"Send to laptop\" on the phone will not work: it needs systemd."   # throwing works without it
echo "Done. Log out and in once, then run: gnome-extensions enable grab-throw@local"
echo "Pick your phone and camera with: gnome-extensions prefs grab-throw@local"
