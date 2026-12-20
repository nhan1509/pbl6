import json
import unittest
from unittest.mock import patch

from scripts.ptz_control import Console, SerialMode, SerialService, SerialState
from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.ptz.manual import command, parse


class ManualTests(unittest.TestCase):
    def test_syntax(self):
        for line, kind, payload in [
            ("60 120", "PAIR", {"pan": 60, "tilt": 120}),
            ("z -12960", "STEPS", {"steps": -12960}),
            ("cycle 25920", "CYCLE", {"steps": 25920}),
            ("rel -2.5", "Z", {"delta_mm": -2.5}),
            ("preset 60 120 50", "PRESET", {"pan": 60, "tilt": 120, "z_mm": 50}),
            ("!", "ESTOP", {}),
        ]:
            self.assertEqual(command(*parse(line)), ("PTZ_" + kind, payload))
        for bad in ("z 0", "z 12961", "cycle -25921", "60 181", "mm -1", "preset 0 0 181"):
            with self.assertRaises(ValueError):
                parse(bad)

    @patch("builtins.print")
    def test_session(self, _):
        channel = PTZChannel()
        client = Console(channel)
        service = SerialService(None, client, SerialMode.PTZ_MANUAL, ptz_channel=channel)
        service.state = SerialState.LOCKED

        def reply(key, status, high, armed, now, error="NONE", stable=1):
            data = dict(v=1, minor=1, command_id=key, verified_physical=False, unloaded=1,
                        status=status, ptz_state="UNHOMED", armed=armed, error=error, high=high,
                        reversals=0, steps=0, dir=0, z_min=0, z_max=0, stable=stable, pan_commanded=None,
                        tilt_commanded=None, z_estimated_mm=None)
            for byte in json.dumps(data).encode() + b"\n":
                self.assertFalse(channel.vehicle(byte))
            client.pump(now)

        client.send("status", (), 0)
        channel.take(0)
        reply("PTZ_1", "REJECTED", 42, 0, .01, "DUPLICATE_OR_STALE")
        self.assertEqual(json.loads(channel.take(.01))["sequence"], 43)
        reply("PTZ_43", "EXECUTED", 43, 0, .02)
        client.send("pair", (60, 120), .03)
        self.assertIsNone(channel.take(.03))
        client.send("arm", (), .04)
        self.assertIn(b"ARM_UNLOADED", channel.take(.04, allow_motion=client.permits_motion()))
        reply("PTZ_44", "EXECUTED", 44, 1, .05)
        self.assertFalse(service.arm("LIFTED"))
        client.send("pair", (60, 120), .06)
        self.assertIn(b"PTZ_PAIR", channel.take(.06))
        reply("PTZ_45", "ACCEPTED", 45, 1, .08)
        client.pump(.35)
        self.assertIn(b"PTZ_STATUS", channel.take(.35))
        reply("PTZ_46", "EXECUTED", 46, 1, .36)
        self.assertIn("PTZ_45", client.pending)
        client.send("stop", (), .4)
        self.assertIn(b"PTZ_STOP", channel.take(.4, priority_only=True))
        reply("PTZ_47", "EXECUTED", 47, 0, .41)
        self.assertFalse(client.permits_motion())
        self.assertFalse(client.pending)
        client.send("arm", (), .5)
        channel.take(.5)
        reply("PTZ_48", "REJECTED", 48, 0, .51, "UNSAFE", stable=0)
        self.assertFalse(client.permits_motion())
        self.assertIn("stable=0", _.call_args_list[-2].args[0])
        self.assertIn("50 ms", _.call_args.args[0])
        client.pump(1)
        self.assertIsNone(channel.take(1))
