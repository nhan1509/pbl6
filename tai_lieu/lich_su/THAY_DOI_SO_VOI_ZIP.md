# Giữ lại code từ hai ZIP

- 50 file gốc giữ nguyên byte, 19 file gốc chỉnh sửa; không xóa file gốc.
- Không viết lại PD/encoder/siêu âm/né vật. Chỉ thêm gate PWM/control/parser cho chế độ Pi.
- Giữ firmware Uno nguyên bản. `dong_co_xe.h` cũ không dùng cho bánh trong kiến trúc ESP32.
- Giữ server HTTP/SQLite, outbox và web camera; chỉ đổi mặc định tuyến và ghi chú UI.
- Thêm thư mục xe thật, detector, công cụ hiệu chỉnh và tests.
- `README_CAMERA_GOC.md` giữ nguyên README camera ban đầu để đối chiếu.
- Patch văn bản: `patches/thay_doi_so_voi_hai_zip.patch`.

| Nguồn | File | Tình trạng |
|---|---|---|
| Camera | `.gitignore` | Giữ nguyên |
| Camera | `CAY_THU_MUC.txt` | Chỉnh sửa |
| Camera | `CHAY_THU_WEBCAM_USB.md` | Giữ nguyên |
| Camera | `DANH_MUC_HAM.csv` | Giữ nguyên |
| Camera | `HUONG_DAN_PHAN_CUNG.md` | Chỉnh sửa |
| Camera | `KIEM_CHUNG.md` | Giữ nguyên |
| Camera | `README.md` | Chỉnh sửa |
| Camera | `SUA_CHUC_NANG_O_DAU.md` | Chỉnh sửa |
| Camera | `arduino/dieu_khien_he_thong/PHAN_XE.md` | Giữ nguyên |
| Camera | `arduino/dieu_khien_he_thong/chan_va_gioi_han.h` | Giữ nguyên |
| Camera | `arduino/dieu_khien_he_thong/dieu_khien_he_thong.ino` | Giữ nguyên |
| Camera | `arduino/dieu_khien_he_thong/dong_co_xe.h` | Giữ nguyên |
| Camera | `arduino/dieu_khien_he_thong/phan_camera.cpp` | Giữ nguyên |
| Camera | `arduino/dieu_khien_he_thong/phan_camera.h` | Giữ nguyên |
| Camera | `cau_hinh/camera.json` | Chỉnh sửa |
| Camera | `cau_hinh/lich_chay.json` | Chỉnh sửa |
| Camera | `giao_uoc_chung/GHEP_CODE.md` | Chỉnh sửa |
| Camera | `giao_uoc_chung/LUONG_VA_HOP_DONG.md` | Chỉnh sửa |
| Camera | `giao_uoc_chung/PHAN_CONG.md` | Chỉnh sửa |
| Camera | `kiem_tra/test_dieu_phoi.py` | Giữ nguyên |
| Camera | `kiem_tra/test_he_thong.py` | Chỉnh sửa |
| Camera | `kiem_tra/test_outbox.py` | Giữ nguyên |
| Camera | `may_chu/__init__.py` | Giữ nguyên |
| Camera | `may_chu/chay_server.py` | Giữ nguyên |
| Camera | `mo_hinh/DAT_MODEL.md` | Giữ nguyên |
| Camera | `raspberry_pi/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/dau_vao/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/dau_vao/lenh_tu_web.py` | Giữ nguyên |
| Camera | `raspberry_pi/dau_vao/lich_chay.py` | Giữ nguyên |
| Camera | `raspberry_pi/dieu_phoi/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/dieu_phoi/bo_dieu_phoi.py` | Chỉnh sửa |
| Camera | `raspberry_pi/dieu_phoi/quan_ly_nhiem_vu.py` | Giữ nguyên |
| Camera | `raspberry_pi/dieu_phoi/quy_tac.py` | Chỉnh sửa |
| Camera | `raspberry_pi/dieu_phoi/trang_thai.py` | Chỉnh sửa |
| Camera | `raspberry_pi/dung_chung/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/dung_chung/khoa_chuyen_dong.py` | Giữ nguyên |
| Camera | `raspberry_pi/dung_chung/kieu_du_lieu.py` | Giữ nguyên |
| Camera | `raspberry_pi/dung_chung/quan_ly_uno.py` | Giữ nguyên |
| Camera | `raspberry_pi/ket_noi_server/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/ket_noi_server/gui_ket_qua.py` | Giữ nguyên |
| Camera | `raspberry_pi/ket_noi_server/ket_noi.py` | Giữ nguyên |
| Camera | `raspberry_pi/main.py` | Chỉnh sửa |
| Camera | `raspberry_pi/phan_camera/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/camera_mo_phong.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/camera_usb.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/cum_camera.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/dich_vu_camera.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/nhan_dien_benh.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_camera/tac_vu.py` | Chỉnh sửa |
| Camera | `raspberry_pi/phan_camera/xem_truc_tiep.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_xe/README.md` | Giữ nguyên |
| Camera | `raspberry_pi/phan_xe/__init__.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_xe/chua_ghep.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_xe/giao_dien.py` | Giữ nguyên |
| Camera | `raspberry_pi/phan_xe/mo_phong.py` | Chỉnh sửa |
| Camera | `requirements.txt` | Chỉnh sửa |
| Camera | `web/PHAN_XE.md` | Giữ nguyên |
| Camera | `web/dieu_khien_chuyen/lenh.js` | Chỉnh sửa |
| Camera | `web/phan_camera/index.html` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/CONTROL_REVIEW.md` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/ENCODER_MONITOR.md` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/README.md` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/RobotTypes.h` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/SONAR_FILTER_NOTES.md` | Giữ nguyên |
| Xe | `esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino` | Chỉnh sửa |
| Xe | `tests/esp32_avoid/Arduino.h` | Giữ nguyên |
| Xe | `tests/esp32_avoid/encoder_monitor.cpp` | Giữ nguyên |
| Xe | `tests/esp32_avoid/prototype_order.cpp` | Giữ nguyên |
| Xe | `tests/esp32_avoid/test.cpp` | Giữ nguyên |
