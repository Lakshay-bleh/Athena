# Read by install.sh and remove.sh: what Athena puts among the apps. Needs $here and $data_home.
old_entries="Book Check Recent Pair Meet IPhone Find News Keys Mine Mirror Phone"   # from when each part was an app of its own

gone() { for f in "$@"; do if [ -e "$f" ]; then rm -f -- "$f"; fi; done; }

# Only an entry that starts something in this very folder is ours, whatever it is called.
gone_if_ours() { for e in "$@"; do if grep -s '^Exec=' "$e" | grep -qF "\"$here/"; then gone "$e"; fi; done; }

desktop_folder() { xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop"; }

clear_old_entries() {
  for n in $old_entries; do gone_if_ours "$data_home/applications/in.grabthrow.$n.desktop"; done
  gone_if_ours "$(desktop_folder)/Athena Notes.desktop"
}

clear_entry() { gone_if_ours "$data_home/applications/in.grabthrow.Athena.desktop" "$(desktop_folder)/Athena.desktop"; }

write_entry() {
  mkdir -p "$data_home/applications"
  # an open notebook is a window of its own; StartupWMClass puts it under the same icon
  cat > "$data_home/applications/in.grabthrow.Athena.desktop" <<J
[Desktop Entry]
Type=Application
Name=Athena
Comment=Your phone and this laptop
Exec=/usr/bin/python3 "$here/home.py"
Icon=$here/docs/athena.svg
Categories=Utility;
Keywords=phone;scan;scanner;qr;code;connect;pair;link;iphone;ipad;notes;notebook;check;fix;find;ring;lost;mirror;screen;type;keyboard;battery;music;files;send;commands;recent;throws;signs;
StartupWMClass=in.grabthrow.Book
Actions=mirror;find;notes;check;

[Desktop Action mirror]
Name=Phone's screen
Exec=/usr/bin/python3 "$here/mirror.py"

[Desktop Action find]
Name=Find my phone
Exec="$here/.venv/bin/python" "$here/asone.py" find

[Desktop Action notes]
Name=Notes
Exec=/usr/bin/python3 "$here/home.py" --page notes

[Desktop Action check]
Name=Check & fix
Exec=/usr/bin/python3 "$here/home.py" --page check
J
  # it also stands on the desktop, where everybody looks first
  folder=$(desktop_folder)
  if [ -d "$folder" ] && [ "$folder" != "$HOME" ]; then
    cp "$data_home/applications/in.grabthrow.Athena.desktop" "$folder/Athena.desktop"; chmod +x "$folder/Athena.desktop"
    gio set "$folder/Athena.desktop" metadata::trusted true 2>/dev/null || true
  fi
}
