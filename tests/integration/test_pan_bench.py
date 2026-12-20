"""Exercise the guided tool against responses produced by the C++ fake HAL."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts.ptz_pan import BenchError, DeviceFault, STEPS, run


class PanBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        firmware = Path(__file__).resolve().parents[2] / "firmware/esp32s3"
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "pan_test.exe"
            options = ["-static"] if os.name == "nt" else []
            subprocess.run([os.getenv("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            *options, "-Iinclude", "-Isrc", "test/pan_bench_test.cpp",
                            "src/hal/PwmResources.cpp", "src/ptz/PtzOutputs.cpp", "-o", str(exe)],
                           cwd=firmware, check=True)
            cls.commands = [b"STATUS\n", b"ARM PAN\n", *(f"PAN {p}\n".encode() for p in STEPS), b"STOP\n"]
            trace = subprocess.check_output([str(exe), "--replay"], input=b"".join(cls.commands))
            cls.lines = trace.splitlines(keepends=True)

    def setUp(self):
        self.port = Mock()
        self.port.write.side_effect = len
        self.record = {"commanded_us": [], "pwm_off_confirmed": False}

    def test_single_confirmation(self):
        self.port.read_until.side_effect = self.lines
        with patch("builtins.input", return_value="y") as confirm, patch("builtins.print"):
            self.assertTrue(run(self.port, self.record))
        confirm.assert_called_once()
        self.assertEqual(self.record["commanded_us"], [1500, 1333, 1667])
        self.assertEqual(self.record["requested_angles_deg"], [60, 120])
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], self.commands)
        self.assertTrue(self.record["pwm_off_confirmed"])

    def test_abort_before_first_pulse(self):
        self.port.read_until.side_effect = [self.lines[0], self.lines[-1]]
        with patch("builtins.input", return_value=""), patch("builtins.print"):
            self.assertFalse(run(self.port, self.record))
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], [b"STATUS\n"])

    def test_missing_ack_never_retries(self):
        self.port.read_until.side_effect = [self.lines[0], self.lines[1], self.lines[3], OSError()]
        with patch("builtins.input", return_value="y"), patch("builtins.print"):
            with self.assertRaises(BenchError):
                run(self.port, self.record)
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], self.commands[:3] + [b"!\n"])
        self.assertFalse(self.record["pwm_off_confirmed"])

    def test_keyboard_interrupt_stops_before_next_command(self):
        self.port.read_until.side_effect = [*self.lines[:3], KeyboardInterrupt(), OSError()]
        with patch("builtins.input", return_value="y"), patch("builtins.print"), self.assertRaises(KeyboardInterrupt):
            run(self.port, self.record)
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], self.commands[:3] + [b"!\n"])

    def test_timeout_from_firmware_preserves_fault(self):
        timeout = b"PAN_V1 event=STOP state=FAULT reason=TIMEOUT pin=1 released=1 pwm=0 us=0 target=0 verified=0\r\n"
        self.port.read_until.side_effect = [*self.lines[:4], timeout]
        with patch("builtins.input", return_value="y"), patch("builtins.print"), self.assertRaises(DeviceFault):
            run(self.port, self.record)
        self.assertEqual(self.record["firmware_reason"], "TIMEOUT")
        self.assertTrue(self.record["pwm_off_confirmed"])
        self.assertEqual(self.record["commanded_us"], [1500])
        self.assertEqual(self.port.write.call_args.args[0], b"PAN 1333\n")

    def test_estop_on_reopen_only_sends_status(self):
        self.port.read_until.side_effect = [
            b"PAN_V1 event=STATUS state=ESTOP reason=ESTOP pin=1 released=1 pwm=0 us=0 target=0 verified=0\n"]
        with self.assertRaises(DeviceFault):
            run(self.port, self.record)
        self.port.write.assert_called_once_with(b"STATUS\n")
        self.assertEqual(self.record["firmware_state"], "ESTOP")
        self.assertTrue(self.record["pwm_off_confirmed"])

    def test_fragmented_second_pulse_with_serial_timeout(self):
        ack = self.lines[4].rstrip(b"\r\n")
        self.port.read_until.side_effect = [
            *self.lines[:4], b"----\r\n", ack[:28], b"", ack[28:] + b"\r", b"\n", *self.lines[5:]]
        with patch("builtins.input", return_value="Y"), patch("builtins.print"):
            self.assertTrue(run(self.port, self.record))
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], self.commands)

    def test_bad_second_pulse_records_emergency_stop(self):
        stop = b"PAN_V1 event=STOP state=ESTOP reason=ESTOP pin=1 released=1 pwm=0 us=0 target=0 verified=0\r\n"
        self.port.read_until.side_effect = [
            *self.lines[:4], b"PAN_V1 event=BAD\r\n", self.lines[5], stop[:15], stop[15:]]
        with patch("builtins.input", return_value="Y"), patch("builtins.print"), self.assertRaisesRegex(
                BenchError, "sai định dạng"):
            run(self.port, self.record)
        self.assertEqual(self.record["last_requested_us"], 1333)
        self.assertEqual(self.record["commanded_us"], [1500])
        self.assertEqual(self.record["firmware_state"], "ESTOP")
        self.assertTrue(self.record["pwm_off_confirmed"])
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list], self.commands[:4] + [b"!\n"])

    def test_old_firmware_rejects_delta(self):
        fault = b"PAN_V1 event=STOP state=FAULT reason=ERR DELTA pin=1 released=1 pwm=0 us=0 target=0 verified=0\r\n"
        self.port.read_until.side_effect = [*self.lines[:4], fault]
        with patch("builtins.input", return_value="Y"), patch("builtins.print"), self.assertRaises(DeviceFault):
            run(self.port, self.record)
        self.assertEqual(self.record["firmware_reason"], "ERR DELTA")
        self.assertTrue(self.record["pwm_off_confirmed"])
        self.assertEqual(self.port.write.call_args.args[0], b"PAN 1333\n")
