from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

import numpy as np
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.usb_webcam import UsbWebcam
from pbl6_edge.camera.usb_profile import load_usb_profile, usb_tracking
from pbl6_edge.control.path_geometry.coordinates import CoordinateTransform, CoordinateSpace
from pbl6_edge.vision.pipeline import VisionPipeline

ROOT = Path(__file__).resolve().parents[2]


class UsbMigrationTests(unittest.TestCase):
    def test_coordinate_signs_and_axle(self):
        size = (320, 240)
        t = CoordinateTransform(CoordinateSpace.GROUND_SPACE, CoordinateTransform.usb_ground(size, .001, .002))
        np.testing.assert_allclose(t.to_camera(160, 120), (0, 0))
        np.testing.assert_allclose(t.to_path(160, 120, size, 160), (0, .15))
        np.testing.assert_allclose(t.to_path(170, 110, size, 160), (.01, .17))
        np.testing.assert_allclose(t.to_image(0, 0, size, 160), (160, 195))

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
