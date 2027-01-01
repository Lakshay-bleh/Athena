# Read by install.sh --remove. Each file here is one that install.sh made; nothing is searched for and nobody else's file is touched.
gone() { for f in "$@"; do if [ -e "$f" ]; then rm -f -- "$f"; fi; done; }
empty() { rmdir -- "$1" 2>/dev/null || true; }   # only if nothing is left in it

command -v gnome-extensions >/dev/null 2>&1 && gnome-extensions disable grab-throw@local 2>/dev/null || true
/usr/bin/python3 "$here/athena" desk quit 2>/dev/null || true
systemctl --user disable -q --now athena-door.socket athena-update.timer athena-iphone.socket 2>/dev/null || true
for n in door.socket door.service update.timer update.service iphone.socket iphone.service; do gone "$HOME/.config/systemd/user/athena-$n"; done
systemctl --user daemon-reload 2>/dev/null || true

ext="$HOME/.local/share/gnome-shell/extensions/grab-throw@local"
gone "$ext/undo.js" "$ext/board.js" "$ext/away.js" "$ext/keys.js" "$ext/card.js" "$ext/extension.js" "$ext/prefs.js" "$ext/start.js" "$ext/metadata.json" "$ext/schemas/gschemas.compiled" "$ext/schemas/org.gnome.shell.extensions.grab-throw.gschema.xml"
empty "$ext/schemas"; empty "$ext"

for b in google-chrome chromium BraveSoftware/Brave-Browser microsoft-edge vivaldi; do gone "$HOME/.config/$b/NativeMessagingHosts/in.grabthrow.host.json"; done
gone "$HOME/.mozilla/native-messaging-hosts/in.grabthrow.host.json" "$HOME/.librewolf/native-messaging-hosts/in.grabthrow.host.json"
for n in Book Check Recent Pair Meet IPhone Find News Keys Mine Mirror; do gone "$data_home/applications/in.grabthrow.$n.desktop"; done
if grep -qs 'put here by the install.sh of Athena' "$HOME/.local/bin/athena"; then gone "$HOME/.local/bin/athena"; fi
desktop=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
gone "$desktop/Athena Notes.desktop" "$data_home/fonts/PatrickHand.ttf" "$conf_home/autostart/in.grabthrow.Desk.desktop" "$conf_home/grab-throw/folder"

echo "Athena is out. Your notes are still in ~/.cache/grab-throw, your settings in $conf_home/grab-throw and this folder is as it was: delete them yourself if you want."
echo "Packages stay installed. The add-on in Chrome is taken out in chrome://extensions, and a line in Sway's or Hyprland's settings is yours to delete."
