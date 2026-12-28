from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

import numpy as np
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.usb_webcam import UsbWebcam
from pbl6_edge.camera.usb_profile import load_usb_profile, usb_camera, usb_tracking
from pbl6_edge.control.path_geometry.coordinates import CoordinateTransform, CoordinateSpace
from pbl6_edge.vision.pipeline import VisionPipeline

ROOT = Path(__file__).resolve().parents[2]


class UsbMigrationTests(unittest.TestCase):
    def test_jieli_forward_left_becomes_up(self):
        profile = load_usb_profile(ROOT / 'edge/config/usb_webcam_jieli.json')
        raw = np.zeros((240, 320, 3), np.uint8)
        raw[120, 20] = 255
        handle = MagicMock()
        handle.isOpened.return_value = True
        handle.get.return_value = 30
        handle.read.return_value = (True, raw)
        with patch('cv2.VideoCapture', return_value=handle):
            with usb_camera(profile) as camera:
                self.assertEqual(camera.size, (320, 240))
                frame = camera.capture().bgr
        self.assertEqual(frame.shape, (320, 240, 3))
        self.assertTrue(frame[20, 119].all())
        settings, calibration, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
        self.assertEqual(calibration.width_at(.5), 48)
        VisionPipeline(settings, calibration).process(frame, 1.)
        self.assertTrue(tracker.estimator.transform.available(calibration.resolution))
        self.assertFalse(profile['field_verified'])

    def test_coordinate_signs_and_axle(self):
        size = (320, 240)
        t = CoordinateTransform(CoordinateSpace.GROUND_SPACE, CoordinateTransform.usb_ground(size, .001, .002))
        np.testing.assert_allclose(t.to_camera(160, 120), (0, 0))
        np.testing.assert_allclose(t.to_path(160, 120, size, 160), (0, .15))
        np.testing.assert_allclose(t.to_path(170, 110, size, 160), (.01, .17))
        np.testing.assert_allclose(t.to_image(0, 0, size, 160), (160, 195))

    def test_usb_measured_mount_and_forward_direction(self):
        profile = load_usb_profile(ROOT / 'edge/config/usb_webcam_jieli.json')
        _, calibration, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
        transform = tracker.estimator.transform
        self.assertEqual(calibration.camera_height_mm, 250)
        self.assertEqual(calibration.forward_mount_mm, 165)
        self.assertAlmostEqual(transform.ground.camera_height_m, .250)
        size = calibration.resolution
        np.testing.assert_allclose(transform.to_path(120, 160, size, 120), (0., .165))
        self.assertGreater(transform.to_path(120, 120, size, 120)[1], .165)
        self.assertGreater(transform.to_path(130, 160, size, 120)[0], 0.)
        axle = transform.to_image(0., 0., size, 120)
        self.assertGreater(axle[1], size[1])
        np.testing.assert_allclose(transform.to_path(*axle, size, 120), (0., 0.), atol=1e-12)

    def test_jieli_independent_grid_spans(self):
        profile = load_usb_profile(ROOT / 'edge/config/usb_webcam_jieli.json')
        _, _, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
        project = tracker.estimator.transform.to_camera
        grid = profile['measurement']
        for row, (span, cells) in zip(grid['validation_x_rows_px'], grid['validation_x_spans']):
            width = project(120 + span / 2, row)[0] - project(120 - span / 2, row)[0]
            self.assertAlmostEqual(width, cells * grid['grid_mm'] / 1000, delta=.002)
        for col, (top, bottom) in zip(grid['validation_y_columns_px'], grid['validation_y_endpoints_px']):
            self.assertAlmostEqual(project(col, top)[1] - project(col, bottom)[1], .100, delta=.002)
        with self.assertRaises(ValueError):
            CoordinateTransform.usb_ground((240, 320), .001, .001, perspective_per_px=.01)

    def test_uncalibrated_and_steering_signs(self):
        profile = load_usb_profile(ROOT / 'edge/config/usb_webcam.json')
        settings, calibration, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
        self.assertFalse(tracker.estimator.transform.available(calibration.resolution))
        _, _, candidate = usb_tracking({**profile, 'lookahead_min_m': .13}, ROOT / 'edge/config/phase3_path_tracking.json')
        self.assertEqual(candidate.lookahead.base_distance, .19)
        self.assertEqual(candidate.lookahead.min_distance, .13)
        with self.assertRaises(ValueError):
            usb_tracking({**profile, 'lookahead_min_m': .25}, ROOT / 'edge/config/phase3_path_tracking.json')
        # Analytic images and scales test sign only, never used as calibration or hardware evidence.
        profile.update(calibration_verified=True, calibration_image='synthetic unit test',
                       meters_per_pixel_x=.001, meters_per_pixel_y=.001)
        for direction in (-1, 0, 1):
            for curve in (False, True):
                settings, calibration, tracker = usb_tracking(profile, ROOT / 'edge/config/phase3_path_tracking.json')
                image = np.full((240, 320, 3), 240, np.uint8)
                for row in range(240):
                    center = 160 + direction * (15 + round(35 * ((120-row)/120)**2) if curve else 20)
                    image[row, center-15:center+16] = 10
                vision, _ = VisionPipeline(settings, calibration).process(image, 1.)
                motion = tracker.update(vision, 1.).command
                self.assertTrue(motion.valid, (direction, curve, motion.stop_reason))
                if direction == 0:
                    self.assertAlmostEqual(motion.target_angular_velocity, 0., places=5)
                else:
                    self.assertLess(direction * motion.target_angular_velocity, 0.)
                    self.assertLess(direction * (motion.target_right_wheel_velocity-motion.target_left_wheel_velocity), 0.)

    def test_reconnect_releases_old_device(self):
        frame = np.zeros((240,320,3), np.uint8)
        old, new = MagicMock(), MagicMock()
        for handle in (old, new):
            handle.isOpened.return_value = True
            handle.get.return_value = 30
        old.read.side_effect = [(True, frame), (False, None)]
        new.read.return_value = (True, frame)
        with patch('cv2.VideoCapture', side_effect=[old, new]):
            with UsbWebcam((320,240), device='/dev/video-test') as camera:
                with self.assertRaises(CameraError):
                    camera.capture()
                old.release.assert_called_once()
                camera._retry_at = 0
                self.assertEqual(camera.capture().bgr.shape, frame.shape)
        new.release.assert_called_once()
