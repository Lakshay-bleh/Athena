"""Which cameras the Mac knows. An iPhone nearby can be among them."""

import cv2

WAYS = (cv2.CAP_AVFOUNDATION,)


def names():
    """All cameras, in the order of OpenCV's numbers: it sorts them by their own number, so that
    they stay the same."""
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeMuxed, AVMediaTypeVideo

        all = [
            *AVCaptureDevice.devicesWithMediaType_(AVMediaTypeVideo),
            *AVCaptureDevice.devicesWithMediaType_(AVMediaTypeMuxed),
        ]
    except Exception as e:
        print("no list of cameras", repr(e), flush=True)
        return []
    return [str(d.localizedName()) for d in sorted(all, key=lambda d: str(d.uniqueID()))]
