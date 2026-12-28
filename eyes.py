"""Finds the hand in a camera picture, also when it is dark, small or half out of view."""
import math
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
SHADOWS = (255 * (np.arange(256) / 255.0) ** .5).astype(np.uint8)   # brightens the dark parts, leaves the light ones

class Moving:
    """Tells the hand that carries something from things that only look like one: a fold of cloth, a handle, or the other hand resting on the desk. Those keep still."""
    SMALL, STILL = .055, .8   # a find this small must have moved first; and after this many seconds in one place it is resting
    def __init__(self): self.spots, self.mine = [], None
    def pick(self, finds, t):
        """finds: [(landmarks, world)]. Returns the one to follow, or None."""
        self.spots = [s for s in self.spots if t - s["t"] < (60 if s["rest"] else 3)]; good = []
        for f in finds:
            p = f[0]; x, y = sum(p[i][0] for i in (0, 5, 9, 13, 17)) / 5, sum(p[i][1] for i in (0, 5, 9, 13, 17)) / 5; size = math.hypot(p[0][0] - p[9][0], (p[0][1] - p[9][1]) * .75)
            near = [s for s in self.spots if math.hypot(s["x"] - x, s["y"] - y) < (.05 if s["rest"] or t - s["t"] > .6 else .2) and .5 < size / s["size"] < 2]
            s = min(near, key=lambda s: math.hypot(s["x"] - x, s["y"] - y), default=None)
            if s is None: s = dict(x=x, y=y, size=size, t=t, t0=t, low=(x, y), high=(x, y), alive=False, rest=False, ours=False); self.spots.append(s)
            k = .5; s["x"] += (x - s["x"]) * k; s["y"] += (y - s["y"]) * k; s["size"] += (size - s["size"]) * .2; s["t"] = t
            s["low"] = min(s["low"][0], s["x"]), min(s["low"][1], s["y"]); s["high"] = max(s["high"][0], s["x"]), max(s["high"][1], s["y"])
            if math.dist(s["low"], s["high"]) > .06: s["alive"], s["rest"] = True, False
            if t - s["t0"] > 3:   # looks again every 3 seconds: a hand that was put down rests too
                if s["alive"] and math.dist(s["low"], s["high"]) < .02: s["alive"], s["rest"] = False, True
                s["t0"], s["low"], s["high"] = t, (s["x"], s["y"]), (s["x"], s["y"])
            elif not s["alive"] and t - s["t0"] > self.STILL: s["rest"] = True
            s["ours"] |= s["alive"]
            if s["alive"] or size > self.SMALL: good.append((s["alive"], s is self.mine and not s["rest"], not s["rest"], s is self.mine, size, id(s), f, s))
        if not good: return None
        best = max(good, key=lambda g: g[:5]); self.mine = best[7]; return best[6]
    def resting(self): return bool(self.mine and self.mine["rest"])
    def thing(self): return self.resting() and not self.mine["ours"]   # it never moved at all
    def grabbed(self):
        if self.mine: self.mine["ours"] = True

class Eyes:
    """video: follows the hands it has found, quickly. stills: several close-up lookers that work at the same time. All take a BGR picture and give a MediaPipe result."""
    def __init__(self, video, stills):
        self.video, self.stills, self.last, self.lost, self.turn, self.moving = video, stills, None, 99, 0, Moving(); self.pool = ThreadPoolExecutor(len(stills))
    def look(self, frame, ms):
        """Returns (landmarks as (x, y), 0..1 of the whole picture; world landmarks as (x, y, z)), or None."""
        im = cv2.LUT(frame, SHADOWS); H, W = im.shape[:2]
        finds = self.read(self.video(im, ms), 0, 0, W, H, W, H); found = self.moving.pick(finds, ms / 1000)
        if not found or self.moving.resting():   # nothing, or only something resting: look closer. A closed, blurred or dark fist is seldom found at the first look.
            grid = [(x, y, W // 2, H * 5 // 8, 0) for x in (W // 4, 0, W // 2) for y in (0, H * 3 // 8)]
            spots = [(*self.last, 0), (*self.last, 1)] if self.last and self.lost < 20 else []   # where it just was, also turned on its side
            while len(spots) < len(self.stills): spots.append(grid[self.turn % 6]); self.turn += 1
            more = [f for part in self.pool.map(lambda s, q: self.close(s, im, *q), self.stills, spots) for f in part]
            if more: found = self.moving.pick(finds + more, ms / 1000) or found
        if found:
            xs, ys = [p[0] * W for p in found[0]], [p[1] * H for p in found[0]]; side = int(max(120, 2.6 * max(max(xs) - min(xs), max(ys) - min(ys))))
            self.last = (int((max(xs) + min(xs) - side) / 2), int((max(ys) + min(ys) - side) / 2), side, side); self.lost = 0
        else: self.lost += 1
        return found
    def close(self, still, im, x, y, w, h, side):
        H, W = im.shape[:2]; q = self.cut(im, x, y, w, h)
        if not side: return self.read(still(q), x, y, w, h, W, H)
        r = still(np.ascontiguousarray(np.rot90(q)))   # turned a quarter to the left, so the find is turned back
        return [([((x + (1 - p.y) * w) / W, (y + p.x * h) / H) for p in a], [(-p.y, p.x, p.z) for p in b]) for a, b in zip(r.hand_landmarks, r.hand_world_landmarks)]
    @staticmethod
    def cut(im, x, y, w, h):
        """A close-up. Past the edge of the picture it is grey, which helps with a hand that is half out."""
        H, W = im.shape[:2]; out = np.full((h, w, 3), 110, np.uint8); a, b, c, d = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if c > a and d > b: out[b - y:d - y, a - x:c - x] = im[b:d, a:c]
        return out
    @staticmethod
    def read(r, x, y, w, h, W, H):
        return [([((x + p.x * w) / W, (y + p.y * h) / H) for p in a], [(p.x, p.y, p.z) for p in b]) for a, b in zip(r.hand_landmarks, r.hand_world_landmarks)]
