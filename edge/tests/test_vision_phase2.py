import http.client
import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

from pbl6_edge.vision.config import Calibration, THRESHOLD_MODES, VisionConfig, load_config
from pbl6_edge.vision.models import CenterSource, ScanlineResult, ScanlineState, TrackingState


@unittest.skipUnless(cv2 is not None, "Phase 2 tests require OpenCV and NumPy")
class VisionTests(unittest.TestCase):
    def setUp(self):
        from pbl6_edge.vision.pipeline import VisionPipeline

        self.pipeline_class = VisionPipeline
        self.size = (320, 240)
        self.settings = VisionConfig()

    def pipeline(self, size=None, settings=None, calibrated=False):
        width, height = size or self.size
        calibration = Calibration(
            (width, height), camera_height_mm=150, geometry_verified=calibrated,
            expected_width_px=((0.0, 0.24 * width), (1.0, 0.24 * width)),
            pixel_to_mm=0.4 if calibrated else None,
        )
        return self.pipeline_class(settings or self.settings, calibration)

    @staticmethod
    def scene(size, center, background=220):
        width, height = size
        image = np.full((height, width, 3), background, np.uint8)
        half = round(width * 0.12)
        for row in range(height):
            x = round(center(row / (height - 1)))
            image[row, max(0, x - half):max(0, x + half + 1)] = 32
        return image

    def test_straight_offset_sign_and_accuracy_at_two_resolutions(self):
        for width, height in ((320, 240), (640, 480)):
            for fraction in (0.50, 0.27, 0.73):
                for mode in THRESHOLD_MODES:
                    with self.subTest(size=(width, height), offset=fraction, mode=mode):
                        center = width * fraction
                        pipeline = self.pipeline((width, height), replace(self.settings, threshold_mode=mode))
                        result, debug = pipeline.process(self.scene((width, height), lambda _: center))
                        self.assertEqual(result.tracking_state, TrackingState.TRACKING)
                        self.assertAlmostEqual(result.center_x, center, delta=2)
                        self.assertEqual(round(result.offset_normalized, 1), round(2 * (fraction - 0.5), 1))
                        self.assertEqual(result.total_scanlines, 9)
                        self.assertEqual(debug.binary_raw.shape, (height, width))
                        self.assertEqual(debug.binary_clean.shape, (height, width))
                        self.assertIsNone(result.offset_mm)

    def test_curves_in_both_directions(self):
        for direction in (-1, 1):
            width, height = self.size
            def center(fraction):
                return width * (0.50 + direction * 0.30 * (1 - fraction) ** 2)

            result, _ = self.pipeline().process(self.scene(self.size, center))
            self.assertEqual(result.tracking_state, TrackingState.TRACKING)
            self.assertAlmostEqual(result.center_x, center(result.evaluation_y / (height - 1)), delta=2)
            self.assertGreater(direction * (result.scanline_results[-1].center_x
                                            - result.scanline_results[0].center_x), 20)

    def test_reflection_gap_and_shadow(self):
        image = self.scene(self.size, lambda _: 153)
        image[:, 150:158] = 235
        image[129:, :105] = 160
        pipeline = self.pipeline(settings=replace(self.settings, threshold_mode="fixed"))
        result, _ = pipeline.process(image)
        self.assertEqual(result.tracking_state, TrackingState.TRACKING)
        self.assertAlmostEqual(result.center_x, 153, delta=2)

    def test_horizontal_marker_is_not_a_center(self):
        image = self.scene(self.size, lambda _: 148)
        image[168:218, 17:299] = 32
        for mode in THRESHOLD_MODES:
            result, _ = self.pipeline(settings=replace(self.settings, threshold_mode=mode)).process(image)
            self.assertTrue(result.wide_region_detected, mode)
            self.assertAlmostEqual(result.center_x, 148, delta=3)
            for line in result.scanline_results:
                if 172 <= line.y <= 211:
                    self.assertEqual(line.state, ScanlineState.WIDE_REGION, mode)
                    self.assertIsNone(line.center_x)

    def test_otsu_keeps_interior_line_separate_from_gray_border(self):
        from pbl6_edge.vision.scanline import extract

        mask = np.zeros((3, 320), dtype=np.uint8)
        mask[:, 44:124] = 255
        gray = np.full_like(mask, 210)
        gray[:, :36] = 110
        gray[:, 39:126] = 35
        line = extract(1, mask, gray, 66, 85, None, 66, True, self.settings)
        self.assertEqual(line.state, ScanlineState.NORMAL_LINE)
        self.assertEqual((line.left_edge, line.right_edge), (44, 123))

        # A continuous wide gray stripe still blocks an interior mask run.
        gray[:, :126] = 35
        marker = extract(1, mask, gray, 66, 85, None, 66, True, self.settings)
        self.assertEqual(marker.state, ScanlineState.WIDE_REGION)
        self.assertIsNone(marker.center_x)

        # A binary strip reaching the border cannot use the interior-run rule.
        mask[:, :44] = 255
        gray[:, 36:39] = 210
        clipped = extract(1, mask, gray, 66, 85, None, 66, True, self.settings)
        self.assertEqual(clipped.state, ScanlineState.WIDE_REGION)

    def test_wide_foreground_white_black_and_missing_line(self):
        wide = np.full((240, 320, 3), 240, np.uint8)
        wide[:, 10:300] = 20
        for image in (wide, np.full_like(wide, 255), np.zeros_like(wide)):
            for mode in THRESHOLD_MODES:
                result, _ = self.pipeline(settings=replace(self.settings, threshold_mode=mode)).process(image)
                self.assertEqual(result.tracking_state, TrackingState.LOST, mode)
                self.assertFalse(result.line_valid)
                self.assertIsNone(result.offset_px)
                self.assertIsNone(result.filtered_offset_px)

    def test_partial_line_reports_only_observed_edge(self):
        image = self.scene(self.size, lambda _: 10)
        result, _ = self.pipeline(calibrated=True).process(image)
        self.assertEqual(result.tracking_state, TrackingState.DEGRADED)
        self.assertTrue(result.line_valid)
        self.assertAlmostEqual(result.center_x, 10, delta=2)
        self.assertTrue(all(r.state == ScanlineState.PARTIAL_LINE for r in result.scanline_results))
        self.assertTrue(all(r.left_edge is None and r.right_edge is not None and r.width_px is None
                            for r in result.scanline_results))
        self.assertAlmostEqual(result.offset_mm, result.offset_px * 0.4)
        uncalibrated, _ = self.pipeline().process(image)
        self.assertEqual(uncalibrated.tracking_state, TrackingState.LOST)

    def test_ambiguous_candidates_are_not_reported_as_line(self):
        image = self.scene(self.size, lambda _: 99)
        image[:, 183:260] = 32
        result, _ = self.pipeline().process(image)
        self.assertEqual(result.tracking_state, TrackingState.LOST)
        self.assertTrue(all(row.state == ScanlineState.AMBIGUOUS for row in result.scanline_results))

    def test_ema_recovery_gap_stale_and_invalid_frame(self):
        pipeline = self.pipeline()
        first, _ = pipeline.process(self.scene(self.size, lambda _: 160), 1.0)
        second, _ = pipeline.process(self.scene(self.size, lambda _: 180), 1.03)
        self.assertAlmostEqual(second.filtered_offset_px, first.offset_px + 0.55 * (second.offset_px - first.offset_px))
        stale, _ = pipeline.process(self.scene(self.size, lambda _: 180), 1.03)
        self.assertEqual(stale.reason, "stale_frame")
        self.assertIsNone(stale.filtered_offset_px)
        after_loss, _ = pipeline.process(self.scene(self.size, lambda _: 180), 1.06)
        self.assertEqual(after_loss.filtered_offset_px, after_loss.offset_px)
        after_gap, _ = pipeline.process(self.scene(self.size, lambda _: 150), 2.0)
        self.assertEqual(after_gap.filtered_offset_px, after_gap.offset_px)
        invalid, debug = pipeline.process(np.zeros((12, 12), np.uint8), 2.03)
        self.assertIsNone(debug)
        self.assertEqual(invalid.tracking_state, TrackingState.LOST)
        self.assertEqual(invalid.reason, "invalid_frame")
        self.assertIsNone(invalid.offset_px)
        self.assertEqual(invalid.frame_id, 6)
        self.assertEqual(json.loads(invalid.to_json())["offset_mm"], None)

    def test_camera_timeout_produces_fault_and_cleans_up(self):
        from pbl6_edge.camera.picamera2_manager import CameraError

        root = Path(__file__).resolve().parents[2]
        with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
            import line_test

        class TimedOutCamera:
            model = "mock-camera"
            lens_position = 7.547
            closed = False

            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def capture(self):
                raise CameraError("Frame capture failed: TimeoutError")

            def __exit__(self, *args):
                type(self).closed = True

        args = line_test.arguments(["--no-web", "--benchmark", "0.1"], None)
        with patch.object(line_test, "WARMUP_SECONDS", 0), self.assertLogs(line_test.LOG, "INFO") as logs:
            exit_code = line_test.run(args, self.settings, Calibration(self.size), TimedOutCamera)
        self.assertTrue(TimedOutCamera.closed)
        self.assertEqual(exit_code, 1)
        self.assertTrue(any("state=CAMERA_FAULT" in line for line in logs.output))
        validation = next(line for line in logs.output if "event=phase2_validation" in line)
        self.assertEqual(json.loads(validation.split("result=", 1)[1])["capture_errors"], 1)
        self.assertEqual(json.loads(self.pipeline().fault("timeout").to_json())["line_valid"], False)

    def test_center_provenance_uses_only_normal_bracketing_rows(self):
        pipeline = self.pipeline(calibrated=True)
        rows = (
            ScanlineResult(220, ScanlineState.NORMAL_LINE, center_x=140.0),
            ScanlineResult(199, ScanlineState.WIDE_REGION, wide_region_detected=True),
            ScanlineResult(178, ScanlineState.AMBIGUOUS),
            ScanlineResult(157, ScanlineState.PARTIAL_LINE, right_edge=60, center_x=23.0),
            ScanlineResult(136, ScanlineState.NORMAL_LINE, center_x=160.0),
            ScanlineResult(115, ScanlineState.NORMAL_LINE, center_x=162.0),
        )
        with patch.object(pipeline.tracker, "scan", return_value=rows):
            result, _ = pipeline.process(self.scene(self.size, lambda _: 150))
        payload = json.loads(result.to_json())
        self.assertEqual(payload["center_source"], "INTERPOLATED_NORMAL")
        self.assertEqual(payload["interpolation_source_rows"], [136, 220])
        self.assertEqual(payload["nearest_valid_row"], 220)
        self.assertAlmostEqual(payload["center_x"], 144.5238095)
        self.assertEqual(result.tracking_state, TrackingState.DEGRADED)
        self.assertEqual((payload["normal_scanline_count"], payload["wide_region_count"],
                          payload["ambiguous_count"]), (3, 1, 1))

    def test_nearest_normal_stays_degraded_and_loss_drops_provenance(self):
        pipeline = self.pipeline()
        rows = tuple(ScanlineResult(y, ScanlineState.NORMAL_LINE, center_x=145.0,
                                    width_px=76, quality=1.0) for y in (178, 157, 136, 115, 94))
        with patch.object(pipeline.tracker, "scan", return_value=rows):
            result, _ = pipeline.process(self.scene(self.size, lambda _: 145))
        self.assertEqual(result.tracking_state, TrackingState.DEGRADED)
        self.assertEqual(result.center_source, CenterSource.NEAREST_NORMAL)
        self.assertEqual(result.nearest_valid_row, 178)
        self.assertEqual(result.interpolation_source_rows, ())
        lost, _ = pipeline.process(None)
        self.assertIsNone(lost.center_source)
        self.assertIsNone(lost.nearest_valid_row)
        self.assertIsNone(lost.filtered_offset_px)


