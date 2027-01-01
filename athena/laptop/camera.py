"""The webcam. Its number is in the settings; a phone that the system shows as a camera has a number
too."""

import os
import time

import cv2

from athena import lens
from athena import own
from athena.laptop import eyes


class Film:
    """A recorded film in the place of a camera, for the tests. As fast as a camera, no faster."""

    def __init__(self, path):
        self.cap, self.next = cv2.VideoCapture(path), time.time()

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        time.sleep(max(0, self.next - time.time()))
        self.next = max(self.next + 1 / 30, time.time() - 0.1)
        return self.cap.read()

    def release(self):
        self.cap.release()


def there():
    return own.CAMERA.isdigit() or os.path.isfile(own.CAMERA)


def open(_=None):
    if not own.CAMERA.isdigit():
        return lens.Straight(Film(own.CAMERA))
    for way in eyes.WAYS:
        cap = cv2.VideoCapture(int(own.CAMERA), way)
        if cap.isOpened():
            break
        cap.release()
    for k, v in (
        (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")),
        (cv2.CAP_PROP_FRAME_WIDTH, 640),
        (cv2.CAP_PROP_FRAME_HEIGHT, 480),
        (cv2.CAP_PROP_FPS, 30),
    ):
        cap.set(k, v)
    return lens.Straight(cap)
