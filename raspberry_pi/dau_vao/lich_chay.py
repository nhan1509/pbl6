"""Lịch tại Pi, bật rõ trong JSON; ghi slot trước khi phát, không replay sau restart.
Bỏ qua giờ đã lỡ. Đồng hồ Pi phải đúng; mặc định Asia/Ho_Chi_Minh.
"""

import sqlite3, json, uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from ..dung_chung.kieu_du_lieu import Lenh


class LichChay:
    def __init__(self, cfg, path, nhan):
        self.cfg, self.path, self.nhan = cfg, path, nhan
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE IF NOT EXISTS slots(k TEXT PRIMARY KEY)")

    def tick(self, now=None):
        if not self.cfg.get("bat", False):
            return
        now = now or datetime.now(ZoneInfo(self.cfg.get("mui_gio", "Asia/Ho_Chi_Minh")))
        for item in self.cfg.get("lich", []):
            if item["gio"] != now.strftime("%H:%M"):
                continue
            key = now.strftime("%Y-%m-%d") + "/" + item["id"]
            with sqlite3.connect(self.path) as c:
                inserted = c.execute(
                    "INSERT OR IGNORE INTO slots VALUES(?)", (key,)
                ).rowcount
            if inserted:
                self.nhan(
                    Lenh(uuid.uuid4().hex, "BAT_DAU_CHUYEN", {"tram": item["tram"]})
                )
