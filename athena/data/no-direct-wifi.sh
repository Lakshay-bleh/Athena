#!/bin/sh
# Run once as root. Phones on the same Wi-Fi can offer this laptop a direct link (TDLS). It dies silently and that phone
# then looks offline, so the laptop refuses such links from now on. Undo: sudo rm /etc/NetworkManager/dispatcher.d/50-no-tdls
set -e
[ "$(id -u)" = 0 ] || { echo "Run it with sudo"; exit 1; }
cat > /etc/NetworkManager/dispatcher.d/50-no-tdls <<'D'
#!/bin/sh
# Refuse direct phone-to-laptop Wi-Fi links (TDLS); see no-direct-wifi.sh in grab-throw
[ "$2" = up ] && [ -d "/sys/class/net/$1/wireless" ] || exit 0
wpa_cli -p /run/wpa_supplicant -i "$1" set tdls_disabled 1 >/dev/null 2>&1 && logger -t no-tdls "direct links off on $1" || logger -t no-tdls "could not turn direct links off on $1"
# second lock: drop the packets that ask for one (0x890d)
nft delete table netdev no_tdls 2>/dev/null
nft -f - <<N
table netdev no_tdls { chain in { type filter hook ingress device "$1" priority 0; ether type 0x890d counter drop; } }
N
exit 0
D
chmod 755 /etc/NetworkManager/dispatcher.d/50-no-tdls
for w in /sys/class/net/*/wireless; do i=$(basename "$(dirname "$w")"); echo "supplicant: $(wpa_cli -p /run/wpa_supplicant -i "$i" set tdls_disabled 1 2>&1 | tail -1)"
  /etc/NetworkManager/dispatcher.d/50-no-tdls "$i" up
  for m in $(iw dev "$i" station dump | awk '/^Station/{s=$2} /TDLS peer:.*yes/{print s}'); do echo "closing dead direct link $m: $(wpa_cli -p /run/wpa_supplicant -i "$i" tdls_teardown "$m" 2>&1 | tail -1)"; iw dev "$i" station del "$m" 2>&1 || true; done
done
nft list table netdev no_tdls
