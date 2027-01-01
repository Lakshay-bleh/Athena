"""Which device the hand means. A device whose camera sees the hand is found by carry.Judge. One
without a camera, such as a second computer, can't see it,
so its name stands in a small row by the card: moving the hand left or right goes from name to name,
and an open hand throws to the one that is marked.
The last choice is marked the next time. Without such a device there is no row."""

STAY = "Stay here"


class Row:
    # seconds with the hand before it shows, so a quick throw to the phone never meets it; and how
    # far the hand goes from one name to the next
    SOON, STEP = (
        0.5,
        0.12,
    )

    def __init__(self, card, all_, last=None):
        """all_: [{"id", "name"}]. last: the id that was chosen last, "" for staying here, None when
        nothing was chosen yet."""
        self.card, self.all, self.names = card, all_, [STAY, *(m["name"] for m in all_)]
        self.on = next((i for i, m in enumerate(all_, 1) if m["id"] == last), 0)
        self.fresh()

    def fresh(self):
        """The card comes in from somewhere else, so the hand begins anew."""
        self.since, self.at, self.seen = None, 0, False

    def hand(self, x, now):
        if self.since is None:
            self.since = now
        if not self.seen:
            self.at = x
            if now - self.since >= self.SOON:
                self.seen = True
                self.show()
            return
        if self.on == 0:
            self.at = min(self.at, x)
        if self.on == len(self.names) - 1:
            # past the end of the row, the way back stays as short as any other
            self.at = max(self.at, x)
        far = (x - self.at) / self.STEP
        if abs(far) < 1:
            return
        step = 1 if far > 0 else -1
        self.at += step * self.STEP
        self.on += step
        self.show()

    def show(self):
        """An add-on from before this has no row, so the sign at the top says it."""
        if self.card.ask(do="names", names=self.names, on=self.on):
            return
        from athena import carry

        carry.sign("   ".join(f"[{n}]" if i == self.on else n for i, n in enumerate(self.names)))

    def chosen(self):
        """The device under the mark, or None. Only a name that could be read counts."""
        return self.all[self.on - 1] if self.seen and self.on else None


def row(card):
    from athena import mates

    all_ = mates.all_()
    if not all_:
        return None
    last = mates.aim()
    return Row(card, all_, all_[0]["id"] if last is None and not mates.phone_there() else last)
