> Cấu hình Uno mới: không dùng nút E-stop/A4; xem KHONG_DUNG_ESTOP.md. Các nhắc tới E-stop bên dưới là mô tả phiên bản trước.

# Danh mục file → hàm → input/output → caller → TV → STATUS

**Nguồn:** toàn bộ project hiện hành, cập nhật Uno ULN2003 và camera CSI ngày 22/11/2026. Tài liệu không thay cho kiểm thử phần cứng.

## Cách đọc

1. Chọn FILE trước, đọc những hàm trong file đó.
2. Cột Input liệt kê tham số thật, không tính self. Với hàm không tham số vẫn có thể đọc camera, GPIO, globals hoặc thuộc tính đối tượng.
3. Output phân biệt return, file ghi ra, lệnh Serial, HTTP response và callback/sự kiện. `None`/`void` không đồng nghĩa hàm không làm gì.
4. Caller Python ghi theo luồng thực; C++ caller là callsite tĩnh cùng firmware cộng runtime/ngắt. Không tìm thấy caller không có nghĩa tự động xóa hàm.
5. TV1 = xe ESP32; TV2 = Pi/Uno/camera/AI/server/web. Đầu Serial hai bên phải cùng thống nhất.
6. Dấu `→` là chuyển dữ liệu/trạng thái thực; không phải mọi hàm đều có chuyển FSM. Hàm chỉ kiểm tra phải ghi không đổi.
7. Phạm vi: toàn bộ hàm Python sản xuất (kể cả nested), hàm C++ có implementation, handler web; thêm khai báo di sản. Không liệt kê mọi hàm unittest, hàm thư viện hoặc constructor dataclass được tự sinh.

## Không trộn các lớp STATUS

| Ký hiệu | Chủ sở hữu | Trạng thái / ý nghĩa |
|---|---|---|
| G | BoDieuPhoi.state trên Pi | SAN_SANG, DANG_DI, DANG_DUNG, DANG_CAMERA, TAM_DUNG, DANG_DI_END, LOI; DANG_VE chỉ nhánh demo/chưa có tuyến về thật |
| P | XeESP32.phase trên Pi | BOOT, IDLE, WAIT_RUN, SEEK, APPROACH, WAIT_STOP, WAIT_PAUSE, LEAVE, LOI. IDLE chỉ nghĩa adapter không có bước đang chờ, không phải tự động “chuyến xong” |
| E | mode trên ESP32 | MANUAL, FOLLOW_LINE, ABORTED và các mode né gốc. piHeld/piFault là cờ riêng; MANUAL trong Pi mode không cho tùy ý gửi F/A để chạy |
| U | Uno camera | mode RANH(0)/HOME_XUONG(1)/HOME_LUI(2)/DI_TU_THE(3), busy, homed, faultLatched. Không có enum SAN_SANG/DANG_CAMERA ở Uno |
| J | jobs.state của server | CHO, DANG_LAM, XONG, LOI, HET_HAN, DA_HUY; khác trạng thái robot |
| C | Dịch vụ camera | running/cancel và mutex; busy của worker khác busy trong firmware Uno |
| S / W / N | Sonar / giám sát bánh / tiến độ nhiệm vụ | Dữ liệu cục bộ hỗ trợ điều khiển, không phải G |

Ví dụ: khi chụp tại trạm, G=DANG_CAMERA, P=IDLE, ESP32 held=true và mode=MANUAL. Chúng không mâu thuẫn vì mô tả các tầng khác nhau.

### Từ điển tham số thường gặp

| Tham số | Nghĩa |
|---|---|
| ma / id / ticket | Mã yêu cầu; ma sự kiện Pi và ticket Serial là hai lớp mã khác nhau |
| tram / stations / tuyen | Trạm hiện tại / danh sách trạm / cấu hình tuyến |
| cfg | Dictionary cấu hình đã đọc từ JSON |
| phat / nhan / luu / post | Callback: phát sự kiện / nhận lệnh / ghi outbox / HTTP POST |
| net / xe / cam / camera / cum / ai / khoa | Đối tượng kết nối / xe / camera / cơ cấu / model / bảo vệ |
| frame / so / luc | Ảnh mảng pixel / số thứ tự frame / timestamp monotonic |
| x / data / l / e | Gói tham số tác vụ / Lenh / SuKien, tùy hàm; đọc cột tác dụng |
| path / root / output | Đường dẫn ảnh hoặc thư mục dữ liệu |
| z / pan / tilt | mm hành trình Z / độ góc servo; số mẫu phải hiệu chỉnh |
| i / side | Kênh sonar hoặc phía trái/phải |

## Mục lục theo file

