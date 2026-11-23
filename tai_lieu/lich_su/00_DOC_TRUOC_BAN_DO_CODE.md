> Cấu hình Uno mới: không dùng nút E-stop/A4; xem KHONG_DUNG_ESTOP.md. Các nhắc tới E-stop bên dưới là mô tả phiên bản trước.

> Cập nhật camera: Pi Camera CSI cố định nhận trạm; USB webcam trên Z/Pan/Tilt chụp lá. Xem CAMERA_CSI_TRAM_USB_LA.md và THAY_DOI_CODE_TV1.md; mô tả hai webcam cũ đã được thay thế.

# Bản đồ đọc và sửa code — dành cho cả hai thành viên

**Không đọc hết các file từ trên xuống.** Đọc phần 1 trong ba phút, chọn một tình huống ở phần 2, khi cần sửa thì tra phần 3.

Mở thư mục project trong VS Code. Mở file này rồi bấm **Ctrl + Shift + V** để xem Markdown. Các liên kết file bên dưới tính từ thư mục gốc project. Nếu VS Code không mở code trực tiếp từ preview, dùng Ctrl + P nhập đường dẫn; Ctrl + Shift + F tìm tên hàm.

## 1. Nhìn toàn bài trước — năm hộp, hai người

**Mục tiêu:** START → trạm 1…6 → END. Mỗi trạm: dừng → chụp phải/trái → YOLO → về tư thế → đi tiếp.

| Hộp chức năng | Hiểu bằng một câu | Nơi chạy | Người chủ trì |
|---|---|---|---|
| Xe | Bám line và thực hiện chạy/dừng | ESP32 | TV1 |
| Nhận trạm | Camera cố định nhìn vạch và yêu cầu tiếp cận/dừng | Pi | TV2 |
| Điều phối | Quyết định khi nào đi, chụp, tiếp tục hoặc giữ lỗi | Pi | TV2, thống nhất với TV1 |
| Camera lá | Uno chỉnh cơ cấu; Pi chụp và chạy YOLO | Uno + Pi | TV2 |
| Web và dữ liệu | Nhận ý định người dùng, lưu/hiển thị kết quả | Pi + server + trình duyệt | TV2 |

```mermaid
flowchart TB
    W["Web và server"] -->|"HTTP: Pi lấy lệnh"| P["Pi: bộ điều phối"]
    M["Camera cố định: nhận trạm"] -->|"Quan sát mốc"| P
    P -->|"USB Serial riêng"| E["ESP32: bánh và cảm biến line"]
    E -->|"Trạng thái dừng hoặc lỗi"| P
    P -->|"USB Serial riêng"| U["Uno: Z và Pan/Tilt"]
    P --> C["Camera lá và YOLO"]
    C -->|"Ảnh và kết quả"| W
```

**Phải nhớ:** camera trạm CSI cố định không quay theo Pan/Tilt; camera lá là webcam USB trên cụm Z/Pan/Tilt. ESP32 không xử lý ảnh. Uno không điều khiển bánh trong bản này. Không dùng AI để nhận mốc đỏ: phần đó dùng OpenCV theo màu/hình dạng.

### Khi hai người nói “đã xong”, cần phân biệt

| Tín hiệu | Nghĩa | Không có nghĩa |
|---|---|---|
| Server nhận lệnh | Đã xếp yêu cầu vào hàng đợi | Xe đã làm xong |
| ESP32 trả OK HOLD | Đã nhận/thực hiện yêu cầu giữ dừng | Encoder đã yên và camera hết rung |
| STATE đúng ticket, held=1, quiet=1, fault=0 | Giữ dừng và encoder yên theo tiêu chí firmware | Biết vị trí tuyệt đối, có phanh cơ khí |
| DEN_TRAM | Adapter Pi đã chấp nhận vị trí mốc và xác nhận dừng | Hai ảnh đã chụp xong |
| CAMERA_XONG | Tác vụ camera hoàn tất | Server đã nhận hết ảnh |
| Server xác nhận ảnh | Ảnh/kết quả đã được xử lý theo API server | Chuyến đã hoàn thành END |

## 2. Đọc code bằng ba tình huống, không đọc theo thứ tự thư mục

### Tình huống A — xe tới một trạm rồi tự chụp

