"""Whose hand it is. The hand that grabbed is the one that may let go, or the one it was given to
with a fist bump.
A camera can't prove who somebody is. This only goes by where a hand came from, that it was a fist
first, whether it is a left or a right one, and the time.
The colours of hand and sleeve and the length of the bones were tried on 3980 photos of 1172 people,
two of the same person against two of different people: they hardly tell them apart.
A limit that refused one in ten of the right hands still let 86 of 100 strangers pass, so they are
not used, and nothing like that is ever noted.
A hand that is another one lets nothing fall. When it can't be told, it counts as the right one, as
long as that one is in no picture; nobody is ever asked. What is known lives as long as one throw,
see Whose.wipe."""

import math, statistics


class Known:
    """Left or right, as one camera saw it. On the same photos the finder was wrong in 1 of 100
    looks when it was sure (.96 and more), and in up to half of them when it wasn't."""

    def __init__(self):
        self.side, self.n = 0.0, 0.0

    def add(self, side):
        k = 1 if abs(side) >= 0.96 else 0.3 if abs(side) >= 0.9 else 0
        self.side += k * (1 if side > 0 else -1)
        self.n += k

    def hand(self):
        """1 right, -1 left, 0 not clear."""
        m = self.side / self.n if self.n >= 2.5 else 0
        return 0 if abs(m) < 0.5 else 1 if m > 0 else -1

    def join(self, o):
        self.side += o.side
        self.n += o.n


class Track:
    """One hand, followed by one camera without a jump."""

    def __init__(self, t, o):
        self.born = self.t = t
        self.x, self.y, self.size, self.shape = o["x"], o["y"], o["size"], o["shape"]
        self.low = self.high = (o["x"], o["y"])
        # now: left or right just lately; weak: when it was last hard to follow
        self.known, self.now, self.weak = (
            Known(),
            0.0,
            -9,
        )
        # shut: when the open hand last closed, as this camera saw it
        self.fists, self.palms, self.shut, self.opened, self.told = (
            0,
            0,
            None,
            0,
            False,
        )
        self.met = self.came = None
        self.near = False
        self.opens = 0
        self.asked, self.wide, self.clear = False, 0, 0
        self.gave = False
        self.ok = self.out = self.both = (
            # it is the hand that has it; it surely isn't; it closed in the same moment as that one
            False
        )
        self.late, self.clash, self.at, self.n = 0, 0, t, 0

    def feed(self, o, t):
        dt = min(0.3, t - self.t)
        far = math.hypot(o["x"] - self.x, o["y"] - self.y)
        if t - self.t > 0.2 or far > 0.12:
            self.weak = t
        if o["shape"] == "open":
            self.look(o)
        self.n += 1
        self.x, self.y, self.t = o["x"], o["y"], t
        self.size += (o["size"] - self.size) * 0.3
        self.low, self.high = (
            (min(self.low[0], self.x), min(self.low[1], self.y)),
            (max(self.high[0], self.x), max(self.high[1], self.y)),
        )
        s = o["shape"]
        if s == "fist":
            if self.palms > 1:
                self.shut = t
            self.fists += 1
            self.palms = 0
            self.opened = 0
            self.told = False
            self.opens = 0
        elif s == "open":
            self.opened = self.opened + dt if self.shape == "open" else 0
            self.palms += 1
            self.opens = self.opens or t
        self.shape = s
        side = o.get("side") or 0
        self.now += (side - self.now) * 0.3 if side else 0
        self.known.add(side)

    def look(self, o):
        """Is it a real open hand? wide: how often that was asked, clear: how often it was. Where
        nobody looked twice, it goes by whether left or right was plain."""
        if o.get("sure") is not None and not self.asked:
            self.asked, self.wide, self.clear = True, 0, 0
        if self.asked and o.get("sure") is None:
            return
        self.wide += 1
        self.clear += o["sure"] if self.asked else abs(o.get("side") or 0) >= 0.9

    def moved(self):
        return math.dist(self.low, self.high) > 0.5 * self.size