- [1. `web/phan_camera/index.html`](#file-1) — 11 dòng
- [2. `web/dieu_khien_chuyen/lenh.js`](#file-2) — 1 dòng
- [3. `may_chu/chay_server.py`](#file-3) — 6 dòng
- [4. `raspberry_pi/main.py`](#file-4) — 3 dòng
- [5. `raspberry_pi/dau_vao/lenh_tu_web.py`](#file-5) — 1 dòng
- [6. `raspberry_pi/dau_vao/lich_chay.py`](#file-6) — 2 dòng
- [7. `raspberry_pi/dieu_phoi/bo_dieu_phoi.py`](#file-7) — 12 dòng
- [8. `raspberry_pi/dieu_phoi/quy_tac.py`](#file-8) — 1 dòng
- [9. `raspberry_pi/dieu_phoi/quan_ly_nhiem_vu.py`](#file-9) — 4 dòng
- [10. `raspberry_pi/phan_xe/xe_esp32.py`](#file-10) — 13 dòng
- [11. `raspberry_pi/phan_xe/camera_tram.py`](#file-11) — 4 dòng
- [12. `raspberry_pi/phan_xe/nhan_vach_do.py`](#file-12) — 2 dòng
- [13. `raspberry_pi/phan_xe/ket_noi_esp32.py`](#file-13) — 6 dòng
- [14. `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h`](#file-14) — 4 dòng
- [15. `esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino`](#file-15) — 79 dòng
- [16. `raspberry_pi/phan_camera/dich_vu_camera.py`](#file-16) — 6 dòng
- [17. `raspberry_pi/phan_camera/tac_vu.py`](#file-17) — 3 dòng
- [18. `raspberry_pi/phan_camera/cum_camera.py`](#file-18) — 4 dòng
- [19. `raspberry_pi/dung_chung/khoa_chuyen_dong.py`](#file-19) — 2 dòng
- [20. `raspberry_pi/dung_chung/quan_ly_uno.py`](#file-20) — 8 dòng
- [21. `arduino/dieu_khien_he_thong/dieu_khien_he_thong.ino`](#file-21) — 2 dòng
- [22. `arduino/dieu_khien_he_thong/phan_camera.cpp`](#file-22) — 7 dòng
- [23. `arduino/dieu_khien_he_thong/dong_co_z.cpp`](#file-23) — 3 dòng
- [24. `raspberry_pi/phan_camera/camera_usb.py`](#file-24) — 5 dòng
- [25. `raspberry_pi/phan_camera/nhan_dien_benh.py`](#file-25) — 2 dòng
- [26. `raspberry_pi/phan_camera/xem_truc_tiep.py`](#file-26) — 4 dòng
- [27. `raspberry_pi/ket_noi_server/gui_ket_qua.py`](#file-27) — 4 dòng
- [28. `raspberry_pi/ket_noi_server/ket_noi.py`](#file-28) — 6 dòng
- [29. `raspberry_pi/phan_xe/giao_dien.py`](#file-29) — 6 dòng
- [30. `raspberry_pi/phan_xe/chua_ghep.py`](#file-30) — 7 dòng
- [31. `raspberry_pi/phan_xe/mo_phong.py`](#file-31) — 8 dòng
- [32. `raspberry_pi/phan_camera/camera_mo_phong.py`](#file-32) — 3 dòng
- [33. `raspberry_pi/phan_xe/hieu_chinh_tram.py`](#file-33) — 1 dòng
- [34. `arduino/dieu_khien_he_thong/dong_co_xe.h`](#file-34) — 5 dòng
- [35. `kiem_tra/chay_tat_ca.py`](#file-35) — 1 dòng
- [36. `kiem_tra_phan_cung/thu_servo/src/main.cpp`](#file-36) — 3 dòng
- [37. `kiem_tra_phan_cung/thu_stepper/src/main.cpp`](#file-37) — 3 dòng
- [38. `raspberry_pi/phan_xe/nguon_camera_tram.py`](#file-38) — 3 dòng
- [39. `kiem_tra_phan_cung/hieu_chuan_z/src/main.cpp`](#file-39) — 6 dòng
- [40. `arduino/dieu_khien_tay_cum/src/main.cpp`](#file-40) — 5 dòng
- [41. `PBL6_Autonomous_Car/src/app/RobotApp.cpp`](#file-41) — 9 dòng
- [42. `PBL6_Autonomous_Car/src/app/RobotStateMachine.cpp`](#file-42) — 1 dòng
- [43. `PBL6_Autonomous_Car/src/communication/Logger.cpp`](#file-43) — 10 dòng
- [44. `PBL6_Autonomous_Car/src/communication/PiControl.cpp`](#file-44) — 4 dòng
- [45. `PBL6_Autonomous_Car/src/communication/SerialCommand.cpp`](#file-45) — 4 dòng
- [46. `PBL6_Autonomous_Car/src/communication/Telemetry.cpp`](#file-46) — 8 dòng
- [47. `PBL6_Autonomous_Car/src/control/LineController.cpp`](#file-47) — 3 dòng
- [48. `PBL6_Autonomous_Car/src/control/MotionController.cpp`](#file-48) — 13 dòng
- [49. `PBL6_Autonomous_Car/src/control/ObstacleAvoidance.cpp`](#file-49) — 1 dòng
- [50. `PBL6_Autonomous_Car/src/core/RobotContext.cpp`](#file-50) — 1 dòng
- [51. `PBL6_Autonomous_Car/src/core/Scheduler.cpp`](#file-51) — 1 dòng
- [52. `PBL6_Autonomous_Car/src/drivers/EncoderDriver.cpp`](#file-52) — 7 dòng
- [53. `PBL6_Autonomous_Car/src/drivers/LineSensor.cpp`](#file-53) — 3 dòng
- [54. `PBL6_Autonomous_Car/src/drivers/MotorDriver.cpp`](#file-54) — 7 dòng
- [55. `PBL6_Autonomous_Car/src/drivers/UltrasonicSensor.cpp`](#file-55) — 17 dòng
- [56. `PBL6_Autonomous_Car/src/main.cpp`](#file-56) — 2 dòng
- [57. `PBL6_Autonomous_Car/src/safety/EncoderMonitor.cpp`](#file-57) — 2 dòng
- [58. `PBL6_Autonomous_Car/src/safety/SafetyManager.cpp`](#file-58) — 10 dòng

## Bảng chi tiết

<a id="file-1"></a>

### 1. [web/phan_camera/index.html](web/phan_camera/index.html)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| $(id) — arrow function | id phần tử HTML | Tìm phần tử DOM | HTMLElement hoặc null | Các hàm/handler trong web | TV2 | Không đổi G/P; chỉ truy cập DOM |  |
| api(path,x) | path API; x JSON tùy chọn | GET khi không có x, POST khi có x, gửi Bearer token | Promise JSON; HTTP lỗi thì throw | refresh, liveLoop, các nút | TV2 | Không đổi G trực tiếp; POST /api/lenh chỉ tạo J=CHO |  |
| chiLaBenh(boxes) | list box YOLO | Loại healthy theo nhãn/ID8 cho hiển thị | list box bệnh | refresh | TV2 | Không đổi G/J; chỉ lọc hiển thị, không xóa bản gốc server |  |
| refresh() | Không tham số; token/DOM | GET trạng thái, đọc job, vẽ ảnh/bbox và Z đã lưu | Promise; side effect DOM | Nút Kết nối, setInterval, sau khi gửi lệnh | TV2 | UI cập nhật theo dữ liệu; không điều khiển G |  |
| liveLoop() | watching, token | Gia hạn nhu cầu xem, tải frame JPEG và lập lịch lần sau | Promise; liveImg/liveState/ObjectURL | Nút Bật xem; setTimeout | TV2 | UI xem↔chờ/lỗi; không YOLO live, không đổi G |  |
| handler nút connect.onclick | Click Kết nối | Gọi refresh và lập timer 2 giây | Timer/DOM | Trình duyệt phát click | TV2 | UI chưa kết nối→đang cập nhật |  |
| handler nút luuZ.onclick | zQuet.valueAsNumber | Kiểm tra Z và gửi DAT_Z_QUET, nhớ job ID để chờ xác nhận | Promise; zJob và thông báo | Click Lưu Z | TV2 | UI đã gửi→đợi Pi; G giữ nguyên, trục chưa chạy |  |
| handler các nút [data-kind].onclick | loai home/tu_the/chup/quet và giá trị ô Z/Pan/Tilt | Tạo JSON, POST /api/lenh rồi refresh | Promise; yêu cầu server | Click nút camera | TV2 | J tạo CHO; G đổi sau khi Pi nhận/xử lý, không phải tại handler |  |
| handler liveOn.onclick | Click Bật xem | Đặt watching và gọi liveLoop nếu chưa chạy | None/undefined; bắt đầu vòng xem | Trình duyệt click | TV2 | UI watching false→true |  |
| handler liveOff.onclick | Click Tắt xem | Đặt watching=false, bỏ src và cập nhật thông báo | None/undefined | Trình duyệt click | TV2 | UI watching true→false; không trực tiếp đóng camera Pi |  |
| callback tải ảnh và im.onload bên trong refresh | Blob JPEG và metadata box | Vẽ ảnh canvas, vẽ box, giải phóng ObjectURL | Canvas và nhãn trên trang; không upload ngược | Promise fetch ảnh, sự kiện load Image | TV2 | Chỉ UI; không đổi dữ liệu server |  |

<a id="file-2"></a>

### 2. [web/dieu_khien_chuyen/lenh.js](web/dieu_khien_chuyen/lenh.js)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| handler b.onclick trong vòng tạo nút | Danh sách trạm và type nút | Gửi BAT_DAU_CHUYEN/TAM_DUNG/TIEP_TUC/HUY_VA_VE/DI_DEN_TRAM | Promise API và refresh | Click nút chuyến | TV2 | J=CHO rồi Pi xử lý; xe thật từ chối về/nhảy trạm chưa hỗ trợ |  |

<a id="file-3"></a>

### 3. [may_chu/chay_server.py](may_chu/chay_server.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| db() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Mở SQLite và đặt Row factory | sqlite3.Connection; caller chịu context/đóng | Khởi tạo schema; Handler.do_GET/do_POST | TV2 | Không đổi G; thao tác lưu trữ |  |
| Handler.log_message() | *a | Ghi đè logger mặc định để không in access log | None | BaseHTTPRequestHandler framework | TV2 | Không đổi trạng thái |  |
| Handler.reply() | obj, status=200 | Mã hóa JSON, đặt HTTP status/header và ghi response | None; HTTP JSON gửi ra socket | Handler.auth/do_GET/do_POST | TV2 | Không tự đổi G hoặc job |  |
| Handler.do_GET() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Cấp HTML/JS, JPEG/live hoặc đọc trạng thái/30 job gần nhất | None; HTTP response, không phải return dữ liệu Python cho Pi | HTTP server khi browser GET | TV2 | Job giữ nguyên; không đổi G |  |
| Handler.auth() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | So token Authorization với token server | bool; sai thì reply 401 | do_GET API, do_POST | TV2 | Không đổi G; xác thực cho phép/từ chối |  |
| Handler.do_POST() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Nhận lệnh, cấp lệnh cho Pi, lưu kết quả/trạng thái hoặc live | None; HTTP JSON, SQLite/JPEG/các biến LIVE | Browser api(); Pi KetNoi.post() | TV2 | J: tạo→CHO; CHO→DANG_LAM/HET_HAN/DA_HUY; kết quả→XONG/LOI; không trực tiếp đổi G |  |

<a id="file-4"></a>

### 4. [raspberry_pi/main.py](raspberry_pi/main.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| main() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đọc CLI/config, tạo và nối module, xử lý queue/events/tick, đóng tài nguyên | Không return bình thường; vòng điều hành, IO và cleanup | python -m raspberry_pi.main | TV2 | Khởi tạo G=SAN_SANG; các chuyển G do BoDieuPhoi; P BOOT bắt tay riêng |  |
| main.nhan() | l | Xếp Lenh vào PriorityQueue; nhóm dừng có ưu tiên cao hơn | None; queue có lệnh | KetNoi.run, LichChay.tick qua callback | TV2 | Lệnh: vừa nhận→xếp hàng; chưa đổi G |  |
| main.luu_z() | z | Ghi Z quét qua file tạm rồi rename | None; z_quet.json | BoDieuPhoi.nhan(DAT_Z_QUET) qua callback | TV2 | Cấu hình: cũ→mới; chưa di chuyển trục |  |

<a id="file-5"></a>

### 5. [raspberry_pi/dau_vao/lenh_tu_web.py](raspberry_pi/dau_vao/lenh_tu_web.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| giai_ma() | job | Chuyển job JSON thành kiểu Lenh nội bộ | Lenh(ma,loai,tham_so) | KetNoi.run | TV2 | Không đổi G; chỉ đổi dạng dữ liệu |  |

<a id="file-6"></a>

### 6. [raspberry_pi/dau_vao/lich_chay.py](raspberry_pi/dau_vao/lich_chay.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LichChay.__init__() | cfg, path, nhan | Nối lịch/callback và tạo SQLite slots chống lặp | Đối tượng lịch | main | TV2 | Lịch chưa phát slot |  |
| LichChay.tick() | now=None | So giờ/múi giờ; ghi slot/ngày trước khi phát lệnh một lần | Callback Lenh BAT_DAU_CHUYEN hoặc không làm gì | main vòng lặp | TV2 | Slot: chưa phát→đã ghi/phát; không tự đổi G |  |

<a id="file-7"></a>

### 7. [raspberry_pi/dieu_phoi/bo_dieu_phoi.py](raspberry_pi/dieu_phoi/bo_dieu_phoi.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BoDieuPhoi.__init__() | xe, camera, luu, z_quet=0, z_max_mm=100, luu_z=None | Nối xe/camera/outbox và khởi tạo tiến độ | Đối tượng điều phối, nv, z_quet; không chạy bánh | main.main | TV2 | G: khởi tạo → SAN_SANG |  |
| BoDieuPhoi._kiem_tra_z() | z | Kiểm tra Z hữu hạn, đúng kiểu và trong hành trình | Z hợp lệ hoặc ValueError | __init__, nhan khi DAT_Z_QUET | TV2 | Không đổi G; chỉ kiểm tra dữ liệu |  |
| BoDieuPhoi._ket_qua() | ma, ket_qua=None, loi=None | Đóng gói mã/kết quả/lỗi đưa vào outbox | None; callback luu ghi gói chờ gửi | nhan, su_kien, loi, tick | TV2 | Không đổi G; không tự chuyển job thành XONG ở server |  |
| BoDieuPhoi._moi() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Sinh mã công việc mới để loại phản hồi cũ | Chuỗi UUID; cập nhật self.ma | _dung, _di_tiep, _bat_camera, tick, loi | TV2 | Không đổi G |  |
| BoDieuPhoi._dung() | action | Ghi việc cần làm sau dừng và yêu cầu xe giữ | None; gọi xe.dung(ma mới), đặt deadline | nhan | TV2 | G: trạng thái được nhận lệnh → DANG_DUNG |  |
| BoDieuPhoi.nhan() | l | Phân nhánh lệnh web/lịch, kiểm tra quyền và trạng thái | None; điều khiển hoặc ghi kết quả/lỗi; DAT_Z_QUET chỉ lưu cấu hình | main vòng lấy hàng đợi lệnh | TV2 | G: bắt đầu/tiếp tục → DANG_DI qua _di_tiep; camera/dừng → DANG_DUNG; lỗi có thể → LOI; DAT_Z_QUET giữ G |  |
| BoDieuPhoi._di_tiep() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Lấy trạm hiện tại; hết trạm thì đi END ở adapter hỗ trợ | None; gọi xe.di_den hoặc xe.den_end | nhan; su_kien sau CAMERA_XONG | TV2 | G: → DANG_DI hoặc DANG_DI_END; adapter không hỗ trợ END thì → SAN_SANG |  |
| BoDieuPhoi._bat_camera() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Xác nhận bánh khóa, chốt Z cả cặp ảnh, giao việc camera | None; camera.bat_dau(ma,data); tự động dùng loai=quet | su_kien(DEN_TRAM), tick sau xác nhận dừng | TV2 | G: DANG_DI hoặc DANG_DUNG → DANG_CAMERA |  |
| BoDieuPhoi.su_kien() | e | Nhận sự kiện, kiểm tra đúng mã và chuyển bước | None; gọi tác vụ tiếp, lưu kết quả hoặc chốt lỗi | main vòng lấy hàng đợi events | TV2 | G: DEN_TRAM: DANG_DI→DANG_CAMERA; CAMERA_XONG tự động→DANG_DI/DANG_DI_END, thủ công→TAM_DUNG; DEN_END→SAN_SANG; lỗi→LOI |  |
| BoDieuPhoi.tick() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Cập nhật adapter xe; hoàn tất bước đợi dừng; kiểm tra deadline | None; gọi xe.cap_nhat, tác vụ sau dừng hoặc loi | main vòng lặp | TV2 | G: DANG_DUNG→DANG_CAMERA/TAM_DUNG; nhánh về mô phỏng→DANG_VE; quá hạn→LOI |  |
| BoDieuPhoi.loi() | msg | Hủy camera, chốt lỗi, đổi mã cũ và yêu cầu dừng xe | None; lưu gói lỗi; không tự resume | nhan, su_kien, tick | TV2 | G: trạng thái hiện tại → LOI |  |
| BoDieuPhoi.trang_thai() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đọc snapshot để gửi server | dict gồm trang_thai, Z, trạm, mã chuyến | main tạo net.status | TV2 | Không đổi G |  |

<a id="file-8"></a>

### 8. [raspberry_pi/dieu_phoi/quy_tac.py](raspberry_pi/dieu_phoi/quy_tac.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| kiem_tra() | lenh, state | Kiểm tra loại lệnh và quyền nhận theo trạng thái robot | None nếu cho phép; ValueError nếu không | BoDieuPhoi.nhan | TV2 | Không đổi G trực tiếp; caller quyết định xử lý lỗi |  |

<a id="file-9"></a>

### 9. [raspberry_pi/dieu_phoi/quan_ly_nhiem_vu.py](raspberry_pi/dieu_phoi/quan_ly_nhiem_vu.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NhiemVu.__init__() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Khởi tạo danh sách trạm rỗng | Đối tượng tiến độ, vi_tri=0 | BoDieuPhoi.__init__ | TV2 | N: chưa có nhiệm vụ |  |
| NhiemVu.bat_dau() | ma, tram | Kiểm tra danh sách rồi lưu tuyến và mã chuyến | None; tram, vi_tri=0, ma_chuyen; sai thì ValueError | BoDieuPhoi.nhan | TV2 | N: rỗng/cũ → tuyến mới; không tự đổi G |  |
| NhiemVu.hien_tai() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Lấy trạm tại chỉ số tiến độ | Tên trạm hoặc None khi hết | BoDieuPhoi._di_tiep, _bat_camera, trang_thai, nhan | TV2 | Không đổi N/G |  |
| NhiemVu.huy() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Xóa danh sách trạm và mã chuyến | None; danh sách rỗng | Điều phối khi END hoặc hủy mô phỏng | TV2 | N: có tuyến→rỗng, không tự đổi G |  |

<a id="file-10"></a>

### 10. [raspberry_pi/phan_xe/xe_esp32.py](raspberry_pi/phan_xe/xe_esp32.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| XeESP32.__init__() | net, cam, cfg, tuyen, phat, xac_nhan_start=False, clock=time.monotonic | Nối net/camera/config/tuyến/callback; chưa gửi RUN | Đối tượng adapter; đặt các bộ đếm và cờ | main | TV2 | P: khởi tạo→BOOT |  |
| XeESP32._error() | msg | Chốt lỗi adapter, yêu cầu HOLD và phát LOI_XE | None; callback SuKien lỗi | cap_nhat | TV2 | P: hiện tại→LOI; G chỉ đổi khi điều phối xử lý LOI_XE |  |
| XeESP32.bat_dau_tuyen() | stations | Kiểm tra xác nhận START một lần, đúng toàn tuyến và da_khoa | None hoặc lỗi; tiêu thụ quyền START, next=0 | BoDieuPhoi.nhan(BAT_DAU_CHUYEN) | TV2 | P giữ IDLE; N adapter: chưa bắt đầu→started |  |
| XeESP32._frame() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Lấy quan sát và kiểm tra tuổi ảnh | QuanSat hợp lệ hoặc RuntimeError | _run; cap_nhat | TV2 | Không đổi P trực tiếp |  |
| XeESP32._run() | ma, target | Kiểm tra giữ dừng và camera; gửi RUN giới hạn PWM | None; mã RUN, đích, timeout | di_den, den_end | TV2 | P: IDLE→WAIT_RUN |  |
| XeESP32.di_den() | ma, tram | Kiểm tra đúng trạm kế; nếu đang ở cùng trạm thì báo lại để chụp lại | None; gọi _run hoặc phát DEN_TRAM | BoDieuPhoi._di_tiep | TV2 | P: IDLE→WAIT_RUN; chụp lại tại chỗ giữ IDLE |  |
| XeESP32.den_end() | ma | Chỉ cho đi END sau đủ trạm, chưa finished | None; gọi _run với target END hoặc lỗi | BoDieuPhoi._di_tiep | TV2 | P: IDLE→WAIT_RUN |  |
| XeESP32.ve() | ma | Từ chối tự về vì chưa có tuyến về thật | Luôn RuntimeError | Hợp đồng xe/nhánh về; bị điều phối chặn trên xe thật | TV2 | Không có chuyển trạng thái về thành công |  |
| XeESP32.dung() | ma | Gửi HOLD và ghi mã/timeout đợi dừng | None; ticket HOLD | BoDieuPhoi._dung, loi, nhan lúc lỗi | TV2 | P: trạng thái hiện tại→WAIT_PAUSE; fault đã chốt không được xóa |  |
| XeESP32.da_khoa() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Kiểm tra ready, held, quiet, fault và tuổi telemetry | bool; không di chuyển | KhoaChuyenDong; điều phối; _run; _held_for_ticket; main | TV2 | Không đổi P/G; đây là điều kiện, không phải lệnh dừng |  |
| XeESP32._held_for_ticket() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Kiểm tra da_khoa và đúng ticket HOLD đang chờ | bool | cap_nhat(WAIT_STOP, WAIT_PAUSE) | TV2 | Không đổi P |  |
| XeESP32.cap_nhat() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Bắt tay, đọc STATE, kiểm tra lỗi/ảnh mới, tiến trình mốc | None; gửi CAP/HOLD; phát DA_DUNG, DEN_TRAM, DEN_END, LOI_XE | BoDieuPhoi.tick | TV2 | P: BOOT→IDLE; WAIT_RUN→SEEK/LEAVE; SEEK→APPROACH; APPROACH→WAIT_STOP; WAIT_STOP→IDLE; WAIT_PAUSE→IDLE; LEAVE→SEEK; lỗi→LOI |  |
| XeESP32.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Bỏ ready, chặn sử dụng, yêu cầu HOLD, đóng Serial/camera | None; tài nguyên đóng | main finally | TV2 | ready=false, fault=true; không gán phase mới |  |

<a id="file-11"></a>

### 11. [raspberry_pi/phan_xe/camera_tram.py](raspberry_pi/phan_xe/camera_tram.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CameraTram.__init__() | cfg | Tạo khóa và luồng đọc riêng cho camera trạm | Đối tượng; thread bắt đầu | main | TV2 | Camera trạm: khởi tạo→đang đọc |  |
| CameraTram.run() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đọc camera cố định, đánh số frame và gọi detector | Ghi latest QuanSat hoặc loi; không trả JPEG cho web | Thread của CameraTram | TV2 | Đọc→lỗi/đóng; không đổi P trực tiếp |  |
| CameraTram.doc() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Lấy quan sát mới nhất dưới khóa | QuanSat, None lúc chưa có, hoặc RuntimeError | XeESP32._frame | TV2 | Không đổi trạng thái |  |
| CameraTram.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Yêu cầu dừng luồng; worker release camera | None; join có giới hạn | XeESP32.close | TV2 | Camera trạm: đọc→yêu cầu đóng |  |

<a id="file-12"></a>

### 12. [raspberry_pi/phan_xe/nhan_vach_do.py](raspberry_pi/phan_xe/nhan_vach_do.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NhanVach.__init__() | cfg | Nhớ cấu hình HSV/ROI/hình dạng | Đối tượng detector | CameraTram.run; công cụ hiệu chỉnh | TV2 | Không có FSM |  |
| NhanVach.doc() | frame, so, luc | Lọc HSV/hình dạng, ghép mảng hai bên nếu phù hợp | QuanSat(so,luc,loai,x,y,goc); loai TRAM/END/MO_HO/rỗng | CameraTram.run; hieu_chinh_tram.main | TV2 | Không đổi P/G; chỉ trả kết quả quan sát |  |

<a id="file-13"></a>

### 13. [raspberry_pi/phan_xe/ket_noi_esp32.py](raspberry_pi/phan_xe/ket_noi_esp32.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| KetNoiESP32.__init__() | port | Mở Serial 115200, tạo queue và thread duy nhất | Đối tượng kết nối, worker chạy | main | TV2; phối hợp TV1 | Kết nối: đóng→đang mở; không đổi G/P |  |
| KetNoiESP32.gui() | op, value=None | Sinh ticket và xếp dòng PI vào hàng đợi gửi | Chuỗi ticket; queue có lệnh hoặc lỗi queue đầy | XeESP32 | TV2; phối hợp TV1 | Không đổi G/P; chưa phải ACK hoặc DONE |  |
| KetNoiESP32.song() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Ghi thời điểm main còn hoạt động | None; cập nhật last_main | XeESP32.cap_nhat | TV2; phối hợp TV1 | Lease hoạt động được làm mới, không đổi G |  |
| KetNoiESP32.doc() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Rút tối đa 100 thông điệp nhận | list (thời điểm nhận, tokens) | XeESP32.cap_nhat | TV2; phối hợp TV1 | Không đổi G/P |  |
| KetNoiESP32.run() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Worker gửi lệnh/HB/STATUS, gom dòng Serial và lọc tiền tố PI | Không trả kết quả cho main; đẩy message hoặc ERROR vào queue | Thread tạo trong __init__ | TV2; phối hợp TV1 | Kết nối: hoạt động→đóng khi dừng/lỗi; không tự đổi G/P |  |
| KetNoiESP32.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Yêu cầu thread dừng; worker finally cố gửi HOLD và đóng cổng | None | XeESP32.close, main xử lý khởi tạo lỗi | TV2; phối hợp TV1 | Kết nối: chạy→dừng; không chờ xác nhận bánh yên |  |

<a id="file-14"></a>

### 14. [esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h](esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| piHold() | unsigned long ticket | Đặt giữ dừng, giữ ticket không lùi, mode MANUAL và lấy mốc encoder | void; motor0, bộ đếm quiet/deadline | giao_tiep_pi_impl.h: piBeforeControl(); giao_tiep_pi_impl.h: piHandle() | TV1; phối hợp TV2 | E: hiện tại→MANUAL; held→true; fault không bị xóa | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| piQuiet() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Đọc encoder, cập nhật mốc yên nếu còn xung | bool held và không đổi xung >=MOTOR_SETTLE_MS | giao_tiep_pi_impl.h: piBeforeControl(); giao_tiep_pi_impl.h: piHandle() | TV1; phối hợp TV2 | Quiet suy ra false/true; không tự nhả held hoặc đổi G | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| piBeforeControl() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Chặn chuyển động khi giữ/lỗi, kiểm tra HB và vật trước | bool true nghĩa đã chặn và control phải return | esp32_line_3sensor_ultrasonic_avoid.ino: control() | TV1; phối hợp TV2 | Mất HB/vật trước/ABORTED→piHeld=true,piFault=true; E về MANUAL qua piHold | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| piHandle() | char* line | Parse PI HELLO/HB/STATUS/HOLD/RUN/CAP và kiểm tra ID/phiên | bool đã nhận dạng PI; Serial OK/ERR/STATE | esp32_line_3sensor_ultrasonic_avoid.ino: pollSerialCommands() | TV1; phối hợp TV2 | HELLO/HOLD→held=true,E=MANUAL; RUN hợp lệ→held=false,E=FOLLOW_LINE; CAP đổi trần, HB đổi timestamp; không đổi G | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |

<a id="file-15"></a>

### 15. [esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino](esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| resetLineController() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Xóa sai lệch/đạo hàm và cờ tìm line | void; bộ điều khiển line về mốc đầu | esp32_line_3sensor_ultrasonic_avoid.ino: setMode() | TV1 | E giữ mode; reset biến PD | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| printSeparator() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | In dấu ngăn log | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: beginLog(); esp32_line_3sensor_ultrasonic_avoid.ino: endLog() | TV1 | Không đổi mode | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| beginLog() | const char *title | In tiêu đề log | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: logMessage(); esp32_line_3sensor_ultrasonic_avoid.ino: logControlAction(); esp32_line_3sensor_ultrasonic_avoid.ino: logStateChange(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: logEncoderMonitorChanges(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: logSonarStatus(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: setup() | TV1 | Không đổi mode | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| endLog() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Kết thúc khối log | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: logMessage(); esp32_line_3sensor_ultrasonic_avoid.ino: logControlAction(); esp32_line_3sensor_ultrasonic_avoid.ino: logStateChange(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: logEncoderMonitorChanges(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: logSonarStatus(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: setup() | TV1 | Không đổi mode | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| logMessage() | const char *title, const char *message | In một thông điệp có tiêu đề | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: waitForClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: pollSerialCommands() | TV1 | Không đổi mode | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| encoderLeftISR() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Ngắt cạnh lên encoder trái, loại cạnh quá sát | void; tăng encoderLeftPulses, cập nhật thời điểm | Ngắt phần cứng encoder đã attach trong setup | TV1 | Chỉ bộ đếm xung thay đổi | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| encoderRightISR() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Ngắt cạnh lên encoder phải, loại cạnh quá sát | void; tăng encoderRightPulses | Ngắt phần cứng encoder đã attach trong setup | TV1 | Chỉ bộ đếm xung thay đổi | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| readEncoderCounts() | uint32_t &left, uint32_t &right | Chụp bộ đếm trong vùng critical section | void; ghi left và right qua tham chiếu | esp32_line_3sensor_ultrasonic_avoid.ino: resetWheelMonitoring(); esp32_line_3sensor_ultrasonic_avoid.ino: phaseLeftCm(); esp32_line_3sensor_ultrasonic_avoid.ino: phaseRightCm(); esp32_line_3sensor_ultrasonic_avoid.ino: phaseDistanceCm(); esp32_line_3sensor_ultrasonic_avoid.ino: resetEncoderPhase(); esp32_line_3sensor_ultrasonic_avoid.ino: smoothDrive(); esp32_line_3sensor_ultrasonic_avoid.ino: setMode(); esp32_line_3sensor_ultrasonic_avoid.ino: waitForMotorSettle(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders(); giao_tiep_pi_impl.h: piHold(); giao_tiep_pi_impl.h: piQuiet(); giao_tiep_pi_impl.h: piHandle() | TV1 | Không đổi E/G | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| resetWheelMonitoring() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Reset giám sát hai bánh từ số đếm hiện tại | void; WheelMonitor mới, bỏ cờ bothMotionArmed | esp32_line_3sensor_ultrasonic_avoid.ino: resetEncoderPhase() | TV1 | W→trạng thái theo mặc định struct; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| leftPulseCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Quy đổi một xung bánh trái ra cm theo đường kính/PPR | float cm/xung | esp32_line_3sensor_ultrasonic_avoid.ino: phaseLeftCm(); esp32_line_3sensor_ultrasonic_avoid.ino: phaseDistanceCm(); esp32_line_3sensor_ultrasonic_avoid.ino: smoothDrive(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| rightPulseCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Quy đổi một xung bánh phải ra cm | float cm/xung | esp32_line_3sensor_ultrasonic_avoid.ino: phaseRightCm(); esp32_line_3sensor_ultrasonic_avoid.ino: phaseDistanceCm(); esp32_line_3sensor_ultrasonic_avoid.ino: smoothDrive(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| phaseLeftCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Tính đường bánh trái từ mốc phase | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: encoderMove(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| phaseRightCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Tính đường bánh phải từ mốc phase | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: encoderMove(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| phaseDistanceCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Lấy quãng nhỏ hơn của hai bánh để không cho một bánh quay thay cả xe | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: turnReached(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| turnWheelCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Tính đường bánh cần đi cho góc quay và hệ số hiệu chỉnh | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: turnReached(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: turnAway(); esp32_line_3sensor_ultrasonic_avoid.ino: turnToward(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement() | TV1 | Đọc E, không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| turnReached() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | So quãng phase với đích quay | bool đạt/chưa đạt | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không tự đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| resetEncoderPhase() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Lấy số đếm làm mốc mới, reset đồng bộ/giám sát | void; cập nhật phase start | esp32_line_3sensor_ultrasonic_avoid.ino: setMode(); esp32_line_3sensor_ultrasonic_avoid.ino: waitForMotorSettle(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: setup() | TV1 | Không xóa tổng xung; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| readRaw() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Đọc ba chân line và so BLACK_LEVEL | Sensors(l,c,r) | esp32_line_3sensor_ultrasonic_avoid.ino: updateLine(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: setup() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| updateLine() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Chống dội tín hiệu line theo thời gian | void; cập nhật stable/rawPrev/changedAt | esp32_line_3sensor_ultrasonic_avoid.ino: loop() | TV1 | Chỉ trạng thái tín hiệu line thay đổi | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| setMotor() | int a, int b, int en, int pwm | Đặt chiều chân IN và duty PWM của một motor | void; GPIO/PWM phần cứng | esp32_line_3sensor_ultrasonic_avoid.ino: applyMotorPWM() | TV1 | Không trực tiếp đổi E; hàm mức thấp | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| applyMotorPWM() | int left, int right | Cửa xuất PWM hai bánh; trong chế độ Pi chặn khi HOLD/fault và kẹp trần | void; currentLeft/currentRight, tín hiệu motor | esp32_line_3sensor_ultrasonic_avoid.ino: drive(); esp32_line_3sensor_ultrasonic_avoid.ino: smoothDrive(); esp32_line_3sensor_ultrasonic_avoid.ino: encoderMove(); esp32_line_3sensor_ultrasonic_avoid.ino: followLine(); giao_tiep_pi_impl.h: piHandle() | TV1 | Cờ held/fault không đổi; đầu ra bắt buộc 0 nếu bị khóa | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| drive() | int left, int right | Đặt mục tiêu hai bánh rồi xuất PWM | void; target và actual PWM | esp32_line_3sensor_ultrasonic_avoid.ino: stopMotors(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi E trực tiếp | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| stopMotors() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Đưa target/actual PWM về 0 và reset mục tiêu đồng bộ | void; bánh nhận lệnh dừng | esp32_line_3sensor_ultrasonic_avoid.ino: encoderMove(); esp32_line_3sensor_ultrasonic_avoid.ino: setMode(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: followLine(); esp32_line_3sensor_ultrasonic_avoid.ino: waitForClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: waitForMotorSettle(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); esp32_line_3sensor_ultrasonic_avoid.ino: setup(); giao_tiep_pi_impl.h: piHold(); giao_tiep_pi_impl.h: piBeforeControl() | TV1 | Không tự đổi E; không xác nhận encoder quiet | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| rampPWM() | int now, int target | Giới hạn bước tăng/giảm PWM, đổi chiều qua 0 | int PWM bước tiếp | esp32_line_3sensor_ultrasonic_avoid.ino: smoothDrive() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| smoothDrive() | int left, int right | Tạo điều khiển mượt và bù đồng bộ encoder khi phù hợp | void; cập nhật PWM qua applyMotorPWM | esp32_line_3sensor_ultrasonic_avoid.ino: encoderMove(); esp32_line_3sensor_ultrasonic_avoid.ino: followLine(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không đổi E trực tiếp | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| encoderMove() | float leftCm, float rightCm, int pwm | Đi quãng hai bánh có dấu, giảm tốc gần đích và dừng bánh đã đủ | bool true khi cả hai đủ, false nếu đang đi; side effect motor | esp32_line_3sensor_ultrasonic_avoid.ino: turnAway(); esp32_line_3sensor_ultrasonic_avoid.ino: turnToward(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không tự chuyển E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| median3() | float a, float b, float c | Lấy trung vị ba giá trị | float trung vị | esp32_line_3sensor_ultrasonic_avoid.ino: addSonarSample() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| resetSonarHistory() | uint8_t i | Xóa lịch sử echo hợp lệ của một cảm biến | void; samples/count/filter reset | esp32_line_3sensor_ultrasonic_avoid.ino: addSonarSample() | TV1 | S: lịch sử→rỗng; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| refreshSonarStatus() | uint8_t i | Đánh dấu dữ liệu sonar cũ | void; có thể set SONAR_LOST | esp32_line_3sensor_ultrasonic_avoid.ino: addSonarSample(); esp32_line_3sensor_ultrasonic_avoid.ino: pollSonar(); esp32_line_3sensor_ultrasonic_avoid.ino: sonarOk(); esp32_line_3sensor_ultrasonic_avoid.ino: sonarStatusName(); esp32_line_3sensor_ultrasonic_avoid.ino: sonarDataName() | TV1 | S: trạng thái còn hợp lệ nhưng quá tuổi→SONAR_LOST | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| addSonarSample() | uint8_t i, unsigned long us, bool signalFault = false, const char *faultReason = nullptr | Nhận độ rộng echo/lỗi, phân loại và cập nhật median/EMA/cờ cảnh báo | void; cập nhật SonarFilter của kênh i | esp32_line_3sensor_ultrasonic_avoid.ino: inspectPendingEcho(); esp32_line_3sensor_ultrasonic_avoid.ino: pollSonar() | TV1 | S/measurement thay đổi theo valid, no_echo, fault và phục hồi; không trực tiếp đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| inspectPendingEcho() | uint8_t i | Kiểm tra lỗi chân echo đang chờ/giữ mức cao | void; cập nhật cờ pending/fault theo tín hiệu | esp32_line_3sensor_ultrasonic_avoid.ino: pollSonar() | TV1 | S có thể chuyển lỗi; không trực tiếp đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| pollSonar() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Lập lịch kích/đọc từng sonar để hạn chế nhiễu chéo | void; gọi addSonarSample và cập nhật phép đo | esp32_line_3sensor_ultrasonic_avoid.ino: loop() | TV1 | S cập nhật; không trực tiếp đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarOk() | uint8_t i | Kiểm tra dữ liệu sonar mới/hợp lệ/đã phục hồi đủ | bool | esp32_line_3sensor_ultrasonic_avoid.ino: sonarUsable(); esp32_line_3sensor_ultrasonic_avoid.ino: confirmedClear(); esp32_line_3sensor_ultrasonic_avoid.ino: sonarNear(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Có thể refresh S→LOST; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarUsable() | uint8_t i | Alias chính sách sonarOk, không dùng giá trị HELD để ra lệnh chạy | bool | esp32_line_3sensor_ultrasonic_avoid.ino: avoidanceClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Như sonarOk | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| confirmedClear() | uint8_t i, float minimumCm | Yêu cầu echo hiện tại/trước và giá trị lọc đều vượt ngưỡng | bool đã xác nhận trống | esp32_line_3sensor_ultrasonic_avoid.ino: sonarClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: sidesClear(); esp32_line_3sensor_ultrasonic_avoid.ino: freshSidesReady(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Có thể refresh S; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarNear() | uint8_t i, float thresholdCm | Xác định nguy cơ gần từ echo mới/giá trị lọc hợp lệ | bool gần | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); giao_tiep_pi_impl.h: piBeforeControl() | TV1 | Không đổi E; caller quyết định dừng | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarStatusName() | uint8_t i | Đổi mã trạng thái sonar thành chữ để log | const char* WAITING/OK/TEMP_LOSS/LOST/FAULT/UNKNOWN | esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: printSonar() | TV1 | Có refresh S; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarDataName() | uint8_t i | Phân loại độ mới của dữ liệu để log | const char* FRESH/HELD/STALE/UNKNOWN | esp32_line_3sensor_ultrasonic_avoid.ino: printSonar() | TV1 | Có refresh S; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| measurementFresh() | uint8_t i | Kiểm tra phép đo được khởi tạo và chưa quá tuổi | bool | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sonarClearance() | uint8_t i | Phân loại khoảng hở từ ngưỡng gần/trống | ClearanceState NEAR/CLEAR/UNKNOWN | esp32_line_3sensor_ultrasonic_avoid.ino: clearanceName(); esp32_line_3sensor_ultrasonic_avoid.ino: printSonar() | TV1 | Không đổi E trực tiếp | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| measurementName() | uint8_t i | Tên loại phép đo echo | const char* VALID/NO_ECHO/FAULT/UNINITIALIZED | esp32_line_3sensor_ultrasonic_avoid.ino: printSonar() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| clearanceName() | uint8_t i | Tên khoảng hở từ sonarClearance | const char* NEAR/CLEAR/UNKNOWN | esp32_line_3sensor_ultrasonic_avoid.ino: printSonar() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| logControlAction() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | In hành động mới có giới hạn nhịp log | void; Serial log, nhớ lastPrinted | esp32_line_3sensor_ultrasonic_avoid.ino: loop() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| modeName() | Mode m | Đổi enum Mode thành tên | const char* tên mode | esp32_line_3sensor_ultrasonic_avoid.ino: logControlAction(); esp32_line_3sensor_ultrasonic_avoid.ino: logStateChange(); esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoderMonitoring(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| logStateChange() | Mode from, Mode to, const char *reason | Ghi from/to/reason ra Serial | void; log | esp32_line_3sensor_ultrasonic_avoid.ino: setMode() | TV1 | Không thực hiện chuyển E; chỉ ghi nhận | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| setMode() | Mode m, const char *reason = "STATE_TRANSITION" | Đặt mode mới và reset timer/phase/PD/cờ cần thiết | void; mode và dữ liệu liên quan | esp32_line_3sensor_ultrasonic_avoid.ino: abortAvoid(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand(); giao_tiep_pi_impl.h: piHold() | TV1 | E: previous→m; có thể yêu cầu dừng khi vào pha né | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| abortAvoid() | const char *reason | Dừng motor, chốt ABORTED và in chẩn đoán | void; motor 0, log lỗi | esp32_line_3sensor_ultrasonic_avoid.ino: waitForClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: waitForMotorSettle(); esp32_line_3sensor_ultrasonic_avoid.ino: checkTurnEncoderAgreement(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | E: hiện tại→ABORTED; gate Pi có thể sau đó chuyển MANUAL và chốt piFault | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| followLine() | int speed, int pwmCap = 255 | Tính sai lệch từ mẫu line, PD, giới hạn tốc độ và phục hồi mất line | void; target/PWM hoặc stop khi mất quá lâu | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | E thường giữ FOLLOW_LINE; controlAction/recoveringLine đổi, không có enum DANG_DI của Pi | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sideOffset() | uint8_t side | Lấy phần thân nhô so mặt cảm biến bên | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: freshSidesReady(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| sidesClear() | float extra = 0.0f | Kiểm tra cả hai bên có khoảng hở xác nhận | bool | esp32_line_3sensor_ultrasonic_avoid.ino: avoidanceClearance() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| avoidanceClearance() | bool frontSafe | Chọn điều kiện khoảng hở cần cho pha quay/đi ngang | bool | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Đọc E, không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| resetSideChecks() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Đặt lại chuỗi xác nhận hai bên | void; bộ đếm sideReadyCount về 0 | esp32_line_3sensor_ultrasonic_avoid.ino: waitForClearance(); esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| freshSidesReady() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Đếm mẫu trống mới ở cả hai bên | bool đã đủ xác nhận | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Cập nhật bộ đếm phụ, không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| waitForClearance() | bool clear, uint32_t now | Thiếu khoảng hở thì dừng chờ; quá hạn thì abort | bool true nếu được làm tiếp, false nếu chờ/lỗi | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | waitingClearance true/false; quá hạn E→ABORTED | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| turnAway() | int pwm | Yêu cầu hai bánh quay ra phía né đã chọn | void; gọi encoderMove | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không tự chuyển E; dùng nhánh né standalone | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| turnToward() | int pwm | Yêu cầu hai bánh quay về phía line | void; gọi encoderMove | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Không tự chuyển E; dùng nhánh né standalone | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| edgeBodyMarginCm() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Tính quãng bù hình bao thân sau mép đo được | float cm | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl(); esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| waitForMotorSettle() | uint32_t now | Dừng và chờ số đếm encoder yên giữa các bước né | bool true đã yên, false còn chờ/lỗi | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | settlingMotion true→false; quá hạn E→ABORTED; không phải helper HOLD của Pi | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| checkTurnEncoderAgreement() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Kiểm tra chênh lệch hai đường bánh/vượt đích quay | bool true hợp lệ; false nếu abort | esp32_line_3sensor_ultrasonic_avoid.ino: updateControl() | TV1 | Sai lệch E→ABORTED, đúng giữ E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/. Nhánh xe gốc/né standalone; Pi tích hợp chặn khi gặp vật trước, không coi các hàm này là tự quay cuối luống. |
| encoderMotionContext() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Suy ngữ cảnh chuyển động từ mode, target và mẫu line | MotionContext enum | esp32_line_3sensor_ultrasonic_avoid.ino: printEncoderMonitoring(); esp32_line_3sensor_ultrasonic_avoid.ino: logEncoderMonitorChanges(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| motionContextName() | MotionContext context | Tên ngữ cảnh chuyển động để log | const char* | esp32_line_3sensor_ultrasonic_avoid.ino: printEncoderMonitoring() | TV1 | Không đổi E/W | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| wheelStatusName() | WheelMotionStatus status | Tên trạng thái giám sát bánh để log | const char* | esp32_line_3sensor_ultrasonic_avoid.ino: printWheelMonitor() | TV1 | Không đổi E/W | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| updateWheelMonitor() | WheelMonitor &wheel, uint32_t count, int target, int actual, MotionContext context, bool insideCurve, float cmPerPulse, uint32_t now | Cập nhật một bánh theo PWM/xung/ngữ cảnh; watchdog thích nghi | void; sửa WheelMonitor qua tham chiếu | esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall() | TV1 | W: IDLE/LOW_SPEED/ACCELERATING/MOVING/STALL_SUSPECTED/STALL_CONFIRMED theo điều kiện | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| printWheelMonitor() | const char *name, const WheelMonitor &wheel, int target, int actual | In snapshot một bánh | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: printEncoderMonitoring() | TV1 | Không đổi W/E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| printEncoderMonitoring() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | In ngữ cảnh và hai WheelMonitor | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: logEncoderMonitorChanges(); esp32_line_3sensor_ultrasonic_avoid.ino: checkEncoderStall(); esp32_line_3sensor_ultrasonic_avoid.ino: printEncoders() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| logEncoderMonitorChanges() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Chỉ log khi giám sát bánh thay đổi | void; nhớ snapshot log | esp32_line_3sensor_ultrasonic_avoid.ino: control() | TV1 | Không tự chuyển E/W | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| checkEncoderStall() | uint32_t now | Giám sát từng bánh và toàn xe sau lệnh điều khiển mới | bool true nếu chưa phải abort, false khi đã abort | esp32_line_3sensor_ultrasonic_avoid.ino: control() | TV1 | W cập nhật; kẹt xác nhận E→ABORTED | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| printEncoders() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | In tổng xung/quãng và phase | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| updateControl() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Điều khiển line/siêu âm và máy trạng thái né gốc | void; PWM và mode theo điều kiện | esp32_line_3sensor_ultrasonic_avoid.ino: control() | TV1 | Standalone: FOLLOW_LINE→CHECK_SIDES→TURN_OUT→OFFSET_OUT→TURN_PARALLEL→BYPASS→FORWARD_CLEAR→TURN_IN→FIND_LINE→ALIGN_HEADING/ALIGN_LINE→FOLLOW_LINE hoặc ABORTED; Pi gate dừng trước chuỗi né khi có vật trước | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| control() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Cửa cập nhật: gate Pi trước, sau đó thuật toán xe và giám sát kẹt | void | esp32_line_3sensor_ultrasonic_avoid.ino: loop() | TV1 | E/cờ theo piBeforeControl/updateControl/checkEncoderStall; G trên Pi độc lập | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| isNumber() | const String &s | Kiểm tra chuỗi chỉ có chữ số | bool | esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không đổi trạng thái | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| printSonar() | uint8_t i, const char *name | In tình trạng một cảm biến | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: logSonarStatus() | TV1 | Có thể gọi helper refresh S; không đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| logSonarStatus() | bool grouped = true | In các sonar theo nhóm hoặc không | void; Serial log | esp32_line_3sensor_ultrasonic_avoid.ino: handleCommand() | TV1 | Không trực tiếp đổi E | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| handleCommand() | String cmd | Giải mã lệnh Serial cũ, chặn lệnh tay khi chế độ Pi | void; log/điều khiển theo lệnh | esp32_line_3sensor_ultrasonic_avoid.ino: pollSerialCommands(); giao_tiep_pi_impl.h: piHandle() | TV1 | Standalone A→FOLLOW_LINE, S/M→MANUAL; lệnh tay chạy motor trong MANUAL; Pi mode chỉ A nội bộ từ RUN, D/E chẩn đoán | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| pollSerialCommands() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Gom ký tự có giới hạn rồi dispatch PI hoặc legacy | void; gọi piHandle hoặc handleCommand | esp32_line_3sensor_ultrasonic_avoid.ino: loop() | TV1 | Không tự gán E; các handler đổi cờ/mode | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| setup() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Khởi tạo chân/PWM/encoder/Serial/line và in READY | void; thiết bị sẵn sàng, motor nhận 0 | Runtime Arduino gọi một lần sau bật/reset | TV1 | ESP32 khởi động mode MANUAL; gate Pi giữ piHeld=true | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| loop() | Không tham số; đọc globals/cảm biến/thời gian theo thân hàm | Poll sonar, line, Serial; tới kỳ gọi control/log | void; lặp bởi runtime | Runtime Arduino gọi lặp lại sau setup | TV1 | E/cờ thay đổi gián tiếp theo các hàm con | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| lambda lineDrive(left,right) bên trong followLine | PWM trái/phải; pwmCap capture | Kẹp PWM không âm và áp trần nhánh line, gọi smoothDrive | void; motor qua cửa applyMotorPWM | followLine | TV1 | Không đổi E trực tiếp | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |
| lambda dispatch() bên trong pollSerialCommands | buffer/length/overflow capture | Đủ dòng thì gọi piHandle hoặc handler legacy, reset buffer | void; xử lý lệnh hoặc log lỗi | pollSerialCommands | TV1 | Theo handler, lambda không có FSM riêng | BẢN XE CŨ LƯU ĐỐI CHIẾU; bản hiện hành ở PBL6_Autonomous_Car/.  |

<a id="file-16"></a>

### 16. [raspberry_pi/phan_camera/dich_vu_camera.py](raspberry_pi/phan_camera/dich_vu_camera.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DichVuCamera.__init__() | tac_vu, phat, khoa_camera, uno | Nối tác vụ/callback/khóa/Uno, tạo cờ bận và hủy | Đối tượng dịch vụ chưa chạy tác vụ | main | TV2 | C: rảnh, cancel=false | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| DichVuCamera.ban() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đọc cờ running của worker | bool | Điều phối; bat_dau; huy; main finally | TV2 | Không đổi C/G | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| DichVuCamera.bat_dau() | ma, data | Từ chối nếu bận; xóa hủy và tạo worker một công việc | None; thread được start | BoDieuPhoi._bat_camera | TV2 | C: rảnh→bận; G đã được caller đặt DANG_CAMERA | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| DichVuCamera.bat_dau.run() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Giữ khóa camera, gọi tác vụ; phát hoàn thành/lỗi nếu chưa hủy | Callback CAMERA_XONG hoặc CAMERA_LOI; không trả trực tiếp cho caller | Thread bên trong bat_dau | TV2 | C: bận→rảnh; G chỉ đổi sau điều phối nhận sự kiện | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| DichVuCamera.huy() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đánh dấu hủy; nếu bận xóa tư thế đã nhớ và gửi STOP Uno | None; chặn bước sau, không ngắt tức thì native inference | Điều phối nhan/loi; close | TV2 | C: cancel=false→true; running có thể còn true tới khi worker kết thúc | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| DichVuCamera.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Hủy rồi chờ worker tối đa thời gian join | None | main finally | TV2 | C: yêu cầu hủy/đóng; không bảo đảm native call đã ngắt tức thì | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |

<a id="file-17"></a>

### 17. [raspberry_pi/phan_camera/tac_vu.py](raspberry_pi/phan_camera/tac_vu.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TacVu.__init__() | cum, camera, khoa, output, luu, cfg, ai | Nối cơ cấu/camera/khóa/lưu trữ/config/model | Đối tượng tác vụ và thư mục ảnh | main | TV2 | Không đổi G | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| TacVu._chup() | x, ma_quet, ben | Kiểm tra khóa/bộ đệm, chụp JPEG, chạy AI, gắn metadata, ghi outbox | anh_id; ảnh/gói được lưu; lỗi có thể raise sau khi giữ ảnh | TacVu.thuc_hien | TV2 | Dữ liệu: chưa có→JPEG/outbox chờ gửi; không đổi G | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| TacVu.thuc_hien() | x | Phân nhánh home/tu_the/chup/quet; quet phải→trái→về | dict kết quả hoặc lỗi; quet trả ma_quet, danh sách ID, so_anh | DichVuCamera worker | TV2 | G vẫn DANG_CAMERA; bước cơ cấu diễn ra bên trong, không có enum QUAY_PHAI/QUAY_TRAI | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |

<a id="file-18"></a>

### 18. [raspberry_pi/phan_camera/cum_camera.py](raspberry_pi/phan_camera/cum_camera.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CumCamera.__init__() | uno, khoa, cfg | Nối Uno/khóa/config, tư thế chưa biết | Đối tượng cơ cấu | main | TV2 | Tư thế nhớ=None | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| CumCamera.doi() | command | Kiểm tra khóa xe rồi gọi Uno.lenh | Chuỗi phần DONE từ Uno hoặc lỗi | home, tu_the | TV2 | Không đổi G; gửi lệnh cơ cấu | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| CumCamera.home() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Yêu cầu xác nhận mốc đặt tay rồi gửi SET_ZERO; không di chuyển | Kết quả Uno.lenh hoặc lỗi | TacVu.thuc_hien | TV2 | Tư thế nhớ→None; U chuyển homing ở firmware | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| CumCamera.tu_the() | z, pan, tilt | Kiểm tra số/góc/Z, gửi POSE, chờ ổn định có kiểm tra khóa | None; cập nhật tu_the_hien_tai sau thành công | TacVu.thuc_hien | TV2 | Tư thế nhớ→tư thế mới; G không đổi | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |

<a id="file-19"></a>

### 19. [raspberry_pi/dung_chung/khoa_chuyen_dong.py](raspberry_pi/dung_chung/khoa_chuyen_dong.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| KhoaChuyenDong.__init__() | xe | Nối xe, callback hủy mặc định false | Đối tượng bảo vệ | main | TV2 | Không có FSM |  |
| KhoaChuyenDong.kiem_tra() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Từ chối khi tác vụ bị hủy hoặc xe.da_khoa không còn đúng | None nếu hợp lệ; RuntimeError nếu sai | TacVu; CumCamera; Uno.lenh qua callback check | TV2 | Không tự đổi G; caller xử lý lỗi |  |

<a id="file-20"></a>

### 20. [raspberry_pi/dung_chung/quan_ly_uno.py](raspberry_pi/dung_chung/quan_ly_uno.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Uno.__init__() | port | Mở cổng Uno 115200, chờ reset, tạo khóa giao dịch/ghi | Đối tượng Serial Uno | main chế độ xe thật | TV2 | Kết nối Uno: đóng→mở; không đổi G |  |
| Uno._gui() | s | Ghi một dòng qua khóa ghi | None; bytes ra Serial | lenh, dung_khan | TV2 | Không đổi G; chưa xác nhận thực thi |  |
| Uno.dung_khan() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đánh dấu hủy và gửi 0 STOP không chờ khóa giao dịch dài | None; gửi lệnh phần mềm | DichVuCamera.huy/worker lỗi; lenh timeout; close | TV2 | Cờ cancel=true; không thay E-stop phần cứng |  |
| Uno.lenh() | command, timeout=130 | Gắn ID, gửi lệnh/HB, chờ đúng DONE/ERR, kiểm tra khóa xe | Chuỗi nội dung DONE hoặc RuntimeError/TimeoutError | CumCamera.doi | TV2 | G không đổi; U do firmware đổi; timeout gửi STOP |  |
| Uno.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Gửi STOP rồi đóng Serial | None | main finally | TV2 | Serial Uno: mở→đóng |  |
| UnoMoPhong.lenh() | command, timeout=130 | Thay Uno thật khi thử mô phỏng/webcam | lenh trả MO_PHONG; dung_khan/close trả None; không ghi chân | main và CumCamera/DichVuCamera ở chế độ mô phỏng chuyển động | TV2 | Không có U thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| UnoMoPhong.dung_khan() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Thay Uno thật khi thử mô phỏng/webcam | lenh trả MO_PHONG; dung_khan/close trả None; không ghi chân | main và CumCamera/DichVuCamera ở chế độ mô phỏng chuyển động | TV2 | Không có U thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| UnoMoPhong.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Thay Uno thật khi thử mô phỏng/webcam | lenh trả MO_PHONG; dung_khan/close trả None; không ghi chân | main và CumCamera/DichVuCamera ở chế độ mô phỏng chuyển động | TV2 | Không có U thật | Chỉ mô phỏng, không xác nhận phần cứng. |

<a id="file-21"></a>

### 21. [arduino/dieu_khien_he_thong/dieu_khien_he_thong.ino](arduino/dieu_khien_he_thong/dieu_khien_he_thong.ino)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| setup() | Không | Khởi tạo cụm camera một lần | void | Runtime Arduino | TV2 | U: ban đầu RANH(0), busy=false, homed=false | ULN2003: kiểm tra host; chưa Build AVR/chạy phần cứng. Góc và bước là lệnh, không phải vị trí đo. |
| loop() | Serial và thời gian | Đọc tối đa 24 byte/lượt, gom dòng rồi cập nhật cơ cấu | void; gọi command/cameraCapNhat | Runtime Arduino lặp liên tục | TV2 | Chuyển U qua hàm con; không chờ motor chạy xong | ULN2003: kiểm tra host; chưa Build AVR/chạy phần cứng. Góc và bước là lệnh, không phải vị trí đo. |

<a id="file-22"></a>

### 22. [arduino/dieu_khien_he_thong/phan_camera.cpp](arduino/dieu_khien_he_thong/phan_camera.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| answer() | id, state, msg="" | Gửi một dòng ID ACK/DONE/ERR cho Pi | void; Serial | command, stopFault, cameraCapNhat | TV2 | Không đổi U trực tiếp | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| cauHinhHopLe() | Các hằng trong chan_va_gioi_han.h | Kiểm tra số đo bước/mm và hành trình, không cần công tắc | bool | command, cameraKhoiTao, cameraCapNhat | TV2 | Không đổi U; false khóa SET_ZERO/POSE và không attach servo | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| stopFault() | msg | Ngừng lệnh, chốt lỗi và xóa homing, giữ pha Z cuối | void; ERR nếu trước đó đang busy | loop khi dòng quá dài; command STOP; cameraCapNhat khi lỗi | TV2 | busy=false, homed=false, faultLatched=true; giữ pha cuối | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| motBuoc() | bool len | Gọi zBuoc rồi cập nhật bộ đếm vị trí theo chiều logic | void; pos +/-1 | cameraCapNhat | TV2 | pos suy ra thay đổi; không phải encoder Z | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| command() | char* s: ID + tên lệnh + tham số | Nhận SET_ZERO (không chuyển động), POSE, HB, STOP; từ chối HOME cũ | void; ACK/DONE/ERR hoặc đặt đích | loop | TV2 | SET_ZERO→homed=true; POSE→busy=true; STOP→homed=false | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| cameraKhoiTao() | Không | Khởi tạo Serial và output Z; chưa attach servo, không tự di chuyển | void | setup | TV2 | homed=false, busy=false | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |
| cameraCapNhat() | GPIO hai limit, millis/micros và globals | Phát bước và cập nhật servo; dừng khi timeout/HB mất | void; zBuoc/servo và DONE/ERR | loop | TV2 | Không đọc GPIO đầu vào; xong→busy=false; lỗi→homed=false | Bản chính không A2/A3/A4; gốc đặt tay SET_ZERO qua xác nhận web; không tự HOME. Pan 30–150°, Tilt 60–120°. |

<a id="file-23"></a>

### 23. [arduino/dieu_khien_he_thong/dong_co_z.cpp](arduino/dieu_khien_he_thong/dong_co_z.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| zKhoiTao() | Không | Đặt D4/D7/D11/D12 OUTPUT và LOW, đặt lại chỉ số pha | void; 4 cuộn tắt lúc khởi tạo | cameraKhoiTao; setup bài thử stepper | TV2 | daCapCuon=false; không đổi trạng thái điều phối | ULN2003: kiểm tra host; chưa Build AVR/chạy phần cứng. Góc và bước là lệnh, không phải vị trí đo. |
| zBuoc() | bool len | Đổi 1 pha trong chuỗi 8 half-step, đảo chiều theo DAO_CHIEU_Z | void; 4 mức logic tới IN1–IN4 | motBuoc; loop bài thử stepper | TV2 | pha đổi 1 bước khi đã cấp cuộn; không đổi busy/homed hoặc G | ULN2003: kiểm tra host; chưa Build AVR/chạy phần cứng. Góc và bước là lệnh, không phải vị trí đo. |
| zTatCuonKhiKhongTai() | Không | Tắt cả 4 cuộn; chỉ dành motor rời không mang tải | void; IN1–IN4 LOW | xuLy OFF trong bài thử stepper | TV2 | daCapCuon=false; firmware chính không tự gọi khi STOP/lỗi | ULN2003: kiểm tra host; chưa Build AVR/chạy phần cứng. Góc và bước là lệnh, không phải vị trí đo. |

<a id="file-24"></a>

### 24. [raspberry_pi/phan_camera/camera_usb.py](raspberry_pi/phan_camera/camera_usb.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CameraUSB.__init__() | index, width=1280, height=720 | Mở webcam lá và đặt kích thước yêu cầu | Đối tượng VideoCapture hoặc RuntimeError | main | TV2 | Camera lá: đóng→mở |  |
| CameraUSB._jpeg() | preview=False | Đọc bỏ vài frame đệm; thu nhỏ nếu preview; mã hóa JPEG | bytes JPEG hoặc lỗi | preview, chup | TV2 | Không đổi FSM; không điều khiển lấy nét chủ động |  |
| CameraUSB.preview() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Lấy JPEG preview từ webcam lá | bytes JPEG | XemTrucTiep.run | TV2 | Không đổi G |  |
| CameraUSB.chup() | path | Lấy JPEG mới rồi ghi path | None; file JPEG | TacVu._chup | TV2 | Ảnh: chưa có→đã ghi; không đổi G |  |
| CameraUSB.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Release webcam lá | None | main finally | TV2 | Camera lá: mở→đóng |  |

<a id="file-25"></a>

### 25. [raspberry_pi/phan_camera/nhan_dien_benh.py](raspberry_pi/phan_camera/nhan_dien_benh.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NhanDien.__init__() | path, mo_phong=False | Kiểm tra model ONNX và nạp YOLO một lần; mô phỏng không nạp model | Đối tượng model hoặc lỗi | main | TV2 | AI: chưa nạp→sẵn sàng; không đổi G |  |
| NhanDien.chay() | path | Predict CPU imgsz=640, kiểm tra 10 lớp/healthy ID 8 | dict doi_tuong, nhãn, confidence, box, timing; fake trả rỗng | TacVu._chup | TV2 | AI xử lý trong G=DANG_CAMERA; không tự chuyển G |  |

<a id="file-26"></a>

### 26. [raspberry_pi/phan_camera/xem_truc_tiep.py](raspberry_pi/phan_camera/xem_truc_tiep.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| XemTrucTiep.__init__() | cam, post | Nối camera và HTTP post; tạo mutex dùng chung với tác vụ | Đối tượng preview và khóa | main | TV2 | Preview chưa chạy |  |
| XemTrucTiep.start() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Khởi động thread preview | None | main | TV2 | Preview: chưa chạy→worker chạy |  |
| XemTrucTiep.run() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Hỏi còn người xem, lấy khóa không chờ, gửi JPEG nếu rảnh | POST frame hoặc ghi loi; không lưu video/không YOLO live | Thread preview | TV2 | Preview: tắt/đang xem/nhường khóa; không đổi G |  |
| XemTrucTiep.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Yêu cầu dừng và join thread | None | main finally | TV2 | Preview: chạy→yêu cầu dừng |  |

<a id="file-27"></a>

### 27. [raspberry_pi/ket_noi_server/gui_ket_qua.py](raspberry_pi/ket_noi_server/gui_ket_qua.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HangDoiKetQua.__init__() | root | Tạo thư mục hàng đợi bền vững | Đối tượng outbox | main | TV2 | Outbox sẵn sàng |  |
| HangDoiKetQua.so_anh() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đếm JPEG tạm còn trong thư mục Pi | int số ảnh | main tạo trạng thái | TV2 | Không đổi trạng thái |  |
| HangDoiKetQua.luu() | x | Ghi JSON tạm, flush/fsync rồi rename | None; mục chờ gửi trên đĩa | TacVu._chup; BoDieuPhoi._ket_qua qua callback | TV2 | Dữ liệu: mới→chờ gửi; không đổi G |  |
| HangDoiKetQua.gui_mot() | post | Đọc một mục, nhúng JPEG, POST; chỉ xóa sau ok=true | True nếu gửi/xóa một mục, False nếu rỗng; lỗi giữ để retry | KetNoi.gui_anh | TV2 | Dữ liệu: chờ→server ACK→xóa bản tạm; lỗi giữ chờ |  |

<a id="file-28"></a>

### 28. [raspberry_pi/ket_noi_server/ket_noi.py](raspberry_pi/ket_noi_server/ket_noi.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| KetNoi.__init__() | url, token, nhan, outbox | Nối URL/token/callback/outbox; tạo hai worker mạng và ảnh | Đối tượng, chưa start | main | TV2 | Mạng chưa chạy |  |
| KetNoi.post() | path, x | Tạo HTTP POST JSON, token, timeout và đọc JSON trả về | Đối tượng JSON hoặc lỗi HTTP/mạng | run, gui_anh qua outbox, XemTrucTiep.run | TV2 | Không đổi G trực tiếp |  |
| KetNoi.run() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Polling nhận lệnh và gửi trạng thái robot | Callback lệnh; cập nhật server; lỗi in log | Thread mạng từ start | TV2 | Không đổi G; lệnh được xếp hàng để main xử lý |  |
| KetNoi.gui_anh() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Gửi từng mục outbox, lỗi thì tăng thời gian chờ retry | Không trả cho main; upload nền | Thread sender từ start | TV2 | Outbox chờ→đã gửi; mất mạng giữ chờ |  |
| KetNoi.start() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Start hai thread mạng/ảnh | None | main | TV2 | Worker: chưa chạy→chạy |  |
| KetNoi.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Báo dừng và join hai worker nếu còn sống | None | main finally | TV2 | Worker: chạy→yêu cầu dừng |  |

<a id="file-29"></a>

### 29. [raspberry_pi/phan_xe/giao_dien.py](raspberry_pi/phan_xe/giao_dien.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GiaoDienXe.dung() | ma: str | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |
| GiaoDienXe.di_den() | ma: str, tram: str | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |
| GiaoDienXe.ve() | ma: str | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |
| GiaoDienXe.da_khoa() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |
| GiaoDienXe.cap_nhat() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |
| GiaoDienXe.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Khai báo hợp đồng bằng typing.Protocol, không phải thuật toán thực thi | Dấu ... trong thân; xem implementation XeESP32/XeMoPhong, không gọi Protocol để chạy xe | Adapter phải đáp ứng để điều phối dùng | TV2; phối hợp TV1 | Không trực tiếp đổi trạng thái; chỉ mô tả giao diện | Protocol, không phải thuật toán xe. |

<a id="file-30"></a>

### 30. [raspberry_pi/phan_xe/chua_ghep.py](raspberry_pi/phan_xe/chua_ghep.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| XeChuaGhep.__init__() | *args | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.dung() | ma | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.di_den() | ma, tram | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.ve() | ma | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.da_khoa() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.cap_nhat() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |
| XeChuaGhep.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Stub báo chưa có adapter xe; không giả xác nhận dừng | da_khoa trả False; dung/di_den/ve raise; các hàm khác None | Chỉ khi chủ động dùng XeChuaGhep thay adapter thật | TV2 | Không có FSM xe thật; không được coi là triển khai hoàn tất | Stub chưa ghép, không dùng thay XeESP32. |

<a id="file-31"></a>

### 31. [raspberry_pi/phan_xe/mo_phong.py](raspberry_pi/phan_xe/mo_phong.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| XeMoPhong.__init__() | phat | Tạo xe giả và callback | Đối tượng pending=None, khoa=true | main khi mô phỏng | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.dung() | ma | Hẹn phát DA_DUNG sau khoảng giả lập | None; pending sự kiện | BoDieuPhoi._dung/loi | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.di_den() | ma, tram | Hẹn DEN_TRAM, không dùng camera thật | None; pending sự kiện | BoDieuPhoi._di_tiep | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.ve() | ma | Hẹn DA_VE, không có đường về thật | None; pending sự kiện | BoDieuPhoi.tick nhánh demo | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.den_end() | ma | Hẹn DEN_END để thử toàn tuyến | None; pending sự kiện | BoDieuPhoi._di_tiep | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.da_khoa() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Trả cờ dừng mô phỏng | bool | Điều phối/KhoaChuyenDong | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.cap_nhat() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Đến hạn thì phát sự kiện pending | None; callback SuKien | BoDieuPhoi.tick | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| XeMoPhong.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Xóa pending và đặt cờ khóa | None | main finally | TV2 | Mô phỏng: khoa true/false; không phải trạng thái chuyển động đo được trên xe thật | Chỉ mô phỏng, không xác nhận phần cứng. |

<a id="file-32"></a>

### 32. [raspberry_pi/phan_camera/camera_mo_phong.py](raspberry_pi/phan_camera/camera_mo_phong.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CameraMoPhong.preview() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Tạo ảnh giả preview có thời gian | bytes JPEG | XemTrucTiep.run | TV2 | Không có camera thật | Chỉ mô phỏng, không xác nhận phần cứng. |
| CameraMoPhong.chup() | path | Tạo ảnh giả rồi ghi vào path | None; JPEG mô phỏng | TacVu._chup | TV2 | Dữ liệu ảnh giả được tạo | Chỉ mô phỏng, không xác nhận phần cứng. |
| CameraMoPhong.close() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Không có tài nguyên camera vật lý để đóng | None | main finally | TV2 | Không có FSM thật | Chỉ mô phỏng, không xác nhận phần cứng. |

<a id="file-33"></a>

### 33. [raspberry_pi/phan_xe/hieu_chinh_tram.py](raspberry_pi/phan_xe/hieu_chinh_tram.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| main() | Không tham số ngoài self; đọc dữ liệu đã nối trong đối tượng | Công cụ xem ảnh/ROI/vị trí mốc, không mở Serial | Console QuanSat hoặc cửa sổ camera; ESC thoát | python -m raspberry_pi.phan_xe.hieu_chinh_tram | TV2 | Không đổi G/P; công cụ độc lập |  |

<a id="file-34"></a>

### 34. [arduino/dieu_khien_he_thong/dong_co_xe.h](arduino/dieu_khien_he_thong/dong_co_xe.h)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| xeKhoiTao() — chỉ khai báo | Không | Khởi tạo motor trong thiết kế cũ, không có implementation đang dùng | Chưa có implementation trong gói | Không được include/gọi trong Uno hiện tại | Di sản cũ; không giao TV1 viết motor bánh vào Uno | Không có chuyển trạng thái thực thi | Bánh hiện thuộc ESP32. Đây không phải hàm đã triển khai. |
| xeCapNhat() — chỉ khai báo | Không | Cập nhật xe trong thiết kế cũ, không có implementation đang dùng | Chưa có implementation trong gói | Không được include/gọi trong Uno hiện tại | Di sản cũ; không giao TV1 viết motor bánh vào Uno | Không có chuyển trạng thái thực thi | Bánh hiện thuộc ESP32. Đây không phải hàm đã triển khai. |
| xeDatPWM() — chỉ khai báo | int trai, int phai | Đặt PWM trong thiết kế cũ, không có implementation đang dùng | Chưa có implementation trong gói | Không được include/gọi trong Uno hiện tại | Di sản cũ; không giao TV1 viết motor bánh vào Uno | Không có chuyển trạng thái thực thi | Bánh hiện thuộc ESP32. Đây không phải hàm đã triển khai. |
| xeDung() — chỉ khai báo | Không | Dừng xe trong thiết kế cũ, không có implementation đang dùng | Chưa có implementation trong gói | Không được include/gọi trong Uno hiện tại | Di sản cũ; không giao TV1 viết motor bánh vào Uno | Không có chuyển trạng thái thực thi | Bánh hiện thuộc ESP32. Đây không phải hàm đã triển khai. |
| xeKhoaChuyenDong() — chỉ khai báo | bool khoa | Khóa quyền chạy trong thiết kế cũ, không có implementation đang dùng | Chưa có implementation trong gói | Không được include/gọi trong Uno hiện tại | Di sản cũ; không giao TV1 viết motor bánh vào Uno | Không có chuyển trạng thái thực thi | Bánh hiện thuộc ESP32. Đây không phải hàm đã triển khai. |

<a id="file-35"></a>

### 35. [kiem_tra/chay_tat_ca.py](kiem_tra/chay_tat_ca.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| main() | Không; Python/g++ và thư mục tests | Chạy unittest Python, 4 suite ESP32 host rồi suite Uno/linh kiện host nếu có g++ | Log, exit code; không upload firmware | python kiem_tra/chay_tat_ca.py | Cả hai | Không điều khiển G/P/E/U thật |  |

<a id="file-36"></a>

### 36. [kiem_tra_phan_cung/thu_servo/src/main.cpp](kiem_tra_phan_cung/thu_servo/src/main.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| setup() | Không | Mở Serial, không tự quay servo | void | Runtime Arduino của firmware thử | TV2 | Firmware thử riêng; không có dp.state | Nạp bài thử thay firmware chính; chỉ dùng linh kiện rời, không mang tải. |
| xuLy() | char* line | Nhận PAN/TILT 80–100°, OFF, PING | void; phản hồi và đích | loop firmware thử | TV2 | attached/đích servo thay đổi | Bài thử không phải giao thức ID HOME/POSE của Pi; không dùng trên cơ cấu có tải. |
| loop() | Serial, thời gian | Gom dòng, cập nhật góc 1°/20 ms | void | Runtime Arduino lặp liên tục | TV2 | Góc lệnh tiến tới đích | Không có vòng chờ chuyển động; bài thử stepper không đọc limit/E-stop. |

<a id="file-37"></a>

### 37. [kiem_tra_phan_cung/thu_stepper/src/main.cpp](kiem_tra_phan_cung/thu_stepper/src/main.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| setup() | Không | Mở Serial, zKhoiTao; không tự quay motor | void | Runtime Arduino của firmware thử | TV2 | Firmware thử riêng; không có dp.state | Nạp bài thử thay firmware chính; chỉ dùng linh kiện rời, không mang tải. |
| xuLy() | char* line | Nhận STEP ±1..256 half-step, STOP/OFF/PING | void; phản hồi và đích | loop firmware thử | TV2 | conLai thay đổi; OFF tắt cuộn; không dùng mm/limit | Bài thử không phải giao thức ID HOME/POSE của Pi; không dùng trên cơ cấu có tải. |
| loop() | Serial, thời gian | Gom dòng, chạy tối đa 1 half-step/10 ms | void | Runtime Arduino lặp liên tục | TV2 | conLai→0 rồi DONE | Không có vòng chờ chuyển động; bài thử stepper không đọc limit/E-stop. |

<a id="file-38"></a>

### 38. [raspberry_pi/phan_xe/nguon_camera_tram.py](raspberry_pi/phan_xe/nguon_camera_tram.py)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NguonCameraTram.__init__() | cfg camera.loai, camera_num, width, height, fps | Mở Picamera2 CSI; cấu hình RGB888/queue=False, start và dọn khi lỗi | Nguồn camera hoặc exception | CameraTram._run, công cụ hiệu chỉnh | TV2 | CSI chưa mở→đang capture | CSI được mock trong kiểm thử, chưa thử camera thật. |
| NguonCameraTram.doc() | Không | capture_array main và kiểm tra ndarray ba kênh | Frame BGR hoặc RuntimeError | CameraTram._run, hieu_chinh_tram.main | TV2 | Không đổi G/P; trả ảnh cho nhận mốc | Ảnh BGR theo adapter hiện có. |
| NguonCameraTram.close() | Không | Stop rồi close nguồn CSI, close ngay cả khi stop lỗi | None | CameraTram._run finally, hieu_chinh_tram.main finally | TV2 | CSI mở→đóng |  |

<a id="file-39"></a>

### 39. [kiem_tra_phan_cung/hieu_chuan_z/src/main.cpp](kiem_tra_phan_cung/hieu_chuan_z/src/main.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tinHieuAnToan() | GPIO A2/A3 | Kiểm tra cả hai limit NC  LOW | bool | xuLy, loop | TV2 | Không đổi trạng thái; false chặn/dừng hiệu chuẩn | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |
| dungDo() | lyDo | Ngừng bước, khóa chạy, hủy tính hợp lệ phép đo, giữ pha Z | void; Serial báo dừng | xuLy hoặc loop khi lỗi | TV2 | conLai→0, choPhep→false; cần kiểm tra và SAN_SANG/DAT_MOC lại | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |
| trangThai() | GPIO và biến đếm | In hai limit, quyền chạy và số half-step đã ra lệnh | void; Serial | xuLy TRANG_THAI; loop khi xong đoạn | TV2 | Không đổi trạng thái; bộ đếm không phải encoder | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |
| xuLy() | char* line | Nhận SAN_SANG/DAT_MOC/LEN/XUONG/DO/DUNG; kiểm tra tham số và tính bước/mm | void; lệnh bước hoặc số BUOC_MM đề xuất | loop | TV2 | Không tự chạy lúc mở khóa; conLai đặt 1..1000 bước; đảo chiều/lỗi hủy phép đo | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |
| setup() | Không | Mở Serial, 4 output Z thấp và pull-up hai limit | void | Runtime Arduino | TV2 | Khởi động: choPhep=false, conLai=0 | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |
| loop() | GPIO, Serial, millis/micros | Kiểm tra bảo vệ, gom dòng và phát tối đa một half-step/lượt 5 ms | void; bước hoặc báo hoàn tất | Runtime Arduino lặp | TV2 | conLai→0 khi xong; hai limit/timeout→khóa, không tự resume | Firmware hiệu chuẩn không tải riêng, không dùng giao thức Pi. Chỉ kiểm tra host, chưa Build AVR/thử thật. |

<a id="file-40"></a>

### 40. [arduino/dieu_khien_tay_cum/src/main.cpp](arduino/dieu_khien_tay_cum/src/main.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dungCum() | lyDo | Dừng Z và giữ góc lệnh hiện tại | void; Serial | xuLy, loop | TV2 | zConLai→0; đích servo→góc hiện tại | Bản kiểm tra trục không công tắc; A2/A3/A4 không dùng. Chạy tay theo bước, không homing; firmware Pi giữ nguyên. |
| trangThai() | Góc lệnh và bước còn lại | In tình trạng cụm, ghi rõ không dùng công tắc | void; Serial | xuLy TRANG_THAI | TV2 | Không đổi trạng thái | Bản kiểm tra trục không công tắc; A2/A3/A4 không dùng. Chạy tay theo bước, không homing; firmware Pi giữ nguyên. |
| xuLy() | char* line | Nhận PAN/TILT/LEN/XUONG/DUNG/PING; kiểm tra tham số | void; cập nhật đích hoặc lỗi | loop | TV2 | Servo nhận đích; Z tối đa 1000 half-step/lệnh | Bản kiểm tra trục không công tắc; A2/A3/A4 không dùng. Chạy tay theo bước, không homing; firmware Pi giữ nguyên. |
| setup() | Không | Mở Serial và khởi tạo driver Z; không đọc A2/A3/A4 | void | Runtime Arduino | TV2 | Chưa attach servo; Z không chạy | Bản kiểm tra trục không công tắc; A2/A3/A4 không dùng. Chạy tay theo bước, không homing; firmware Pi giữ nguyên. |
| loop() | Serial và đồng hồ | Cập nhật Z và hai servo không chặn vòng lặp | void; chuyển động hoặc báo dừng | Runtime Arduino lặp | TV2 | Z xong/timeout→zConLai=0; không tự nhận biết cuối hành trình | Bản kiểm tra trục không công tắc; A2/A3/A4 không dùng. Chạy tay theo bước, không homing; firmware Pi giữ nguyên. |

<a id="file-41"></a>

### 41. [PBL6_Autonomous_Car/src/app/RobotApp.cpp](PBL6_Autonomous_Car/src/app/RobotApp.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RobotApp::updateControl() | Không | Điều hành vòng lặp xe và trạng thái: updateControl | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::control() | Không | Kiểm tra Pi trước khi chạy updateControl và giám sát encoder | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::commandStop() | Không | Trong Pi mode giữ dừng và chốt lỗi; độc lập giữ hành vi TV1 | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::commandAuto() | Không | Điều hành vòng lặp xe và trạng thái: commandAuto | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::commandZero() | Không | Điều hành vòng lặp xe và trạng thái: commandZero | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::commandManual() | char command | Điều hành vòng lặp xe và trạng thái: commandManual | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::commandSpeed() | int speed | Điều hành vòng lặp xe và trạng thái: commandSpeed | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::begin() | Không | Điều hành vòng lặp xe và trạng thái: begin | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| RobotApp::tick() | Không | Cập nhật sonar/line/Serial rồi control theo lịch | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-42"></a>

### 42. [PBL6_Autonomous_Car/src/app/RobotStateMachine.cpp](PBL6_Autonomous_Car/src/app/RobotStateMachine.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RobotStateMachine::setMode() | Mode m, const char *reason | Chuyển trạng thái xe, khởi tạo lại theo logic TV1 | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-43"></a>

### 43. [PBL6_Autonomous_Car/src/communication/Logger.cpp](PBL6_Autonomous_Car/src/communication/Logger.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Logger::printSeparator() | Không | Nhận lệnh, log và báo trạng thái: printSeparator | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::beginLog() | const char *title, LogLevel level | Nhận lệnh, log và báo trạng thái: beginLog | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::endLog() | Không | Nhận lệnh, log và báo trạng thái: endLog | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::logMessage() | const char *title, const char *message | Nhận lệnh, log và báo trạng thái: logMessage | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::logControlAction() | Không | Nhận lệnh, log và báo trạng thái: logControlAction | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::modeName() | Mode m | Nhận lệnh, log và báo trạng thái: modeName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::logStateChange() | Mode from, Mode to, const char *reason | Nhận lệnh, log và báo trạng thái: logStateChange | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::motionContextName() | MotionContext context | Nhận lệnh, log và báo trạng thái: motionContextName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::wheelStatusName() | WheelMotionStatus status | Nhận lệnh, log và báo trạng thái: wheelStatusName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Logger::log() | LogLevel level,const char *title,const char *message | Nhận lệnh, log và báo trạng thái: log | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-44"></a>

### 44. [PBL6_Autonomous_Car/src/communication/PiControl.cpp](PBL6_Autonomous_Car/src/communication/PiControl.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PiControl::hold() | unsigned long ticket | Giữ dừng, chụp số đếm encoder để xác nhận yên | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | Chung | Theo ctx.mode / ctx.pi; Pi mode giữ dừng cho đến RUN hợp lệ | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| PiControl::quiet() | Không | Kiểm tra encoder không đổi đủ MOTOR_SETTLE_MS | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | Chung | Theo ctx.mode / ctx.pi; Pi mode giữ dừng cho đến RUN hợp lệ | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| PiControl::beforeControl() | Không | Ưu tiên HOLD/lỗi/mất HB/vật cản trước thuật toán xe | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | Chung | Theo ctx.mode / ctx.pi; Pi mode giữ dừng cho đến RUN hợp lệ | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| PiControl::handle() | char* line | Nhận HELLO/HB/STATUS/RUN/CAP/HOLD từ Pi; kiểm tra ticket và PWM90–100 | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | Chung | Theo ctx.mode / ctx.pi; Pi mode giữ dừng cho đến RUN hợp lệ | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-45"></a>

### 45. [PBL6_Autonomous_Car/src/communication/SerialCommand.cpp](PBL6_Autonomous_Car/src/communication/SerialCommand.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SerialCommand::isNumber() | const String &s | Nhận lệnh, log và báo trạng thái: isNumber | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SerialCommand::handleCommand() | String cmd | Nhận lệnh, log và báo trạng thái: handleCommand | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SerialCommand::pollSerialCommands() | Không | Một parser không chặn; gọi commandPi trước lệnh xe cũ | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SerialCommand::beginSerial() | Không | Nhận lệnh, log và báo trạng thái: beginSerial | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-46"></a>

### 46. [PBL6_Autonomous_Car/src/communication/Telemetry.cpp](PBL6_Autonomous_Car/src/communication/Telemetry.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Telemetry::printWheelMonitor() | const char *name, const WheelMonitor &wheel, int target, int actual | Nhận lệnh, log và báo trạng thái: printWheelMonitor | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::printEncoderMonitoring() | Không | Nhận lệnh, log và báo trạng thái: printEncoderMonitoring | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::logEncoderMonitorChanges() | Không | Nhận lệnh, log và báo trạng thái: logEncoderMonitorChanges | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::printEncoders() | Không | Nhận lệnh, log và báo trạng thái: printEncoders | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::printSonar() | uint8_t i, const char *name | Nhận lệnh, log và báo trạng thái: printSonar | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::logSonarStatus() | bool grouped | Nhận lệnh, log và báo trạng thái: logSonarStatus | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::printDebugSnapshot() | Không | Nhận lệnh, log và báo trạng thái: printDebugSnapshot | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| Telemetry::snapshot() | Không | Nhận lệnh, log và báo trạng thái: snapshot | RobotSnapshot | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-47"></a>

### 47. [PBL6_Autonomous_Car/src/control/LineController.cpp](PBL6_Autonomous_Car/src/control/LineController.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LineController::resetLineController() | Không | Điều khiển bám line/chuyển động/né vật của TV1: resetLineController | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| LineController::driveLinePWM() | int left, int right, int pwmCap | Điều khiển bám line/chuyển động/né vật của TV1: driveLinePWM | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| LineController::followLine() | int speed, int pwmCap | Bám line bằng thuật toán TV1; giữ nguyên mã nguồn | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-48"></a>

### 48. [PBL6_Autonomous_Car/src/control/MotionController.cpp](PBL6_Autonomous_Car/src/control/MotionController.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MotionController::resetWheelMonitoring() | Không | Điều khiển bám line/chuyển động/né vật của TV1: resetWheelMonitoring | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::phaseLeftCm() | Không | Điều khiển bám line/chuyển động/né vật của TV1: phaseLeftCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::phaseRightCm() | Không | Điều khiển bám line/chuyển động/né vật của TV1: phaseRightCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::phaseDistanceCm() | Không | Điều khiển bám line/chuyển động/né vật của TV1: phaseDistanceCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::turnWheelCm() | Không | Điều khiển bám line/chuyển động/né vật của TV1: turnWheelCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::turnReached() | Không | Điều khiển bám line/chuyển động/né vật của TV1: turnReached | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::resetEncoderPhase() | Không | Điều khiển bám line/chuyển động/né vật của TV1: resetEncoderPhase | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::rampPWM() | int now, int target | Điều khiển bám line/chuyển động/né vật của TV1: rampPWM | int | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::smoothDrive() | int left, int right | Điều khiển bám line/chuyển động/né vật của TV1: smoothDrive | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::encoderMove() | float leftCm, float rightCm, int pwm | Điều khiển bám line/chuyển động/né vật của TV1: encoderMove | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::turnAway() | int pwm | Điều khiển bám line/chuyển động/né vật của TV1: turnAway | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::turnToward() | int pwm | Điều khiển bám line/chuyển động/né vật của TV1: turnToward | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotionController::edgeBodyMarginCm() | Không | Điều khiển bám line/chuyển động/né vật của TV1: edgeBodyMarginCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-49"></a>

### 49. [PBL6_Autonomous_Car/src/control/ObstacleAvoidance.cpp](PBL6_Autonomous_Car/src/control/ObstacleAvoidance.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ObstacleAvoidance::updateAvoidance() | uint32_t now | Điều khiển bám line/chuyển động/né vật của TV1: updateAvoidance | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-50"></a>

### 50. [PBL6_Autonomous_Car/src/core/RobotContext.cpp](PBL6_Autonomous_Car/src/core/RobotContext.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RobotContext::encoderMotionContext() | Không | Trạng thái và lịch cập nhật: encoderMotionContext | MotionContext | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-51"></a>

### 51. [PBL6_Autonomous_Car/src/core/Scheduler.cpp](PBL6_Autonomous_Car/src/core/Scheduler.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Scheduler::controlDue() | Không | Trạng thái và lịch cập nhật: controlDue | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-52"></a>

### 52. [PBL6_Autonomous_Car/src/drivers/EncoderDriver.cpp](PBL6_Autonomous_Car/src/drivers/EncoderDriver.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EncoderDriver::encoderLeftISR() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: encoderLeftISR | void ARDUINO_ISR_ATTR | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::encoderRightISR() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: encoderRightISR | void ARDUINO_ISR_ATTR | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::readEncoderCounts() | uint32_t &left, uint32_t &right | Đọc cảm biến hoặc xuất tín hiệu phần cứng: readEncoderCounts | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::leftPulseCm() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: leftPulseCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::rightPulseCm() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: rightPulseCm | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::resetCounts() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: resetCounts | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderDriver::beginEncoder() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: beginEncoder | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-53"></a>

### 53. [PBL6_Autonomous_Car/src/drivers/LineSensor.cpp](PBL6_Autonomous_Car/src/drivers/LineSensor.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| LineSensor::readRaw() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: readRaw | Sensors | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| LineSensor::updateLine() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: updateLine | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| LineSensor::beginLine() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: beginLine | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-54"></a>

### 54. [PBL6_Autonomous_Car/src/drivers/MotorDriver.cpp](PBL6_Autonomous_Car/src/drivers/MotorDriver.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MotorDriver::normalizePWM() | int pwm | Đọc cảm biến hoặc xuất tín hiệu phần cứng: normalizePWM | int | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::setMotor() | int a, int b, int en, int pwm | Đọc cảm biến hoặc xuất tín hiệu phần cứng: setMotor | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::applyMotorPWM() | int left, int right | Chuẩn hóa PWM90; chặn HOLD/lỗi và giới hạn cap trước xuất motor | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::drive() | int left, int right | Đọc cảm biến hoặc xuất tín hiệu phần cứng: drive | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::stopMotors() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: stopMotors | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::beginPins() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: beginPins | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| MotorDriver::beginPWM() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: beginPWM | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-55"></a>

### 55. [PBL6_Autonomous_Car/src/drivers/UltrasonicSensor.cpp](PBL6_Autonomous_Car/src/drivers/UltrasonicSensor.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UltrasonicSensor::median3() | float a, float b, float c | Đọc cảm biến hoặc xuất tín hiệu phần cứng: median3 | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::resetSonarHistory() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: resetSonarHistory | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::refreshSonarStatus() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: refreshSonarStatus | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::addSonarSample() | uint8_t i, unsigned long us, bool signalFault, const char *faultReason | Đọc cảm biến hoặc xuất tín hiệu phần cứng: addSonarSample | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::inspectPendingEcho() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: inspectPendingEcho | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::pollSonar() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: pollSonar | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarOk() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarOk | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarUsable() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarUsable | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::confirmedClear() | uint8_t i, float minimumCm | Đọc cảm biến hoặc xuất tín hiệu phần cứng: confirmedClear | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarNear() | uint8_t i, float thresholdCm | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarNear | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarStatusName() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarStatusName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarDataName() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarDataName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::measurementFresh() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: measurementFresh | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::sonarClearance() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: sonarClearance | ClearanceState | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::measurementName() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: measurementName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::clearanceName() | uint8_t i | Đọc cảm biến hoặc xuất tín hiệu phần cứng: clearanceName | const char * | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| UltrasonicSensor::beginSonar() | Không | Đọc cảm biến hoặc xuất tín hiệu phần cứng: beginSonar | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-56"></a>

### 56. [PBL6_Autonomous_Car/src/main.cpp](PBL6_Autonomous_Car/src/main.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| setup() | Không | Firmware xe module: setup | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| loop() | Không | Firmware xe module: loop | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-57"></a>

### 57. [PBL6_Autonomous_Car/src/safety/EncoderMonitor.cpp](PBL6_Autonomous_Car/src/safety/EncoderMonitor.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EncoderMonitor::updateWheelMonitor() | WheelMonitor &wheel, uint32_t count, int target, int actual, MotionContext context, bool insideCurve, float cmPerPulse, uint32_t now | Giám sát lỗi và dừng xe: updateWheelMonitor | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| EncoderMonitor::checkEncoderStall() | uint32_t now | Giám sát lỗi và dừng xe: checkEncoderStall | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

<a id="file-58"></a>

### 58. [PBL6_Autonomous_Car/src/safety/SafetyManager.cpp](PBL6_Autonomous_Car/src/safety/SafetyManager.cpp)

| Hàm / handler | Input | Tác dụng | Output / tác động | Ai gọi / dùng | TV | STATUS trước → sau | Ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SafetyManager::abortAvoid() | const char *reason | Giám sát lỗi và dừng xe: abortAvoid | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::sideOffset() | uint8_t side | Giám sát lỗi và dừng xe: sideOffset | float | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::sidesClear() | float extra | Giám sát lỗi và dừng xe: sidesClear | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::avoidanceClearance() | bool frontSafe | Giám sát lỗi và dừng xe: avoidanceClearance | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::resetSideChecks() | Không | Giám sát lỗi và dừng xe: resetSideChecks | void | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::freshSidesReady() | Không | Giám sát lỗi và dừng xe: freshSidesReady | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::waitForClearance() | bool clear, uint32_t now | Giám sát lỗi và dừng xe: waitForClearance | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::waitForMotorSettle() | uint32_t now | Giám sát lỗi và dừng xe: waitForMotorSettle | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::checkTurnEncoderAgreement() | Không | Giám sát lỗi và dừng xe: checkTurnEncoderAgreement | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |
| SafetyManager::checkCollisionAndAvoidLimits() | uint32_t now | Giám sát lỗi và dừng xe: checkCollisionAndAvoidLimits | bool | Xem lớp tương ứng và docs/FUNCTION_MAP.md trong project xe mới | TV1 | Theo RobotContext; xem docs/STATE_MACHINE.md | Xe module hiện hành; kiểm tra byte gốc tại DOI_CHIEU_XE_MOI.json. |

## Bảng chuyển trạng thái

| Tầng | Từ | Sang | Hàm | Điều kiện / hệ quả | TV |
| --- | --- | --- | --- | --- | --- |
| G | Khởi tạo | SAN_SANG | BoDieuPhoi.__init__ | Tạo bộ điều phối | TV2 |
| G | SAN_SANG / TAM_DUNG | DANG_DI | nhan → _di_tiep | Bắt đầu toàn tuyến hoặc tiếp tục khi còn trạm | TV2 + TV1 |
| G | Trạng thái chấp nhận lệnh camera/dừng | DANG_DUNG | nhan → _dung | Yêu cầu xe dừng trước việc tiếp theo | TV2 |
| G | DANG_DUNG | TAM_DUNG | su_kien(DA_DUNG) → tick | Bánh khóa và camera cũ hết bận; action=nghi | TV2 + TV1 |
| G | DANG_DUNG | DANG_CAMERA | tick → _bat_camera | Đã dừng/khóa và action=camera | TV2 |
| G | DANG_DI | DANG_CAMERA | su_kien(DEN_TRAM) → _bat_camera | Đúng mã và xe.da_khoa() hợp lệ | TV2 + TV1 |
| G | DANG_CAMERA | DANG_DI | su_kien(CAMERA_XONG) → _di_tiep | Tự động và còn trạm | TV2 |
| G | DANG_CAMERA | DANG_DI_END | su_kien(CAMERA_XONG) → _di_tiep | Tự động, hết trạm, adapter hỗ trợ END | TV2 |
| G | DANG_CAMERA | TAM_DUNG | su_kien(CAMERA_XONG) | Lệnh camera thủ công | TV2 |
| G | DANG_DI_END | SAN_SANG | su_kien(DEN_END) | Đúng mã, bánh giữ dừng; xóa nhiệm vụ | TV2 + TV1 |
| G | Đang hoạt động | LOI | loi | Lỗi xe/camera/quá hạn; không tự resume | TV2 |
| G | DANG_DUNG | DANG_VE | tick, action=ve | Chỉ nhánh demo/adapter hỗ trợ; XeESP32 chặn yêu cầu về | TV2 |
| G | DANG_VE | SAN_SANG | su_kien(DA_VE) | Chỉ mô phỏng hoặc adapter tương lai | TV2 |
| P | Khởi tạo | BOOT | XeESP32.__init__ | Chưa chạy, chưa bắt tay | TV2 |
| P | BOOT | IDLE | XeESP32.cap_nhat | STATE đúng HELLO ticket, held/quiet, không fault | TV2 + TV1 |
| P | IDLE | WAIT_RUN | XeESP32._run | Đủ điều kiện rồi gửi RUN | TV2 |
| P | WAIT_RUN | SEEK | XeESP32.cap_nhat | STATE đúng RUN, chưa occupied | TV2 |
| P | WAIT_RUN | LEAVE | XeESP32.cap_nhat | Đã ở mốc cũ, cần rời trước | TV2 |
| P | SEEK | APPROACH | XeESP32.cap_nhat | Đủ frame mốc và y_tiep_can; gửi CAP | TV2 |
| P | APPROACH | WAIT_STOP | XeESP32.cap_nhat | Mốc tới y_dung, chưa quá vùng; gửi HOLD | TV2 |
| P | WAIT_STOP | IDLE | XeESP32.cap_nhat | Đúng HOLD/quiet và mốc sau dừng đạt; phát DEN_TRAM/DEN_END | TV2 + TV1 |
| P | Trạng thái được yêu cầu dừng | WAIT_PAUSE | XeESP32.dung | Gửi HOLD | TV2 |
| P | WAIT_PAUSE | IDLE | XeESP32.cap_nhat | Đúng ticket/quiet; phát DA_DUNG | TV2 + TV1 |
| P | LEAVE | SEEK | XeESP32.cap_nhat | Đủ frame mới không còn mốc cũ | TV2 |
| P | Đang xử lý | LOI | XeESP32._error | Chốt fault, gửi HOLD, phát LOI_XE | TV2 |
| E + gate | Khởi động / mode khác | MANUAL, held=true | piHold; setup mặc định | Giữ dừng; không có nghĩa điều khiển tay được phép trong Pi mode | TV1 |
| E + gate | MANUAL, held=true | FOLLOW_LINE, held=false | piHandle RUN → handleCommand(A nội bộ) | Đúng phiên/ID, heartbeat, quiet và PWM hợp lệ | TV1 |
| E + gate | Đang chạy | MANUAL, held=true, fault=true | piBeforeControl | Mất HB/vật trước hoặc lỗi ABORTED | TV1 |
| J | Chưa có job | CHO | Handler.do_POST /api/lenh | Server nhận yêu cầu hợp lệ | TV2 |
| J | CHO | DANG_LAM | Handler.do_POST /api/nhan_lenh | Cấp cho Pi | TV2 |
| J | CHO | HET_HAN / DA_HUY | Handler.do_POST | Quá30s chưa nhận / bị lệnh dừng-hủy thay thế | TV2 |
| J | Job/ảnh kết quả | XONG / LOI | Handler.do_POST /api/ket_qua | Lưu thành công hoặc có trường loi | TV2 |
| U | Chưa xác nhận gốc | RANH, homed=true | command SET_ZERO | Người dùng đặt đúng mốc; cấu hình đã đo; không di chuyển | TV2 |
| U | RANH, homed=true | DI_TU_THE, busy=true | command POSE | Z và góc trong giới hạn, nhận lệnh từ Pi | TV2 |
| U | DI_TU_THE | busy=false | cameraCapNhat | Đã phát đủ bước/góc lệnh; không có phản hồi vị trí thực | TV2 |
| U | Bất kỳ | homed=false, faultLatched=true | stopFault | STOP/timeout; cần xác nhận gốc đặt tay lại | TV2 |
| ESP32 mới | Khởi động | MANUAL + held=true | RobotApp::begin / PiControlState | Chưa có quyền chạy, tất cả PWM bị chặn | Chung |
| ESP32 mới | HOLD/QUIET | FOLLOW_LINE + held=false | PiControl::handle RUN | HELLO/HB hợp lệ, ticket mới, PWM90–100; gọi commandAuto TV1 | Chung |
| ESP32 mới | Đang chạy | MANUAL + held=true | PiControl::hold | Pi yêu cầu HOLD; chờ encoder yên trước chụp | Chung |
| ESP32 mới | Đang chạy | held=true + fault=true | PiControl::beforeControl | Mất HB/vật cản/lỗi; không tự resume | Chung |

## File kiểu dữ liệu, cấu hình và khai báo


| File không có hàm thực thi riêng | Nội dung | TV phụ trách |
|---|---|---|
| `raspberry_pi/dieu_phoi/trang_thai.py` | Enum G của toàn robot | TV2, cùng thống nhất |
| `raspberry_pi/dung_chung/kieu_du_lieu.py` | Dataclass Lenh(ma,loai,tham_so), SuKien(ma,loai,du_lieu); __init__ do dataclass sinh, không phải hàm viết tay | TV2, cùng thống nhất |
| `esp32_line_3sensor_ultrasonic_avoid/RobotTypes.h` | Enum/struct Mode, Sensors, SonarFilter, WheelMonitor…; không có hàm triển khai | TV1 |
| `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi.h` | Cờ/biến gate Pi và prototype; thân hàm nằm ở giao_tiep_pi_impl.h | TV1 + TV2 |
| `arduino/dieu_khien_he_thong/chan_va_gioi_han.h` | Chân, bước/mm, hành trình, góc, timeout và cờ DA_XAC_NHAN | TV2 |
| `arduino/dieu_khien_he_thong/phan_camera.h` | Prototype các hàm camera; thân nằm ở phan_camera.cpp | TV2 |
| `arduino/dieu_khien_he_thong/dong_co_z.h` | Prototype module 4 pha Z; thân ở dong_co_z.cpp | TV2 |
| `cau_hinh/*.json` | Giá trị và tuyến/lịch, không phải hàm | Theo nhóm cấu hình |
| `__init__.py` | File package rỗng, không có hàm | TV2 |

## Giới hạn và điểm cần đọc đúng trong code hiện tại

- Hàm `cap_nhat()` có nhiều nhánh chuyển P, không phải một lệnh gọi là BOOT đi thẳng đến trạm. Nó chạy lặp theo tick.
- `DichVuCamera.bat_dau()` trả về sớm; kết quả nằm trong CAMERA_XONG/CAMERA_LOI của worker, không phải giá trị return của bat_dau.
- `RUN/CAP` trả ticket ở Pi nghĩa đã xếp lệnh vào queue; chỉ phản hồi mới cho biết ESP32 đã nhận/thay trạng thái.
- `da_khoa()` kiểm tra telemetry mới và cờ giữ/yên; không tự dừng xe, không chứng minh vị trí tuyệt đối.
- `DAT_Z_QUET` giữ trạng thái hiện tại và chỉ thay độ cao lượt quét sau; không nâng Z ngay.
- `WAIT_STOP` chờ đúng ticket và kiểm tra quan sát mốc sau lệnh; timestamp frame/độ trễ thực vẫn phải đo trên camera thật.
- `XeESP32._error()` đặt P=LOI, nhưng `BoDieuPhoi.loi()` có thể sau đó gọi xe.dung(), gán P=WAIT_PAUSE trong khi fault vẫn true. Không được suy “P không còn LOI là đã xóa lỗi”; cờ fault vẫn chặn xử lý/chạy.
- Nhánh từ chối lệnh trong `BoDieuPhoi.nhan()` khi đang DANG_DI/DANG_DUNG/DANG_DI_END/DANG_VE có thể gọi loi và chốt G=LOI. Bảng mô tả hành vi hiện tại, không chỉ ý định giao diện.
- Trạng thái vòng né giữ từ code gốc, không đồng nghĩa bản Pi tích hợp tự né vật hoặc có tuyến tự về.
- `Handler.do_POST` cấp job chuyển J=DANG_LAM trước khi robot thực thi. Không dùng J thay cho xác nhận dừng.
- Server hiện bind theo XE_BIND và port cố định **8080** ở cuối chay_server.py. XE_PORT trong vài ghi chú/test không được code server hiện tại đọc; muốn đổi port phải sửa điểm tạo ThreadingHTTPServer và URL client.
- Camera trạm CSI qua NguonCameraTram/Picamera2; webcam USB chụp lá. Uno dùng ULN2003. Số đo dừng, cơ cấu và inference thực chưa được kiểm chứng trên phần cứng trong bản ghép.

Đây là danh mục tra cứu, không cần học hết một lần: chọn một file, đọc hàm chính, theo caller/callee rồi xem bảng chuyển trạng thái. Các file kiểm thử vẫn ở `kiem_tra/` và `tests/` để kiểm tra sau sửa.
