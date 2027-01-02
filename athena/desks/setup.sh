# Read by install.sh: which system and desktop this is, and what is still missing on it.
# Every part is looked for by using it. Only what isn't there is installed, with the system's own tool, after showing the order.

[ -r /etc/os-release ] && . /etc/os-release
family=""
for i in ${ID:-} ${ID_LIKE:-}; do
  case $i in
    debian|ubuntu) family=apt ;;
    fedora|rhel) family=dnf ;;
    arch) family=pacman ;;
    suse|opensuse*) family=zypper ;;
    *) continue ;;
  esac
  break
done

# the desktop: gnome, x11, kwin, sway, hypr, or why it can't be
where=$(printf %s "${XDG_CURRENT_DESKTOP:-}" | tr '[:upper:]' '[:lower:]')
no=""
case ":$where:" in
  *gnome*)
    desk=gnome
    v=$(gnome-shell --version 2>/dev/null | tr -dc '0-9. ' | awk '{print int($1)}')
    known=$(sed -n 's/.*"shell-version":\[\([^]]*\)\].*/\1/p' shell-ext/metadata.json | tr -d '"' | tr , ' ')
    case " $known " in *" ${v:-0} "*) ;; *) no="GNOME ${v:-of this kind} isn't supported. These are: $known." ;; esac ;;
  *kde*)
    if [ "${XDG_SESSION_TYPE:-}" = x11 ]; then desk=x11
    elif [ "${KDE_SESSION_VERSION:-6}" = 6 ]; then desk=kwin
    else no="Plasma 5 on Wayland isn't supported. Choose \"Plasma (X11)\" when you log in, or update to Plasma 6."; fi ;;
  *hyprland*) desk=hypr ;;
  *sway*) desk=sway ;;
  *)
    if [ -n "${SWAYSOCK:-}" ]; then desk=sway
    elif [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then desk=hypr
    elif [ -n "${WAYLAND_DISPLAY:-}" ]; then no="${XDG_CURRENT_DESKTOP:-This desktop} on Wayland isn't supported. Its X11 session is: choose it when you log in."
    elif [ -n "${DISPLAY:-}" ]; then desk=x11
    else no="Run this inside your desktop, not over the network: it has to see which one it is."; fi ;;
esac

lack=""
has() { command -v "$1" >/dev/null 2>&1; }
gir() { /usr/bin/python3 -c "import gi; gi.require_version('$1', '$2'); from gi.repository import $1" >/dev/null 2>&1; }
so() { /usr/bin/python3 -c "import ctypes; ctypes.CDLL('$1')" 2>/dev/null; }
# need APT DNF PACMAN ZYPPER, after a check that failed
need() {
  case $family in apt) p=$1 ;; dnf) p=$2 ;; pacman) p=$3 ;; zypper) p=$4 ;; *) p=$2 ;; esac
  case " $lack " in *" $p "*) ;; *) lack="$lack $p" ;; esac
}

look() {
  lack=""
  /usr/bin/python3 -c 'import ensurepip, venv' 2>/dev/null || need python3-venv python3 python python3
  /usr/bin/python3 -c 'from gi import require_version' 2>/dev/null || need python3-gi python3-gobject python-gobject python3-gobject   # an empty "gi" is there as soon as another package has something to add to it
  gir Atspi 2.0 || need gir1.2-atspi-2.0 at-spi2-core at-spi2-core typelib-1_0-Atspi-2_0
  [ -e /usr/share/dbus-1/services/org.a11y.Bus.service ] || need at-spi2-core at-spi2-core at-spi2-core at-spi2-core   # answers what the line above asks
  gir Gtk 4.0 || need gir1.2-gtk-4.0 gtk4 gtk4 typelib-1_0-Gtk-4_0
  gir Adw 1 || need gir1.2-adw-1 libadwaita libadwaita typelib-1_0-Adw-1
  has gdbus && has gio || need libglib2.0-bin glib2 glib2 glib2-tools
  has notify-send || need libnotify-bin libnotify libnotify libnotify-tools
  has pdftoppm || need poppler-utils poppler-utils poppler poppler-tools
  # OpenCV wants these two and doesn't bring them along
  so libgthread-2.0.so.0 || need libglib2.0-0t64 glib2 glib2 libgthread-2_0-0
  so libGL.so.1 || need libgl1 libglvnd-glx libglvnd libglvnd
  has xdg-open || need xdg-utils xdg-utils xdg-utils xdg-utils
  if [ "$desk" = gnome ]; then
    has glib-compile-schemas || need libglib2.0-bin glib2 glib2 glib2-tools
    return 0
  fi
  /usr/bin/python3 -c 'import gi, cairo; gi.require_foreign("cairo")' 2>/dev/null || need python3-gi-cairo python3-gobject python-cairo python3-gobject-cairo
  gir Gtk 3.0 || need gir1.2-gtk-3.0 gtk3 gtk3 typelib-1_0-Gtk-3_0
  if [ "$desk" = x11 ]; then
    gir Wnck 3.0 || need gir1.2-wnck-3.0 libwnck3 libwnck3 typelib-1_0-Wnck-3_0
    has xprop || need x11-utils xprop xorg-xprop xprop
    return 0
  fi
  gir GtkLayerShell 0.1 || need gir1.2-gtklayershell-0.1 gtk-layer-shell gtk-layer-shell typelib-1_0-GtkLayerShell-0_1
  has wl-copy || need wl-clipboard wl-clipboard wl-clipboard wl-clipboard
  case $desk in
    kwin) has spectacle || need kde-spectacle spectacle spectacle spectacle ;;
    *) has grim || need grim grim grim grim
       has wtype || need wtype wtype wtype wtype ;;
  esac
}

fetch() {   # what is missing, in one go
  case $family in
    apt) set -- apt-get install -y ;;
    dnf) set -- dnf install -y ;;
    pacman) set -- pacman -S --needed --noconfirm ;;
    zypper) set -- zypper --non-interactive install ;;
    *) echo "This Linux isn't known here. Please install these yourself (Fedora's names), then run this again:$lack"; return 1 ;;
  esac
  # shellcheck disable=SC2086
  set -- "$@" $lack
  root=sudo; [ "$(id -u)" != 0 ] || root=""
  echo "Still missing. This installs it:"
  if [ "$family" = apt ]; then echo "  ${root:+$root }apt-get update"; $root apt-get update -q || true; fi   # a list that is old or was never fetched names files that aren't there
  echo "  ${root:+$root }$*"
  $root "$@" || { [ "$family" != pacman ] || echo "If files weren't found, the system is behind its package list. Bring it up to date with \"sudo pacman -Syu\", then run this again."; return 1; }
}
