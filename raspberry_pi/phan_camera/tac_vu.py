"""Chụp và nhận diện từng JPEG ngay trên Pi trước khi đồng bộ."""

import os
import time
import uuid
from pathlib import Path


class TacVu:
    def __init__(self, cum, camera, khoa, output, luu, cfg, ai):
        self.ai = ai
        self.cum, self.camera, self.khoa = cum, camera, khoa
        self.output, self.luu, self.cfg = Path(output), luu, cfg
        self.output.mkdir(parents=True, exist_ok=True)

    def _chup(self, x, ma_quet, ben):
        self.khoa.kiem_tra()
        used = 0
        for p in self.output.glob("*.jpg"):
            try:
                used += p.stat().st_size
            except FileNotFoundError:
                pass  # Sender đã nhận ACK và vừa xóa ảnh.
        if used >= 190 * 1024 * 1024:
            raise RuntimeError("Bộ đệm ảnh đầy: dừng quét, chờ gửi ảnh")
        aid = uuid.uuid4().hex
        path = self.output / (aid + ".jpg")
        tmp = self.output / (aid + ".part.jpg")
        try:
            self.camera.chup(tmp)
            if not 0 < tmp.stat().st_size <= 6_000_000:
                raise ValueError("JPEG rỗng hoặc vượt 6 MB")
            with tmp.open("rb") as f:
                os.fsync(f.fileno())
            tmp.replace(path)
            if os.name == "posix":
                fd = os.open(self.output, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            a = dict(anh_id=aid, anh=str(path), tram=x.get("tram", "thu_tay"),
                     ma_chuyen=x.get("ma_chuyen"), ma_quet=ma_quet, ben=ben,
                     time=time.time(), tu_the=self.cum.tu_the_hien_tai)
            # Lưu ảnh trước suy luận; lỗi AI vẫn giữ ảnh và hiển thị lỗi.
            self.khoa.kiem_tra()
            loi = None
            try:
                a.update(self.ai.chay(path))
            except Exception as e:
                loi = f"Nhận diện trên Pi thất bại: {e}"
            self.luu({"id": aid, "ket_qua": {"anh": [a]}, "loi": loi})
            if loi and not self.cfg.get('cho_di_tiep_khi_loi_ai',False):
                raise RuntimeError(loi)
        finally:
            tmp.unlink(missing_ok=True)
        self.khoa.kiem_tra()
        return aid

    def thuc_hien(self, x):
        self.khoa.kiem_tra()
        kind = x["loai"]
        if kind == "home":
            self.cum.home(x.get("xac_nhan_dat_tay") is True)
            return {"goc_z_dat_tay": True, "da_di_chuyen_z": False}
        if kind == "tu_the":
            self.cum.tu_the(x["z"], x["pan"], x["tilt"])
            return {"tu_the": x}
        ma_quet = uuid.uuid4().hex
        if kind == "chup":
            ids = [self._chup(x, ma_quet, "thu_tay")]
        elif kind == "quet":
            q = self.cfg["quet"]
            ids = []
            if not self.cum.goc_z_da_xac_nhan:
                raise RuntimeError("Xác nhận gốc Z đặt tay trên web trước khi quét")
            for ben in ("phai", "trai"):
                self.cum.tu_the(x["z"], q["pan_" + ben], q["tilt"])
                ids.append(self._chup(x, ma_quet, ben))
            self.cum.tu_the(**dict(q["tu_the_ve"], z=x["z"]))
        else:
            raise ValueError("Tác vụ camera không hợp lệ")
        return {"ma_quet": ma_quet, "anh_da_luu": ids, "so_anh": len(ids)}
