"""Server web/API SQLite. Chay 1 instance; chi bind localhost mac dinh."""

import json, os, secrets, sqlite3, time, uuid, base64, io, threading
from PIL import Image
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("XE_DATA", str(ROOT / "du_lieu_server")))
DATA.mkdir(parents=True, exist_ok=True)
TOKEN = os.environ.get("XE_TOKEN")
if not TOKEN:
    raise SystemExit("Phai dat XE_TOKEN (toi thieu 24 ky tu)")
if len(TOKEN) < 24:
    raise SystemExit("XE_TOKEN qua ngan")


def db():
    c = sqlite3.connect(DATA / "xe.db", timeout=10)
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute(
        "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, payload TEXT, state TEXT, created REAL, result TEXT)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS robot(id INTEGER PRIMARY KEY, payload TEXT, updated REAL)"
    )
LIVE = {"viewer": 0, "frame": None, "time": 0}
LIVE_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/lenh_chuyen.js":
            raw = (ROOT / "web/dieu_khien_chuyen/lenh.js").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/":
            raw = (ROOT / "web/phan_camera/index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(raw)
            return
        if not self.auth():
            return
        if self.path == "/api/live/frame":
            with LIVE_LOCK:
                frame = LIVE["frame"]
                age = time.monotonic() - LIVE["time"]
            if frame is None or age > 3:
                self.reply({"loi": "Chua co frame moi / dang chup AI"}, 503)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(frame)
            return
        if self.path.startswith("/api/anh/"):
            name = self.path.rsplit("/", 1)[-1]
            if (
                len(name) != 36
                or not name.endswith(".jpg")
                or any(c not in "0123456789abcdef" for c in name[:-4])
            ):
                self.reply({"loi": "Ten anh sai"}, 400)
                return
            p = DATA / "anh" / name
            if not p.is_file():
                self.reply({"loi": "Khong co anh"}, 404)
                return
            raw = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/api/trang_thai":
            with db() as c:
                jobs = [
                    dict(x)
                    for x in c.execute(
                        "SELECT * FROM jobs ORDER BY created DESC LIMIT 30"
                    )
                ]
                r = c.execute("SELECT * FROM robot WHERE id=1").fetchone()
            self.reply(dict(robot=dict(r) if r else None, jobs=jobs))
            return
        self.reply({"loi": "Khong tim thay"}, 404)

    def auth(self):
        if not secrets.compare_digest(
            self.headers.get("Authorization", ""), "Bearer " + TOKEN
        ):
            self.reply({"loi": "Sai token"}, 401)
            return False
        return True

    def do_POST(self):
        if not self.auth():
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n < 12_000_000:
                raise ValueError("Du lieu qua lon/rong")
            x = json.loads(self.rfile.read(n))
            path = self.path
            if path.startswith("/api/live/"):
                with LIVE_LOCK:
                    if path == "/api/live/xem":
                        LIVE["viewer"] = time.monotonic() + 4
                        out = {"ok": True}
                    elif path == "/api/live/yeu_cau":
                        out = {"bat": time.monotonic() < LIVE["viewer"]}
                    elif path == "/api/live/frame":
                        raw = base64.b64decode(x["jpeg"], validate=True)
                        if len(raw) > 300000:
                            raise ValueError("Frame qua lon")
                        with Image.open(io.BytesIO(raw)) as im:
                            if im.size[0] > 640 or im.size[1] > 480:
                                raise ValueError("Frame qua lon")
                            im.verify()
                        LIVE.update(frame=raw, time=time.monotonic())
                        out = {"ok": True}
                    else:
                        raise ValueError("API live sai")
                self.reply(out)
                return
            with db() as c:
                if path == "/api/lenh":
                    if x.get("loai") not in [
                        "home",
                        "tu_the",
                        "chup",
                        "quet",
                        "DAT_Z_QUET",
                        "TAM_DUNG",
                        "DUNG",
                        "HUY_VA_VE",
                        "BAT_DAU_CHUYEN",
                        "DI_DEN_TRAM",
                        "TIEP_TUC",
                    ]:
                        raise ValueError("Loai lenh sai")
                    c.execute("BEGIN IMMEDIATE")
                    if (
                        x["loai"] not in ["DUNG", "TAM_DUNG", "HUY_VA_VE"]
                        and c.execute(
                            "SELECT count(*) FROM jobs WHERE state='CHO'"
                        ).fetchone()[0]
                        > 20
                    ):
                        raise ValueError("Hang doi day")
                    if x["loai"] in ["DUNG", "TAM_DUNG", "HUY_VA_VE"]:
                        c.execute("UPDATE jobs SET state='DA_HUY' WHERE state='CHO'")
                    jid = uuid.uuid4().hex
                    c.execute(
                        "INSERT INTO jobs VALUES(?,?,?,?,?)",
                        (jid, json.dumps(x), "CHO", time.time(), None),
                    )
                    out = {"id": jid}
                elif path == "/api/nhan_lenh":
                    c.execute("BEGIN IMMEDIATE")
                    c.execute(
                        "UPDATE jobs SET state='HET_HAN' WHERE state='CHO' AND created<?",
                        (time.time() - 30,),
                    )
                    r = c.execute(
                        "SELECT * FROM jobs WHERE state='CHO' ORDER BY created LIMIT 1"
                    ).fetchone()
                    out = None
                    if r:
                        c.execute(
                            "UPDATE jobs SET state='DANG_LAM' WHERE id=?", (r["id"],)
                        )
                        out = {"id": r["id"], "lenh": json.loads(r["payload"])}
                elif path == "/api/ket_qua":
                    # Luu anh goc truoc khi ACK; ten on dinh cho retry.
                    images = x.get("ket_qua", {}).get("anh", [])
                    if images:
                        if len(images) != 1 or x["id"] != images[0]["anh_id"]:
                            raise ValueError("Mỗi kết quả ảnh cần một ID ổn định")
                        c.execute("BEGIN IMMEDIATE")
                        if c.execute("SELECT 1 FROM jobs WHERE id=?", (x["id"],)).fetchone():
                            self.reply({"ok": True, "da_co": True})
                            return
                    for a in images:
                        raw = base64.b64decode(a.pop("anh_goc_base64"), validate=True)
                        if len(raw) > 6_000_000:
                            raise ValueError("Anh qua lon")
                        with Image.open(io.BytesIO(raw)) as im:
                            im.verify()
                        name = a["anh_id"]
                        if len(name) != 32 or any(
                            ch not in "0123456789abcdef" for ch in name
                        ):
                            raise ValueError("ID anh sai")
                        folder = DATA / "anh"
                        folder.mkdir(exist_ok=True)
                        tmp = folder / (name + ".tmp")
                        with tmp.open("wb") as f:
                            f.write(raw)
                            f.flush()
                            os.fsync(f.fileno())
                        tmp.replace(folder / (name + ".jpg"))
                        a["url_anh"] = "/api/anh/" + name + ".jpg"
                    # Retry ket qua la idempotent; khong lap lai chuyen dong.
                    c.execute(
                        "INSERT INTO jobs VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,result=excluded.result",
                        (
                            x["id"],
                            "{}",
                            "LOI" if x.get("loi") else "XONG",
                            time.time(),
                            json.dumps(x),
                        ),
                    )
                    out = {"ok": True}
                elif path == "/api/robot":
                    c.execute(
                        "INSERT OR REPLACE INTO robot VALUES(1,?,?)",
                        (json.dumps(x), time.time()),
                    )
                    out = {"ok": True}
                else:
                    self.reply({"loi": "Khong tim thay"}, 404)
                    return
            self.reply(out)
        except (ValueError, KeyError, TypeError) as e:
            self.reply({"loi": str(e)}, 400)


if __name__ == "__main__":
    print("Web: http://127.0.0.1:8080")
    ThreadingHTTPServer(
        (os.getenv("XE_BIND", "127.0.0.1"), 8080), Handler
    ).serve_forever()
