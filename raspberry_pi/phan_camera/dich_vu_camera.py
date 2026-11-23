"""Camera bất đồng bộ; mỗi lúc chỉ một tác vụ sở hữu camera."""

import threading
from ..dung_chung.kieu_du_lieu import SuKien


class DichVuCamera:
    def __init__(self, tac_vu, phat, khoa_camera, uno):
        self.tac_vu, self.phat, self.khoa, self.uno = tac_vu, phat, khoa_camera, uno
        self.cancel = threading.Event()
        self.worker = None
        self.running = threading.Event()

    def ban(self):
        return self.running.is_set()

    def bat_dau(self, ma, data):
        if self.ban():
            raise RuntimeError("Camera bận")
        self.cancel.clear()
        self.running.set()

        def run():
            try:
                with self.khoa:
                    if self.cancel.is_set():
                        self.running.clear()
                        return
                    result = self.tac_vu.thuc_hien(data)
                self.running.clear()
                if not self.cancel.is_set():
                    self.phat(SuKien(ma, "CAMERA_XONG", result))
            except Exception as e:
                self.tac_vu.cum.goc_z_da_xac_nhan = False
                try:
                    self.uno.dung_khan()
                except Exception:
                    pass
                self.running.clear()
                if not self.cancel.is_set():
                    self.phat(SuKien(ma, "CAMERA_LOI", str(e)))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def huy(self):
        self.cancel.set()
        if self.ban():
            self.tac_vu.cum.tu_the_hien_tai = None
            self.tac_vu.cum.goc_z_da_xac_nhan = False
            self.uno.dung_khan()

    def close(self):
        self.huy()
        if self.worker:
            self.worker.join(timeout=5)
