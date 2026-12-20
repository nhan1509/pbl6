import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import phase6_wheel_test as bench
from pbl6_edge.communication.motion_mock import MotionMock


class WheelTest(unittest.TestCase):
    def run_bench(self, selected, stall=False):
        clock = [1.0]
        events = []

        class TestPeer(MotionMock):
            def tick(self):
                super().tick()
                if not stall:
                    self.encoder_counts[selected] += int(self.pwm[selected] != 0)

        def advance(seconds):
            clock[0] += seconds

        peer = TestPeer(lambda: clock[0], bench=False, calibrated=False, pwm_capable=True)
        with (patch.object(bench, "monotonic", lambda: clock[0]),
              patch.object(bench, "sleep", advance),
              patch.object(bench, "emit", events.append)):
            status = bench.run_wheel(peer, selected, 190)
        result = next(event for event in events if event.get("event") == "wheel_test_result")
        packets = [frame for frame in peer.commands if frame.name == "SET_WHEEL_PWM"]
        self.assertTrue(packets)
        self.assertTrue(all(frame.payload["left_pwm"] == ("190" if selected == 0 else "0")
                            and frame.payload["right_pwm"] == ("190" if selected == 1 else "0")
                            and frame.payload["lease_ms"] == "200" for frame in packets))
        self.assertEqual(peer.pwm, (0, 0))
        self.assertFalse(peer.armed)
        return status, result

    def test_each_wheel_requires_motion_in_its_own_encoder(self):
        for selected in (0, 1):
            with self.subTest(selected=selected):
                status, result = self.run_bench(selected)
                self.assertEqual(status, 0)
                self.assertGreater(result["encoder_delta"][selected], 0)
                self.assertEqual(result["encoder_delta"][1 - selected], 0)
                self.assertTrue(result["stop_confirmed"])

    def test_zero_encoder_movement_fails_even_when_pwm_and_stop_are_confirmed(self):
        status, result = self.run_bench(0, stall=True)
        self.assertEqual(status, 1)
        self.assertEqual(result["result"], "FAIL")
