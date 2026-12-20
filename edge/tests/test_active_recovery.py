import unittest
from pathlib import Path
from types import SimpleNamespace as S

from pbl6_edge.control.active_recovery import ActiveRecovery, RecoveryConfig
from pbl6_edge.control.pure_pursuit import CommandState
from pbl6_edge.vision.models import TrackingState


class ActiveRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.policy = ActiveRecovery(RecoveryConfig())

    def observed(self, frame, heading=.7, state=TrackingState.TRACKING):
        stamp = frame / 30
        vision = S(frame_id=frame, timestamp_monotonic=stamp, tracking_state=state)
        path = S(command=S(valid=True, command_state=CommandState.FOLLOW, confidence=.85, target_curvature=4.),
                 geometry=S(heading_error_rad=heading, lateral_error_px=-10, curvature_estimate=4.),
                 lookahead_debug=S(target_confidence=.85),
                 lookahead=S(right=-.02, forward=.18))
        return vision, path

    def test_history_is_bounded_and_ignores_degraded_paths(self):
        for frame in range(1, 50):
            vision, path = self.observed(frame)
            self.policy.observe(vision, path, False, frame / 30)
        self.assertEqual(len(self.policy.history), 20)
        self.assertEqual(self.policy.direction(49 / 30), 1)
        vision, path = self.observed(50, heading=-.8, state=TrackingState.DEGRADED)
        self.policy.observe(vision, path, False, 50 / 30)
        self.assertEqual(self.policy.last.frame_id, 49)
        self.assertIsNone(self.policy.direction(3.))
        self.assertEqual(self.policy.vision_code(*self.observed(51, heading=-.8), False, expected_direction=1), (0, 0))

    def test_request_requires_active_trip_and_direction_and_rejects_marker(self):
        for frame in range(1, 6):
            vision, path = self.observed(frame)
            self.policy.observe(vision, path, False, frame / 30)
        vision, _ = self.observed(6, state=TrackingState.LOST)
        decision = S(stop_reason="line_lost")
        now = .21
        encoder = (now, {"left_valid": True, "right_valid": True})
        telemetry = (now, {"fault": "NONE", "armed": True, "state": "RUNNING"})
        self.assertEqual(self.policy.request_direction(vision, decision, False, now, encoder, telemetry), (1, None))
        self.assertIsNone(self.policy.request_direction(vision, decision, True, now, encoder, telemetry)[0])
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now + 2, encoder, telemetry)[0])
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now, None, telemetry)[0])
        telemetry[1]["armed"] = False
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now, encoder, telemetry)[0])

    def test_supported_degraded_curve_requests_before_short_lease(self):
        for frame in range(1, 11):
            vision, path = self.observed(frame)
            self.policy.observe(vision, path, False, frame / 30)
        vision, path = self.observed(11, heading=.85, state=TrackingState.DEGRADED)
        now = 11 / 30 + .02
        encoder = (now, {"left_valid": True, "right_valid": True})
        telemetry = (now, {"fault": "NONE", "armed": True, "state": "RUNNING"})
        decision = S(state="DEGRADED", stop_reason=None, target_pwm=(116, 227))
        self.assertEqual(self.policy.request_direction(vision, decision, False, now, encoder, telemetry, path=path), (1, None))
        path.geometry.heading_error_rad = -.85
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now, encoder, telemetry, path=path)[0])
        path.geometry.heading_error_rad = .85
        path.lookahead_debug.target_confidence = .4
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now, encoder, telemetry, path=path)[0])
        path.lookahead_debug.target_confidence = .85
        telemetry[1]["fault"] = "LEASE_EXPIRED"
        self.assertIsNone(self.policy.request_direction(vision, decision, False, now, encoder, telemetry, path=path)[0])

    def test_adaptive_handover_requires_current_tracking_approval(self):
        vision, path = self.observed(11, heading=.60)
        path.lookahead_debug.target_support_rows = (178, 199)
        decision = S(state="FOLLOW_LINE", target_pwm=(180, 240))
        self.assertEqual(self.policy.vision_code(vision, path, False), (1, 1))
        self.assertEqual(self.policy.vision_code(vision, path, False, tracking_decision=decision), (2, 1))
        decision.state = "DEGRADED"
        self.assertEqual(self.policy.vision_code(vision, path, False, tracking_decision=decision), (1, 1))
        decision.state = "FOLLOW_LINE"
        path.lookahead.right = .06
        self.assertEqual(self.policy.vision_code(vision, path, False, tracking_decision=decision), (1, 1))

    def test_marker_guard_on_actual_field_marker(self):
        import cv2
        from pbl6_edge.vision.config import load_config
        from pbl6_edge.vision.pipeline import VisionPipeline
        root = Path(__file__).resolve().parents[2]
        settings, calibration = load_config(root / "edge/config/vision_phase2.json", (320, 240), "phase1-230mm")
        directory = root / "edge/tests/fixtures/field-regression"
        for name, marker in (("field-marker-single-230mm.png", True), ("field-marker-double-230mm.png", True),
                             ("field-marker-triple-230mm.png", True), ("field-stop-395.png", False)):
            image = cv2.imread(str(directory / name))
            vision, debug = VisionPipeline(settings, calibration, orientation_width=True).process(image, 1.)
            self.assertEqual(self.policy.marker_suspected(debug.binary_clean, 66), marker)
            self.assertEqual(self.policy.marker_suspected(debug.binary_clean, 66, grayscale=debug.grayscale,
                                                          scanlines=vision.scanline_results), marker)
        self.assertTrue(self.policy.marker_suspected(None, 66))

    def test_shadow_on_continuous_curve_is_not_a_transverse_marker(self):
        import cv2
        from pbl6_edge.vision.config import load_config
        from pbl6_edge.vision.pipeline import VisionPipeline
        root = Path(__file__).resolve().parents[2]
        settings, calibration = load_config(root / "edge/config/vision_phase2.json", (320, 240), "phase1-230mm")
        pipeline = VisionPipeline(settings, calibration, orientation_width=True)
        for index in (232, 233, 234):
            image = cv2.imread(str(root / f"edge/tests/fixtures/field-regression/field-shadow-stop-{index}.png"))
            vision, debug = pipeline.process(image, index / 30)
            self.assertTrue(self.policy.marker_suspected(debug.binary_clean, 66))
            self.assertFalse(self.policy.marker_suspected(debug.binary_clean, 66, grayscale=debug.grayscale,
                                                           scanlines=vision.scanline_results))
            self.assertTrue(self.policy.marker_suspected(debug.binary_clean, 66, grayscale=debug.grayscale))

    def test_real_png_replay_detects_corner_loss_without_creating_motion(self):
        import cv2
        from pbl6_edge.vision.config import load_config
        from pbl6_edge.vision.pipeline import VisionPipeline
        from pbl6_edge.control.path_tracking import load_tracking
        from pbl6_edge.control.autonomous import AutonomousController
        from pbl6_edge.communication.serial_service import SerialState
        root = Path(__file__).resolve().parents[2]
        settings, calibration = load_config(root / "edge/config/vision_phase2.json", (320, 240), "phase1-230mm")
        pipeline = VisionPipeline(settings, calibration, orientation_width=True)
        tracker = load_tracking(root / "edge/config/phase3_path_tracking.json", "ground-230mm", field_cornering=True)
        planner = AutonomousController(.12, min_confidence=.4, field=True)
        directory = root / "edge/tests/fixtures/field-regression"
        for index, name in enumerate(["field-stop-407.png"] * 3 + ["field-stop-395.png"]):
            stamp = 1 + index / 30
            now = stamp + .02
            vision, debug = pipeline.process(cv2.imread(str(directory / name)), stamp)
            path = tracker.update(vision, now)
            marker = self.policy.marker_suspected(debug.binary_clean, 66, grayscale=debug.grayscale,
                                                  scanlines=vision.scanline_results)
            decision = planner.plan(vision, path, now, SerialState.ARMED)
            self.policy.observe(vision, path, marker, now)
        encoder = (now, {"left_valid": True, "right_valid": True})
        telemetry = (now, {"fault": "NONE", "armed": False, "state": "STOPPED"})
        self.assertEqual(decision.target_pwm, (0, 0))
        self.assertEqual(self.policy.request_direction(vision, decision, marker, now, encoder, telemetry, dry_run=True), (1, None))


if __name__ == "__main__":
    unittest.main()
