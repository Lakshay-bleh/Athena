"""Whose hand it is. The hand that grabbed is the one that may let go, or the one it was given to with a fist bump.
A camera can't prove who somebody is. This only tells apart what it can see: left or right, where a hand came from, the colours of hand and sleeve, how long its bones are.
So a doubt never lets anything fall: it stays in the hand, and the person is asked. No picture is kept. The numbers live as long as one throw, see Whose.wipe.
Whose.java on the phone makes the same numbers with the same rules."""
import math, statistics

FINGERS = ((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))
# How much each number may differ between two cameras that look at the same hand: four fingers and the width of the palm; the hand's colour; the sleeve's colour and how light it is
SPREAD = (.10, .10, .10, .12, .12, .16, .16, .20, .20, .45)
BRIGHT = 22   # of 255: a darker patch has no colour worth comparing

def look(w, is_open, hand=None, sleeve=None, room=None):
    """Ten numbers, None for what can't be known from this picture. w: the hand's points in space. hand, sleeve, room: how red, green and blue each of them is, 0..255.
    Lengths are only read from an open hand, and only against its own palm. Colours only against others in the same picture, or two cameras could never agree."""
    out = [None] * 10; palm = math.dist(w[0], w[9])
    if is_open and palm > 0:
        for i, f in enumerate(FINGERS): out[i] = math.log(max(.05, sum(math.dist(w[a], w[b]) for a, b in zip(f, f[1:])) / palm))
        out[4] = math.log(max(.05, math.dist(w[5], w[17]) / palm))
    tint = lambda c: (math.log((c[0] + 8) / (c[1] + 8)), math.log((c[2] + 8) / (c[1] + 8)))
    lit = lambda c: c is not None and max(c) >= BRIGHT
    if lit(hand):
        h = tint(hand)
        if lit(room): r = tint(room); out[5], out[6] = h[0] - r[0], h[1] - r[1]
        if sleeve is not None: s = tint(sleeve); out[7], out[8], out[9] = s[0] - h[0], s[1] - h[1], math.log((sum(sleeve) + 24) / (sum(hand) + 24))
    return out

def places(p):
    """Where to look for the colours: the middle of the palm, and the sleeve, a little behind the wrist. p: the points in the picture, 0..1."""
    m = [sum(p[i][k] for i in (0, 5, 9, 13, 17)) / 5 for k in (0, 1)]
    return m, [p[0][k] + (p[0][k] - p[9][k]) * .7 for k in (0, 1)]

class Known:
    """What was seen of one hand by one camera."""
    MOST = 60
    def __init__(self): self.all, self.side, self.n, self.mid = [[] for _ in SPREAD], 0., 0, None
    def add(self, side, looks):
        if side: self.side += side; self.n += 1
        for l, v in zip(self.all, looks or ()):
            if v is not None: l.append(v); self.mid = None; len(l) > self.MOST and l.pop(0)
    def hand(self):
        """1 right, -1 left, 0 not clear."""
        m = self.side / self.n if self.n >= 4 else 0; return 0 if abs(m) < .4 else 1 if m > 0 else -1
    def middle(self):
        if self.mid is None: self.mid = [statistics.median(l) if len(l) >= 3 else None for l in self.all]
        return self.mid
    def join(self, o):
        self.side += o.side; self.n += o.n; self.mid = None
        for a, b in zip(self.all, o.all): a[:] = (a + b)[-self.MOST:]

def apart(a, b, same):
    """How different two hands look, 1 is what one and the same hand usually gives, and from how many numbers. same: seen by the same camera, which agrees with itself better."""
    z = [min(4, abs(x - y) / s / (.7 if same else 1)) for x, y, s in zip(a.middle(), b.middle(), SPREAD) if x is not None and y is not None]
    return (math.sqrt(sum(v * v for v in z) / len(z)) if z else 0), len(z)

class Track:
    """One hand, followed by one camera without a jump."""
    def __init__(self, t, o):
        self.born = self.t = t; self.x, self.y, self.size, self.shape = o["x"], o["y"], o["size"], o["shape"]; self.low = self.high = (o["x"], o["y"])
        self.known, self.now, self.weak = Known(), 0., -9   # now: left or right just lately; weak: when it was last hard to follow
        self.fists, self.palms, self.shut, self.opened, self.told = 0, 0, None, 0, False   # shut: when the open hand last closed, as this camera saw it
        self.ok = self.out = self.both = False   # it is the hand that has it; it surely isn't; it closed in the same moment as that one
        self.late, self.clash, self.at = 0, 0, t
    def feed(self, o, t):
        dt = min(.3, t - self.t); far = math.hypot(o["x"] - self.x, o["y"] - self.y)
        if t - self.t > .2 or far > .12: self.weak = t
        self.x, self.y, self.t = o["x"], o["y"], t; self.size += (o["size"] - self.size) * .3
        self.low, self.high = (min(self.low[0], self.x), min(self.low[1], self.y)), (max(self.high[0], self.x), max(self.high[1], self.y))
        s = o["shape"]
        if s == "fist":
            if self.palms > 1: self.shut = t
            self.fists += 1; self.palms = 0; self.opened = 0; self.told = False
        elif s == "open":
            self.opened = self.opened + dt if self.shape == "open" else 0; self.palms += 1
        self.shape = s; side = o.get("side") or 0; self.now += (side - self.now) * .3 if side else 0; self.known.add(side, o.get("look"))
    def moved(self): return math.dist(self.low, self.high) > .5 * self.size

