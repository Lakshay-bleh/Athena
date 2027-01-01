#!/bin/sh
H=$(cd "$(dirname "$(readlink -f "$0")")" && pwd -P)
# Turns the camera phone's webcam on, or off if it is already on.
R=$(cat "$HOME/.cache/grab-throw/redmi-ip" 2>/dev/null || python3 -c 'import json,os; print(json.load(open(os.path.expanduser("~/.config/grab-throw/config.json")))["camera_ip"])'):5555
beep() { pw-play "$H/sounds/$1.wav" & }
say() { notify-send -e -a "Athena" "Athena webcam" "$1"; }
if systemctl --user -q is-active redmi-cam; then systemctl --user stop redmi-cam; beep off; say "Off"; exit; fi
[ -e /dev/video10 ] || { say "Webcam driver is not loaded"; exit 1; }
python3 "$H/.." redmi.py 20 || { say "Can't reach the camera phone. Turn on its Wireless debugging once."; exit 1; }
systemd-run --user -q --collect --unit=redmi-cam -E ADB=/usr/bin/adb "$(cd "$H/../.." && python3 -c 'from athena import own; print(own.SCRCPY)')" -s $R \
  --video-source=camera --camera-id=0 --camera-size=1920x1080 --camera-fps=30 --video-bit-rate=8M --no-audio --no-window --v4l2-sink=/dev/video10
sleep 3; systemctl --user -q is-active redmi-cam && { beep on; say "On. Choose the camera named Redmi in your meeting."; } || { beep problem; say "Could not start"; }
