import unittest, time, tempfile, queue, threading, json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from raspberry_pi.dung_chung.kieu_du_lieu import Lenh, SuKien
from raspberry_pi.dieu_phoi.bo_dieu_phoi import BoDieuPhoi
from raspberry_pi.dieu_phoi.trang_thai import TrangThai as T
from raspberry_pi.phan_xe.mo_phong import XeMoPhong


class Cam:
    def __init__(self, q):
        self.q = q
        self.running = False
        self.calls = []
        self.cancelled = False

    def ban(self):
        return self.running

    def bat_dau(self, ma, data):
        self.running = True
        self.calls.append((ma, data))

    def huy(self):
        self.cancelled = True

    def done(self):
        ma, data = self.calls[-1]
        self.running = False
        self.q.put(SuKien(ma, "CAMERA_XONG", {"tram": data.get("tram")}))


class Test(unittest.TestCase):
    def setUp(self):
        self.q = queue.SimpleQueue()
        self.results = []
        self.xe = XeMoPhong(self.q.put)
        self.cam = Cam(self.q)
        self.dp = BoDieuPhoi(self.xe, self.cam, self.results.append)

    def pump(self, seconds=0.3):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.dp.tick()
            while not self.q.empty():
                self.dp.su_kien(self.q.get())
            time.sleep(0.005)

    def test_auto_two_stations(self):
        self.dp.nhan(Lenh("a", "BAT_DAU_CHUYEN", {"tram": ["1", "2"]}))
        self.pump()
        self.assertEqual(self.dp.state, T.DANG_CAMERA)
        self.cam.done()
        self.pump()
        self.assertEqual(self.cam.calls[-1][1]["tram"], "2")
        self.cam.done()
        self.pump()
        self.assertEqual(self.dp.state, T.SAN_SANG)

    def test_z_deferred_and_frozen_for_scan(self):
        self.dp.nhan(Lenh("a", "BAT_DAU_CHUYEN", {"tram": ["1", "2"]}))
        ma = self.dp.ma
        self.dp.nhan(Lenh("z1", "DAT_Z_QUET", {"z": 42}))
        self.assertEqual(self.dp.ma, ma)
        self.assertEqual(self.dp.state, T.DANG_DI)
        self.assertEqual(self.cam.calls, [])
        self.dp.nhan(Lenh("invalid", "DAT_Z_QUET", {"z": 101}))
        self.assertEqual(self.dp.state, T.DANG_DI)
        self.assertEqual(self.dp.z_quet, 42)
        self.pump()
        self.assertEqual(self.cam.calls[-1][1]["z"], 42)
        self.dp.nhan(Lenh("z2", "DAT_Z_QUET", {"z": 60}))
        self.assertEqual(self.cam.calls[-1][1]["z"], 42)
        self.cam.done()
        self.pump()
        self.assertEqual(self.cam.calls[-1][1]["tram"], "2")
        self.assertEqual(self.cam.calls[-1][1]["z"], 60)

    def test_stop_during_ai_no_resume(self):
        self.dp.nhan(Lenh("a", "BAT_DAU_CHUYEN", {"tram": ["1", "2"]}))
        self.pump()
        old = self.dp.ma
        self.dp.nhan(Lenh("b", "TAM_DUNG"))
        self.pump()
        self.assertEqual(self.dp.state, T.DANG_DUNG)
        self.cam.running = False
        self.dp.su_kien(SuKien(old, "CAMERA_XONG", {}))
        self.pump()
        self.assertEqual(self.dp.state, T.TAM_DUNG)
        self.assertEqual(len(self.cam.calls), 1)

    def test_pose_requires_stop(self):
        self.dp.nhan(Lenh("a", "BAT_DAU_CHUYEN", {"tram": ["1"]}))
        self.dp.nhan(Lenh("b", "tu_the", {"z": 10, "pan": 90, "tilt": 90}))
        self.assertEqual(len(self.cam.calls), 0)
        self.pump(0.1)
        self.assertEqual(self.cam.calls[0][1]["loai"], "tu_the")
        self.cam.done()
        self.pump(0.1)
        self.assertEqual(self.dp.state, T.TAM_DUNG)

    def test_return_cancel_route(self):
        self.dp.nhan(Lenh("a", "BAT_DAU_CHUYEN", {"tram": ["1"]}))
        self.dp.nhan(Lenh("b", "HUY_VA_VE"))
        self.pump(0.5)
        self.assertEqual(self.dp.state, T.SAN_SANG)
        self.assertIsNone(self.dp.nv.hien_tai())

    def test_stop_timeout(self):
        self.dp.nhan(Lenh("a", "TAM_DUNG"))
        self.dp.han = 0
        self.dp.tick()
        self.assertEqual(self.dp.state, T.LOI)

    def test_loi_khong_bi_xoa_bang_tam_dung(self):
        self.dp.loi("test")
        self.dp.nhan(Lenh("pause", "TAM_DUNG"))
        self.pump(0.1)
        self.dp.nhan(Lenh("go", "BAT_DAU_CHUYEN", {"tram": ["1"]}))
        self.assertEqual(self.dp.state, T.LOI)

    def test_schedule_once(self):
        from raspberry_pi.dau_vao.lich_chay import LichChay

        with tempfile.TemporaryDirectory() as d:
            results = []
            cfg = {"bat": True, "lich": [{"id": "am", "gio": "08:00", "tram": ["1"]}]}
            path = str(Path(d) / "db")
            now = datetime(2026, 10, 30, 8, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
            a = LichChay(cfg, path, results.append)
            a.tick(now)
            LichChay(cfg, path, results.append).tick(now)
            self.assertEqual(len(results), 1)

    def test_camera_one_photo(self):
        from raspberry_pi.phan_camera.tac_vu import TacVu
        from raspberry_pi.phan_camera.camera_mo_phong import CameraMoPhong

        class Khoa:
            def kiem_tra(self):
                pass

        class Cum:
            tu_the_hien_tai = {"z": 10}

            def tu_the(self, *a):
                raise AssertionError("Không được đổi góc khi chụp")

        with tempfile.TemporaryDirectory() as d:
            saved = []
            from raspberry_pi.phan_camera.nhan_dien_benh import NhanDien
            t = TacVu(Cum(), CameraMoPhong(), Khoa(), d, saved.append, {}, NhanDien("", True))
            result = t.thuc_hien({"loai": "chup", "tram": "1"})
            self.assertEqual(result["so_anh"], 1)
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["ket_qua"]["anh"][0]["ben"], "thu_tay")


if __name__ == "__main__":
    unittest.main()
