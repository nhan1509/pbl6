"""Network worker không chạy trong vòng điều phối; mất mạng không chặn dừng."""

import json, urllib.request, threading, time
from ..dau_vao.lenh_tu_web import giai_ma


class KetNoi:
    def __init__(self, url, token, nhan, outbox):
        self.url, self.token, self.nhan, self.outbox = url, token, nhan, outbox
        self.status = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

        self.sender = threading.Thread(target=self.gui_anh, daemon=True)

    def post(self, path, x):
        req = urllib.request.Request(
            self.url + path,
            data=json.dumps(x).encode(),
            headers={
                "Authorization": "Bearer " + self.token,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=3) as r:
            return json.load(r)

    def run(self):
        while not self.stop.is_set():
            try:
                job = self.post("/api/nhan_lenh", {})
                if job:
                    self.nhan(giai_ma(job))
                self.post("/api/robot", self.status)
            except Exception as e:
                print("Mạng:", e, flush=True)
            self.stop.wait(0.2)

    def gui_anh(self):
        delay = 1
        while not self.stop.is_set():
            try:
                sent = self.outbox.gui_mot(self.post)
                delay = 1
                if not sent:
                    self.stop.wait(0.2)
            except Exception as e:
                print("Ảnh còn trong hàng đợi:", e, flush=True)
                self.stop.wait(delay)
                delay = min(30, delay * 2)

    def start(self):
        self.thread.start()
        self.sender.start()

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(timeout=10)
        if self.sender.is_alive():
            self.sender.join(timeout=10)
