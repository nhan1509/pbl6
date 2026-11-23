# Sửa chức năng ở đâu?
| Muốn sửa | File |
|---|---|
| PD/bám line/encoder/siêu âm/cua | esp32_line_3sensor_ultrasonic_avoid/*.ino |
| Lệnh Pi, giữ dừng, watchdog, giới hạn PWM cuối | giao_tiep_pi.h + giao_tiep_pi_impl.h |
| Serial ESP32 | raspberry_pi/phan_xe/ket_noi_esp32.py |
| Vùng đỏ/END, màu và hình dạng | nhan_vach_do.py + cau_hinh/xe.json |
| Camera trạm, frame mới | camera_tram.py |
| Tiếp cận/dừng/rời trạm | xe_esp32.py |
| Thứ tự 6 trạm/END | cau_hinh/tuyen.json |
| Quyết định sau chụp/lỗi/tạm dừng | dieu_phoi/bo_dieu_phoi.py |
| Góc phải/trái, Z, tư thế về | camera.json.quet |
| Trình tự chụp hai bên | phan_camera/tac_vu.py |
| Model/YOLO | phan_camera/nhan_dien_benh.py + mo_hinh/ |
| Camera lá USB | phan_camera/camera_usb.py |
| Serial Uno | dung_chung/quan_ly_uno.py |
| Chân và chuyển động Z/servo | arduino/dieu_khien_he_thong/ |
| Lưu ảnh/gửi lại | ket_noi_server/gui_ket_qua.py |
| API/SQLite | may_chu/chay_server.py |
| Giao diện | web/ |
| Cách nối module | raspberry_pi/main.py |

## Cơ cấu Uno ULN2003 (bản cập nhật)

| Muốn sửa | File / nơi sửa | TV |
|---|---|---|
| Chân Pan/Tilt/IN1–IN4, half-step/mm, hành trình | arduino/dieu_khien_he_thong/chan_va_gioi_han.h | TV2 |
| Chuỗi pha hoặc chiều quay motor Z | arduino/dieu_khien_he_thong/dong_co_z.cpp; DAO_CHIEU_Z trong cấu hình chân | TV2 |
| HOME, POSE, dừng, timeout, lỗi cơ cấu | arduino/dieu_khien_he_thong/phan_camera.cpp | TV2 |
| Thử servo rời | Mở project kiem_tra_phan_cung/thu_servo | TV2 |
| Thử motor bước rời | Mở project kiem_tra_phan_cung/thu_stepper | TV2 |
| Đấu dây | tai_lieu/so_do_dau_day/ và HUONG_DAN_SUA_UNO_ULN2003.md | TV2 |

| Hiệu chuẩn Z bằng thước, không tính hộp số | kiem_tra_phan_cung/hieu_chuan_z/src/main.cpp và HIEU_CHUAN_Z_DE_NHAT.md | TV2 |
