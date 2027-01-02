#!/bin/sh
# Runs inside the container that athena/desks/try.sh made, never on a computer somebody uses: it installs and removes things.
#   prepare        as root: an account and what any desktop system has    desktop NAME   as root: that desktop's window manager
#   names          as root: does the system's package list have every name that setup.sh may ask for
#   session NAME   as that account: a desktop without a screen, and in it everything the README says
set -u
[ -e /.dockerenv ] || { echo "Only inside a container. Use athena/desks/try.sh."; exit 1; }
here=$(cd "$(dirname "$0")/../.." && pwd -P); me=$here/athena/desks/try-inside.sh
. /etc/os-release
case " $ID ${ID_LIKE:-} " in *" debian "*) family=apt ;; *" fedora "*) family=dnf ;; *" arch "*) family=pacman ;; *suse*) family=zypper ;; *) echo "not known: $ID"; exit 1 ;; esac

put() {
  case $family in
    apt) apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$@" ;;
    dnf) dnf install -y -q --setopt=install_weak_deps=False "$@" ;;
    pacman) pacman -S --needed --noconfirm --noprogressbar "$@" ;;
    zypper) zypper -q --non-interactive install --no-recommends "$@" ;;
  esac >/tmp/put.log 2>&1 || { tail -5 /tmp/put.log; return 1; }
}
known() {   # on openSUSE python3-gobject is a name that python313-gobject answers to
  case $family in
    apt) apt-cache show "$1" 2>/dev/null | grep -q "^Package: $1\$" ;;
    dnf) [ -n "$(dnf -q repoquery "$1" 2>/dev/null)" ] ;;
    pacman) pacman -Si "$1" >/dev/null 2>&1 ;;
    zypper) zypper -q --non-interactive search --provides -x "$1" >/dev/null 2>&1 ;;
  esac
}
good=0; bad=0
say() { if [ "$1" = 0 ]; then good=$((good + 1)); echo "  ok    $2"; else bad=$((bad + 1)); echo "  FAIL  $2"; fi; }
try() { what=$1; shift; "$@" >/tmp/try.log 2>&1; r=$?; say $r "$what"; [ $r = 0 ] || tail -n "${LINES_SHOWN:-12}" /tmp/try.log | sed 's/^/          /'; return $r; }
wait_for() { n=0; while ! eval "$1" >/dev/null 2>&1 && [ $n -lt 150 ]; do sleep .2; n=$((n + 1)); done; eval "$1" >/dev/null 2>&1; }

case ${1:-} in
prepare)
  case $family in
    apt) put sudo git ca-certificates python3 dbus procps ;;
    dnf) put sudo git python3 dbus-daemon procps-ng diffutils util-linux ;;
    pacman) pacman -Syu --noconfirm --noprogressbar >/tmp/put.log 2>&1 || tail -5 /tmp/put.log; put sudo git python dbus procps-ng diffutils ;;
    zypper) zypper -q --non-interactive --gpg-auto-import-keys refresh >/dev/null; put sudo git python3 dbus-1 dbus-1-daemon procps gawk diffutils util-linux ;;
  esac || exit 1
  useradd -m -s /bin/sh newcomer; echo 'newcomer ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/newcomer; chmod 440 /etc/sudoers.d/newcomer
  mkdir -p /run/user/"$(id -u newcomer)" /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix
  chown newcomer: /run/user/"$(id -u newcomer)"; chmod 700 /run/user/"$(id -u newcomer)"; chown -R newcomer: /home/newcomer
  echo "$PRETTY_NAME, $(/usr/bin/python3 --version)" ;;
desktop)
  case $2:$family in
    gnome:apt) put gnome-shell xwayland ;; gnome:*) put gnome-shell ;;
    xfce:apt) put xvfb xfwm4 ;; xfce:pacman) put xorg-server-xvfb xfwm4 ;; xfce:*) put xorg-x11-server-Xvfb xfwm4 ;;
    sway:*) put sway ;;
    kde:apt) put kwin-wayland ;; kde:zypper) put kwin6 ;; kde:*) put kwin ;;
    *) echo "not known: $2"; exit 1 ;;
  esac ;;
