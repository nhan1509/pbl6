import base64
import json
import os
import time
import uuid
from pathlib import Path


class HangDoiKetQua:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def so_anh(self):
        return sum(1 for _ in self.root.parent.glob("*.jpg"))

    def luu(self, x):
        p = self.root / (f"{time.time_ns():020d}-{uuid.uuid4().hex}.json")
        tmp = p.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(x, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(p)
        if os.name == "posix":
            fd = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def gui_mot(self, post):
        for p in sorted(self.root.glob("*.json"))[:1]:
            x = json.loads(p.read_text(encoding="utf-8"))
            files = []
            for a in x.get("ket_qua", {}).get("anh", []):
                f = Path(a.pop("anh"))
                if f.parent.resolve() != self.root.parent.resolve():
                    raise ValueError("Đường dẫn ảnh ngoài outbox")
                a["anh_goc_base64"] = base64.b64encode(f.read_bytes()).decode()
                files.append(f)
            if post("/api/ket_qua", x).get("ok") is not True:
                raise RuntimeError("Chưa có ACK lưu ảnh")
            # Xóa mục trước JPEG: mất điện giữa hai bước chỉ để lại ảnh mồ côi,
            # không để lại mục retry trỏ đến JPEG đã bị xóa.
            p.unlink()
            for f in files:
                f.unlink(missing_ok=True)
                f.with_suffix(".json").unlink(missing_ok=True)
            return True
        return False
