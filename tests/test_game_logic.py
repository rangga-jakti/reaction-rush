import unittest

from backend.main import TOTAL_ROUNDS, daily_delays


class DailyDelaysTest(unittest.TestCase):
    def test_deterministic_for_a_date(self):
        self.assertEqual(daily_delays("2026-12-24"), daily_delays("2026-12-24"))

    def test_one_delay_per_round_within_bounds(self):
        delays = daily_delays("2026-12-24")
        self.assertEqual(len(delays), TOTAL_ROUNDS)
        for delay in delays:
            self.assertGreaterEqual(delay, 1400)
            self.assertLessEqual(delay, 4000)

    def test_different_dates_differ(self):
        self.assertNotEqual(daily_delays("2026-12-24"), daily_delays("2026-12-25"))


if __name__ == "__main__":
    unittest.main()