names)
  # every "need" line has one name for each of apt, dnf, pacman and zypper
  case $family in apt) n=1 ;; dnf) n=2 ;; pacman) n=3 ;; zypper) n=4 ;; esac
  for p in $(grep -v '^ *#' "$here/athena/desks/setup.sh" | grep -o 'need [a-z][^;|]*' | cut -d' ' -f$((n + 1)) | sort -u); do
    if known "$p"; then say 0 "$p"; else say 1 "$p is not in the package list"; fi
  done ;;
session)
  export XDG_RUNTIME_DIR="/run/user/$(id -u)" HOME=/home/newcomer LANG=C.UTF-8 LIBGL_ALWAYS_SOFTWARE=1
  case $2 in gnome) XDG_CURRENT_DESKTOP=GNOME ;; xfce) XDG_CURRENT_DESKTOP=XFCE ;; sway) XDG_CURRENT_DESKTOP=sway ;; kde) XDG_CURRENT_DESKTOP=KDE KDE_SESSION_VERSION=6; export KDE_SESSION_VERSION ;; esac
  export XDG_CURRENT_DESKTOP; cd "$here" && exec dbus-run-session -- sh "$me" in-session "$2" ;;
in-session)
  desk=$2; conf=$HOME/.config/grab-throw
  shell_on() { timeout 1500 gnome-shell --headless --wayland --wayland-display wayland-gnome-$$ --virtual-monitor 1280x800 >/tmp/gnome.log 2>&1 & export WAYLAND_DISPLAY=wayland-gnome-$$; wait_for 'gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.freedesktop.DBus.Peer.Ping'; }
  case $desk in
    gnome) gnome-shell --version   # it starts after the installation, as on the day somebody logs in again
      DBUS_SYSTEM_BUS_ADDRESS=$(dbus-daemon --session --fork --print-address 2>/dev/null); export DBUS_SYSTEM_BUS_ADDRESS ;;   # GNOME needs a system bus. This one is empty: no logind behind it
    xfce) export DISPLAY=:7 XDG_SESSION_TYPE=x11; timeout 1500 Xvfb :7 -screen 0 1280x800x24 >/tmp/x.log 2>&1 & sleep 2; xfwm4 >/tmp/$desk.log 2>&1 & sleep 2 ;;
    sway) export XDG_SESSION_TYPE=wayland; WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 timeout 1500 sway --unsupported-gpu -c /dev/null >/tmp/$desk.log 2>&1 &
      wait_for 'ls "$XDG_RUNTIME_DIR"/sway-ipc.*'; SWAYSOCK=$(ls -t "$XDG_RUNTIME_DIR"/sway-ipc.* | head -1); WAYLAND_DISPLAY=$(cd "$XDG_RUNTIME_DIR" && ls -t | grep -x 'wayland-[0-9]*' | head -1); export SWAYSOCK WAYLAND_DISPLAY ;;
    kde) export XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=wayland-kde-$$; timeout 1500 kwin_wayland --virtual --width 1280 --height 800 --no-lockscreen --socket "$WAYLAND_DISPLAY" >/tmp/$desk.log 2>&1 &
      wait_for '[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]' ;;
  esac

  # what was there before, which has to be there afterwards
  mkdir -p "$HOME/.cache/grab-throw/books" "$HOME/Desktop" "$conf" "$HOME/.config/google-chrome" "$HOME/.mozilla" "$HOME/.local/share/athena"
  [ -e "$conf/config.json" ] || echo '{"camera": "auto", "sounds": false}' > "$conf/config.json"
  echo '{"title": "a note"}' > "$HOME/.cache/grab-throw/books/a.json"; echo "a letter" > "$HOME/Desktop/letter.txt"; echo '[]' > "$HOME/.local/share/athena/recent.json"
  yours() { (cd "$HOME" && cksum .config/grab-throw/config.json .cache/grab-throw/books/a.json Desktop/letter.txt .local/share/athena/recent.json); }
  before=$(yours)

  echo "  $(./install.sh --check 2>&1 | tail -2 | tr '\n' ' ')"
  LINES_SHOWN=30 try "install.sh" ./install.sh || { tail -5 /tmp/$desk.log 2>/dev/null; exit 1; }
  tail -4 /tmp/try.log | sed 's/^/          /'
  try "install.sh again" ./install.sh
  grep -q 'Still missing' /tmp/try.log && say 1 "the second time installs nothing" || say 0 "the second time installs nothing"
  ./install.sh --check | grep -q 'Everything is there' ; say $? "install.sh --check finds everything"
  for f in "$HOME/.config/google-chrome/NativeMessagingHosts/in.grabthrow.host.json" "$HOME/.mozilla/native-messaging-hosts/in.grabthrow.host.json"; do try "$(basename "$(dirname "$(dirname "$f")")"): the add-on's helper" /usr/bin/python3 -c 'import json, os, sys; assert os.access(json.load(open(sys.argv[1]))["path"], os.X_OK)' "$f"; done

  if [ "$desk" = gnome ]; then
    gsettings set org.gnome.desktop.interface enable-hot-corners false   # the pointer starts in that corner
    sh athena/desks/try-names.sh; try "GNOME starts" shell_on; sleep 3
    try "gnome-extensions enable" gnome-extensions enable grab-throw@local; sleep 4
    gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Extensions.GetExtensionInfo grab-throw@local > /tmp/info.log 2>&1
    grep -q "'state': <1.0>" /tmp/info.log; say $? "the extension runs $(grep -o "'error': <[^>]*>" /tmp/info.log)"
    [ -S "$XDG_RUNTIME_DIR/grab-throw/card.sock" ]; say $? "it listens for throw.py"
    gnome-extensions enable names@try; sleep 5   # it also leaves the overview, where nothing is in front
  else
    /usr/bin/python3 -m athena.desks check 2>&1 | sed 's/^/          /'
  fi
  carried="carried, goes back, is carried again and closes"; [ "$desk" != kde ] || carried="taken, let go and closed (nothing drawn: no frames from KWin in here)"
  try "a window is $carried" /usr/bin/python3 athena/desks/try-carry.py "$XDG_RUNTIME_DIR/grab-throw/card.sock" "$desk"
  if [ "$desk" = gnome ]; then
    [ -e "$HOME/missing-names" ] && [ ! -s "$HOME/missing-names" ]; say $? "typing on the phone gets the keyboard, and this GNOME knows every name the extension uses $(tr '\n' ' ' < "$HOME/missing-names")"
    ! grep -A6 -E 'grab-throw|athena' /tmp/gnome.log > /tmp/complaints.log; say $? "GNOME has no complaint about the extension"; head -20 /tmp/complaints.log
  fi

  try "README's test" .venv/bin/python -m unittest tests.test_judge
  LINES_SHOWN=60 try "the modules load" .venv/bin/python -c 'from athena import throw, carry, eyes, hand, lens, control, signs, mine, pick, bring, spot, page, book, door, mates, iphone, webcam, heal, update, where, asone, leaf'
  for m in front selected booklet recent meet remote mirror news home others; do try "$m.py loads with the system's Python" /usr/bin/python3 -c "import athena.$m"; done
  LINES_SHOWN=60 try "MediaPipe finds no hand in an empty picture" .venv/bin/python -c 'import numpy as np, mediapipe as mp