Đọc theo thứ tự hàng trong bảng. Bắt đầu bằng đường thành công, chưa đọc mọi nhánh lỗi ngay lần đầu.

| Bước | Chuyện đang xảy ra | Mở file và tìm hàm | Người cần hiểu kỹ |
|---|---|---|---|
| 1 | Camera trạm cung cấp ảnh mới | [camera_tram.py](raspberry_pi/phan_xe/camera_tram.py): `run()`, `doc()` | TV2 |
| 2 | Tách vùng đỏ/END, trả vị trí mốc | [nhan_vach_do.py](raspberry_pi/phan_xe/nhan_vach_do.py): `NhanVach.doc()` | TV2 |
| 3 | Xác nhận mốc, yêu cầu giảm tốc rồi giữ dừng | [xe_esp32.py](raspberry_pi/phan_xe/xe_esp32.py): `cap_nhat()` | TV2; TV1 hiểu ý nghĩa yêu cầu |
| 4 | Gửi CAP/HOLD, đọc phản hồi | [ket_noi_esp32.py](raspberry_pi/phan_xe/ket_noi_esp32.py): `gui()`, `run()`, `doc()` | TV2; cùng chốt giao thức |
| 5 | Xe giới hạn PWM, giữ motor và theo dõi encoder | [giao_tiep_pi_impl.h](esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h): `piHandle()`, `piBeforeControl()`, `piQuiet()`; [.ino](esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino): `applyMotorPWM()` | TV1 |
| 6 | Kiểm tra đúng phản hồi và vị trí mốc sau dừng, phát DEN_TRAM | [xe_esp32.py](raspberry_pi/phan_xe/xe_esp32.py): nhánh `WAIT_STOP`, `_held_for_ticket()` | Cả hai |
| 7 | Quyết định bắt đầu camera | [bo_dieu_phoi.py](raspberry_pi/dieu_phoi/bo_dieu_phoi.py): `su_kien()`, `_bat_camera()` | TV2; TV1 hiểu điều kiện |
| 8 | Chạy công việc camera ở worker riêng | [dich_vu_camera.py](raspberry_pi/phan_camera/dich_vu_camera.py): `bat_dau()` | TV2 |
| 9 | Quay phải, chụp/AI; quay trái, chụp/AI; về tư thế | [tac_vu.py](raspberry_pi/phan_camera/tac_vu.py): `thuc_hien()` nhánh `quet`, `_chup()` | TV2 |
| 10 | Báo CAMERA_XONG, chuyển trạm tiếp | [bo_dieu_phoi.py](raspberry_pi/dieu_phoi/bo_dieu_phoi.py): `su_kien()`, `_di_tiep()` | Cả hai |
| 11 | Rời mốc cũ, sau đó mới bật nhận trạm mới | [xe_esp32.py](raspberry_pi/phan_xe/xe_esp32.py): nhánh `LEAVE` | Cả hai |

Sau trạm 6: `den_end()` → đợi mốc END → DEN_END → điều phối kết thúc. Không kết thúc ngay khi chụp xong trạm 6.

### Tình huống B — người dùng đặt góc camera từ web

| Bước | Input → xử lý → output | File cần đọc |
|---|---|---|
| 1 | Giá trị Z/Pan/Tilt → JavaScript tạo JSON → POST /api/lenh | [index.html](web/phan_camera/index.html): `api()`, handler `onclick` |
| 2 | HTTP → kiểm tra token/loại lệnh → lưu công việc chờ | [chay_server.py](may_chu/chay_server.py): `Handler.do_POST()` |
| 3 | Pi hỏi /api/nhan_lenh → giải mã → hàng đợi lệnh Pi | [ket_noi.py](raspberry_pi/ket_noi_server/ket_noi.py): `run()`; [lenh_tu_web.py](raspberry_pi/dau_vao/lenh_tu_web.py): `giai_ma()` |
| 4 | Lệnh → kiểm tra trạng thái → yêu cầu xe giữ dừng trước khi chỉnh | [bo_dieu_phoi.py](raspberry_pi/dieu_phoi/bo_dieu_phoi.py): `nhan()`, `_dung()`, `tick()` |
| 5 | Tác vụ đặt tư thế → kiểm tra giới hạn → gửi POSE qua Uno | [cum_camera.py](raspberry_pi/phan_camera/cum_camera.py): `tu_the()`, `doi()`; [quan_ly_uno.py](raspberry_pi/dung_chung/quan_ly_uno.py): `lenh()` |
| 6 | POSE → Uno điều khiển bốn pha ULN2003 và hai servo → DONE/ERR | [phan_camera.cpp](arduino/dieu_khien_he_thong/phan_camera.cpp): `command()`, `cameraCapNhat()`; [dong_co_z.cpp](arduino/dieu_khien_he_thong/dong_co_z.cpp): `zBuoc()` |
| 7 | Hoàn tất → bộ điều phối giữ tạm dừng → web đọc kết quả | `su_kien()`; `refresh()` trong web |

