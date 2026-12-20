"""Offline unit, integration, and original-PNG regression tests."""

from dataclasses import replace
import json
from math import isfinite
from pathlib import Path
import unittest

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
else:
    from pbl6_edge.communication.serial_service import SerialState
    from pbl6_edge.control.autonomous import AutonomousController
    from pbl6_edge.control.lookahead import LookaheadConfig, select_lookahead
    from pbl6_edge.control.path_geometry import GeometryConfig, PathEstimator, PathState
    from pbl6_edge.control.path_geometry.coordinates import CoordinateSpace, CoordinateTransform
    from pbl6_edge.control.path_tracking import load_tracking
    from pbl6_edge.control.pure_pursuit import CommandState, pursuit_curvature
    from pbl6_edge.vision.config import load_config
    from pbl6_edge.vision.models import ScanlineState, TrackingState
    from pbl6_edge.vision.pipeline import VisionPipeline
    from pbl6_edge.vision.scanline import pivot_recovery_direction


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "edge/tests/fixtures"
CONFIG = ROOT / "edge/config/phase3_path_tracking.json"
SIZE = (320, 240)


@unittest.skipUnless(cv2 is not None, "Phase 3 requires OpenCV and NumPy")
class PathTrackingTests(unittest.TestCase):
    def setUp(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-200mm")
        self.pipeline = VisionPipeline(settings, calibration)

    def test_field_oblique_line_width_recovers_observed_edges_and_preserves_marker(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        directory = FIXTURES / "field-regression"
        image = cv2.imread(str(directory / "field-stop-407.png"))
        baseline, _ = VisionPipeline(settings, calibration).process(image, 1.0)
        corrected, _ = VisionPipeline(settings, calibration, orientation_width=True).process(image, 1.0)
        self.assertEqual(baseline.normal_scanline_count, 3)
        self.assertEqual(corrected.normal_scanline_count, 5)
        self.assertEqual(corrected.tracking_state, TrackingState.TRACKING)
        for row in corrected.scanline_results:
            if row.state == ScanlineState.NORMAL_LINE:
                self.assertIsNotNone(row.left_edge)
                self.assertIsNotNone(row.right_edge)
                self.assertAlmostEqual(row.center_x, (row.left_edge + row.right_edge) / 2)
        tracker = load_tracking(CONFIG, "ground-230mm", normal_refit=True, field_cornering=True)
        path = tracker.update(corrected, 1.02)
        self.assertTrue(path.command.valid)
        marker = cv2.imread(str(directory / "field-marker-double-230mm.png"))
        baseline, _ = VisionPipeline(settings, calibration).process(marker, 1.0)
        corrected, _ = VisionPipeline(settings, calibration, orientation_width=True).process(marker, 1.0)
        self.assertEqual(baseline.scanline_results, corrected.scanline_results)

    def test_field_oblique_width_bootstraps_from_two_normal_rows_without_clipped_edges(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        image = cv2.imread(str(FIXTURES / "field-regression" / "field-stop-245.png"))
        baseline, _ = VisionPipeline(settings, calibration).process(image, 1.0)
        corrected, _ = VisionPipeline(settings, calibration, orientation_width=True).process(image, 1.0)
        self.assertEqual(baseline.normal_scanline_count, 2)
        self.assertEqual(corrected.normal_scanline_count, 4)
        rows = {row.y: row for row in corrected.scanline_results}
        self.assertEqual((rows[178].state, rows[178].width_px), (ScanlineState.NORMAL_LINE, 109))
        self.assertEqual((rows[157].state, rows[157].width_px), (ScanlineState.NORMAL_LINE, 119))
        self.assertEqual(rows[136].state, ScanlineState.WIDE_REGION)
        self.assertIsNone(rows[136].center_x)
        tracker = load_tracking(CONFIG, "ground-230mm", normal_refit=True, field_cornering=True)
        path = tracker.update(corrected, 1.02)
        self.assertTrue(path.command.valid)
        self.assertGreaterEqual(path.lookahead_debug.target_confidence, .65)
        self.assertTrue(set(path.lookahead_debug.target_support_rows) <= {220, 199, 178, 157})

    def test_field_three_near_rows_require_strong_current_curve_evidence(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        directory = FIXTURES / "field-regression"
        tracking_image = cv2.imread(str(directory / "field-stop-407.png"))
        curve_image = cv2.imread(str(directory / "field-stop-335.png"))
        for variant in ("observed", "low_quality", "straight_heading", "missing_support", "low_confidence"):
            with self.subTest(variant=variant):
                pipeline = VisionPipeline(settings, calibration, orientation_width=True)
                tracker = load_tracking(CONFIG, "ground-230mm", normal_refit=True, field_cornering=True)
                controller = AutonomousController(.12, min_confidence=.4, field=True, field_degraded_grace=True)
                for index in range(3):
                    stamp = 1 + index / 30
                    vision, _ = pipeline.process(tracking_image, stamp)
                    path = tracker.update(vision, stamp + .02)
                    self.assertEqual(controller.plan(vision, path, stamp + .02, SerialState.ARMED).state, "FOLLOW_LINE")
                vision, _ = pipeline.process(curve_image, 1.1)
                path = tracker.update(vision, 1.12)
                self.assertEqual(vision.normal_scanline_count, 3)
                if variant == "low_quality":
                    points = tuple(replace(point, quality=.5) for point in path.geometry.centerline_points)
                    path = replace(path, geometry=replace(path.geometry, centerline_points=points))
                elif variant == "straight_heading":
                    path = replace(path, geometry=replace(path.geometry, heading_error_rad=0.0))
                elif variant == "missing_support":
                    path = replace(path, lookahead_debug=replace(path.lookahead_debug, target_support_rows=(199, 115)))
                elif variant == "low_confidence":
                    path = replace(path, lookahead_debug=replace(path.lookahead_debug, target_confidence=.59))
                decision = controller.plan(vision, path, 1.12, SerialState.ARMED)
                if variant == "observed":
                    self.assertEqual(decision.state, "DEGRADED")
                    self.assertNotEqual(decision.target_pwm, (0, 0))
                    self.assertAlmostEqual(decision.motion_valid_until, 1.17)
                else:
                    self.assertEqual(decision.stop_reason, "field_degraded_support")

    def test_field_pivot_recovers_visible_line_and_stops_when_evidence_disappears(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        directory = FIXTURES / "field-regression"
        tracking_image = cv2.imread(str(directory / "field-stop-407.png"))
        lost_image = cv2.imread(str(directory / "field-stop-395.png"))
        before_loss = cv2.imread(str(directory / "field-before-stop-395.png"))
        for image, direction in ((before_loss, 1), (lost_image, 1), (cv2.flip(lost_image, 1), -1)):
            vision, debug = VisionPipeline(settings, calibration, orientation_width=True).process(image, 1.)
            self.assertEqual(pivot_recovery_direction(vision.scanline_results, debug.binary_clean, 66,
                                                      vision.reference_center_x), direction)
        marker = cv2.imread(str(directory / "field-marker-double-230mm.png"))
        vision, debug = VisionPipeline(settings, calibration, orientation_width=True).process(marker, 1.)
        self.assertIsNone(pivot_recovery_direction(vision.scanline_results, debug.binary_clean, 66,
                                                   vision.reference_center_x))
        for recovered in (True, False):
            pipeline = VisionPipeline(settings, calibration, orientation_width=True)
            tracker = load_tracking(CONFIG, "ground-230mm", normal_refit=True, field_cornering=True)
            planner = AutonomousController(.12, min_confidence=.4, field=True, field_degraded_grace=True,
                                           field_pivot_recovery=True)
            sequence = [tracking_image] * 3 + [lost_image] * 2 + [tracking_image] * 3
            for index, image in enumerate(sequence):
                stamp = 1 + index / 30
                vision, debug = pipeline.process(image, stamp)
                path = tracker.update(vision, stamp + .02)
                direction = pivot_recovery_direction(vision.scanline_results, debug.binary_clean, 66,
                                                     vision.reference_center_x)
                if index == 4 and not recovered:
                    direction = None
                decision = planner.plan(vision, path, stamp + .02, SerialState.ARMED, recovery_direction=direction)
                if index == 3:
                    self.assertEqual(decision.target_pwm, (-180, 180))
                elif index == 4 and not recovered:
                    self.assertEqual(decision.stop_reason, "pivot_evidence_lost")
                elif index >= 5 and not recovered:
                    self.assertEqual(decision.target_pwm, (0, 0))
                elif index >= 5:
                    self.assertEqual(decision.state, "FOLLOW_LINE")
                    self.assertEqual(decision.motion_valid_until is None, index == 7)

    def test_field_pivot_starts_before_stop_for_two_observed_rows_on_curve(self):
        settings, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        directory = FIXTURES / "field-regression"
        tracking_image = cv2.imread(str(directory / "field-stop-407.png"))
        degraded_image = cv2.imread(str(directory / "field-pivot-stop-332.png"))
        for opt_in in (False, True):
            pipeline = VisionPipeline(settings, calibration, orientation_width=True)
            tracker = load_tracking(CONFIG, "ground-230mm", normal_refit=True, field_cornering=True)
            planner = AutonomousController(.12, min_confidence=.4, field=True, field_degraded_grace=True,
                                           field_pivot_recovery=opt_in)
            for index, image in enumerate([tracking_image] * 3 + [degraded_image]):
                stamp = 1 + index / 30
                vision, debug = pipeline.process(image, stamp)
                path = tracker.update(vision, stamp + .02)
                direction = pivot_recovery_direction(vision.scanline_results, debug.binary_clean, 66,
                                                     vision.reference_center_x,
                                                     degraded=vision.tracking_state == TrackingState.DEGRADED)
                decision = planner.plan(vision, path, stamp + .02, SerialState.ARMED, recovery_direction=direction)
            self.assertEqual(vision.normal_scanline_count, 2)
            self.assertEqual(direction, 1)
            self.assertEqual(decision.target_pwm, (-180, 180) if opt_in else (0, 0))
            self.assertEqual(decision.stop_reason, None if opt_in else "field_degraded_support")

    def vision(self, center=lambda s: 160, bars=()):
        image = np.full((240, 320, 3), 225, dtype=np.uint8)
        for y in range(240):
            x = round(center((239 - y) / 239))
            image[y, max(0, x - 37):min(320, x + 38)] = 30
        for low, high in bars:
            image[low:high + 1, 53:267] = 30
        return self.pipeline.process(image, 1.0)[0]

    def virtual_tracker(self):
        return load_tracking(FIXTURES / "phase3_virtual_ground.json", "virtual-fixed")

    def check_zero(self, motion):
        self.assertFalse(motion.valid)
        self.assertEqual(motion.command_state, CommandState.STOP)
        self.assertEqual((motion.target_linear_velocity, motion.target_angular_velocity,
                          motion.target_left_wheel_velocity, motion.target_right_wheel_velocity), (0,) * 4)

    def test_image_straight_left_center_right(self):
        for x in (120, 160, 200):
            self.pipeline.last_timestamp = None
            self.pipeline.reset_tracking()
            tracker = load_tracking(CONFIG, "image-fixed")
            vision = self.vision(lambda _: x)
            result = tracker.update(vision, now=1)
            self.assertAlmostEqual(result.geometry.lateral_error_px, x - 160, delta=1)
            self.assertAlmostEqual(result.geometry.heading_error_rad, 0, delta=1e-6)
            self.assertIsNotNone(result.lookahead)
            self.assertEqual(result.lookahead.coordinate_space, CoordinateSpace.IMAGE_SPACE)
            self.check_zero(result.command)

    def test_quadratic_curves_and_cubic_s_curve(self):
        for direction in (-1, 1):
            with self.subTest(direction=direction):
                self.pipeline.last_timestamp = None
                self.pipeline.reset_tracking()
                vision = self.vision(lambda s: 160 + direction * 92 * s**2)
                path = PathEstimator(GeometryConfig(fit_error_px=2)).estimate(vision)
                self.assertEqual(len(path.polynomial_coefficients), 3)
                self.assertGreater(-direction * path.curvature_estimate, 0)
        vision = self.vision_from_points(lambda s: 160 + 4 * ((s - 120) / 50)**3)
        path = PathEstimator(GeometryConfig(fit_error_px=1)).estimate(vision)
        self.assertEqual(len(path.polynomial_coefficients), 4)
        self.assertTrue(isfinite(path.curvature_estimate))

    def vision_from_points(self, center):
        self.pipeline.last_timestamp = None
        self.pipeline.reset_tracking()
        vision = self.vision()
        rows = tuple(replace(r, center_x=center(239 - r.y)) for r in vision.scanline_results)
        return replace(vision, scanline_results=rows)

    def test_markers_and_ambiguous_rows_excluded_even_with_centers(self):
        for bands in (((120, 149),), ((78, 106), (157, 182)),
                      ((48, 75), (109, 138), (169, 194))):
            with self.subTest(bands=bands):
                self.pipeline.last_timestamp = None
                self.pipeline.reset_tracking()
                vision = self.vision(bars=bands)
                rows = tuple(replace(r, center_x=100)
                             if r.state == ScanlineState.WIDE_REGION else r for r in vision.scanline_results)
                rows = (*rows[:-1], replace(rows[-1], state=ScanlineState.AMBIGUOUS, center_x=240))
                result = PathEstimator().estimate(replace(vision, scanline_results=rows))
                self.assertGreater(len(result.centerline_points), 0)
                self.assertTrue(all(p.row != rows[-1].y and
                                    all(not low <= p.row <= high for low, high in bands)
                                    for p in result.centerline_points))

    def test_partial_rows_use_quality_and_cannot_supply_curvature_alone(self):
        vision = self.vision()
        first, second, third = vision.scanline_results[:3]
        rows = (first, replace(second, state=ScanlineState.PARTIAL_LINE, quality=0.70),
                replace(third, state=ScanlineState.PARTIAL_LINE, quality=0.40))
        path = PathEstimator().estimate(replace(vision, scanline_results=rows))
        self.assertEqual(path.valid_point_count, 2)
        self.assertEqual(path.path_state, PathState.DEGRADED)
        self.assertIsNone(path.curvature_estimate)

    def test_ground_refit_uses_only_contiguous_normal_rows_on_consecutive_frames(self):
        vision = self.vision(lambda forward: 160 + 55 * forward**2)
        self.assertEqual(vision.tracking_state, TrackingState.TRACKING)
        rows = list(vision.scanline_results)
        partial = rows[6].y
        rows[6] = replace(rows[6], state=ScanlineState.PARTIAL_LINE, quality=0.8)
        vision = replace(vision, scanline_results=tuple(rows))
        normal = load_tracking(CONFIG, "ground-200mm", normal_refit=True)
        baseline = load_tracking(CONFIG, "ground-200mm")
        for frame in range(1, 4):
            stamp = 1 + frame / 30
            sample = replace(vision, frame_id=frame, timestamp_monotonic=stamp)
            self.assertEqual(baseline.update(sample, stamp).geometry.path_state, PathState.DEGRADED)
            result = normal.update(sample, stamp)
            self.assertEqual(result.geometry.path_state, PathState.TRACKING)
            self.assertTrue(result.geometry.normal_refit_used)
            self.assertEqual(result.geometry.partial_observation_rows, (partial,))
            self.assertTrue(result.command.valid)
            self.assertTrue(set(result.lookahead_debug.target_support_rows) <= {row.y for row in rows[:6]})
            self.assertTrue(all(not point.partial for point in result.geometry.centerline_points))

    def test_ground_refit_rejects_a_gap_near_reference_and_degraded_vision(self):
        vision = self.vision()
        rows = list(vision.scanline_results)
        rows[2] = replace(rows[2], state=ScanlineState.PARTIAL_LINE, quality=0.8)
        estimator = load_tracking(CONFIG, "ground-200mm", normal_refit=True).estimator
        geometry = estimator.estimate(replace(vision, scanline_results=tuple(rows)))
        self.assertEqual(geometry.path_state, PathState.DEGRADED)
        self.assertFalse(geometry.normal_refit_used)
        rows[2] = vision.scanline_results[2]
        rows[6] = replace(rows[6], state=ScanlineState.PARTIAL_LINE, quality=0.8)
        geometry = estimator.estimate(replace(vision, scanline_results=tuple(rows),
                                              tracking_state=TrackingState.DEGRADED))
        self.assertEqual(geometry.path_state, PathState.DEGRADED)
        self.assertFalse(geometry.normal_refit_used)

    def test_lookahead_adapts_and_rejects_gap_and_outside_observations(self):
        vision = self.vision()
        estimator = PathEstimator()
        path = estimator.estimate(vision)
        config = LookaheadConfig("adaptive", 70, 40, 110, 0.5, 0)
        point = select_lookahead(path, estimator.transform, vision, config, speed=200)
        self.assertAlmostEqual(point.distance, 110)
        self.assertEqual(point.image_xy, (160.0, 129.0))
        in_gap = replace(path, support_intervals=((20, 40), (120, 180)))
        self.assertIsNone(select_lookahead(in_gap, estimator.transform, vision, config, speed=200))
        outside = replace(path, polynomial_coefficients=(170.0,), support_intervals=((19, 190),))
        self.assertIsNone(select_lookahead(outside, estimator.transform, vision,
                                          LookaheadConfig("fixed", 195, 35, 200)))

    def test_calibration_gate_and_ground_round_trip(self):
        vision = self.vision()
        unverified = load_tracking(CONFIG, "ground-unverified").update(vision, 1)
        self.check_zero(unverified.command)
        self.assertEqual(unverified.command.stop_reason, "calibration_unavailable")
        transform = self.virtual_tracker().estimator.transform
        mapped = transform.to_path(160, 239, SIZE, 160)
        self.assertAlmostEqual(mapped[1], 0.15)
        np.testing.assert_allclose(transform.to_image(*mapped, SIZE, 160), (160, 239), atol=1e-10)
        disabled = CoordinateTransform(CoordinateSpace.GROUND_SPACE,
                                       replace(transform.ground, calibration_valid=False))
        self.assertFalse(disabled.available(SIZE))
        self.assertFalse(transform.available((640, 480)))

    def test_ground_230mm_projects_reference_and_measured_camera_origin(self):
        _, calibration = load_config(ROOT / "edge/config/vision_phase2.json", SIZE, "phase1-230mm")
        transform = load_tracking(CONFIG, "ground-230mm").estimator.transform
        self.assertEqual(calibration.camera_height_mm, 230)
        self.assertEqual(calibration.lens_position, 4.549)
        self.assertEqual(transform.ground.forward_offset_m, .21)
        np.testing.assert_allclose(transform.to_path(146, 122, SIZE, 160), (0, .21), atol=1e-6)
        reference = calibration.reference_center_fraction * SIZE[0]
        row = round(calibration.evaluation_row_fraction * (SIZE[1] - 1))
        self.assertAlmostEqual(transform.to_path(reference, row, SIZE, reference)[0], 0, places=6)

    def test_metric_pursuit_sign_limits_and_continuity(self):
        tracker = self.virtual_tracker()
        right = self.vision(lambda _: 198)
        previous = None
        for index in range(1, 40):
            timestamp = 1 + (index - 1) / 30
            vision = replace(right, frame_id=index, timestamp_monotonic=timestamp)
            output = tracker.update(vision, timestamp)
            motion = output.command
            self.assertTrue(motion.valid)
            self.assertLess(pursuit_curvature(output.lookahead), 0)
            self.assertGreater(motion.target_left_wheel_velocity, motion.target_right_wheel_velocity)
            self.assertAlmostEqual(motion.target_left_wheel_velocity - motion.target_right_wheel_velocity,
                                   -motion.target_angular_velocity * tracker.pursuit.wheelbase_m)
            self.assertLessEqual(motion.target_linear_velocity, tracker.pursuit.max_linear_mps)
            for field, limit in (("target_linear_velocity", tracker.pursuit.max_linear_accel),
                                 ("target_angular_velocity", tracker.pursuit.max_angular_accel),
                                 ("target_left_wheel_velocity", tracker.pursuit.max_wheel_accel),
                                 ("target_right_wheel_velocity", tracker.pursuit.max_wheel_accel)):
                old = getattr(previous, field) if previous else 0
                self.assertLessEqual(abs(getattr(motion, field) - old), limit / 30 + 1e-9)
            previous = motion
        self.assertLessEqual(abs(motion.target_angular_velocity), tracker.pursuit.max_angular_rps)
        self.assertLessEqual(max(motion.target_left_wheel_velocity, motion.target_right_wheel_velocity),
                             tracker.pursuit.max_wheel_mps)
        self.assertAlmostEqual(tracker.pursuit.wheel_angular_velocity(0.065), 2)
        direct = tracker.update(replace(vision, frame_id=40, timestamp_monotonic=2.3,
                                        tracking_state=TrackingState.DEGRADED, confidence=0.6), 2.3)
        self.assertEqual(direct.command.command_state, CommandState.REDUCED_SPEED)
        self.assertLess(direct.command.target_linear_velocity, motion.target_linear_velocity)

    def test_lost_fault_duplicate_delayed_invalid_timestamp_and_low_confidence_stop(self):
        vision = self.vision()
        for update, now, reason in (
            (None, 1.03, "missing_vision"),
            (replace(vision, frame_id=2, timestamp_monotonic=1.03, tracking_state=TrackingState.LOST),
             1.03, "line_lost"),
            (replace(vision, frame_id=2, timestamp_monotonic=1.03, tracking_state=TrackingState.CAMERA_FAULT),
             1.03, "camera_fault"),
            (vision, 1.03, "stale_frame"),
            (replace(vision, frame_id=2, timestamp_monotonic=1.03), 1.6, "stale_frame"),
            (replace(vision, frame_id=2, timestamp_monotonic=float("nan")), 1.03, "stale_frame"),
            (replace(vision, frame_id=2, timestamp_monotonic=None), 1.03, "stale_frame"),
            (replace(vision, frame_id=2, timestamp_monotonic=1.03, confidence=0.05),
             1.03, "insufficient_fit_confidence"),
        ):
            with self.subTest(reason=reason):
                tracker = self.virtual_tracker()
                self.assertTrue(tracker.update(vision, 1).command.valid)
                result = tracker.update(update, now)
                self.check_zero(result.command)
                self.assertEqual(result.command.stop_reason, reason)
                self.assertIsNone(result.lookahead)
                self.assertIsNone(tracker.previous)

    def test_real_regression_images_and_reproducibility(self):
        old = json.loads((FIXTURES / "vision_phase2_final_labels.json").read_text())
        captured = json.loads((FIXTURES / "vision_phase2_captured_200mm_followup_labels.json").read_text())
        files = sorted((FIXTURES / "phase3-regression").glob("*.png"))
        self.assertEqual(len(files), 3)
        expected_errors = {"54131": 15, "58277": 17.5, "320x240": 7}
        for sample in files:
            with self.subTest(sample=sample.name):
                self.pipeline.last_timestamp = None
                self.pipeline.reset_tracking()
                vision, _ = self.pipeline.process(cv2.imread(str(sample)), 1)
                label = (old if sample.name in old else captured)[sample.name]
                self.assertAlmostEqual(abs(vision.center_x - label["center_x"]),
                                       expected_errors[sample.stem.rsplit("-", 1)[1]], delta=0.5)
                result = load_tracking(CONFIG, "image-fixed").update(vision, 1)
                self.assertEqual(result, load_tracking(CONFIG, "image-fixed").update(vision, 1))
                if result.geometry.lateral_error_px is not None:
                    self.assertTrue(isfinite(result.geometry.lateral_error_px))
                else:
                    self.assertIsNone(result.geometry.curvature_estimate)
                for p in result.geometry.centerline_points:
                    self.assertTrue(all(not low <= p.row <= high for low, high in label.get("marker_bands_y", ())))
                self.check_zero(result.command)
