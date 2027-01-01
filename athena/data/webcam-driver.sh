#!/bin/sh
# Run once with sudo: loads the Redmi webcam driver now and at every start.
set -e
[ "$(id -u)" = 0 ] || { echo "Run it with sudo"; exit 1; }
cat > /etc/systemd/system/redmi-webcam-driver.service <<'U'
[Unit]
Description=Virtual camera driver for the Redmi webcam
ConditionPathExists=!/dev/video10

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStartPre=/sbin/modprobe videodev
# Ubuntu's own signed copy first (Secure Boot accepts it), otherwise the one from v4l2loopback-dkms
ExecStart=/bin/sh -c 'f=/lib/modules/$(uname -r)/ubuntu/dkms/v4l2loopback/v4l2loopback.ko.zst; o="video_nr=10 card_label=Redmi exclusive_caps=1"; if [ -e $f ]; then exec /sbin/insmod $f $o; else exec /sbin/modprobe v4l2loopback $o; fi'

[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
systemctl enable redmi-webcam-driver.service
systemctl restart redmi-webcam-driver.service
sleep 1
[ -e /dev/video10 ] && echo "Webcam driver ready"
