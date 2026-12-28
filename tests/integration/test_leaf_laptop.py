from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import leaf_laptop as app


class LaptopTest(unittest.TestCase):
    def serve(self, handler):
        server = app.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_save_all_labels(self):
        try:
            import leaf_web
        except ModuleNotFoundError as exc:
            self.skipTest(str(exc))
        sample = ROOT.parent / "PBL6_TestLa/Tomato_healthy/tomato_health (1).JPG"
        if not sample.exists():
            self.skipTest("Missing sample")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        dest = base / "laptop"
        detectors = {name: leaf_web.LeafDiseaseDetector(ROOT / name) for name in app.MODELS}
        for detector in detectors.values():
            self.assertEqual(set(detector.names.values()), {x.replace("Tomato_healthy", "Tomato__healthy") for x in app.FOLDERS})

        class Sample:
            def capture(self):
                return leaf_web.cv2.imread(str(sample))

        pi = self.serve(leaf_web.handler({"brio": (Sample(), "BRIO")}, detectors, base / "pi"))
        laptop = self.serve(app.handler(dest, "127.0.0.1", pi))
        url = f"http://127.0.0.1:{laptop}"
        self.assertEqual(len(list(dest.iterdir())), 10)

        def detect(value, model=app.MODELS[0]):
            req = Request(url + "/detect", method="POST",
                          headers={"X-Leaf": "1", "X-Camera": "brio", "X-Label": value, "X-Model": model})
            with urlopen(req, timeout=15) as response:
                return json.load(response)

        for bad in ("", "10", "../"):
            with self.assertRaises(HTTPError) as error:
                detect(bad)
            self.assertEqual(error.exception.code, 400)
        with self.assertRaises(HTTPError) as error:
            detect("1", "unknown.onnx")
        self.assertEqual(error.exception.code, 400)
        for i, name in enumerate(app.FOLDERS):
            model = app.MODELS[i % 2]
            record = detect(str(i), model)
            self.assertEqual(record["model"], model)
            self.assertEqual(record["folder"], name)
            self.assertEqual(record["source"], "BRIO")
            self.assertEqual(record["detections"][0]["nhan"], "Tomato__healthy")
            key = record["id"]
            image = (dest / name / (key + ".jpg")).read_bytes()
            self.assertEqual(image, (base / "pi" / key / "result.jpg").read_bytes())
            self.assertEqual(json.loads((dest / name / (key + ".json")).read_bytes()), record)
            with urlopen(url + "/files/" + key + "/result.jpg") as response:
                self.assertEqual(response.read(), image)
        with urlopen(url + "/history") as response:
            self.assertEqual(len(json.load(response)["records"]), 10)
        def update(action, index):
            req = Request(url + "/" + action + "/" + key, method="POST",
                          headers={"X-Leaf": "1", "X-Label": index})
            with urlopen(req, timeout=5) as response:
                return json.load(response)

        with self.assertRaises(HTTPError):
            update("relabel", "10")
        changed = update("relabel", "8")
        self.assertEqual(changed["input_label"], "Tomato__healthy")
        self.assertEqual(changed["saved_at"], record["saved_at"])
        self.assertEqual(changed["detections"], record["detections"])
        new = dest / app.FOLDERS[8]
        self.assertEqual((new / (key + ".jpg")).read_bytes(), image)
        self.assertEqual(json.loads((new / (key + ".json")).read_bytes()), changed)
        self.assertFalse(list((dest / name).glob(key + ".*")))
        self.assertEqual(update("delete", "")["deleted"], key)
        self.assertFalse(list(new.glob(key + ".*")))
        self.assertEqual(len(list((base / "laptop_ThungRac" / key).iterdir())), 2)
        self.assertTrue((base / "pi" / key / "original.jpg").is_file())
        with urlopen(url + "/history?all") as response:
            self.assertEqual(len(json.load(response)["records"]), 9)
