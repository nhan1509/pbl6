import json
import unittest
from unittest.mock import patch

from scripts.ptz_control import Console, SerialMode, SerialService, SerialState
from pbl6_edge.ptz.jsonl import PTZChannel
from pbl6_edge.ptz.manual import command, parse


class ManualTests(unittest.TestCase):
    def test_syntax(self):
        for line, kind, payload in [
            ("pan 60", "PAN", {"pan": 60}),
            ("full 2048", "STEPS", {"steps": 4096}),
            ("full -1024", "STEPS", {"steps": -2048}),
            ("z -10800", "STEPS", {"steps": -10800}),
            ("cycle 21600", "CYCLE", {"steps": 21600}),
            ("rel -2.5", "Z", {"delta_mm": -2.5}),
            ("preset 60 50", "PRESET", {"pan": 60, "tilt": 90, "z_mm": 50}),
            ("!", "ESTOP", {}),
        ]:
            self.assertEqual(command(*parse(line)), ("PTZ_" + kind, payload))
        for bad in ("full 5401", "full 0", "full -5401", "tilt 90", "60 120", "preset 60 120 50", "preset 60 151", "z 0", "z 10801", "cycle -21601", "60 181", "mm -1", "mm 151", "rel -151", "preset 0 0 151"):
            with self.assertRaises(ValueError):
                parse(bad)

    @patch("builtins.print")
    def test_step_timing(self, log):
        channel = PTZChannel()
        client = Console(channel)
        client.enabled = client.ready = True
        key = client.send(*parse("full 360"), 0)
        self.assertEqual(json.loads(channel.take(0))["payload"], {"steps": 720})
        for status, now in (("ACCEPTED", .1), ("EXECUTED", 1.4546875)):
            reply = dict(v=1, minor=1, unloaded=1, command_id=key, status=status, high=1,
                         verified_physical=False, ptz_state="UNHOMED", error="NONE",
                         armed=1, reversals=0, stable=1, z_min=0, z_max=0, steps=720, dir=0,
                         pan_commanded=None, z_estimated_mm=None)
            for byte in json.dumps(reply).encode()+b"\n":
                channel.vehicle(byte)
            client.pump(now)
        self.assertIn("10.00 RPM", log.call_args.args[0])
        self.assertIsNone(client.z_run)

    @patch("builtins.print")
    def test_min_stuck_after_accepted_jog(self, log):
        channel = PTZChannel()
        client = Console(channel)
        client.enabled = client.ready = True
        key = client.send(*parse("full 720"), 0)
        self.assertEqual(json.loads(channel.take(0))["payload"], {"steps": 1440})
        for status, now in (("ACCEPTED", .01), ("FAILED", .45)):
            reply = dict(v=1, minor=1, unloaded=1, command_id=key, status=status, high=1,
                         verified_physical=False, ptz_state="FAULT", error="STUCK_OR_OPEN",
                         armed=0, reversals=0, stable=1, z_min=1, z_max=0, steps=256, dir=0,
                         pan_commanded=None, z_estimated_mm=None)
            for byte in json.dumps(reply).encode()+b"\n":
                channel.vehicle(byte)
            client.pump(now)
        self.assertFalse(client.permits_motion())
        self.assertIsNone(client.z_run)
        self.assertTrue(any("MIN chưa nhả" in call.args[0] for call in log.call_args_list))

    @patch("builtins.print")
    def test_home_diagnostics(self, log):
        channel = PTZChannel()
        client = Console(channel)
        client.enabled = client.ready = True
        key = client.send("home", (), 0)
        channel.take(0)
        for status, now in (("ACCEPTED", .1), ("EXECUTED", 2.6)):
            reply = dict(v=1, minor=1, unloaded=1, command_id=key, status=status, high=1,
                         verified_physical=False, ptz_state="READY", error="NONE", home="HOMED",
                         armed=1, reversals=0, stable=1, z_min=1, z_max=0, steps=0, dir=0,
                         pan_commanded=None, z_estimated_mm=0)
            for byte in json.dumps(reply).encode()+b"\n":
                channel.vehicle(byte)
            client.pump(now)
        self.assertIn("HOME=HOMED t=2.5s", log.call_args.args[0])
        self.assertIsNone(client.home_started)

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
        client.send("pan", (60,), .03)
        self.assertIsNone(channel.take(.03))
        client.send("arm", (), .04)
        self.assertIn(b"ARM_UNLOADED", channel.take(.04, allow_motion=client.permits_motion()))
        reply("PTZ_44", "EXECUTED", 44, 1, .05)
        self.assertFalse(service.arm("LIFTED"))
        client.send("pan", (60,), .06)
        self.assertIn(b"PTZ_PAN", channel.take(.06))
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