from athena import data
from mediapipe.tasks.python import BaseOptions, vision
h = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(data("hand_landmarker.task")))))
assert not h.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), np.uint8))).hand_landmarks'
  try "lens.py" .venv/bin/python -m athena.lens; sed 's/^/          /' /tmp/try.log
  try "lens.py as in the README" python3 lens.py
  if [ "${TESTS:-}" = all ] && [ ! -e /tmp/tests.log ]; then   # once is enough, whatever the desktop
    .venv/bin/python -m unittest $(ls tests/test_*.py | sed 's/\.py$//; s,/,.,' | grep -v -e mac -e windows) >/tmp/tests.log 2>&1; say $? "all tests: $(tail -1 /tmp/tests.log), $(grep '^Ran' /tmp/tests.log)"; grep -E '^(ERROR|FAIL):' /tmp/tests.log | sed 's/^/          /'
  fi

  [ "$(yours)" = "$before" ]; say $? "notes, settings and files as before"
  try "install.sh --remove" ./install.sh --remove
  [ "$(yours)" = "$before" ]; say $? "they are still there afterwards"
  left=$(cd "$HOME" && find .config .local .mozilla Desktop -name '*grabthrow*' -o -name 'athena-*' -o -name 'PatrickHand*' -o -name 'Athena Notes*' -o -path '*grab-throw@local*'); [ -z "$left" ]; say $? "nothing of Athena is left outside its folder $left"
  echo "$good ok, $bad failed" ;;
*) echo "prepare, desktop NAME, names or session NAME"; exit 2 ;;
esac
[ "$bad" = 0 ]
