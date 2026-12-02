"""Synthetic minute-bar regression checks for the round 3 execution model."""

import unittest

from passive_replay import outcome, penetrates


START = 3600
LIMIT = 100.0
TICK = 0.25


def bar(minute, side, opening=0.0, adverse=0.0, favorable=0.0, volume=3):
    """Offsets are measured in the trade direction from LIMIT."""
    prices = [LIMIT + side * value for value in (opening, adverse, favorable)]
    return dict(time=START + minute * 60, open=prices[0], close=prices[0],
                low=min(prices), high=max(prices), volume=volume)


def quiet_tape(side):
    tape = {START + m * 60: bar(m, side) for m in range(11)}
    tape[START] = bar(0, side, opening=0.25, adverse=-0.25)
    return tape


class PassiveChecks(unittest.TestCase):
    def test_strict_open_penetration_and_size(self):
        for side in (1, -1):
            for opening, adverse, volume, expected in (
                (0.25, -0.25, 3, True),
                (0.25, 0.00, 50, False),
                (0.25, -0.125, 50, False),
                (0.25, -0.25, 2, False),
                (0.00, -0.50, 50, False),
                (-0.25, -0.50, 50, False),
            ):
                with self.subTest(side=side, opening=opening, adverse=adverse, volume=volume):
                    row = bar(0, side, opening=opening, adverse=adverse, volume=volume)
                    self.assertEqual(penetrates(row, side, LIMIT, TICK), expected)

    def test_exit_events(self):
        for side in (1, -1):
            for event, m, opening, adverse, favorable, pnl, exit_minute, reason in (
                ("fill-minute dual touch", 0, 0.25, -1.25, 2.50, -1.0, 1, "stop"),
                ("fill-minute target only", 0, 0.25, -0.25, 2.50, 0.0, 10, "deadline"),
                ("next-minute target", 1, 0.00, -0.25, 2.50, 2.0, 2, "target"),
                ("next-minute dual touch", 1, 0.00, -1.25, 2.50, -1.0, 2, "stop"),
                ("adverse opening gap", 1, -1.50, -1.75, 0.50, -1.5, 1, "stop"),
                ("favorable opening gap", 1, 2.50, 0.00, 2.75, 2.0, 1, "target"),
                ("deadline opening", 10, 0.50, -2.00, 3.00, 0.5, 10, "deadline"),
            ):
                with self.subTest(side=side, event=event):
                    tape = quiet_tape(side)
                    tape[START + 60*m] = bar(m, side, opening, adverse, favorable)
                    price, exit_time, label = outcome(tape, START, side, LIMIT, TICK)
                    self.assertAlmostEqual(price, LIMIT + side * pnl)
                    self.assertEqual(exit_time, START + 60 * exit_minute)
                    self.assertIn(reason, label.lower())

    def test_unresolved_exit(self):
        for side in (1, -1):
            for missing_minute in (1, 9, 10):
                with self.subTest(side=side, minute=missing_minute):
                    tape = quiet_tape(side)
                    del tape[START + 60 * missing_minute]
                    self.assertIsNone(outcome(tape, START, side, LIMIT, TICK))
            tape = quiet_tape(side)
            tape[START + 600]["volume"] = 0
            self.assertIsNone(outcome(tape, START, side, LIMIT, TICK))

    def test_brackets_already_on_tick(self):
        # Multiplying the price by a binary float before tick rounding moves
        # these exact thresholds one tick away from their intended levels.
        for limit, tick, side, threshold, reason in (
            (2005.00, 0.05, 1, 2045.10, "target"),
            (1.1000, 0.0001, -1, 1.1110, "stop"),
        ):
            with self.subTest(limit=limit):
                tape = {}
                for m in range(11):
                    tape[START + 60*m] = dict(time=START + 60*m, open=limit, close=limit,
                                               low=limit, high=limit, volume=3)
                fill = tape[START]
                fill.update(open=limit + side*tick, high=limit+tick, low=limit-tick)
                tape[START + 60]["high"] = threshold
                price, when, label = outcome(tape, START, side, limit, tick)
                self.assertAlmostEqual(price, threshold)
                self.assertEqual(when, START + 120)
                self.assertIn(reason, label)


if __name__ == "__main__":
    unittest.main()