class ValidationTests(unittest.TestCase):
    def test_snapshot_requires_a_fresh_preview_frame_and_is_opt_in(self):
        root = Path(__file__).resolve().parents[2]
        with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
            import camera_debug

        preview = camera_debug.Preview(state="starting", snapshot_available=False)
        with camera_debug.serve("127.0.0.1", 0, preview, snapshot_encoder=lambda image: image) as port:
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                client.request("GET", "/snapshot.png")
                with client.getresponse() as response:
                    self.assertEqual(response.status, 503)
                    response.read()
                preview.update({"state": "streaming"}, b"jpeg", snapshot=(27, b"raw"))
                self.assertTrue(preview.status()["snapshot_available"])
                client.request("GET", "/snapshot.png")
                with client.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("Content-Type"), "image/png")
                    self.assertEqual(response.getheader("X-Frame-Id"), "27")
                    self.assertEqual(response.read(), b"raw")
                preview.update({"state": "streaming"}, clear_image=True)
                self.assertFalse(preview.status()["snapshot_available"])
                client.request("GET", "/snapshot.png")
                with client.getresponse() as response:
                    self.assertEqual(response.status, 503)
                    response.read()
            finally:
                client.close()

    def test_offline_rates_distinguish_no_negatives_from_zero_errors(self):
        root = Path(__file__).resolve().parents[2]
        with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
            import line_analyze

        marker = {"line_present": True, "marker_used_as_line": False,
                  "line_valid": True, "tracking_state": "DEGRADED"}
        alone = line_analyze.summarize_outcomes([marker])
        self.assertIsNone(alone["false_tracking_rate"])
        self.assertEqual(alone["marker_confusion_rate"], 0.0)
        records = [
            marker, {**marker, "marker_used_as_line": True},
            {"line_present": False, "marker_used_as_line": None,
             "line_valid": True, "tracking_state": "TRACKING"},
            {"line_present": False, "marker_used_as_line": None,
             "line_valid": False, "tracking_state": "LOST"},
        ]
        summary = line_analyze.summarize_outcomes(records)
        self.assertEqual(summary["false_tracking_rate"], 0.5)
        self.assertEqual(summary["marker_confusion_rate"], 0.5)

    def test_telemetry_windows_are_bounded_and_report_new_samples(self):
        from types import SimpleNamespace
        from pbl6_edge.vision.metrics import ValidationWindow

        telemetry = ValidationWindow(0.0)
        result = SimpleNamespace(processing_ms=9.5, tracking_state=TrackingState.DEGRADED,
                                 confidence=0.8, valid_scanlines=4, total_scanlines=9, frame_id=1)
        for _ in range(600):
            telemetry.record_frame(result)
        self.assertLessEqual(len(telemetry.processing), 512)
        self.assertIsNone(telemetry.sample(4.9, result, "streaming"))
        sample = telemetry.sample(5.0, result, "streaming")
        self.assertEqual(sample["frames"], 600)
        self.assertEqual(sample["processing_p95_ms"], 9.5)
        self.assertEqual(sample["camera_state"], "streaming")
        self.assertEqual(len(telemetry.processing), 0)
        telemetry.record_frame(result)
        self.assertEqual(telemetry.sample(10.0, result, "streaming")["window_frames"], 1)

    def test_stalled_http_status_clears_old_result_and_jpeg(self):
        root = Path(__file__).resolve().parents[2]
        with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
            import camera_debug

        preview = camera_debug.Preview(state="starting")
        with patch.object(camera_debug, "monotonic", return_value=10.0):
            preview.update({"state": "streaming", "vision": {"center_x": 7},
                            "preview_frame_id": 1, "frame_available": True}, b"jpeg")
        with patch.object(camera_debug, "monotonic", return_value=12.1):
            with camera_debug.serve("127.0.0.1", 0, preview) as port:
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    client.request("GET", "/status.json")
                    with client.getresponse() as response:
                        payload = json.load(response)
                    self.assertEqual(payload["state"], "stalled")
                    self.assertIsNone(payload["vision"])
                    self.assertIsNone(payload["preview_frame_id"])
                    self.assertFalse(payload["frame_available"])
                    self.assertEqual(preview.next_image(0), (1, None))
                finally:
                    client.close()


class ConfigTests(unittest.TestCase):
    def test_config_keeps_mounts_and_resolution_separate(self):
        config = Path(__file__).resolve().parents[1] / "config/vision_phase2.json"
        settings, first = load_config(config, (320, 240), "phase1-150mm")
        _, second = load_config(config, (640, 480), "phase1-200mm")
        self.assertEqual(settings.threshold_mode, "otsu")
        self.assertEqual(first.lens_position, 7.547)
        self.assertEqual(second.lens_position, 4.549)
        self.assertNotEqual(first.expected_width_px, second.expected_width_px)
        self.assertIsNone(second.pixel_to_mm)
        with self.assertRaises(ValueError):
            load_config(config, (320, 240))
