#!/bin/sh
# Tries the installation on a clean system, in a container of its own. This computer isn't changed.
#   athena/desks/try.sh ubuntu:24.04                    GNOME and XFCE
#   athena/desks/try.sh fedora:latest gnome sway kde    these desktops: gnome, xfce, sway, kde
# Takes what is committed, not what you are still writing. TESTS=all runs every test, not only the README's. Needs Docker.
set -eu
image=${1:?Which image? For example ubuntu:24.04}; shift
[ $# -gt 0 ] || set -- gnome xfce
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
name=athena-try-$(printf %s "$image" | tr -c 'a-z0-9\n' -)-$(date +%d%H%M)
hide=""; [ ! -d /sys/class/video4linux ] || hide="--tmpfs /sys/class/video4linux"   # the names of this computer's cameras are nobody's business in there
docker run -d --init --cap-add SYS_NICE $hide --name "$name" --memory 3g --cpus 4 "$image" sleep 7200 >/dev/null
docker exec "$name" mkdir -p /home/newcomer/Athena
git archive HEAD | docker cp - "$name:/home/newcomer/Athena"
inside() { user=$1; shift; docker exec -u "$user" -e TESTS="${TESTS:-}" "$name" sh /home/newcomer/Athena/athena/desks/try-inside.sh "$@"; }
echo "== $image"; inside root prepare
echo "== package names"; failed=0; inside root names || failed=1
for d in "$@"; do
  echo "== $d"
  if inside root desktop "$d"; then inside newcomer session "$d" || failed=1; else echo "  not in this system's packages"; failed=1; fi
done
echo "The container $name is still there, to look around in. It stops by itself after two hours. Taking it away is up to you."
exit $failed
