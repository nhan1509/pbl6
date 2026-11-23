"""Composition root: chỉ khởi tạo/nối thành phần. Sửa hành vi ở dieu_phoi/."""

import argparse, json, os, time, queue, itertools
from pathlib import Path
from .dung_chung.quan_ly_uno import Uno, UnoMoPhong
from .dung_chung.khoa_chuyen_dong import KhoaChuyenDong
from .phan_xe.mo_phong import XeMoPhong
from .phan_xe.chua_ghep import XeChuaGhep
from .phan_xe.xe_esp32 import XeESP32
from .phan_xe.ket_noi_esp32 import KetNoiESP32
from .phan_xe.camera_tram import CameraTram
from .phan_camera.camera_mo_phong import CameraMoPhong
from .phan_camera.camera_usb import CameraUSB
from .phan_camera.cum_camera import CumCamera
from .phan_camera.nhan_dien_benh import NhanDien
from .phan_camera.tac_vu import TacVu
from .phan_camera.dich_vu_camera import DichVuCamera
from .phan_camera.xem_truc_tiep import XemTrucTiep
from .dieu_phoi.bo_dieu_phoi import BoDieuPhoi
from .dau_vao.lich_chay import LichChay
from .ket_noi_server.gui_ket_qua import HangDoiKetQua
from .ket_noi_server.ket_noi import KetNoi

ROOT = Path(__file__).resolve().parents[1]


