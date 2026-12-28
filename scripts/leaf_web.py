"""Standalone local leaf inspection. No mission, GPIO or motor initialization."""
import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
from threading import Condition, Lock, Thread
from time import monotonic, sleep
from uuid import uuid4

import cv2
from leaf_models import MODELS, ID, LABELS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge/src"))
from pbl6_edge.camera.frames import CameraError
from pbl6_edge.camera.usb_webcam import UsbWebcam
from pbl6_edge.vision.leaf_disease import LeafDiseaseDetector

USB_ID = "4c4a:4a55"
SOURCES = {"jieli": "Jieli USB · " + USB_ID, "brio": "Logitech BRIO"}


def find_camera(kind, root=Path("/sys/class/video4linux")):
    matches = []
    for node in root.glob("video*"):
        try:
            if (node / "index").read_text().strip() != "0":
                continue
            for parent in node.resolve().parents:
                if (parent / "idVendor").is_file():
                    ids = [ (parent / key).read_text().strip().lower()
                            for key in ("idVendor", "idProduct") ]
                    if kind == "jieli" and ":".join(ids) == USB_ID:
                        matches.append("/dev/" + node.name)
                    elif kind == "brio" and ids[0] == "046d" and any(
                        "brio" in path.read_text().lower()
                        for path in (parent / "product", node / "name") if path.is_file()
                    ):
                        matches.append("/dev/" + node.name)
                    break
        except OSError:
            continue
    if len(matches) != 1:
        raise CameraError(f"Cần kết nối đúng một webcam {SOURCES[kind]}.")
    return matches[0]


class LiveCamera:
    """One reader drains V4L2 buffers. Each request waits for a new frame."""
    def __init__(self, kind):
        self.kind = kind
        self.changed = Condition()
        self.last_request = -10
        self.frame = None
        self.error = None
        Thread(target=self.read_loop, daemon=True).start()

    def read_loop(self):
        while True:
            with self.changed:
                self.changed.wait_for(lambda: monotonic() - self.last_request < 2)
            try:
                with UsbWebcam((640, 480), device=find_camera(self.kind)) as camera:
                    for _ in range(5):
                        camera.capture()
                    while monotonic() - self.last_request < 2:
                        frame = camera.capture().bgr
                        with self.changed:
                            self.frame, self.error = frame, None
                            self.changed.notify_all()
            except (CameraError, OSError, cv2.error) as exc:
                with self.changed:
                    self.error = str(exc)
                    self.changed.notify_all()
                sleep(1)

    def capture(self):
        with self.changed:
            self.last_request = monotonic()
            previous = self.frame
            self.changed.notify_all()
            self.changed.wait_for(lambda: self.frame is not previous or self.error, timeout=6)
            if self.error or self.frame is previous:
                raise CameraError(self.error or "Webcam không trả về ảnh.")
            return self.frame


def jpeg(frame):
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise OSError("JPEG encoding failed")
    return buf.tobytes()


