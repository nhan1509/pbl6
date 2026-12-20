import builtins
from dataclasses import replace
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import phase6_autonomous as cli
from pbl6_edge.camera import picamera2_manager

try:
    import cv2
except ImportError:
    cv2 = None


@unittest.skipIf(cv2 is None, "OpenCV is required for the dry-run integration")
class DryRunTests(unittest.TestCase):
    def test_usb_dry_run_only_uses_read_only_serial(self):
        import numpy as np
        from pbl6_edge.camera.frames import CameraFrame
        peer = cli.MotionMock(monotonic)
        image = np.full((240, 320, 3), 240, np.uint8)
        image[:, 145:176] = 10
        reports = []

        class FakeUsb:
            active_device = 'mock-usb'
            actual_fps = 30
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def capture(self):
                sleep(.02)
                return CameraFrame(image, {}, 20)

        with TemporaryDirectory() as directory:
            profile_path = Path(directory)/'profile.json'
            profile = json.loads((ROOT/'edge/config/usb_webcam.json').read_text())
            profile.update(calibration_verified=True, calibration_image='synthetic fixture',
                           meters_per_pixel_x=.001, meters_per_pixel_y=.001)
            profile_path.write_text(json.dumps(profile))
            with (patch.object(cli, 'NativeUsbTransport', return_value=peer),
                  patch('pbl6_edge.camera.usb_profile.usb_camera', return_value=FakeUsb()),
                  patch.object(cli, 'emit', reports.append)):
                self.assertEqual(cli.main(['--mode', cli.DRY_RUN, '--usb-profile', str(profile_path),
                                           '--seconds', '.5', '--no-web']), 0)
        self.assertEqual([cmd.name for cmd in peer.commands], ['HELLO', 'STOP'])
        samples = [report for report in reports if report.get('camera_calibration') == 'usb-200mm']
        self.assertTrue(any(sample['lookahead'] for sample in samples))
        self.assertTrue(all(sample['applied_pwm'] == [0, 0] for sample in samples if None not in sample['applied_pwm']))

    def test_speed_requires_fresh_valid_encoder_and_speed_telemetry(self):
        telemetry = {"fault": "NONE", "left_measured_abs_mps": .10, "right_measured_abs_mps": .14}
        encoder = {"left_valid": True, "right_valid": True}
        self.assertAlmostEqual(cli.encoder_speed((10, telemetry), (10.02, encoder), 10.1), .12)
        for sample, encoder_status, now in (
            (None, (10.02, encoder), 10.1),
            ((10, telemetry), (10.02, encoder), 10.4),
            ((10, telemetry), (10.1, encoder), 10.2),
            ((10, telemetry), (10.02, {**encoder, "right_valid": False}), 10.1),
            ((10, {**telemetry, "left_measured_abs_mps": float("nan")}), (10.02, encoder), 10.1),
            ((10, {**telemetry, "fault": "E_STOP"}), (10.02, encoder), 10.1),
        ):
            self.assertIsNone(cli.encoder_speed(sample, encoder_status, now))

    def test_capture_preserves_trigger_context_and_raw_images(self):
        from lookahead_record import LookaheadRecorder
        from path_simulate import demo_frame, load_tracking, load_config, VisionPipeline

        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json",
                                            (320, 240), "phase1-200mm")
        pipeline = VisionPipeline(settings, calibration)
        tracker = load_tracking(ROOT / "edge/config/phase3_path_tracking.json", "ground-200mm")
        with TemporaryDirectory() as temp:
            directory = Path(temp) / "capture"
            events = []
            with LookaheadRecorder(directory, tracker, events.append) as recorder:
                for idx in range(5):
                    timestamp = (idx + 1) / 30
                    vision, debug = pipeline.process(demo_frame(0), timestamp)
                    path = tracker.update(vision, timestamp)
                    self.assertIsNotNone(path.lookahead)
                    if idx == 2:
                        path = replace(path, lookahead=None, command=replace(
                            path.command, valid=False, stop_reason="lookahead_unavailable"))
                    recorder.observe({"frame_id": vision.frame_id}, vision, debug, path)
            event_dir = directory / "stop-00000003"
            metadata = json.loads((event_dir / "metadata.json").read_text())
            self.assertEqual(metadata["stop_frame_id"], 3)
            self.assertEqual([frame["role"] for frame in metadata["frames"]],
                             ["before", "before", "stop", "after", "after"])
            self.assertTrue(metadata["frames"][3]["lookahead_recovered"])
            self.assertEqual(len(list((event_dir / "originals").glob("*.png"))), 5)
            self.assertEqual(len(list((event_dir / "diagnostics").glob("*.png"))), 15)
            self.assertEqual(events[0]["event"], "lookahead_capture_saved")

    def test_camera_starts_before_serial_and_dry_run_sends_no_motion(self):
        from path_simulate import demo_frame

        events = []
        reports = []
        image = demo_frame(0)

        class FakeCamera:
            def __init__(self, size, lens, *, target_fps):
                self.timestamp = 0

            def __enter__(self):
                events.append("camera_open")
                return self

            def __exit__(self, *_):
                events.append("camera_close")

            def capture(self):
                sleep(.02)
                self.timestamp += 1
                return picamera2_manager.CameraFrame(image, {"SensorTimestamp": self.timestamp}, 20)

        class SpyTransport(cli.MotionMock):
            def open(self):
                events.append("serial_open")
                super().open()

            def close(self):
                events.append("serial_close")
                super().close()

        transport = SpyTransport(monotonic)
        real_import = builtins.__import__

        def import_without_preview(name, *args, **kwargs):
            if name in {"autonomous_web", "camera_debug", "path_simulate"}:
                raise ModuleNotFoundError(name)
            return real_import(name, *args, **kwargs)

        with (patch.object(cli, "NativeUsbTransport", return_value=transport),
              patch.object(picamera2_manager, "Picamera2Manager", FakeCamera),
              patch.object(cli, "emit", reports.append),
              patch("builtins.__import__", side_effect=import_without_preview)):
            result = cli.main(["--camera-height", "200mm", "--mode", cli.DRY_RUN, "--seconds", ".5", "--no-web",
                               "--lookahead-m", ".2"])
        self.assertEqual(result, 0)
        self.assertEqual(events, ["camera_open", "serial_open", "serial_close", "camera_close"])
        self.assertEqual([command.name for command in transport.commands], ["HELLO", "STOP"])
        self.assertTrue(any(any(report.get("target_pwm", (0, 0))) for report in reports))
        self.assertEqual({report["lookahead_target_m"] for report in reports if "frame_id" in report}, {.2})
        self.assertTrue(all(report.get("safety_state", "LOCKED") == "LOCKED" for report in reports))
        self.assertTrue(all(not any(report.get("applied_pwm", (0, 0))) for report in reports))

    def test_noninteractive_lifted_and_field_never_enter_run(self):
        with (patch.object(cli, "run") as run, patch("sys.stderr"),
              patch("sys.stdin.isatty", return_value=False)):
            for mode in (cli.LIFTED, cli.FIELD):
                with self.assertRaises(SystemExit) as caught:
                    cli.main(["--mode", mode])
                self.assertEqual(caught.exception.code, 2)
        run.assert_not_called()

    def test_lookahead_override_cannot_arm_live_modes(self):
        with patch.object(cli, "run") as run, patch("sys.stderr"):
            for mode in (cli.LIFTED, cli.FIELD):
                with self.assertRaises(SystemExit):
                    cli.main(["--mode", mode, "--lookahead-m", ".20"])
        run.assert_not_called()

    def test_field_rejects_lifted_firmware_before_arming(self):
        from path_simulate import demo_frame

        reports = []
        peer = cli.MotionMock(monotonic, bench=False, calibrated=False, pwm_capable=True)

        class FakeCamera:
            def __init__(self, *_args, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def capture(self):
                sleep(.02)
                return picamera2_manager.CameraFrame(demo_frame(0), {}, 20)

        class NoCommand:
            def isatty(self):
                return True

            def __iter__(self):
                return iter(())

        with (patch.object(cli, "NativeUsbTransport", return_value=peer),
              patch.object(picamera2_manager, "Picamera2Manager", FakeCamera),
              patch.object(cli, "emit", reports.append),
              patch.object(sys, "stdin", NoCommand())):
            result = cli.main(["--camera-height", "200mm", "--mode", cli.FIELD, "--seconds", ".5", "--no-web"])
        self.assertEqual(result, 1)
        self.assertTrue(any("requires matching firmware" in r.get("reason", "") for r in reports))
        self.assertFalse(any(frame.name in ("ARM_PWM", "SET_WHEEL_PWM") for frame in peer.commands))

    def test_lifted_operator_arm_then_line_loss_requires_new_arm(self):
        from path_simulate import demo_frame

        reports = []
        peer = cli.MotionMock(monotonic, bench=False, calibrated=False, pwm_capable=True)
        tracking, lost = demo_frame(0), demo_frame(29)

        class FakeCamera:
            timestamp = 0
            remaining_lost = 8
            moved = False

            def __init__(self, *_args, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def capture(self):
                sleep(.02)
                self.timestamp += 1
                self.moved |= any(peer.pwm)
                image = tracking
                if self.moved and self.remaining_lost:
                    self.remaining_lost -= 1
                    image = lost
                return picamera2_manager.CameraFrame(image, {"SensorTimestamp": self.timestamp}, 20)

        class OperatorInput:
            def isatty(self):
                return True

            def __iter__(self):
                deadline = monotonic() + .5
                while monotonic() < deadline:
                    if any(row.get("pwm_capable") and any(row.get("target_pwm", ())) for row in reports):
                        yield "ARM PWM LIFTED\n"
                        break
                    sleep(.01)
                while monotonic() < deadline + .8:
                    sleep(.01)

        with (patch.object(cli, "NativeUsbTransport", return_value=peer),
              patch.object(picamera2_manager, "Picamera2Manager", FakeCamera),
              patch.object(cli, "emit", reports.append),
              patch.object(sys, "stdin", OperatorInput())):
            result = cli.main(["--camera-height", "200mm", "--mode", cli.LIFTED, "--seconds", "1.3", "--no-web"])
        self.assertEqual(result, 0)
        names = [frame.name for frame in peer.commands]
        self.assertEqual(names.count("ARM_PWM"), 1)
        self.assertNotIn("SET_WHEEL_SPEED", names)
        motion = names.index("SET_WHEEL_PWM")
        stop = names.index("STOP", motion)
        self.assertNotIn("SET_WHEEL_PWM", names[stop:])
        self.assertEqual(peer.pwm, (0, 0))
        lost_index = next(i for i, report in enumerate(reports) if report.get("vision_state") == "LOST")
        self.assertTrue(any(report.get("vision_state") == "TRACKING"
                            and report.get("safety_state") == "LOCKED" for report in reports[lost_index:]))

    def test_field_ends_on_first_stop_and_reports_zero_pwm(self):
        from path_simulate import demo_frame

        reports = []
        peer = cli.MotionMock(monotonic, bench=False, calibrated=False, pwm_field=True)
        tracking, lost = demo_frame(0), demo_frame(29)

        class FakeCamera:
            def __init__(self, *_args, **_kwargs):
                self.timestamp = 0

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def capture(self):
                sleep(.02)
                self.timestamp += 1
                return picamera2_manager.CameraFrame(lost if any(peer.pwm) else tracking,
                                                     {"SensorTimestamp": self.timestamp}, 20)

        class OperatorInput:
            def isatty(self):
                return True

            def __iter__(self):
                deadline = monotonic() + .8
                while monotonic() < deadline:
                    if any(r.get("pwm_field") and any(r.get("target_pwm", ())) for r in reports):
                        yield "ARM PWM FIELD\n"
                        break
                    sleep(.01)
                while monotonic() < deadline:
                    sleep(.01)

        with (patch.object(cli, "NativeUsbTransport", return_value=peer),
              patch.object(picamera2_manager, "Picamera2Manager", FakeCamera),
              patch.object(cli, "emit", reports.append), patch.object(sys, "stdin", OperatorInput())):
            started = monotonic()
            result = cli.main(["--camera-height", "200mm", "--mode", cli.FIELD, "--seconds", "4", "--no-web"])
        self.assertEqual(result, 1)
        self.assertLess(monotonic() - started, 2)
        summary = next(r for r in reports if r.get("event") == "field_run_stopped")
        self.assertEqual(summary["reason"], "line_lost")
        self.assertTrue(summary["stop_done"])
        self.assertTrue(summary["pwm_zero_confirmed"])
        self.assertEqual(summary["applied_pwm"], [0, 0])
        self.assertEqual(summary["stop_frame"]["vision_state"], "LOST")
        commands = [frame.name for frame in peer.commands]
        self.assertIn("SET_WHEEL_PWM", commands)
        stop_index = commands.index("STOP", commands.index("SET_WHEEL_PWM"))
        self.assertNotIn("SET_WHEEL_PWM", commands[stop_index:])
