"""Loopback-only UI for saving labeled Pi inspections on the operator's laptop."""
from datetime import datetime
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Lock
from tempfile import TemporaryDirectory
from leaf_models import MODELS, ID, FOLDERS, LABELS

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT.parent / "KetQuaLaCaChua"
CAMERAS = {"jieli": "Jieli USB · 4c4a:4a55", "brio": "Logitech BRIO"}


class PiError(Exception):
    pass


def fetch(host, port, path, camera, model=MODELS[0]):
    conn = HTTPConnection(host, port, timeout=20 if path == "/detect" else 7)
    try:
        method = "POST" if path == "/detect" else "GET"
        conn.request(method, path, headers={"X-Leaf": "1", "X-Camera": camera, "X-Model": model})
        response = conn.getresponse()
        data = response.read(8 * 1024 * 1024)
        if response.status != 200:
            raise PiError(json.loads(data).get("error", "Pi không trả về kết quả."))
        if path == "/detect":
            record = json.loads(data)
            if not isinstance(record, dict) or not re.fullmatch(ID, str(record.get("id"))):
                raise PiError("Mã ảnh từ Pi không hợp lệ.")
            if record.get("model") != model:
                raise PiError("Pi đang chạy model khác. Hãy cập nhật web trên Pi.")
            return record
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise PiError("Ảnh từ Pi chưa tải đầy đủ.")
        return data
    except (OSError, HTTPException, ValueError) as exc:
        raise PiError(f"Không kết nối được với Pi tại {host}:{port}. Kiểm tra mạng và web trên Pi.") from exc
    finally:
        conn.close()


def save(folder, record, image):
    record.update(folder=folder.name, input_label=folder.name.replace("Tomato_healthy", "Tomato__healthy"),
                  saved_at=datetime.now().astimezone().isoformat())
    key = record["id"]
    photo = folder / (key + ".jpg")
    meta = folder / (key + ".json")
    if photo.exists() or meta.exists():
        raise FileExistsError(key)
    with TemporaryDirectory(dir=folder) as staging:
        temp = Path(staging)
        (temp / photo.name).write_bytes(image)
        (temp / meta.name).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
        (temp / photo.name).rename(photo)
        try:
            (temp / meta.name).rename(meta)
        except OSError:
            photo.unlink(missing_ok=True)
            raise


def change_record(meta, target):
    record = json.loads(meta.read_bytes())
    photo = meta.with_suffix(".jpg")
    if record["id"] != meta.stem or not photo.is_file():
        raise ValueError("Dữ liệu ảnh không khớp.")
    if target == meta.parent:
        return record
    if target is None:
        trash = meta.parents[1].parent / (meta.parents[1].name + "_ThungRac") / meta.stem
        trash.mkdir(parents=True)
        try:
            photo.rename(trash / photo.name)
            try:
                meta.rename(trash / meta.name)
            except OSError:
                (trash / photo.name).rename(photo)
                raise
        except OSError:
            trash.rmdir()
            raise
        return {"deleted": meta.stem}
    if (target / meta.name).exists() or (target / photo.name).exists():
        raise FileExistsError(meta.stem)
    record.update(folder=target.name, input_label=LABELS[FOLDERS.index(target.name)])
    with TemporaryDirectory(dir=target) as staging:
        tmp = Path(staging) / meta.name
        tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8")
        os.utime(tmp, ns=(meta.stat().st_atime_ns, meta.stat().st_mtime_ns))
        photo.rename(target / photo.name)
        try:
            tmp.rename(target / meta.name)
            try:
                meta.unlink()
            except OSError:
                (target / meta.name).unlink()
                raise
        except OSError:
            (target / photo.name).rename(photo)
            raise
    return record


