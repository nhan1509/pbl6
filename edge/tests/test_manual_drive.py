import importlib.util
from http.client import HTTPConnection
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Event, Lock, Semaphore, Thread
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from time import monotonic, sleep
import unittest

MODULE = Path(__file__).resolve().parents[2] / "scripts/manual_drive.py"
SPEC = importlib.util.spec_from_file_location("pbl6_manual_drive", MODULE)
manual = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manual)


class ManualDriveMappingTests(unittest.TestCase):
    def test_calibration_kick_is_bounded_to_startup(self):
        console = SimpleNamespace(calibration_kick_pwm=220)
        command = {'pwm':(190,190),'base_pwm':190,'started_at':1.0}
        self.assertEqual(manual.ManualConsole.command_duty(console,command,1.2),((220,220),'startup'))
        self.assertEqual(manual.ManualConsole.command_duty(console,command,1.5),((190,190),'steady'))
        self.assertEqual(manual.ManualConsole.command_duty(console,{'pwm':(230,230),'base_pwm':230,'started_at':1.0},1.1),((230,230),'steady'))
    def test_directions_produce_signed_bounded_wheel_pwm(self):
        self.assertEqual(manual.wheel_pwm("forward", 190, 30), (190, 190))
        self.assertEqual(manual.wheel_pwm("left", 190, 30), (160, 220))
        self.assertEqual(manual.wheel_pwm("right", 190, 30), (220, 160))
        self.assertEqual(manual.wheel_pwm("reverse", 200, 0), (-180, -180))
        self.assertEqual(manual.wheel_pwm("reverse_left", 170, 30), (-140, -180))
        self.assertEqual(manual.wheel_pwm("reverse_right", 170, 30), (-180, -140))
        self.assertEqual(manual.wheel_pwm("spin_left", 220, 0), (-180, 180))
        self.assertEqual(manual.wheel_pwm("spin_right", 220, 0), (180, -180))

    def test_invalid_directions_and_values_are_rejected(self):
        for args in (("arcade", 100, 0), ("forward", 0, 0), ("forward", 256, 0),
                     ("left", 100, -1), ("left", 100, 121)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                manual.wheel_pwm(*args)


class ManualHttpTests(unittest.TestCase):
    def test_unauthorized_post_body_does_not_corrupt_next_http_request(self):
        class Console:
            token = "test-token"
            exit = Event()
            lock = Lock()
            stream_slots = Semaphore(1)

        server = ThreadingHTTPServer(("127.0.0.1", 0), manual.make_handler(Console()))
        server.daemon_threads = True
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            connection.request("POST", "/api/release", body="{}", headers={"Content-Type": "application/json"})
            unauthorized = connection.getresponse()
            self.assertEqual(unauthorized.status, 401)
            unauthorized.read()
            connection.request("GET", "/favicon.ico")
            favicon = connection.getresponse()
            self.assertEqual(favicon.status, 204)
            favicon.read()
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)


class ManualArmTests(unittest.TestCase):
    def test_waiting_for_mcu_does_not_revoke_permit(self):
        with TemporaryDirectory() as directory:
            console = manual.ManualConsole(SimpleNamespace(output=Path(directory)/"session"), "test")
            console.camera_status = "streaming"
            console.telemetry_at = console.encoder_at = monotonic()
            class Peer:
                state = manual.SerialState.LOCKED
                manual_pwm_capable = pwm_capable = True
                telemetry = {"armed": False, "fault": "NONE", "left_pwm": 0, "right_pwm": 0}
                encoder = {"left_valid": True, "right_valid": True}
                def arm(self, confirmation):
                    def reply():
                        sleep(.12)
                        if console.permit.permits_motion():
                            self.state = manual.SerialState.ARMED
                            console.log_serial({"done": "ARM_PWM"})
                    Thread(target=reply).start()
                    return True
                def publish_manual_pwm(self, *args, **kwargs):
                    return True
                def stop(self, *args):
                    self.state = manual.SerialState.LOCKED
            console.service = Peer()
            worker = Thread(target=console.publisher_loop)
            worker.start()
            try:
                self.assertEqual(console.arm(), "ARM_CONFIRMED")
                self.assertTrue(console.permit.permits_motion())
                self.assertEqual(console.arm_blocker(), "ALREADY_ARMED")
                console.stop()
                console.service.manual_pwm_capable = False
                self.assertTrue(console.arm_blocker().startswith("FIRMWARE_CAPABILITY_MISSING"))
            finally:
                console.exit.set()
                worker.join(timeout=2)
                console.recorder.close()


if __name__ == "__main__":
    unittest.main()
