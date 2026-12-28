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
ExecStart=/bin/sh -c 'exec /sbin/insmod /lib/modules/$(uname -r)/ubuntu/dkms/v4l2loopback/v4l2loopback.ko.zst video_nr=10 card_label=Redmi exclusive_caps=1'

[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
systemctl enable redmi-webcam-driver.service
systemctl restart redmi-webcam-driver.service
sleep 1
[ -e /dev/video10 ] && echo "Webcam driver ready"
