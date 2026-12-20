import json
from pathlib import Path
import unittest

from pbl6_edge.ptz.jsonl import PTZChannel, encode, decode


class JsonTests(unittest.TestCase):
    def test_vectors(self):
        vectors = Path(__file__).with_name("ptz_jsonl_v1.jsonl")
        for raw in vectors.read_bytes().splitlines():
            c = json.loads(raw)
            self.assertEqual(encode(c["command_id"], c["sequence"], c["type"], c["payload"]), raw + b"\n")

    def test_invalid(self):
        for value in (True, float("nan"), 1.2345, "5", None):
            with self.assertRaises(ValueError):
                encode("PTZ_1", 1, "PTZ_PAN", {"pan": value})
        with self.assertRaises(ValueError):
            decode(b'{"v":1,"verified_physical":true}\n')

    def test_interleaving_and_priority(self):
        ch = PTZChannel()
        self.assertTrue(ch.submit("PTZ_1", 1, "PTZ_HOME", {}, 0))
        self.assertIsNone(ch.take(0.31))
        ch.submit("PTZ_2", 2, "PTZ_PAN", {"pan": 90}, 1)
        self.assertTrue(ch.submit("PTZ_3", 3, "PTZ_ESTOP", {}, 1))
        self.assertIn(b"PTZ_ESTOP", ch.take(1, priority_only=True))
        self.assertIsNone(ch.take(1))
        response = (b'{"v":1,"command_id":"PTZ_3","status":"EXECUTED","error":"ESTOP",'
                    b'"ptz_state":"ESTOP","verified_physical":false}\n')
        stream = b"V1|a\n" + response + b"{" + b"x"*700 + b"\nV1|b\n"
        self.assertEqual(bytes(b for b in stream if ch.vehicle(b)), b"V1|a\nV1|b\n")
        self.assertEqual(ch.poll()["ptz_state"], "ESTOP")
        self.assertIsNone(ch.poll())
