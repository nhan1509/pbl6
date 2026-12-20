from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts.ptz_limits import Sample, assess, snapshot, main


def sequence(levels):
    counts = [(0, 0), (1, 0), (2, 0), (2, 1), (2, 2)]
    return [Sample(i * 250000, level, level, counts[i]) for i, level in enumerate(levels)]


class LimitDisplayTests(unittest.TestCase):
    def test_guided_session_reads_only(self):
        serial = Mock()
        port = Mock(spec=["reset_input_buffer", "read_until"])
        serial.Serial.return_value = nullcontext(port)
        lines = []
        for i, s in enumerate(sequence(["00", "10", "00", "01", "00"])):
            for j in (0, 1):
                lines.append((f"PTZ_LIMIT_V1 us={(2*i+j)*250000} raw={s.raw} stable={s.stable} "
                              f"edges={s.edges[0]},{s.edges[1]}\r\n").encode())
        port.read_until.side_effect = lines
        with TemporaryDirectory() as tmp, patch("scripts.ptz_limits.ROOT", Path(tmp)), \
                patch("sys.argv", ["ptz_limits", "--port", "mock"]), \
                patch.dict("sys.modules", serial=serial), patch("builtins.input"), patch("builtins.print"):
            self.assertEqual(main(), 0)
            report = json.loads(next(Path(tmp).rglob("*.json")).read_text(encoding="utf-8"))
            self.assertEqual(len(report["samples"]), 5)
            self.assertFalse(report["motion_authorized"])

    def test_independent_polarity(self):
        report = assess(sequence(["01", "11", "01", "00", "01"]))
        self.assertEqual(report["result"], "PASS")
        self.assertEqual(report["pressed_levels"], {"Z_MIN": 1, "Z_MAX": 0})
        self.assertFalse(report["motion_authorized"])

    def test_swapped_stuck_and_both_changed(self):
        for pressed in ("01", "00", "11"):
            report = assess(sequence(["00", pressed, "00", "01", "00"]))
            self.assertEqual(report["result"], "FAIL")
            self.assertNotIn("pressed_levels", report)

    def test_extra_transition(self):
        data = sequence(["00", "10", "00", "01", "00"])
        data[1] = Sample(250000, "10", "10", (3, 0))
        self.assertEqual(assess(data)["result"], "FAIL")

    def test_snapshot_rejects_unstable_and_duplicate(self):
        port = Mock(spec=["reset_input_buffer", "read_until"])
        port.read_until.side_effect = [
            b"----\r\n",
            b"PTZ_LIMIT_V1 us=199 raw=01 stable=?1 edges=1,0\r\n",
            b"PTZ_LIMIT_V1 us=4294900000 raw=01 stable=01 edges=1,0\r\n",
            b"PTZ_LIMIT_V1 us=4294900000 raw=01 stable=01 edges=1,0\r\n",
            b"PTZ_LIMIT_V1 us=182704 raw=01 stable=01 edges=1,0\r\n",
        ]
        self.assertEqual(snapshot(port), Sample(182704, "01", "01", (1, 0)))
        with self.assertRaises(TimeoutError):
            snapshot(port, 0)
