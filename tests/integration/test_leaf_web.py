import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


class LeafWebTest(unittest.TestCase):
    def setUp(self):
        try:
            import leaf_web
            import numpy as np
        except ModuleNotFoundError as exc:
            if exc.name in {"cv2", "numpy", "onnxruntime"}:
                self.skipTest(str(exc))
            raise
        self.web = leaf_web
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "results"
        self.camera = Mock()
        self.camera.capture.return_value = np.zeros((480, 640, 3), dtype=np.uint8)
        self.brio = Mock()
        self.brio.capture.return_value = np.full((480, 640, 3), 255, dtype=np.uint8)
        self.detector = Mock(path=Path("test.onnx"), version="test", confidence=0.25)
        self.detector.infer.return_value = ([], 10)
        server = leaf_web.ThreadingHTTPServer(("127.0.0.1", 0), leaf_web.handler(
            {"jieli": (self.camera, "Jieli"), "brio": (self.brio, "BRIO")}, {"test.onnx": self.detector}, self.folder))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = "http://127.0.0.1:" + str(server.server_port)

    def get(self, path):
        with urlopen(self.base + path, timeout=5) as response:
            return response.read()

    def detect(self, camera="jieli"):
        req = Request(self.base + "/detect", method="POST", headers={"X-Leaf": "1", "X-Camera": camera})
        with urlopen(req, timeout=5) as response:
            return json.load(response)

    def test_empty_and_repeat(self):
        self.assertTrue(self.get("/preview").startswith(b"\xff\xd8"))
        first, second = self.detect(), self.detect()
        self.assertEqual(first["detections"], [])
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(json.loads(self.get("/history"))["records"], [second, first])
        base = "/files/" + first["id"] + "/"
        self.assertEqual(json.loads(self.get(base + "result.json")), first)
        for name in ("original.jpg", "result.jpg"):
            self.assertTrue(self.get(base + name).startswith(b"\xff\xd8"))

    def test_edit_and_delete(self):
        key = self.detect()["id"]
        def update(action, index):
            req = Request(self.base + "/" + action + "/" + key, method="POST",
                          headers={"X-Leaf": "1", "X-Label": index})
            with urlopen(req, timeout=5) as response:
                return json.load(response)
        with self.assertRaises(HTTPError):
            update("relabel", "-1")
        self.assertEqual(update("relabel", "0")["input_label"], "Bacterial_spot")
        self.assertEqual(json.loads(self.get("/history?all"))["records"][0]["input_label"], "Bacterial_spot")
        self.assertEqual(update("delete", "")["deleted"], key)
        self.assertEqual(json.loads(self.get("/history"))["records"], [])
        with self.assertRaises(HTTPError):
            update("delete", "")
        trash = self.folder.parent / (self.folder.name + "-trash")
        self.assertTrue((trash / key / "original.jpg").exists())
        self.assertFalse((self.folder / key).exists())

    def test_disconnect(self):
        self.camera.capture.side_effect = self.web.CameraError("missing")
        with self.assertRaises(HTTPError) as error:
            self.detect()
        self.assertEqual(error.exception.code, 503)
        self.assertFalse(list(self.folder.iterdir()))

    def test_switch(self):
        self.assertEqual(json.loads(self.get("/history"))["cameras"]["brio"], "BRIO")
        with urlopen(Request(self.base + "/preview", headers={"X-Camera": "brio"})) as response:
            self.assertEqual(response.read(), self.web.jpeg(self.brio.capture.return_value))
        self.assertEqual(self.detect("brio")["source"], "BRIO")
        self.camera.capture.assert_not_called()
        self.assertEqual(self.detect()["source"], "Jieli")
        self.brio.capture.side_effect = self.web.CameraError("BRIO missing")
        with self.assertRaises(HTTPError):
            self.detect("brio")
        self.camera.capture.assert_called_once()

    def test_usb_selection(self):
        for index, vendor in enumerate(["1234", "4c4a", "4c4a"]):
            device = self.folder / str(index)
            node = device / ("video" + str(index))
            node.mkdir(parents=True)
            (node / "index").write_text("1" if index == 2 else "0")
            (device / "idVendor").write_text(vendor)
            (device / "idProduct").write_text("4A55")
        self.assertEqual(self.web.find_camera("jieli", self.folder / "1"), "/dev/video1")
        for index in ("0", "2"):
            with self.assertRaises(self.web.CameraError):
                self.web.find_camera("jieli", self.folder / index)
        device = self.folder / "0"
        (device / "idVendor").write_text("046d")
        (device / "product").write_text("Brio 100")
        self.assertEqual(self.web.find_camera("brio", device), "/dev/video0")
        (device / "product").write_text("Other Webcam")
        with self.assertRaises(self.web.CameraError):
            self.web.find_camera("brio", device)
