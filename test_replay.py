import csv
from unittest import TestCase, main
from replay import Probe, Steering, TRACE, load, replay, flag

GOOD = Probe(65, 8, 0.5)
DOWN = Probe(0, 0, 0, tunnel=False)
BAD = Probe(103, 24, 3)


class SteeringTests(TestCase):
    def setUp(self):
        self.engine = Steering("voice")
        self.assertEqual(self.engine.step(GOOD, GOOD), ("A", "SELECT"))

    def test_one_spike_recovers(self):
        self.assertEqual(self.engine.step(BAD, GOOD), ("A", "DEGRADED"))
        self.assertEqual(self.engine.step(GOOD, GOOD), ("A", "STAY"))
        self.assertEqual(self.engine.step(BAD, GOOD)[0], "A")

    def test_hard_failure_precedes_hysteresis(self):
        self.assertEqual(self.engine.step(DOWN, GOOD), ("B", "HARD_SWITCH"))

    def test_route_withdrawal_is_independent_of_delay(self):
        self.assertEqual(self.engine.step(Probe(5, 1, 0, route=False), GOOD)[0], "B")

    def test_do_not_send_into_a_missing_route(self):
        self.assertEqual(self.engine.step(DOWN, DOWN), (None, "NO_PATH"))
        self.assertEqual(self.engine.step(BAD, DOWN), (None, "NO_PATH"))
        self.assertEqual(self.engine.step(DOWN, GOOD), ("B", "SELECT"))

    def test_no_flapping_between_two_poor_links(self):
        for _ in range(5):
            self.assertEqual(self.engine.step(BAD, BAD), ("A", "DEGRADED"))

    def test_consecutive_healthy_samples_before_failback(self):
        self.engine.step(DOWN, GOOD)
        for probe in [GOOD, GOOD, BAD, GOOD, GOOD]:
            self.assertEqual(self.engine.step(probe, GOOD)[0], "B")
        self.assertEqual(self.engine.step(GOOD, GOOD), ("A", "FAILBACK"))

    def test_full_loss_is_hard_failure(self):
        self.assertEqual(self.engine.step(Probe(1, 0, 100), GOOD)[1], "HARD_SWITCH")

    def test_application_specific_thresholds(self):
        self.assertTrue(Probe(150, 20, 1).healthy("voice"))
        self.assertFalse(BAD.healthy("voice"))
        self.assertTrue(BAD.healthy("invoice"))

    def test_reject_invalid_telemetry(self):
        for value in [-1, float("nan"), float("inf"), 101]:
            with self.assertRaises(ValueError):
                Probe(1, 1, value)
        with self.assertRaises(ValueError):
            flag("false")

    def test_missing_interval_is_not_consecutive(self):
        with TRACE.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        with self.assertRaisesRegex(ValueError, "contiguous"):
            list(replay([rows[0], rows[2]]))

    def test_recorded_paths_are_independent(self):
        runs = load()
        self.assertEqual(len(runs), 38)
        def trail(site, app):
            return "".join(e["path"] or "-" for e in runs if e["site"] == site and e["app"] == app)
        self.assertEqual(trail("KUL", "voice"), "AABBBBA")
        self.assertEqual(trail("KUL", "invoice"), "AAAAAAA")
        self.assertEqual(trail("SIN", "invoice"), "ABBBBA")
        self.assertEqual(trail("SYD", "invoice"), "AB-AAA")


if __name__ == "__main__":
    main()
