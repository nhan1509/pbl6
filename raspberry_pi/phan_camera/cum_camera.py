import math, time


class CumCamera:
    def __init__(self, uno, khoa, cfg):
        self.uno, self.khoa, self.cfg = uno, khoa, cfg
        self.tu_the_hien_tai = None
        self.goc_z_da_xac_nhan = bool(getattr(uno, "la_mo_phong", False))

    def doi(self, command):
        self.khoa.kiem_tra()
        return self.uno.lenh(command)

    def home(self, xac_nhan_dat_tay=False):
        """API home cu: chi ghi nhan goc da dat tay, khong chay motor."""
        if xac_nhan_dat_tay is not True:
            raise ValueError("Đặt Z tại mốc gốc bằng tay rồi xác nhận Z = 0 trên web")
        self.goc_z_da_xac_nhan = False
        self.tu_the_hien_tai = None
        result = self.doi("SET_ZERO")
        self.goc_z_da_xac_nhan = True
        return result

    def tu_the(self, z, pan, tilt):
        if not self.goc_z_da_xac_nhan:
            raise ValueError("Chưa xác nhận gốc Z đặt tay")
        for val, lo, hi in [
            (z, 0, self.cfg["z_max_mm"]),
            (pan, self.cfg["pan_min"], self.cfg["pan_max"]),
            (tilt, self.cfg["tilt_min"], self.cfg["tilt_max"]),
        ]:
            if (
                not isinstance(val, (float, int))
                or not math.isfinite(val)
                or not lo <= val <= hi
            ):
                raise ValueError("Tu the vuot gioi han")
        try:
            self.doi(f"POSE {z:.2f} {pan:.2f} {tilt:.2f}")
        except Exception:
            self.goc_z_da_xac_nhan = False
            self.tu_the_hien_tai = None
            raise
        end = time.monotonic() + self.cfg["on_dinh_s"]
        while time.monotonic() < end:
            self.khoa.kiem_tra()
            time.sleep(0.05)

        self.tu_the_hien_tai = {"z": z, "pan": pan, "tilt": tilt}
