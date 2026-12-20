import http.client
import json
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pbl6_edge.camera.picamera2_manager import CameraError, Picamera2Manager
from scripts.camera_debug import Preview, serve


class CameraManagerTests(unittest.TestCase):
    def setUp(self):
        self.device = Mock()
        self.device.camera_controls = {
            "AfMode": None, "FrameDurationLimits": None, "LensPosition": (0.0, 10.0, 1.0),
        }
        self.device.camera_configuration.return_value = {"main": {"size": (320, 240)}}
        self.request = Mock()
        self.request.get_metadata.return_value = {"LensPosition": 6.4}
        self.device.wait.return_value = self.request
        self.camera_class = Mock(return_value=self.device)
        self.camera_class.global_camera_info.return_value = [
            {"Model": "usb-camera", "Num": 0}, {"Model": "imx708", "Num": 1},
        ]
        importer = patch(
            "pbl6_edge.camera.picamera2_manager._picamera2_class", return_value=self.camera_class
        )
        modules = patch.dict(sys.modules, {
            "libcamera": SimpleNamespace(controls=SimpleNamespace(
                AfModeEnum=SimpleNamespace(Manual=0)
            )),
        })
        importer.start()
        modules.start()
        self.addCleanup(importer.stop)
        self.addCleanup(modules.stop)

    def test_manual_config_and_close(self):
        with Picamera2Manager((320, 240), 6.5) as camera:
            frame = camera.capture()
            self.assertEqual(frame.metadata["LensPosition"], 6.4)
        self.camera_class.assert_called_once_with(1)
        self.device.create_video_configuration.assert_called_once_with(
            main={"size": (320, 240), "format": "RGB888"},
            controls={"FrameDurationLimits": (33333, 33333), "AfMode": 0, "LensPosition": 6.5},
            queue=False, display=None,
        )
        self.device.autofocus_cycle.assert_not_called()
        self.request.release.assert_called_once_with()
        self.device.close.assert_called_once_with()

    def test_autofocus_then_lock(self):
        self.device.wait.side_effect = [True, self.request]
        with Picamera2Manager((320, 240)) as camera:
            self.assertEqual(camera.lens_position, 6.4)
        self.device.autofocus_cycle.assert_called_once_with(wait=False)
        self.device.set_controls.assert_called_once_with({"AfMode": 0, "LensPosition": 6.4})
        self.request.release.assert_called_once_with()

    def test_missing_imx708_does_not_open_other_camera(self):
        self.camera_class.global_camera_info.return_value = [{"Model": "usb-camera", "Num": 0}]
        with self.assertRaisesRegex(CameraError, "Expected one IMX708"):
            with Picamera2Manager((320, 240), 6):
                self.fail("Should fail to initialize")
        self.camera_class.assert_not_called()

    def test_failed_autofocus_closes_camera(self):
        self.device.wait.return_value = False
        with self.assertRaisesRegex(CameraError, "Autofocus failed"):
            with Picamera2Manager((320, 240)):
                self.fail("Should fail to initialize")
        self.device.close.assert_called_once_with()

    def test_capture_error_releases_request_and_closes_camera(self):
        self.request.make_array.side_effect = OSError("lost image")
        with self.assertRaisesRegex(CameraError, "lost image"):
            with Picamera2Manager((320, 240), 6) as camera:
                camera.capture()
        self.request.release.assert_called_once_with()
        self.device.close.assert_called_once_with()


class PreviewTests(unittest.TestCase):
    def test_status_and_multipart_stream(self):
        preview = Preview(state="starting", fps=None)
        with serve("127.0.0.1", 0, preview) as port:
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", "/status.json")
                with client.getresponse() as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.load(response)["state"], "starting")
                jpeg = b"jpeg-fixture"
                preview.update({"state": "streaming", "fps": 29.9}, jpeg)
                client.request("GET", "/stream.mjpg")
                with client.getresponse() as response:
                    self.assertEqual(response.getheader("Content-Type"),
                                     "multipart/x-mixed-replace; boundary=frame")
                    header = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 12\r\n\r\n"
                    self.assertEqual(response.read(len(header) + len(jpeg)), header + jpeg)
            finally:
                client.close()