class Whose:
    """Follows the hands in both cameras' pictures and knows which of them has the thing. Exactly one has it at any time."""
    GAP = .9   # seconds a hand may be out of sight in its place and still be the same one
    CROWD = .3   # the same, when another hand was there too
    SOON = 6   # seconds the way to the other screen usually takes
    AT_ONCE = .35   # both cameras see a hand close at the same moment: that is one hand
    NEAR, MIDDLE, FAR = 1.15, 1.45, 2.3   # see apart
    TOUCH, CLOSE, PART, HELD = .5, .75, .9, .2   # fist bump, in palms from knuckle to knuckle: so near at least once, so near all the time, apart again; and seconds
    def __init__(self, plain=False):
        """plain: a pinch instead of a fist, or a glove. Then the hand's own numbers say nothing, and only its path, its side and the time count."""
        self.plain, self.old = plain, set(); self.wipe()   # old: cameras of an app that can't tell hands apart
    def wipe(self): self.tracks, self.main, self.known, self.former, self.shut, self.last, self.held, self.meet, self.gave = {"laptop": [], "phone": []}, {}, {}, None, None, None, False, {}, None
    def feed(self, camera, hands, t, old=False, first=True, choose=False):
        """hands: what the camera sees now, the one it follows first: shape, x, y (both as a share of the picture's long side), size, side (1 right, -1 left, or in between), look, knuckles.
        first: whether it follows one at all; the others are only kept in mind.
        choose: whether another than the first may be gone by. Returns which of them it is, or None."""
        if old: self.old.add(camera)
        else: self.old.discard(camera)
        all = self.tracks[camera] = [k for k in self.tracks[camera] if t - k.t <= self.GAP]; mine, free, old_ones = [None] * len(hands), list(range(len(hands))), list(all)
        pairs = sorted((math.hypot(k.x - o["x"], k.y - o["y"]) + (.1 if k.now * (o.get("side") or 0) < -.3 else 0), i, j) for i, o in enumerate(hands) for j, k in enumerate(old_ones) if self.follows(k, o, t, all))
        used = set()
        for _, i, j in pairs:
            if mine[i] is None and j not in used: mine[i] = old_ones[j]; used.add(j)
        for i, o in enumerate(hands):
            k = mine[i]
            if k is not None:
                k.feed(o, t)
                if t - k.weak < 1 and k.known.hand() * k.now < -.5: k.t = -9; k = None   # it was lost for a moment, and what came back is the other hand
            if k is None:
                k = Track(t, o); k.late = t - self.last if self.last else 0; k.feed(o, t); all.append(k)
            mine[i] = k
        if self.held:
            one = next((k for k in mine if k.ok), None)
            for k in mine:
                if one and k is not one: k.ok, k.out = False, True   # beside the hand that has it, so it is another one
                if k.ok: self.last = t; self.known[camera] = k.known
                if self.shut and k.shut and abs(self.shut - k.shut) < self.AT_ONCE: k.both = True
                self.clashes(camera, k, t)
            if not self.plain: self.bumps(camera, hands, mine, t)
        if not hands or not first: return None
        i = next((i for i, k in enumerate(mine) if k.ok), 0) if choose else 0; k = self.main[camera] = mine[i]
        if self.held and not k.ok and t - k.born > .5 and k.known.n >= 8 and self.says(camera, t) == "same" and not k.clash: self.take(camera, k, t)
        return i
    def follows(self, k, o, t, all):
        gap = t - k.t; far = math.hypot(k.x - o["x"], k.y - o["y"])
        if far > min(.45, .12 + 1.3 * gap) or not .5 < o["size"] / (k.size or 1) < 2: return False
        return gap <= self.CROWD or not any(q is not k and t - q.t < 1 for q in all)
    def clashes(self, camera, k, t):
        """The hand that has it is seen closed by the other camera while this one is open. One hand can't be both, but a camera at its side may be a little late."""
        m = next((q for c in self.tracks if c != camera for q in self.tracks[c] if q.ok and t - q.t < .15), None); dt = min(.2, t - k.at); k.at = t
        if m and k.shape == "open" and m.shape == "fist": k.clash += dt
        elif k.shape == "open" or not m: k.clash = max(0, k.clash - dt)
        elif k.shape == "fist": k.clash = 0
    def take(self, camera, k, t):
        for q in self.tracks[camera]: q.ok = False   # never two
        k.ok, k.out = True, False; had = self.known.get(camera); had and had is not k.known and k.known.join(had); self.known[camera] = k.known; self.last = t
    def begin(self, camera, t):
        """The grab: the hand this camera follows has it from now on."""
        k = self.main.get(camera); self.held = True; self.last = t
        if k and t - k.t <= self.GAP:
            self.shut = k.shut; k.both = True; self.take(camera, k, t); k.fists = max(k.fists, 2)
            for c in self.tracks:
                for q in self.tracks[c]:
                    if c == camera and q is not k: q.out = True   # beside it in the same picture, so it is another one
    def says(self, camera, t):
        """same, other, unsure; new: it never was a fist here; none: no hand."""
        k = self.main.get(camera)
        if not k or t - k.t > self.GAP: return "none"
        if k.out: return "other"
        if k.ok: return "same"
        if k.fists < 2: return "new"
        if camera in self.old: return "same"
        good = self.points(camera, k)
        if good is None: return "other"
        if any(q is not k and not q.out and q.fists > 1 and t - q.t < .6 and q.born < k.born and (self.points(camera, q) or 0) >= good for q in self.tracks[camera]): good = min(good, 1)   # another one is as likely, and was here first
        return "same" if good >= 2 else "other" if good < 0 else "unsure"
    def points(self, camera, k):
        """What speaks for this hand. None: it is the other one, left instead of right."""
        good, seen = 0, list(self.known); near = camera if camera in self.known else seen[0] if seen else None
        side = next((h for c in (near, *seen) if c and (h := self.known[c].hand())), 0); here = k.known.hand()
        if side and here:
            if side != here: return None
            good += 1
        if near and not self.plain:
            far, n = apart(self.known[near], k.known, near == camera)
            if n >= 4:
                good += 1 if far < self.NEAR else -2 if far > self.FAR else -1 if far > self.MIDDLE else 0
                if self.former and camera in self.former and apart(self.former[camera], k.known, True)[0] < .7 * far: good -= 1
        if k.both: good += 2
        return good + (k.late <= self.SOON)
    def waits(self, camera):
        """The other camera still sees the thing's own hand closed."""
        k = self.main.get(camera); return bool(k and k.clash > 0 and not k.both)
    def lets(self, camera, t):
        """Whether this hand counts at all for where the thing is."""
        k = self.main.get(camera); said = self.says(camera, t); return said != "other" and not (said == "new" and k.shape == "open")
    def near(self, t): return any(k.ok and t - k.t < .5 for l in self.tracks.values() for k in l)

    def bumps(self, camera, hands, mine, t):
        """Two fists in one picture come together, touch and part again: the other one has it now. Whenever one of them is lost on the way, nothing changes."""
        i = next((i for i, k in enumerate(mine) if k.ok), None); b = self.meet.get(camera)
        if b and (t - b["t"] > .5 or t - b["began"] > 3): b = self.meet[camera] = None
        if i is None or len(hands) < 2 or not hands[i].get("knuckles"): return
        m, best = mine[i], None; long = lambda o: max(o["size"], 1.2 * math.dist(o["knuckles"][0], o["knuckles"][3]))   # a palm seen from its end looks short, its row of knuckles doesn't
        for j, k in enumerate(mine):
            if j == i or hands[j].get("still") or hands[i].get("still") or not hands[j].get("knuckles"): continue
            palm = (long(hands[i]) + long(hands[j])) / 2 or 1; d = min(math.dist(p, q) for p in hands[i]["knuckles"] for q in hands[j]["knuckles"]) / palm
            if best is None or d < best[0]: best = d, j, k
        if not best: return
        d, j, k = best; way = k.x - m.x, k.y - m.y; closed = m.shape != "open" and k.shape != "open" and m.fists > 1 and k.fists > 1
        if not closed: self.meet[camera] = None; return
        if b and (b["m"] is not m or b["k"] is not k): b = None
        if not b:
            self.meet[camera] = dict(m=m, k=k, way=way, first=None, last=None, n=0, began=t, t=t, d=d, least=9, sizes=[]) if d > self.CLOSE else None; return
        d = b["d"] = b["d"] + (d - b["d"]) * .6; b["t"] = t
        if d <= self.CLOSE:
            b["sizes"].append(math.log(long(hands[i]) / (long(hands[j]) or 1)))
            b["first"] = b["first"] or t; b["last"] = t; b["n"] += 1; b["least"] = min(b["least"], d)
        elif not b["first"]: b.update(way=way, began=t)
        elif d > self.PART:   # sizes: neither was far behind the other
            straight = b["way"][0] * way[0] + b["way"][1] * way[1] > 0; self.meet[camera] = None   # each went back to where it came from
            if b["least"] <= self.TOUCH and b["n"] > 1 and b["last"] - b["first"] >= self.HELD - .02 and straight and abs(statistics.median(b["sizes"])) < .55 and k.moved(): self.give(camera, m, k, t)
    def give(self, camera, m, k, t):
        for l in self.tracks.values():
            for q in l: q.ok, q.out, q.both = False, q is m or q.ok, False
        self.former, self.known, self.shut = self.known, {}, None; self.take(camera, k, t); self.gave = camera, k.x, k.y