Đổi tư thế thủ công xong xe không tự chạy lại. Điều này khác với hoàn thành quét tự động trong chuyến.

### Tình huống C — chụp xong nhưng mất Wi-Fi

| Bước | Chuyện đang xảy ra | Mở file |
|---|---|---|
| 1 | Ảnh được chụp, YOLO trả nhãn/box, gắn trạm/bên/thời gian | [tac_vu.py](raspberry_pi/phan_camera/tac_vu.py): `_chup()` |
| 2 | Kết quả ghi vào hàng đợi cục bộ | [gui_ket_qua.py](raspberry_pi/ket_noi_server/gui_ket_qua.py): `luu()` |
| 3 | Worker gửi ảnh thất bại thì giữ để thử lại | [ket_noi.py](raspberry_pi/ket_noi_server/ket_noi.py): `gui_anh()`; `HangDoiKetQua.gui_mot()` |
| 4 | Server nhận thành công, lưu ảnh/SQLite và xác nhận | [chay_server.py](may_chu/chay_server.py): nhánh `/api/ket_qua` |
| 5 | Web hỏi trạng thái, hiển thị kết quả đã lưu | [index.html](web/phan_camera/index.html): `refresh()` |

Mất Wi-Fi/server khác với mất USB Pi–ESP32. Mất mạng upload có hàng đợi; mất liên lạc điều khiển phải dừng theo watchdog. Bộ đệm đầy thì không chụp thêm vô hạn.

## 3. Khi muốn sửa, tra bảng này

### TV1 — xe và ESP32

| Muốn sửa / hiện tượng | File đầu tiên | Hàm/từ khóa | Có cần báo TV2? |
|---|---|---|---|
| Bám line lệch hoặc lắc | [.ino xe](esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino) | `followLine`, `LINE_KP`, `LINE_KD` | Báo để thử lại căn trạm |
| Không qua được cua | `.ino` xe | `followLine`, giới hạn tốc độ và mẫu line | Có, ảnh hưởng thời gian/vị trí trạm |
| Encoder sai quãng hoặc chiều | `.ino` xe | PPR, đường kính bánh, chân encoder | Có, ảnh hưởng xác nhận dừng |
| Siêu âm báo sai/vật cản | `.ino` xe | `sonarNear`, ngưỡng khoảng cách, lọc sonar | Có nếu đổi chính sách dừng/né |
| Bánh chạy lại trong lúc chụp | [giao_tiep_pi_impl.h](esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h) và `.ino` | `piHeld`, `piBeforeControl`, `applyMotorPWM` | Bắt buộc cùng kiểm tra |
| Thay heartbeat/timeout/trần PWM | [giao_tiep_pi.h](esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi.h) | `PI_WATCHDOG_MS`, `PI_MAX_PWM` | Bắt buộc, có đầu Pi tương ứng |
| Thay cú pháp lệnh/STATE | `giao_tiep_pi_impl.h` | `piHandle` | Bắt buộc sửa client và tests cùng phiên bản |

### TV2 — Pi, camera, dữ liệu và giao diện

