# The phone as webcam and microphone

In the Athena app on the phone, tap **Use as webcam**. Or open the phone's camera app and throw it to the laptop. Then choose the camera and the microphone in your meeting; the message on the laptop says their names.

On the phone you can switch between the front and back camera, turn the microphone off, and stop. A notification stays as long as the camera is on. It also goes off by itself when you press Stop on the laptop, when the laptop is out of reach, three minutes after the last app closed the camera, or after ten minutes in which no app opened it.

Picture and sound go over Athena's own encrypted line. Wireless debugging is not needed.

## Which apps see it

Run `python3 webcam.py check`, or Check & fix. It says in one sentence what works on this laptop.

- **With a free v4l2loopback camera**, it is an ordinary camera, which is what Zoom, Meet in Chrome and most others look for.
- **Without one**, it is a PipeWire camera called Athena. Firefox can show those when `media.webrtc.camera.allow-pipewire` is on in `about:config`. Chrome has `chrome://flags/#enable-webrtc-pipewire-camera`. Apps that only know ordinary cameras don't list it.

Athena never loads a driver by itself. To have the ordinary camera, install `v4l2loopback-dkms` and load it once:

```
sudo modprobe v4l2loopback video_nr=11 card_label=Athena exclusive_caps=1
```

If an old phone is your [hand camera](../README.md#use-an-old-phone-as-the-camera), the driver is loaded already and its one camera, `/dev/video10`, stays reserved for the hand. A second one needs the driver loaded with `devices=2 video_nr=10,11 card_label=Redmi,Athena exclusive_caps=1,1`.

GStreamer reads the picture. On Ubuntu and Debian: `python3-gst-1.0`, `gstreamer1.0-libav`, `gstreamer1.0-plugins-good` and `gstreamer1.0-pipewire`.

## Windows and Mac

Not there yet. Windows 11 has a [virtual camera without a driver](https://learn.microsoft.com/en-us/windows/win32/api/mfvirtualcamera/nf-mfvirtualcamera-mfcreatevirtualcamera), but it needs a compiled part that is registered with the system, which Athena doesn't have. We know of no way on a Mac without a signed extension.

## What has been tried

The laptop's side was tried with a made-up phone and test pictures: the PipeWire camera gave the right picture, also turned, and the microphone gave the sound. The v4l2loopback way, a real phone, and real meetings have not been tried.