class Whose:
    """Follows the hands in both cameras' pictures and knows which of them has the thing. Exactly
    one has it at any time."""

    GAP = 0.9  # seconds a hand may be out of sight in its place and still be the same one
    CROWD = 0.3  # the same, when another hand was there too
    # seconds the way to the other screen takes at most, also to another room; later than that it is
    # a doubt
    SOON = 20
    CLASHES = 0.5  # the same for an opening hand
    # seconds the right hand must be out of every picture before a new open one counts as it. Longer
    # where it came from: it may be on its way to the other screen, past somebody else's open hand
    AWAY, LEFT_HOME = 0.7, 2.0
    AT_ONCE = 0.35  # both cameras see a hand close at the same moment: that is one hand
    # fist bump, in palms from knuckle to knuckle: so near at least once, so near all the time,
    # apart again; seconds; and how long one may be hidden behind the other
    TOUCH, CLOSE, PART, HELD, HIDDEN = (
        0.5,
        0.75,
        1.0,
        0.14,
        1.2,
    )

    def __init__(self, plain=False):
        """plain: a pinch instead of a fist, so there is no fist bump."""
        self.plain, self.old = plain, set()
        self.wipe()  # old: cameras of an app that can't tell hands apart

    def wipe(self):
        (
            self.tracks,
            self.main,
            self.known,
            self.former,
            self.shut,
            self.last,
            self.held,
            self.meet,
            self.gave,
        ) = {"laptop": [], "phone": []}, {}, {}, None, None, None, False, {}, None
        self.begun = self.handed = 0
        self.home = None  # the camera that saw the grab
        # seen, for the diary: pictures with a second hand, how close it came in palms, and in how
        # many it was open
        self.place, self.seen, self.brushed = (
            {},
            {},
            {},
        )

    def feed(self, camera, hands, t, old=False, first=True, choose=False):
        """hands: what the camera sees now, the one it follows first: shape, x, y (both as a share
        of the picture's long side), size, side (1 right, -1 left, in between when not sure),
        knuckles.
        first: whether it follows one at all; the others are only kept in mind.
        choose: whether another than the first may be gone by. Returns which of them it is, or
        None."""
        if old:
            self.old.add(camera)
        else:
            self.old.discard(camera)
        all = self.tracks[camera] = [k for k in self.tracks[camera] if t - k.t <= self.GAP]
        mine, free, old_ones = [None] * len(hands), list(range(len(hands))), list(all)
        pairs = sorted(
            (
                math.hypot(k.x - o["x"], k.y - o["y"])
                + (0.1 if k.now * (o.get("side") or 0) < -0.3 else 0),
                i,
                j,
            )
            for i, o in enumerate(hands)
            for j, k in enumerate(old_ones)
            if self.follows(k, o, t, all)
        )
        used = set()
        for _, i, j in pairs:
            if mine[i] is None and j not in used:
                mine[i] = old_ones[j]
                used.add(j)
        for i, o in enumerate(hands):
            k = mine[i]
            if k is not None:
                k.feed(o, t)
                if t - k.weak < 1 and k.known.hand() * k.now < -0.6:
                    k.t = -9
                    k = None  # it was lost for a moment, and what came back is the other hand
            if k is None:
                k = Track(t, o)
                k.late = t - self.last if self.last else 0
                k.feed(o, t)
                all.append(k)
            mine[i] = k
        if self.held:
            one = next((k for k in mine if k.ok), None)
            for k in mine:
                if one and k is not one:
                    k.ok, k.out = False, True  # beside the hand that has it, so it is another one
                if k.ok:
                    self.last = t
                    self.known[camera] = k.known
                if self.shut and k.shut and abs(self.shut - k.shut) < self.AT_ONCE:
                    k.both = True
                self.clashes(camera, k, t)
            if max((k.size for k in mine), default=0) > self.FARAWAY:
                if not self.plain:
                    self.bumps(camera, hands, mine, t)
                self.meets(camera, mine, t)
        if not hands or not first:
            return None
        i = next((i for i, k in enumerate(mine) if k.ok), 0) if choose else 0
        k = self.main[camera] = mine[i]
        if (
            self.held
            and not k.ok
            and t - k.born > 0.5
            and k.known.hand()
            and self.says(camera, t) == "same"
            and not k.clash
        ):
            self.take(camera, k, t)
        return i

    def follows(self, k, o, t, all):
        gap = t - k.t
        far = math.hypot(k.x - o["x"], k.y - o["y"])
        if far > min(0.45, 0.12 + 1.3 * gap) or not 0.5 < o["size"] / (k.size or 1) < 2:
            return False
        return gap <= self.CROWD or not any(q is not k and t - q.t < 1 for q in all)

    def clashes(self, camera, k, t):
        """The hand that has it is seen closed by the other camera while this one is open. One hand
        can't be both, but a camera at its side may be a little late."""
        m = next(
            (
                q
                for c in self.tracks
                if c != camera
                for q in self.tracks[c]
                if q.ok and t - q.t < 0.15
            ),
            None,
        )
        dt = min(0.2, t - k.at)
        k.at = t
        if m and k.shape == "open" and m.shape == "fist":
            k.clash += dt
        elif k.shape == "open" or not m:
            k.clash = max(0, k.clash - dt)
        elif k.shape == "fist":
            k.clash = 0

    def take(self, camera, k, t):
        for q in self.tracks[camera]:
            q.ok = False  # never two
        k.ok, k.out = True, False
        had = self.known.get(camera)
        had and had is not k.known and k.known.join(had)
        self.known[camera] = k.known
        self.last = t

    def begin(self, camera, t):
        """The grab: the hand this camera follows has it from now on."""
        k = self.main.get(camera)
        self.held = True
        self.home = camera
        self.last = self.begun = t
        if k and t - k.t <= self.GAP:
            self.shut = k.shut
            k.both = True
            self.take(camera, k, t)
            k.fists = max(k.fists, 2)
            for c in self.tracks:
                for q in self.tracks[c]:
                    if c == camera and q is not k:
                        q.out = True  # beside it in the same picture, so it is another one

    def says(self, camera, t):
        """same, other, unsure; new: it never was a fist here; none: no hand."""
        k = self.main.get(camera)
        if not k or t - k.t > self.GAP:
            return "none"
        if k.ok:
            return "same"
        if k.met:
            return "unsure" if k.palms < 3 else "same"
        if k.out:
            return "other"
        if k.fists < 2:
            return "new"
        if camera in self.old:
            return "same"
        good = self.points(camera, k)
        if good is None:
            return "other"
        if any(
            q is not k
            and not q.out
            and q.fists > 1
            and t - q.t < 0.6
            and q.born < k.born
            and (self.points(camera, q) or 0) >= good
            for q in self.tracks[camera]
        ):
            good = min(good, 1)  # another one is as likely, and was here first
        return "same" if good >= 2 else "other" if good < 0 else "unsure"

    def points(self, camera, k):
        """What speaks for this hand. None: it is the other one, left instead of right."""
        good, seen = 0, list(self.known)
        near = camera if camera in self.known else seen[0] if seen else None
        side = next((h for c in (near, *seen) if c and (h := self.known[c].hand())), 0)
        here = k.known.hand()
        if side and here:
            if side != here:
                return None
            good += 1
        if self.former and any(q.hand() in (0, here) for q in self.former.values()):
            # the hand that gave it away is of the same side: they can't be told apart on another
            # screen
            good -= 1
        if k.both:
            good += 2
        return good + (k.late <= self.SOON)

    def waits(self, camera):
        """The other camera still sees the thing's own hand closed."""
        k = self.main.get(camera)
        return bool(k and k.clash > 0 and not k.both)

    def alone(self, camera, t):
        """It can't be told for sure whose hand this is. It may let go when the right one is in no
        picture and it doesn't look like the other side, left instead of right."""
        k = self.main.get(camera)
        m = max(self.known.values(), key=lambda q: q.n, default=None)
        return (
            bool(k)
            and not self.near(t)
            and not (m and m.n and k.known.n and m.side / m.n * k.known.side / k.known.n < -0.2)
            and not self.former
        )

    def late(self, camera, t):
        """An open hand that never was a fist here. The right one often opens just before this
        camera finds it, so once that one is in no picture any more, this is it."""
        k = self.main.get(camera)
        if (
            k
            and k.opened > 0.15
            and any(
                q.ok
                and q.shape == "open"
                and t - q.t < 0.2
                and abs(q.opens - k.opens) < self.CLASHES
                for c in self.tracks
                if c != camera
                for q in self.tracks[c]
            )
        ):
            return True  # the other camera sees the right hand open at the same moment
        away = self.LEFT_HOME if camera == self.home else self.AWAY
        return bool(k) and k.opened > 0.3 and t - (self.last or 0) > away and self.alone(camera, t)

    def lets(self, camera, t):
        """Whether this hand counts at all for where the thing is."""
        k = self.main.get(camera)
        said = self.says(camera, t)
        return said != "other" and not (
            said == "new" and k.shape == "open" and not self.late(camera, t)
        )

    def near(self, t):
        return any(k.ok and t - k.t < 0.5 for l in self.tracks.values() for k in l)

    # palm against the longer side of the picture, about 1.7 metres away. Hands further off are too
    # small to say what two of them do
    FARAWAY = 0.045
    # palms from the middle of one hand to the other's; the same for one that comes into view there,
    # open or closed; and for an open one right after something came up to the first; seconds since
    # the first was last seen; and that the second is open
    BESIDE, CAME, FAR, AFTER, OPEN = (
        2.0,
        (3.1, 3.7),
        5.5,
        1.5,
        0.25,
    )

    def felt(self, camera, moved, t):
        """Whether something moved right beside the hand that carries. A camera that never tells is
        not in the list."""
        self.brushed[camera] = t if moved else self.brushed.get(camera, -9)

    def meets(self, camera, mine, t):
        """A fist bump is easily missed: the finder loses fists seen from the side. But whoever
        brings a second hand to the one that has the thing and opens it there means just that.
        So a hand that was right beside it, or came into view there, may let go as well, without
        another fist. Until then the first one keeps it.
        The finder also imagines hands, in an arm or a neck, but hardly ever is sure of their side
        (3 to 9 of 100 looks); of a real open hand it is."""
        one = next((k for k in mine if k.ok), None)
        if one:
            self.place[camera] = one.x, one.y, one.size, t, one
        elif (
            not (one := self.main.get(camera))
            or one.out
            or one.met
            or one not in mine
            or self.says(camera, t) not in ("same", "unsure")
        ):
            one = None
        else:
            self.place[camera] = one.x, one.y, one.size, t, one
        x, y, size, seen, was = self.place.get(camera, (0, 0, 0, -9, None))
        if t - seen > self.AFTER:
            return
        for k in mine:
            if k is one or k is was or k.ok or k.gave or not 0.5 < k.size / (size or 1) < 2:
                continue
            far = math.hypot(k.x - x, k.y - y) / max(k.size, size)
            w = self.seen.setdefault(camera, [0, 9.0, 0])
            w[0] += 1
            w[1] = min(w[1], round(far, 1))
            w[2] += k.shape == "open"
            touched = t - self.brushed.get(camera, -9) < 1.5
            k.came = k.came or (k.x - x, k.y - y)
            # a hand that hung there all the time and was only found now stays where it is
            here = touched or math.dist(k.came, (k.x - x, k.y - y)) > 0.5 * k.size
            if (
                k.born > self.begun + 0.5
                and t - k.born < 0.12
                and far
                < (self.FAR if k.shape == "open" and touched else self.CAME[k.shape != "open"])
            ):
                k.near = True
            if (
                far < self.BESIDE
                and k.n > 1
                and (here or k.fists or not k.asked)
                or k.near
                and here
            ):
                k.met = k.met or t
            if (
                k.met
                and k.palms > 2
                and k.wide
                and k.clear * 2 >= k.wide
                and k.opens
                and t - k.opens >= self.OPEN
                and t - k.met < 8
            ):
                self.give(camera, one or k, k, t)
                return

    def bumps(self, camera, hands, mine, t):
        """Two fists in one picture come together, touch and part again: the other one has it now.
        While they touch, the finder often sees only one of them. So a fist that came in fast, was
        gone right in front of the other and came back out from there has touched it as well."""
        i = next((i for i, k in enumerate(mine) if k.ok), None)
        b = self.meet.get(camera)
        if b and (t - b["t"] > (self.HIDDEN if b["way"] else 0.5) or t - b["began"] > 4):
            b = self.meet[camera] = None
        if i is None or len(hands) < 2 or not hands[i].get("knuckles") or t - self.handed < 1.2:
            return  # the hands still draw back from the last one
        m, best = mine[i], None
        # a palm seen from its end looks short, its row of knuckles doesn't
        long = lambda o: max(o["size"], 1.2 * math.dist(o["knuckles"][0], o["knuckles"][3]))
        for j, k in enumerate(mine):
            if j == i or not hands[j].get("knuckles"):
                continue
            palm = (long(hands[i]) + long(hands[j])) / 2 or 1
            d = (
                min(math.dist(p, q) for p in hands[i]["knuckles"] for q in hands[j]["knuckles"])
                / palm
            )
            if best is None or d < best[0]:
                best = d, j, k
        if not best:
            return
        d, j, k = best
        way = k.x - m.x, k.y - m.y
        if m.shape == "open":
            if m.palms > 2:
                self.meet[camera] = None
            return
        # half hidden behind the other, a fist can look open for a moment. One that touched may open
        # on its way back
        if k.shape == "open" and d > self.CLOSE:
            if not b:
                return
            b["opens"] += 1
            if b["opens"] < 3:
                return
            if not b["first"]:
                self.meet[camera] = None
                return
        size = math.log(long(hands[i]) / (long(hands[j]) or 1))
        if not b:
            # it was never seen coming, but comes out from right in front of the other one
            out = (
                d <= self.PART + 0.1
                and k.born > self.begun + 1
                and t - k.born < 0.15
                and t - self.brushed.get(camera, t) < 2
            )
            if k.shape == "fist" and (d > self.CLOSE or out):
                self.meet[camera] = dict(
                    way=way if out else None,
                    seen=way,
                    first=None,
                    last=None,
                    began=t,
                    t=t,
                    d=d,
                    speed=0.0,
                    least=9,
                    sizes=[size],
                    fists=1,
                    opens=0,
                    out=out,
                )
            return
        gap = max(0.001, t - b["t"])
        speed = (d - b["d"]) / gap
        # it was on its way right into the other one when it was last seen
        hidden = (
            gap > 0.09 and b["speed"] < -1 and b["d"] + b["speed"] * min(gap / 2, 0.2) < self.TOUCH
        )
        if hidden:
            b["first"] = b["first"] or b["t"] + 0.03
            b["last"] = t
            b["least"] = min(b["least"], self.TOUCH)
            b["way"] = b["way"] or b["seen"]
        if d <= self.CLOSE:
            b["first"] = b["first"] or t
            b["last"] = t
            b["least"] = min(b["least"], d)
            b["way"] = b["way"] or b["seen"]
        else:
            b["sizes"].append(size)
            b["fists"] += k.shape == "fist"
        b.update(t=t, d=d, speed=speed if gap > 0.2 else b["speed"] + (speed - b["speed"]) * 0.6)
        if k.shape == "fist" and d > self.CLOSE:
            b["opens"] = 0
        if not b["first"]:
            if not b["out"]:
                b.update(seen=way, began=t)
                return
            if d < 2:
                return
        elif d <= self.PART:
            return
        if k.n < 2:
            return  # one look is no hand yet
        straight = b["way"][0] * way[0] + b["way"][1] * way[1] > 0
        self.meet[camera] = None  # each went back to where it came from
        touched = (
            b["least"] <= self.TOUCH and b["last"] - b["first"] >= self.HELD - 0.02
            if b["first"]
            else True
        )
        if (
            touched
            and straight
            and b["fists"] > 2
            and m.fists > 1
            and abs(statistics.median(b["sizes"])) < 0.55
        ):
            k.fists = max(2, k.fists)
            self.give(camera, m, k, t)  # sizes: neither was far behind the other

    def give(self, camera, m, k, t):
        for l in self.tracks.values():
            for q in l:
                q.gave = m is not k and (q is m or q.ok)
                q.ok, q.out, q.both, q.met = False, q.gave, False, None
        self.former, self.known, self.shut, self.handed, self.meet = self.known, {}, None, t, {}
        self.take(camera, k, t)
        self.gave = camera, k.x, k.y
