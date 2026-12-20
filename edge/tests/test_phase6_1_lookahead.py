from dataclasses import replace
from math import sqrt
from pathlib import Path
from types import SimpleNamespace
import unittest

import numpy as np
from numpy.polynomial import Polynomial

from pbl6_edge.control.lookahead import LookaheadConfig, choose_lookahead
from pbl6_edge.control.path_geometry import GeometryConfig, PathGeometry, PathState
from pbl6_edge.control.path_geometry.coordinates import CoordinateSpace, CoordinateTransform, GroundCalibration
from pbl6_edge.control.path_tracking import PathTracking, load_tracking
from pbl6_edge.control.pure_pursuit import PursuitConfig, pursuit_curvature
from pbl6_edge.vision.models import TrackingState


class AdaptiveLookaheadTests(unittest.TestCase):
    def setUp(self):
        self.transform = CoordinateTransform(CoordinateSpace.GROUND_SPACE, GroundCalibration(
            (320, 240), True, .2, 0, 0, 0, 0, 0,
            ((.001, 0, -.16), (0, -.001, .32), (0, 0, 1))))
        self.vision = SimpleNamespace(resolution=(320, 240), reference_center_x=160.0,
                                      timestamp_monotonic=1.0, frame_id=1,
                                      reason=None, tracking_state=TrackingState.TRACKING)
        self.config = LookaheadConfig("adaptive", .19, .15, .23, .15, .06,
                                      observation_aware=True, smoothing_alpha=.5)
        self.path = PathGeometry(1, 1.0, PathState.TRACKING, CoordinateSpace.GROUND_SPACE,
                                 polynomial_coefficients=(0.0,), geometry_confidence=.9,
                                 curvature_estimate=0.0, lookahead_available=True,
                                 support_intervals=((.16, .22),))

    def choose(self, path=None, speed=None, previous_distance=None):
        return choose_lookahead(path or self.path, self.transform, self.vision, self.config,
                                speed, previous_distance, curvature_limit=18.0)

    def test_fixed_misses_and_adaptive_clips_to_observation_without_extrapolation(self):
        path = replace(self.path, curvature_estimate=5.0, support_intervals=((.198, .215),))
        fixed, info = choose_lookahead(path, self.transform, self.vision, replace(self.config, mode="fixed"))
        self.assertIsNone(fixed)
        self.assertEqual(info.reject_reason, "OUTSIDE_OBSERVED_PATH")
        point, info = self.choose(path)
        self.assertAlmostEqual(info.desired_distance, .15)
        self.assertAlmostEqual(point.distance, .1982)
        self.assertIsNone(info.fixed_reference_xy)

    def test_gap_remains_disjoint_after_smoothing(self):
        path = replace(self.path, support_intervals=((.152, .18), (.208, .22)))
        point, info = self.choose(path, previous_distance=.23)
        self.assertEqual(len(info.observed_radius_intervals), 2)
        self.assertTrue(any(lo <= point.forward <= hi for lo, hi in path.support_intervals))
        self.assertAlmostEqual(point.distance, .2082)

    def test_touching_scanline_pairs_do_not_create_gaps_at_shared_row(self):
        path = replace(self.path, support_intervals=((.16, .19), (.19, .22)))
        point, info = self.choose(path)
        self.assertAlmostEqual(point.distance, .19)
        self.assertEqual(len(info.observed_radius_intervals), 1)

    def test_velocity_and_curvature_validation(self):
        self.assertAlmostEqual(self.choose(speed=-.1)[1].desired_distance, .205)
        self.assertTrue(self.choose(speed=.1)[1].velocity_used)
        for bad in (None, float("nan"), float("inf"), 99.0):
            self.assertFalse(self.choose(speed=bad)[1].velocity_used)
        for bad in (None, float("nan"), float("inf"), 19.0):
            _, info = self.choose(replace(self.path, curvature_estimate=bad), speed=.2)
            self.assertAlmostEqual(info.desired_distance, .19)
            self.assertFalse(info.curvature_used or info.velocity_used)

    def test_no_usable_radius_and_projection_fail_closed(self):
        for path, expected in (
            (replace(self.path, support_intervals=((.1, .12),)), "NO_OBSERVED_RADIUS_INTERVAL"),
            (replace(self.path, polynomial_coefficients=(.3,)), "OUTSIDE_IMAGE"),
            (replace(self.path, support_intervals=((-1, -.5),)), "TARGET_BEHIND_ROBOT"),
            (replace(self.path, geometry_confidence=.3), "LOW_CONFIDENCE"),
            (replace(self.path, polynomial_coefficients=(float("nan"),)), "INVALID_GEOMETRY"),
        ):
            with self.subTest(expected=expected):
                point, info = self.choose(path)
                self.assertIsNone(point)
                self.assertEqual(info.reject_reason, expected)
        path = replace(self.path, polynomial_coefficients=(.21,))
        point, info = choose_lookahead(path, self.transform, self.vision,
                                       replace(self.config, mode="fixed"))
        self.assertIsNone(point)
        self.assertEqual(info.reject_reason, "NO_RADIUS_INTERSECTION")

    def test_r250_curves_and_s_curve_remain_inside_support(self):
        y = np.linspace(.155, .22, 25)
        for shape in (lambda y: .25 - np.sqrt(.25**2 - y**2),
                      lambda y: np.sqrt(.25**2 - y**2) - .25,
                      lambda y: 250 * (y - .185)**3):
            coeffs = tuple(Polynomial.fit(y, shape(y), 3).convert().coef)
            path = replace(self.path, polynomial_coefficients=coeffs,
                           curvature_estimate=4.0, support_intervals=((.155, .22),))
            for mode in ("fixed", "adaptive"):
                point, info = choose_lookahead(path, self.transform, self.vision,
                                               replace(self.config, mode=mode))
                self.assertIsNotNone(point, info.reject_reason)
                self.assertTrue(.155 <= point.forward <= .22)
                self.assertAlmostEqual(point.distance, sqrt(point.right**2 + point.forward**2))
                self.assertAlmostEqual(abs(pursuit_curvature(point)), 2 * abs(point.right) / point.distance**2)

    def test_invalid_vision_stale_and_session_reset_clear_smoothing(self):
        estimator = SimpleNamespace(transform=self.transform, config=GeometryConfig(),
                                    estimate=lambda vision: self.path)
        tracker = PathTracking(estimator, self.config, PursuitConfig())
        self.assertTrue(tracker.update(self.vision, 1.0, .1).command.valid)
        self.assertIsNotNone(tracker.previous_radius)
        stale = tracker.update(self.vision, 1.01, .1)
        self.assertEqual(stale.lookahead_debug.reject_reason, "STALE_FRAME")
        self.assertFalse(stale.command.valid)
        self.assertIsNone(tracker.previous_radius)
        for idx, state in enumerate((TrackingState.LOST, TrackingState.CAMERA_FAULT), 2):
            tracker.previous_radius = .22
            updated = SimpleNamespace(**{**vars(self.vision), "frame_id": idx,
                                         "timestamp_monotonic": float(idx), "tracking_state": state})
            self.assertFalse(tracker.update(updated, float(idx)).command.valid)
            self.assertIsNone(tracker.previous_radius)
        tracker.previous_radius = .22
        tracker.reset_motion()
        self.assertIsNone(tracker.previous_radius)
        tracker.previous_radius = .22
        before = tracker._transform
        estimator.transform = CoordinateTransform(CoordinateSpace.GROUND_SPACE, before.ground)
        updated = SimpleNamespace(**{**vars(self.vision), "frame_id": 4,
                                     "timestamp_monotonic": 3.1})
        self.assertAlmostEqual(tracker.update(updated, 3.1).lookahead.distance, .19)

    def test_ground_calibration_unchanged_across_fixed_adaptive(self):
        config = Path(__file__).resolve().parents[1] / "config/phase3_path_tracking.json"
        fixed = load_tracking(config, "ground-200mm", lookahead_mode="fixed")
        adaptive = load_tracking(config, "ground-200mm")
        self.assertEqual(fixed.estimator.transform.ground, adaptive.estimator.transform.ground)
        self.assertEqual(fixed.lookahead.base_distance, .190)
        self.assertEqual(adaptive.lookahead.mode, "adaptive")