def handler(dest, host, port):
    folders = [dest / name for name in FOLDERS]
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
    lock = Lock()

    class Laptop(BaseHTTPRequestHandler):
        def log_request(self, *args):
            pass

        def reply(self, value, mime="application/json", code=200):
            body = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def run_request(self):
            if self.headers.get("Host") not in {f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")}:
                return self.send_error(403)
            try:
                self.route()
            except PiError as exc:
                self.reply({"error": str(exc)}, code=503)
            except (ConnectionResetError, BrokenPipeError):
                pass
            except OSError as exc:
                print(exc, flush=True)
                self.reply({"error": "Lỗi đọc hoặc ghi trên laptop. Kiểm tra quyền và dung lượng đĩa."}, code=500)

        do_GET = do_POST = run_request

        def route(self):
            camera = self.headers.get("X-Camera", "jieli")
            if camera not in CAMERAS:
                return self.send_error(400)
            if self.command == "POST":
                if self.headers.get("X-Leaf") != "1":
                    return self.send_error(403)
                index = self.headers.get("X-Label", "")
                edit = re.fullmatch(r"/(delete|relabel)/(" + ID + ")", self.path)
                if edit:
                    action, key = edit.groups()
                    if action == "relabel" and not re.fullmatch("[0-9]", index):
                        return self.reply({"error": "Nhãn không hợp lệ."}, code=400)
                    with lock:
                        matches = [f / (key + ".json") for f in folders if (f / (key + ".json")).is_file()]
                        if len(matches) != 1:
                            return self.reply({"error": "Không tìm thấy ảnh duy nhất. Hãy tải lại trang."}, code=409)
                        try:
                            changed = change_record(matches[0], None if action == "delete" else folders[int(index)])
                        except ValueError:
                            return self.reply({"error": "Dữ liệu ảnh không hợp lệ."}, code=409)
                    return self.reply(changed)
                if self.path != "/detect":
                    return self.send_error(404)
                model = self.headers.get("X-Model", MODELS[0])
                if model not in MODELS:
                    return self.reply({"error": "Model không hợp lệ."}, code=400)
                if index not in tuple(map(str, range(len(folders)))):
                    return self.reply({"error": "Hãy chọn nhãn đầu vào."}, code=400)
                if not lock.acquire(False):
                    return self.reply({"error": "Đang xử lý ảnh khác."}, code=409)
                try:
                    record = fetch(host, port, "/detect", camera, model)
                    image = fetch(host, port, f"/files/{record['id']}/result.jpg", camera)
                    save(folders[int(index)], record, image)
                finally:
                    lock.release()
                return self.reply(record)
            if self.path == "/":
                return self.reply((ROOT / "web/leaf.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/preview":
                return self.reply(fetch(host, port, "/preview", camera), "image/jpeg")
            if self.path in ("/history", "/history?all"):
                files = [file for folder in folders for file in folder.glob("*.json")]
                records = []
                for file in sorted(files, key=lambda p: p.stat().st_mtime_ns, reverse=True):
                    try:
                        if re.fullmatch(ID, file.stem) and file.with_suffix(".jpg").is_file():
                            records.append(json.loads(file.read_bytes()))
                    except (ValueError, OSError):
                        continue
                    if len(records) == 30 and self.path == "/history":
                        break
                return self.reply(dict(cameras=CAMERAS, models=MODELS, records=records,
                                       folders=FOLDERS, labels=LABELS, destination=str(dest)))
            match = re.fullmatch(r"/files/(" + ID + r")/(original\.jpg|result\.jpg|result\.json)", self.path)
            if match:
                key, name = match.groups()
                for folder in folders:
                    if (folder / (key + ".json")).is_file():
                        if name == "original.jpg":
                            return self.reply(fetch(host, port, self.path, camera), "image/jpeg")
                        suffix = Path(name).suffix
                        mime = "image/jpeg" if suffix == ".jpg" else "application/json"
                        return self.reply((folder / (key + suffix)).read_bytes(), mime)
            self.send_error(404)
    return Laptop


if __name__ == "__main__":
    host = os.getenv("LEAF_PI", "192.168.2.2")
    with ThreadingHTTPServer(("127.0.0.1", 8090), handler(DEST, host, 8088)) as server:
        print(f"http://127.0.0.1:8090/  |  Pi: {host}  |  {DEST}", flush=True)
        server.serve_forever()