| Muốn sửa / hiện tượng | File đầu tiên | Hàm/từ khóa |
|---|---|---|
| Đổi cổng ESP32/camera trạm | [xe.json](cau_hinh/xe.json) | `serial`, `camera.device` |
| Đổi cổng Uno/camera lá/model | [camera.json](cau_hinh/camera.json) | `serial`, `camera_usb.index`, `model` |
| Không nhận đỏ hoặc nhận nhầm | [xe.json](cau_hinh/xe.json), [nhan_vach_do.py](raspberry_pi/phan_xe/nhan_vach_do.py) | HSV, ROI, kích thước; `NhanVach.doc` |
| Camera mất/ảnh trễ | [camera_tram.py](raspberry_pi/phan_xe/camera_tram.py) | `run`, timestamp; `frame_max_s` trong config |
| Dừng sớm/muộn | `xe.json` + [xe_esp32.py](raspberry_pi/phan_xe/xe_esp32.py) | `y_tiep_can`, `y_dung`, `pwm_tiep_can`; cùng TV1 đo phanh |
| Đếm trùng hoặc bỏ trạm | `xe_esp32.py` | `SEEK`, `APPROACH`, `WAIT_STOP`, `LEAVE` |
| Đổi số/thứ tự trạm | [tuyen.json](cau_hinh/tuyen.json) | `tram`; đồng bộ danh sách web/lịch và thay mốc thật |
| Đổi giờ chạy | [lich_chay.json](cau_hinh/lich_chay.json) | `bat`, `gio`, `tram`; vẫn cần xác nhận START |
| Đổi góc phải/trái/Z/tư thế về | `camera.json` | `quet`; hiệu chỉnh và thống nhất giới hạn Uno |
| Đổi trình tự chụp | [tac_vu.py](raspberry_pi/phan_camera/tac_vu.py) | `thuc_hien`, `_chup` |
| Đổi cách điều khiển servo/Z | [phan_camera.cpp](arduino/dieu_khien_he_thong/phan_camera.cpp), [dong_co_z.cpp](arduino/dieu_khien_he_thong/dong_co_z.cpp) | `cameraCapNhat`, `command`, `zBuoc` |
| Đổi chân/bước mỗi mm/limit Uno | [chan_va_gioi_han.h](arduino/dieu_khien_he_thong/chan_va_gioi_han.h) | `BUOC_MM`, `Z_MAX`, chân |
| Ảnh lá cũ/nhòe/sai thiết bị | [camera_usb.py](raspberry_pi/phan_camera/camera_usb.py) | `_jpeg`, `chup`; kiểm tra lấy nét/gá thực tế |
| Thay model/cấu hình dự đoán | [nhan_dien_benh.py](raspberry_pi/phan_camera/nhan_dien_benh.py) | `__init__`, `chay`; model config |
| Thay phản ứng khi AI lỗi | `tac_vu.py` + `camera.json` | `cho_di_tiep_khi_loi_ai` |
| Thay quyết định sau chụp/dừng/lỗi | [bo_dieu_phoi.py](raspberry_pi/dieu_phoi/bo_dieu_phoi.py) | `nhan`, `su_kien`, `tick`, `loi` |
| Ảnh không lên server | [gui_ket_qua.py](raspberry_pi/ket_noi_server/gui_ket_qua.py), [ket_noi.py](raspberry_pi/ket_noi_server/ket_noi.py) | `luu`, `gui_mot`, `gui_anh` |
| Server đổi IP/port | `camera.json` + cấu hình server | `server`, `XE_BIND`; server hiện cố định port 8080, đổi port cần sửa điểm khởi tạo server |
| Đổi API/SQLite/lưu ảnh server | [chay_server.py](may_chu/chay_server.py) | `Handler.do_GET`, `do_POST`; cùng sửa caller nếu đổi API |
| Đổi nút/hiển thị/trạng thái web | [index.html](web/phan_camera/index.html), [lenh.js](web/dieu_khien_chuyen/lenh.js) | `api`, `refresh`, `liveLoop`, `onclick` |
| Nối thêm thiết bị/module | [main.py](raspberry_pi/main.py) | `main`; sau khi hiểu module mới sửa nơi nối |

## 4. Quy tắc sửa để hai người không làm hỏng phần của nhau

