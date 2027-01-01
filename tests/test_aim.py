"""The row of names by the card: choosing another computer, which has no camera on the hand."""

import unittest
from unittest import mock

from athena import aim, mates

DESK, ATTIC = {"id": "d", "name": "Desk"}, {"id": "a", "name": "Attic"}


class Card:
    """Takes down what is asked of it. knows: an add-on from before has no row."""

    def __init__(self, knows=True):
        self.knows, self.shown = knows, []

    def ask(self, do, names, on):
        self.shown.append(names[on])
        return self.knows


class Row(unittest.TestCase):
    def row(self, last=None, knows=True):
        self.card = Card(knows)
        r = aim.Row(self.card, [DESK, ATTIC], last)
        r.hand(0.5, 10)
        return r

    def open(self, last=None):
        """A row that is already on the screen, with the hand in the middle."""
        r = self.row(last)
        r.hand(0.5, 10.6)
        return r

    def test_a_quick_throw_never_meets_it(self):
        r = self.row(last="d")
        r.hand(0.9, 10.4)
        self.assertEqual((self.card.shown, r.chosen()), ([], None))

    def test_from_name_to_name_and_back(self):
        r = self.open()
        self.assertEqual((self.card.shown, r.chosen()), (["Stay here"], None))
        r.hand(0.6, 10.7)
        self.assertIsNone(r.chosen(), "a small move is no choice")
        r.hand(0.63, 10.8)
        self.assertEqual(r.chosen(), DESK)
        r.hand(0.75, 10.9)
        self.assertEqual(r.chosen(), ATTIC)
        r.hand(0.62, 11)
        self.assertEqual(r.chosen(), DESK)
        r.hand(0.49, 11.1)
        self.assertIsNone(r.chosen())
        self.assertEqual(self.card.shown, ["Stay here", "Desk", "Attic", "Desk", "Stay here"])

    def test_past_the_end_the_way_back_stays_short(self):
        r = self.open(last="a")
        r.hand(0.95, 10.7)
        self.assertEqual(r.chosen(), ATTIC)
        r.hand(0.82, 10.8)
        self.assertEqual(r.chosen(), DESK)
        r = self.open()
        r.hand(0.1, 10.7)
        self.assertIsNone(r.chosen())
        r.hand(0.23, 10.8)
        self.assertEqual(r.chosen(), DESK)

    def test_the_last_choice_is_marked(self):
        self.assertEqual(self.open(last="a").chosen(), ATTIC)
        for last in ("", None, "one that was taken out"):
            self.assertIsNone(self.open(last).chosen(), last)

    def test_coming_back_from_the_phone_begins_anew(self):
        r = self.open(last="d")
        r.fresh()
        self.assertIsNone(r.chosen(), "the name isn't on the screen yet")
        r.hand(0.2, 20)
        r.hand(0.2, 20.6)
        self.assertEqual(r.chosen(), DESK)

    def test_an_add_on_without_a_row(self):
        r = self.row(knows=False)
        with mock.patch("athena.carry.sign") as sign:
            r.hand(0.5, 10.6)
        sign.assert_called_once_with("[Stay here]   Desk   Attic")

    def test_when_there_is_a_row(self):
        def row(computers, last, phone):
            with mock.patch.multiple(
                mates, all_=lambda: computers, aim=lambda: last, phone_there=lambda: phone
            ):
                return aim.row(Card())

        self.assertIsNone(row([], None, True))
        self.assertEqual(row([DESK, ATTIC], None, False).on, 1, "no phone, so the first computer")
        self.assertEqual(row([DESK, ATTIC], None, True).on, 0)
        self.assertEqual(row([DESK, ATTIC], "", False).on, 0, "staying here was chosen")
        self.assertEqual(row([DESK, ATTIC], "a", True).on, 2)


if __name__ == "__main__":
    unittest.main()
