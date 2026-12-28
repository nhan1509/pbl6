import unittest

from pbl6_edge.mission.encoder_guard import EncoderGuard


class EncoderGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = EncoderGuard()

    def feed(self, now, counts, pwm):
        self.guard.power(now, pwm, pwm)
        return self.guard.update(now, counts)[0]

    def test_normal_driving_is_unchanged(self):
        for i in range(20):
            counts = (100+3*i, 200+5*i)
            self.assertEqual(self.feed(.2*i, counts, 190), counts)

    def test_field_chatter_after_stop_does_not_move_the_car(self):
        # Field run 2026-12-27 22:44: left went 2171 -> 2255 -> 2287 after stopping at S02.
        self.feed(0., (2168, 2221), 185)
        self.feed(.2, (2171, 2224), 185)
        stopped = self.feed(.4, (2190, 2226), 0)
        for t, left in ((.6, 2215), (.8, 2240), (1., 2255), (1.2, 2287)):
            stopped = self.feed(t, (left, 2227), 0)
        self.assertLessEqual(stopped[0]-2171, 17)
        later = self.feed(1.4, (2400, 2227), 0)
        self.assertEqual(later, stopped)
        # Driving again counts from the corrected value.
        self.feed(1.6, (2400, 2227), 200)
        self.assertEqual(self.feed(1.8, (2403, 2230), 200), (stopped[0]+3, stopped[1]+3))

    def test_chatter_while_parked_is_removed_and_reported(self):
        self.feed(0., (2304, 2227), 0)
        corrected, removed = self.guard.update(.2, (2334, 2227))
        self.assertEqual((corrected, removed), ((2304, 2227), (30, 0)))

    def test_pushed_car_is_still_visible(self):
        self.feed(0., (10, 10), 0)
        self.feed(5., (10, 10), 0)
        self.assertEqual(self.feed(5.2, (14, 13), 0), (14, 13))

    def test_controller_restart_is_exposed(self):
        self.feed(0., (500, 500), 0)
        self.assertEqual(self.feed(.2, (0, 0), 0), (0, 0))

    def test_unknown_power_state_keeps_plausible_pulses(self):
        self.guard.update(0., (5, 5))
        self.assertEqual(self.guard.update(.2, (8, 5))[0], (8, 5))


if __name__ == '__main__':
    unittest.main()
