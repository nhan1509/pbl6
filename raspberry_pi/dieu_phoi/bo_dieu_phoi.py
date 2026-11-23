"""NƠI DUY NHẤT quyết định hành động. Chỉ gọi tick/nhan/su_kien từ main thread."""

import math, time, uuid
from .trang_thai import TrangThai as T
from .quy_tac import kiem_tra, CAMERA
from .quan_ly_nhiem_vu import NhiemVu


class BoDieuPhoi:
    def __init__(self, xe, camera, luu, z_quet=0, z_max_mm=100, luu_z=None, truoc_chuyen=None):
        self.xe, self.camera, self.luu = xe, camera, luu
        self.state = T.SAN_SANG
        self.nv = NhiemVu()
        self.ma = None
        self.lenh = None
        self.sau_dung = None
        self.han = 0
        self.auto = False
        self.fault = False
        self.z_max_mm, self.luu_z = z_max_mm, luu_z
        self.z_quet = self._kiem_tra_z(z_quet)
        self.truoc_chuyen = truoc_chuyen

    def _kiem_tra_z(self, z):
        if type(z) not in (int, float) or not math.isfinite(z) or not 0 <= z <= self.z_max_mm:
            raise ValueError(f"Z quét phải nằm trong 0–{self.z_max_mm} mm")
        return z

    def _ket_qua(self, ma, ket_qua=None, loi=None):
        self.luu({"id": ma, "ket_qua": ket_qua or {}, "loi": loi})

    def _moi(self):
        self.ma = uuid.uuid4().hex
        return self.ma

    def _dung(self, action):
        self.sau_dung = action
        self.state = T.DANG_DUNG
        self.han = time.monotonic() + 15
        self.xe.dung(self._moi())

    def nhan(self, l):
        # Đổi thông số quét không đổi trạng thái xe và không gọi Uno.
        if l.loai == "DAT_Z_QUET":
            try:
                z = self._kiem_tra_z(l.tham_so.get("z"))
                if self.luu_z is not None:
                    self.luu_z(z)
                self.z_quet = z
                self._ket_qua(l.ma, {"z_quet_ke_tiep_mm": z, "da_di_chuyen_truc_z": False})
            except (ValueError, OSError) as e:
                self._ket_qua(l.ma, loi=str(e))
            return
        try:
            if self.fault:
                if l.loai in {"DUNG", "TAM_DUNG"}:
                    self.xe.dung(self._moi())
                    self._ket_qua(l.ma, {"da_yeu_cau_dung": True, "van_dang_loi": True})
                    return
                raise ValueError(
                    "Lỗi đã chốt: kiểm tra và khởi động lại trước khi di chuyển"
                )
            kiem_tra(l, self.state)
            if hasattr(self.xe,'bat_dau_tuyen') and l.loai=='HUY_VA_VE':
                raise ValueError('Chưa có tuyến về; dùng Tạm dừng để giữ xe tại chỗ')
            if l.loai in {"DUNG", "TAM_DUNG", "HUY_VA_VE"}:
                if self.lenh:
                    self._ket_qua(self.lenh.ma, loi="Bị thay thế bởi yêu cầu dừng/hủy")
                self.camera.huy()
                self.lenh = l
                self.auto = False
                if l.loai == "HUY_VA_VE":
                    self.nv.huy()
                self._dung("ve" if l.loai == "HUY_VA_VE" else "nghi")
                return
            # Adapter xe thật chỉ hỗ trợ tuyến một chiều đã chốt.
            if hasattr(self.xe, 'bat_dau_tuyen'):
                if l.loai in {'DI_DEN_TRAM','HUY_VA_VE'}:
                    raise ValueError('Chưa có tuyến về/định vị để nhảy trạm; dùng Tạm dừng')
                if l.loai=='BAT_DAU_CHUYEN':
                    if self.truoc_chuyen:
                        self.truoc_chuyen()
                    self.xe.bat_dau_tuyen(l.tham_so.get('tram'))
            self.lenh = l
            if l.loai in CAMERA:
                self.auto = False
                self._dung("camera")
            elif l.loai == "BAT_DAU_CHUYEN":
                self.nv.bat_dau(l.ma, l.tham_so.get("tram"))
                self._di_tiep()
                self._ket_qua(l.ma, {"chap_nhan_chuyen": True})
                self.lenh = None
            elif l.loai == "DI_DEN_TRAM":
                self.nv.bat_dau(l.ma, [l.tham_so.get("tram")])
                self._di_tiep()
                self._ket_qua(l.ma, {"chap_nhan_di_tram": True})
                self.lenh = None
            elif l.loai == "TIEP_TUC":
                if not self.nv.hien_tai() and not (self.nv.ma_chuyen and hasattr(self.xe,"den_end")):
                    raise ValueError("Không có nhiệm vụ để tiếp tục")
                self._di_tiep()
                self._ket_qua(l.ma, {"tiep_tuc": True})
                self.lenh = None
        except Exception as e:
            self._ket_qua(l.ma, loi=str(e))
            if self.lenh is l:
                self.lenh = None
            if self.state in {T.DANG_DUNG, T.DANG_DI, T.DANG_DI_END, T.DANG_VE}:
                self.loi(str(e))

    def _di_tiep(self):
        if self.camera.ban():
            raise RuntimeError("Camera chưa kết thúc công việc cũ")
        tram = self.nv.hien_tai()
        if tram is None:
            if hasattr(self.xe,'den_end'):
                self.state=T.DANG_DI_END
                self.han=time.monotonic()+300
                self.xe.den_end(self._moi())
            else:
                self.state = T.SAN_SANG
            return
        self.state = T.DANG_DI
        self.han = time.monotonic() + 300
        self.xe.di_den(self._moi(), tram)

    def _bat_camera(self):
        if not self.xe.da_khoa():
            raise RuntimeError("Xe chưa khóa bánh")
        data = (
            {"loai": "quet", "tram": self.nv.hien_tai(), "ma_chuyen": self.nv.ma_chuyen}
            if self.auto
            else dict(self.lenh.tham_so, loai=self.lenh.loai)
        )
        if data["loai"] == "quet":
            data["z"] = self.z_quet  # Chốt một lần cho cả cặp ảnh.
        self.state = T.DANG_CAMERA
        self.han = time.monotonic() + (420 if data["loai"] == "quet" else 150)
        self.camera.bat_dau(self._moi(), data)

    def su_kien(self, e):
        if e.loai == "LOI_XE":
            self.loi(str(e.du_lieu))
            return
        if e.ma != self.ma:
            return  # phản hồi cũ không được làm xe chạy tiếp
        try:
            if e.loai == "DA_DUNG" and self.state == T.DANG_DUNG:
                if not self.xe.da_khoa():
                    raise RuntimeError("Xác nhận dừng nhưng không khóa bánh")
                self.sau_dung = ("da_dung", self.sau_dung)
            elif e.loai == "DEN_TRAM" and self.state == T.DANG_DI:
                self.auto = True
                self._bat_camera()
            elif e.loai == "CAMERA_XONG" and self.state == T.DANG_CAMERA:
                self._ket_qua(self.lenh.ma if self.lenh else e.ma, e.du_lieu)
                self.lenh = None
                if self.auto:
                    self.nv.vi_tri += 1
                    self._di_tiep()
                else:
                    self.state = T.TAM_DUNG
            elif e.loai == "CAMERA_LOI":
                self.loi(str(e.du_lieu))
            elif e.loai == "DEN_END" and self.state == T.DANG_DI_END:
                if not self.xe.da_khoa():
                    raise RuntimeError('END chưa xác nhận giữ dừng')
                self._ket_qua(e.ma, {'ket_thuc_chuyen':True,'vi_tri':'END'})
                self.nv.huy()
                self.auto=False
                self.state=T.SAN_SANG
            elif e.loai == "DA_VE" and self.state == T.DANG_VE:
                if self.lenh:
                    self._ket_qua(self.lenh.ma, {"da_ve": True})
                    self.lenh = None
                self.state = T.SAN_SANG
        except Exception as ex:
            self.loi(str(ex))

    def tick(self):
        try:
            self.xe.cap_nhat()
            if (
                self.state == T.DANG_DUNG
                and isinstance(self.sau_dung, tuple)
                and not self.camera.ban()
            ):
                action = self.sau_dung[1]
                self.sau_dung = None
                if action == "camera":
                    self._bat_camera()
                elif action == "ve":
                    self.state = T.DANG_VE
                    self.han = time.monotonic() + 300
                    self.xe.ve(self._moi())
                else:
                    self.state = T.TAM_DUNG
                    if self.lenh:
                        self._ket_qua(self.lenh.ma, {"da_dung": True})
                        self.lenh = None
            if (
                self.state in {T.DANG_DUNG, T.DANG_DI, T.DANG_DI_END, T.DANG_CAMERA, T.DANG_VE}
                and time.monotonic() > self.han
            ):
                self.loi("Quá thời gian cho phép")
        except Exception as e:
            self.loi(str(e))

    def loi(self, msg):
        print("LOI CHUYEN:", msg, flush=True)
        self.camera.huy()
        self.fault = True
        self.state = T.LOI
        self._moi()
        try:
            self.xe.dung(self.ma)
        except Exception:
            pass
        self._ket_qua(self.lenh.ma if self.lenh else uuid.uuid4().hex, loi=msg)
        self.lenh = None

    def trang_thai(self):
        return {
            "trang_thai": self.state.value,
            "z_quet_ke_tiep_mm": self.z_quet,
            "z_max_mm": self.z_max_mm,
            "tram": self.nv.hien_tai(),
            "ma_chuyen": self.nv.ma_chuyen,
        }
