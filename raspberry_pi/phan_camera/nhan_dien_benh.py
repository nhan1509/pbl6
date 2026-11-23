class NhanDien:
    def __init__(self, path, mo_phong=False):
        self.fake = mo_phong
        if not self.fake:
            from pathlib import Path

            if not Path(path).is_file():
                raise FileNotFoundError("Can model ONNX that: " + path)
            from ultralytics import YOLO

            self.model = YOLO(path, task="detect")

    def chay(self, path):
        if self.fake:
            return {"mo_phong": True, "doi_tuong": []}
        r = self.model.predict(
            source=str(path), imgsz=640, device="cpu", verbose=False
        )[0]
        if len(r.names) != 10 or r.names[8] != "Tomato__healthy":
            raise ValueError("Cần model cà chua 10 lớp với Tomato__healthy ở ID 8")
        return {
            "mo_phong": False,
            "doi_tuong": [
                {
                    "lop": int(b.cls.item()),
                    "nhan": r.names[int(b.cls.item())],
                    "tin_cay": float(b.conf.item()),
                    "xyxy": b.xyxy[0].tolist(),
                }
                for b in r.boxes
            ],
            "thoi_gian_ms": r.speed,
        }
