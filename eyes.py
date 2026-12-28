"""Finds the hand in a camera picture, also when it is dark, small or half out of view."""
import cv2, numpy as np
SHADOWS = (255 * (np.arange(256) / 255.0) ** .5).astype(np.uint8)   # brightens the dark parts, leaves the light ones

class Eyes:
    """video: follows a hand it has found, quickly. still: looks once at a close-up. Both take a BGR picture and give a MediaPipe result."""
    def __init__(self, video, still): self.video, self.still, self.last, self.lost, self.turn = video, still, None, 99, 0
    def look(self, frame, ms):
        """Returns (landmarks as (x, y), 0..1 of the whole picture; world landmarks as (x, y, z)), or None."""
        im = cv2.LUT(frame, SHADOWS); H, W = im.shape[:2]
        found = self.read(self.video(im, ms), 0, 0, W, H, W, H)
        if not found:
            spots = []
            if self.last and self.lost < 10: spots.append(self.last)
            grid = [(x, y, W // 2, H * 5 // 8) for x in (W // 4, 0, W // 2) for y in (0, H * 3 // 8)]
            for _ in range(2 if not spots else 1): spots.append(grid[self.turn % 6]); self.turn += 1   # a couple each time keeps it at full speed
            for x, y, w, h in spots:
                if (found := self.read(self.still(self.cut(im, x, y, w, h)), x, y, w, h, W, H)): break
        if found:
            xs, ys = [p[0] * W for p in found[0]], [p[1] * H for p in found[0]]; side = int(max(120, 2.6 * max(max(xs) - min(xs), max(ys) - min(ys))))
            self.last = (int((max(xs) + min(xs) - side) / 2), int((max(ys) + min(ys) - side) / 2), side, side); self.lost = 0
        else: self.lost += 1
        return found
    @staticmethod
    def cut(im, x, y, w, h):
        """A close-up. Past the edge of the picture it is grey, which helps with a hand that is half out."""
        H, W = im.shape[:2]; out = np.full((h, w, 3), 110, np.uint8); a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if c > a and d > b: out[b - y:d - y, a - x:c - x] = im[b:d, a:c]
        return out
    @staticmethod
    def read(r, x, y, w, h, W, H):
        if not r.hand_landmarks: return None
        return [((x + p.x * w) / W, (y + p.y * h) / H) for p in r.hand_landmarks[0]], [(p.x, p.y, p.z) for p in r.hand_world_landmarks[0]]