def main():
    cfg = json.loads((ROOT / "cau_hinh/camera.json").read_text())
    parser = argparse.ArgumentParser()
    parser.add_argument("--che-do", choices=("mo-phong", "webcam", "xe-that"))
    parser.add_argument("--camera-index", type=int)
    parser.add_argument('--xac-nhan-start',action='store_true',help='Đã đặt xe tại START; chỉ cho một chuyến thật')
    parser.add_argument('--xac-nhan-phan-cung',action='store_true',help='Cho phép dùng phần cứng thật trong lượt chạy này')
    parser.add_argument('--dung-nguong-mac-dinh',action='store_true',help='Chạy với ngưỡng hiện có dù chưa hoàn tất hiệu chỉnh; không đổi cờ da_hieu_chinh')
    args = parser.parse_args()
    mode = args.che_do or ("mo-phong" if cfg["mo_phong"] else "xe-that")
    fake = mode == "mo-phong"
    simulated_motion = mode != "xe-that"
    index = cfg["camera_usb"]["index"] if args.camera_index is None else args.camera_index
    if isinstance(index,int) and index < 0:
        parser.error("--camera-index phải >= 0")
    if mode == "xe-that" and not cfg["phan_cung_da_xac_nhan"] and not args.xac_nhan_phan_cung:
        raise RuntimeError("Chưa xác nhận phần cứng")
    xe_cfg=json.loads((ROOT/'cau_hinh/xe.json').read_text())
    tuyen=json.loads((ROOT/'cau_hinh/tuyen.json').read_text())
    if mode=='xe-that':
        if not xe_cfg['da_hieu_chinh'] and not args.dung_nguong_mac_dinh:
            raise RuntimeError('Chưa hiệu chỉnh mốc, camera, tốc độ và quãng dừng trong xe.json')
        if not args.xac_nhan_start:
            raise RuntimeError('Đặt xe tại START và dùng --xac-nhan-start')
        leaf=index
        if xe_cfg['camera'].get('loai') != 'picamera2':
            raise RuntimeError('Camera trạm phải là Pi Camera CSI qua Picamera2')
        if cfg['serial']==xe_cfg['serial']:
            raise RuntimeError('Uno và ESP32 phải là hai cổng Serial riêng')
    events = queue.SimpleQueue()
    commands = queue.PriorityQueue()
    count = itertools.count()

    def nhan(l):
        commands.put(
            (0 if l.loai in {"DUNG", "TAM_DUNG", "HUY_VA_VE"} else 1, next(count), l)
        )

    out = Path(os.getenv("XE_PI_DATA", str(ROOT / "du_lieu_pi"))).resolve()
    out.mkdir(exist_ok=True)
    outbox = HangDoiKetQua(out / "cho_gui")
    net = KetNoi(cfg["server"], os.environ["XE_TOKEN"], nhan, outbox)
    uno = UnoMoPhong() if simulated_motion else Uno(cfg["serial"])
    cam = None
    live = None
    service = None
    xe = None
    try:
        if not simulated_motion:
            print('Khoi dong: kiem tra Uno PING...', flush=True)
            if uno.lenh('PING', timeout=5) != 'PONG':
                raise RuntimeError('Uno khong tra PONG; kiem tra firmware/cap USB')
        if simulated_motion:
            xe=XeMoPhong(events.put)
        else:
            print('Khoi dong phien ESP32 moi va camera CSI...', flush=True)
            net_xe=KetNoiESP32(xe_cfg['serial'], reset_on_open=True)
            try:
                cam_tram=CameraTram(xe_cfg)
                xe=XeESP32(net_xe,cam_tram,xe_cfg,tuyen,events.put,args.xac_nhan_start)
            except Exception:
                net_xe.close()
                raise
        khoa = KhoaChuyenDong(xe)
        uno.check = khoa.kiem_tra
        print('Dang nap model nhan dien...', flush=True)
        ai = NhanDien(str(ROOT / cfg["model"]), fake)
        usb = cfg["camera_usb"]
        print('Dang mo camera USB...', flush=True)
        cam = CameraMoPhong() if fake else CameraUSB(index, usb["width"], usb["height"])
        if not fake:
            if not cam.preview().startswith(b'\xff\xd8'):
                raise RuntimeError('Camera USB khong tra JPEG hop le; chua cho chay xe')
        cum = CumCamera(uno, khoa, cfg)
        task = TacVu(cum, cam, khoa, out, outbox.luu, cfg, ai)
        live = XemTrucTiep(cam, net.post)
        service = DichVuCamera(task, events.put, live.khoa, uno)
        khoa.bi_huy = lambda: service.cancel.is_set()
        z_file = out / "z_quet.json"
        z_quet = json.loads(z_file.read_text()) if z_file.exists() else cfg["quet"]["z_mac_dinh"]

        def luu_z(z):
            tmp = z_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(z))
            tmp.replace(z_file)

        def truoc_chuyen():
            if mode == 'xe-that' and not cum.goc_z_da_xac_nhan:
                raise RuntimeError('Dat Z dung moc goc va bam Xac nhan Z=0 tren web truoc khi bat dau chuyen')

        dp = BoDieuPhoi(xe, service, outbox.luu, z_quet, cfg["z_max_mm"], luu_z, truoc_chuyen)
        lich = LichChay(
            json.loads((ROOT / "cau_hinh/lich_chay.json").read_text()),
            out / "lich.db",
            nhan,
        )
        net.start()
        live.start()
        if mode == 'xe-that':
            print('XE THAT: START -> 6 tram -> END. Cho xac nhan Z=0 va Bat dau chuyen tren web.', flush=True)
            if not xe_cfg['da_hieu_chinh']:
                print('Nguong dung CHUA HIEU CHINH: dung gia tri hien co; da_hieu_chinh van false.', flush=True)
        last_state = None
        while True:
            lich.tick()
            # Lệnh dừng ưu tiên hơn sự kiện hoàn thành để không tự chạy tiếp khi user vừa dừng.
            for _ in range(20):
                try:
                    dp.nhan(commands.get_nowait()[2])
                except queue.Empty:
                    break
            for _ in range(20):
                try:
                    dp.su_kien(events.get_nowait())
                except queue.Empty:
                    break
            dp.tick()
            state = (dp.state.value, dp.nv.hien_tai(), getattr(xe,'phase',''))
            if state != last_state:
                print('CHUYEN:', state, flush=True)
                last_state = state
            net.status = dict(dp.trang_thai(), xe_san_sang=xe.da_khoa(), mo_phong=fake, mo_phong_chuyen_dong=simulated_motion, che_do=mode, anh_cho_gui=outbox.so_anh(), da_hieu_chinh=xe_cfg['da_hieu_chinh'], dung_nguong_chua_hieu_chinh=mode=='xe-that' and not xe_cfg['da_hieu_chinh'], goc_z_da_xac_nhan=cum.goc_z_da_xac_nhan, esp32=getattr(xe,'status',None))
            time.sleep(0.02)
    finally:
        if xe:
            xe.close()
        if service:
            service.close()
        if live:
            live.close()
        net.close()
        uno.close()
        if cam and (not service or not service.ban()):
            cam.close()


if __name__ == "__main__":
    main()