| Loại thay đổi | Cách làm |
|---|---|
| Chỉnh số đã có trong config | Sửa config trước; ghi lý do và giá trị đo. Thử lại chức năng liên quan |
| Sửa thuật toán nội bộ | Giữ nguyên đầu vào/đầu ra nếu được. TV1 giữ xe, TV2 giữ camera/Pi |
| Đổi lệnh Serial hoặc dữ liệu trả về | Cùng sửa firmware + client Pi + tài liệu giao thức + tests. Không bàn giao một đầu riêng |
| Đổi mã trạm/số trạm | Cùng sửa tuyến, web/lịch, tests và mốc thật; không sửa một danh sách rồi tưởng toàn bộ đã đồng bộ |
| Thay model | Cập nhật file/config và kiểm tra nhãn/output/thời gian; không mặc định model mới có cùng đặc tính |
| Thay hành vi dừng/hủy/đi tiếp | Cả hai cùng thử; không chỉ kiểm tra riêng một hàm |

Sau khi sửa:
1. Ghi một câu: “Tôi đổi gì, ở file nào, ảnh hưởng ai?”.
2. Chạy bài kiểm tra tương ứng; thay hợp đồng thì chạy cả bộ.
3. Khi đụng phần cứng, kiểm thử trên bàn trước rồi một trạm; ghi rõ PASS phần mềm khác PASS xe thật.
4. Gửi đúng một bản ZIP có tên phiên bản/ngày; tránh gửi nhiều file rời khiến hai đầu khác phiên bản.

Không mở thêm Serial ở file khác; không đọc cùng một camera từ hai owner; không cho ESP32 tự nhả giữ theo số giây trong lúc Pi còn chụp.

## 5. Cách học chung trong ba buổi ngắn

| Buổi | Hai người làm gì? | Kết quả hiểu được |
|---|---|---|
| 1 | Chạy mô phỏng theo [README](README.md); đi theo tình huống A, mỗi người nói phần mình | Biết một trạm đi qua những module nào và tín hiệu cho đi tiếp |
| 2 | TV1 giải thích HOLD/QUIET/RUN; TV2 giải thích tác vụ quét và CAMERA_XONG | Không nhầm “nhận lệnh” với “hoàn thành” |
| 3 | Chọn một thay đổi nhỏ, ví dụ góc phải hoặc vùng đỏ; tra phần 3, sửa/thử và giải thích lại | Biết tìm đúng file thay vì sửa mò cả project |

Mỗi người không cần nhớ mọi dòng code. Cả hai cần nắm luồng và hợp đồng; người chủ trì phải hiểu kỹ phần mình.

Phiếu ghi khi đọc một hàm:
```text
Tên hàm / file:
Ai gọi nó?
Input là gì?
Nó xử lý gì?
Gọi tiếp ai hoặc phát sự kiện gì?
Nếu lỗi thì sao?
Ai chịu trách nhiệm sửa?
```

## 6. Giới hạn phải biết trước khi trình bày hoặc chạy xe

- START xác nhận thủ công; END xanh dương là quy ước hiện có trong cấu hình, phải làm mốc thật.
- Mốc đỏ không có ID nên bỏ sót có thể làm sai thứ tự. Chưa có cơ chế bảo đảm tự định vị lại.
- Chưa có tuyến tự về START/nhảy trạm. Các nút demo cũ không chứng minh đã làm được trên xe thật.
- Chế độ Pi tích hợp dừng khi gặp vật; thuật toán né gốc giữ để thử standalone.
- Chỉ mô phỏng/C++ host đã đạt. Chưa build ESP32 SDK, chưa thử điện/cơ khí, camera và model thật trong pipeline mới.
- E-stop phần cứng độc lập; encoder quiet không bảo đảm camera hết rung hoặc xe có phanh.

**Muốn biết cách chạy:** [BAT_DAU_TRIEN_KHAI.md](BAT_DAU_TRIEN_KHAI.md).
**Muốn xem hợp đồng kỹ:** [GIAO_THUC_PI_ESP32.md](giao_uoc_chung/GIAO_THUC_PI_ESP32.md).
**Muốn xem toàn bộ bàn giao:** [BAN_GIAO_CHO_TV1.md](BAN_GIAO_CHO_TV1.md).
**Muốn xem bằng chứng đã thử:** [KIEM_CHUNG_TICH_HOP.md](KIEM_CHUNG_TICH_HOP.md).

**Bảng chi tiết mọi hàm và trạng thái:** [DANH_MUC_FILE_HAM_STATUS.md](DANH_MUC_FILE_HAM_STATUS.md). Có thể mở `BANG_HAM_TRA_CUU.html` bằng Chrome để tìm/lọc theo TV.