def inspect_leaf(camera, detector, folder, source):
    frame = camera.capture()
    now = datetime.now().astimezone()
    key = now.strftime("%Y%m%d-%H%M%S-%f-") + uuid4().hex[:8]
    objects, elapsed = detector.infer(frame)
    marked = frame.copy()
    for i, item in enumerate(objects, 1):
        x, y, right, bottom = map(round, item["xyxy"])
        cv2.rectangle(marked, (x, y), (right, bottom), (60, 230, 250), 2)
        cv2.putText(marked, str(i), (x+3, y+21), cv2.FONT_HERSHEY_SIMPLEX,
                    0.65, (0, 0, 0), 4)
        cv2.putText(marked, str(i), (x+3, y+21), cv2.FONT_HERSHEY_SIMPLEX,
                    0.65, (60, 230, 250), 2)
    record = dict(id=key, time=now.isoformat(), source=source, model=detector.path.name,
                  version=detector.version, threshold=detector.confidence,
                  ms=round(elapsed), detections=objects)
    tmp = folder / ("." + key)
    tmp.mkdir()
    try:
        (tmp / "original.jpg").write_bytes(jpeg(frame))
        (tmp / "result.jpg").write_bytes(jpeg(marked))
        (tmp / "result.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        tmp.rename(folder / key)
    except Exception:
        for file in tmp.iterdir():
            file.unlink()
        tmp.rmdir()
        raise
    return record


def handler(cameras, detectors, folder):
    busy = Lock()
    folder.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def selected(self):
            key = self.headers.get("X-Camera", next(iter(cameras)))
            if key not in cameras:
                raise CameraError("Camera không hợp lệ.")
            return cameras[key]

        def log_request(self, code="-", size="-"):
            if code != 200 and self.path != "/preview":
                super().log_request(code, size)

        def reply(self, value, mime="application/json", code=200):
            data = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                return self.reply((ROOT / "web/leaf.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/preview":
                try:
                    camera, _ = self.selected()
                    return self.reply(jpeg(camera.capture()), "image/jpeg")
                except CameraError as exc:
                    return self.reply({"error": str(exc)}, code=503)
            if self.path in ("/history", "/history?all"):
                records = []
                for path in sorted(folder.glob("20*/result.json"), reverse=True):
                    try:
                        records.append(json.loads(path.read_bytes()))
                    except (ValueError, OSError):
                        continue
                    if len(records) == 30 and self.path == "/history":
                        break
                sources = {key: pair[1] for key, pair in cameras.items()}
                return self.reply(dict(source=next(iter(sources.values())), cameras=sources,
                                       models=list(detectors), labels=LABELS, records=records))
            if re.fullmatch(r"/files/\d{8}-\d{6}-\d{6}-[a-f0-9]{8}/(original\.jpg|result\.jpg|result\.json)", self.path):
                path = folder / self.path[7:]
                if path.is_file():
                    return self.reply(path.read_bytes(), "image/jpeg" if path.suffix == ".jpg" else "application/json")
            self.send_error(404)

        def do_POST(self):
            if self.headers.get("X-Leaf") != "1":
                return self.send_error(403)
            edit = re.fullmatch(r"/(delete|relabel)/(" + ID + ")", self.path)
            if edit:
                action, key = edit.groups()
                directory = folder / key
                meta = directory / "result.json"
                with busy:
                    if not meta.is_file():
                        return self.reply({"error": "Ảnh không còn trong lịch sử."}, code=404)
                    try:
                        if action == "delete":
                            trash = folder.parent / (folder.name + "-trash")
                            trash.mkdir(exist_ok=True)
                            directory.rename(trash / key)
                            return self.reply({"deleted": key})
                        index = self.headers.get("X-Label", "")
                        if not re.fullmatch("[0-9]", index):
                            return self.reply({"error": "Nhãn không hợp lệ."}, code=400)
                        record = json.loads(meta.read_bytes())
                        record["input_label"] = LABELS[int(index)]
                        tmp = directory / ".result.tmp"
                        tmp.write_text(json.dumps(record, indent=2), encoding="utf8")
                        tmp.replace(meta)
                        return self.reply(record)
                    except (OSError, ValueError):
                        return self.reply({"error": "Không cập nhật được ảnh trên Pi."}, code=500)
            if self.path != "/detect":
                return self.send_error(404)
            detector = detectors.get(self.headers.get("X-Model", next(iter(detectors))))
            if detector is None:
                return self.reply({"error": "Model không hợp lệ."}, code=400)
            if not busy.acquire(False):
                return self.reply({"error": "Đang xử lý ảnh khác."}, code=409)
            try:
                camera, source = self.selected()
                record = inspect_leaf(camera, detector, folder, source)
            except CameraError as exc:
                return self.reply({"error": str(exc)}, code=503)
            except Exception as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return self.reply({"error": "Không thể phân tích hoặc lưu ảnh. Kiểm tra máy chủ."}, code=500)
            finally:
                busy.release()
            self.reply(record)
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--sample", type=Path)
    args = parser.parse_args()
    detectors = {}
    for filename in MODELS:
        model = ROOT / "edge/models" / filename
        detectors[filename] = LeafDiseaseDetector(model if model.exists() else ROOT / filename)
    if args.sample:
        image = cv2.imread(str(args.sample))
        if image is None:
            parser.error("Cannot read sample image")

        class Sample:
            def capture(self):
                return image

        cameras, name = {"sample": (Sample(), "Ảnh thử")}, "leaf-demo"
    else:
        cameras = {key: (LiveCamera(key), label) for key, label in SOURCES.items()}
        name = "leaf-results"
    folder = ROOT / "data" / name
    with ThreadingHTTPServer((args.host, args.port), handler(cameras, detectors, folder)) as server:
        print(f"http://{args.host}:{args.port}/  ->  {folder}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
