> CẬP NHẬT: firmware xe hiện hành ở PBL6_Autonomous_Car/. Xem THAY_DOI_XE_MOI.md để biết các hook Pi và bảng đối chiếu byte với ZIP mới của TV1. Nội dung về thư mục xe cũ bên dưới chỉ mang tính lịch sử.

> Cấu hình Uno mới: không dùng nút E-stop/A4; xem KHONG_DUNG_ESTOP.md. Các nhắc tới E-stop bên dưới là mô tả phiên bản trước.

> Cập nhật camera: Pi Camera CSI cố định nhận trạm; USB webcam trên Z/Pan/Tilt chụp lá. Xem CAMERA_CSI_TRAM_USB_LA.md và THAY_DOI_CODE_TV1.md; mô tả hai webcam cũ đã được thay thế.

# Bàn giao PBL6 — xe ESP32 và camera chụp lá tại trạm

> Đọc file này trước. Đây là bản tích hợp phần mềm từ code xe ESP32 và bộ camera/web có sẵn. Đã thử bằng mô phỏng và C++ host; chưa build bằng ESP32 SDK, chưa nạp/chạy trên phần cứng thật. Không coi các thông số cấu hình mẫu là thông số đã đo.

## 1. Mục tiêu thống nhất

Xe chạy trên một line liên tục, từ START qua trạm 1–6 rồi tới END. Tại mỗi trạm, xe dừng và giữ bánh, camera quay phải rồi trái để chụp và chạy YOLO trên Raspberry Pi. Xong tác vụ, camera về tư thế phù hợp di chuyển, xe mới được chạy tiếp. Ảnh/kết quả gửi server bằng hàng đợi nền, không cần người dùng mở web đúng lúc.

- ESP32 và cảm biến line vẫn phụ trách bám đường, không chuyển toàn bộ sang camera.
- Camera USB cố định trên Pi chỉ nhận trạm và hỗ trợ căn dừng.
- Camera lá trên Z/Pan/Tilt là thiết bị riêng, không dùng chung với camera trạm.
- Không dùng AprilTag, GPS hoặc Visual Teach & Repeat trong bản này.
- Đổi luống bằng line nối liên tục; khả năng qua cua cần thử bằng xe thật.

## 2. Phần cứng và quyền điều khiển

| Thiết bị | Nhiệm vụ | Người phụ trách chính |
|---|---|---|
| ESP32 + L298N + motor bánh | Chạy/dừng, bám line | TV1 |
| 3 cảm biến line | Phản hồi lệch line | TV1 |
| 2 encoder | Chuyển động bánh, giám sát kẹt, xác nhận bánh yên | TV1 |
| 3 siêu âm | Phát hiện vật cản và bảo vệ theo code xe | TV1 |
| Pi + camera trạm cố định | Nhận đỏ/END, logic tiếp cận trạm | TV2 |
| Uno + driver Z + motor bước + 2 servo | Home, nâng hạ và quay camera | TV2 |
| Camera lá + YOLO ONNX | Chụp, nhận diện trên Pi | TV2 |
| Server/web | Lưu dữ liệu, trạng thái và yêu cầu điều khiển | TV2 |
| Nguồn, E-stop, nghiệm thu toàn xe | Chốt điện/cơ khí và thử an toàn | Cả hai |

**Bản hiện tại dùng Pi Camera CSI cố định nhận trạm và một webcam USB trên Z/Pan/Tilt chụp lá.** Adapter CSI là NguonCameraTram/Picamera2. Uno điều khiển 28BYJ-48 5V qua ULN2003 và hai SG90. Không đổi hợp đồng Pi–ESP32 khi thay driver Z.

Pi mở hai cổng USB Serial khác nhau: Pi–ESP32 và Pi–Uno. Không ghép motor bánh vào firmware Uno trong kiến trúc này. Các file Uno nhắc tới motor bánh là di sản bản cũ, không phải module xe đang dùng.

## 3. Luồng hoạt động chi tiết

| Bước | Pi/TV2 | ESP32/TV1 |
|---|---|---|
| Khởi động | Nạp cấu hình/model, mở thiết bị; bắt tay HELLO | Giữ bánh dừng; không tự chạy sau reset |
| START | Người vận hành xác nhận đúng vị trí xuất phát | Cung cấp HOLD/QUIET và trạng thái hợp lệ |
| Chạy line | Đọc camera trạm liên tục | Bám line bằng cảm biến; giám sát encoder/siêu âm |
| Thấy trạm | Xác nhận nhiều frame mới, gửi CAP | Giảm trần PWM, vẫn bám line |
| Tới vùng dừng | Gửi HOLD có mã yêu cầu | Dừng/giữ motor, chờ encoder yên |
| Xác nhận tại trạm | Chờ đúng ticket và held/quiet; kiểm tra vị trí mốc sau dừng | Tiếp tục giữ bánh; không tự chuyển sang chạy |
| Chụp hai bên | Uno đặt tư thế phải → ổn định → chụp/YOLO; làm tương tự bên trái | Giữ dừng suốt tác vụ |
| Đi tiếp | Cơ cấu về tư thế; gửi RUN nếu chưa hủy/lỗi | Chỉ nhả giữ khi nhận RUN hợp lệ |
| Rời mốc cũ | Đợi nhiều frame xác nhận không còn mốc cũ rồi mới nhận trạm mới | Tiếp tục bám line |
| END | Sau trạm 6 vẫn đi tới END, xác nhận giữ dừng rồi kết thúc | Giữ dừng ở END |

Không dùng “đợi đúng N giây rồi tự chạy” để thay cho hoàn thành tác vụ. Thời gian chờ ổn định và timeout vẫn cần, nhưng không phải tín hiệu cho phép chạy tiếp.

## 4. Các quyết định quan trọng, tránh hiểu khác nhau

1. **START hiện là xác nhận thủ công**, không phải camera tự nhận mốc START.
2. Trạm dùng đỏ; END mặc định dùng xanh dương. Mẫu END là cấu hình ban đầu phải làm và thử thực tế.
3. Mốc không mã: đếm theo thứ tự. Bỏ sót một mốc có thể làm sai số trạm; hệ thống chưa có định vị tuyệt đối để tự sửa mọi trường hợp này.
4. Không dán băng đỏ làm mất line đen. Thử bố trí mảng đỏ hai bên, giữ line giữa; kiểm tra trên cảm biến và camera thật.
5. Bản tích hợp **dừng khi gặp vật cản**, không tự đi vòng trong luống. Thuật toán né của code gốc vẫn giữ để thử standalone; muốn bật lại trong chuyến phải thiết kế xử lý bỏ trạm/vùng né trước.
6. Xe thật chỉ hỗ trợ toàn tuyến tuần tự. Chưa hỗ trợ tự về START hoặc đi thẳng tới một trạm tùy chọn. Nút cũ trên web có thể vẫn hiện nhưng các yêu cầu này bị từ chối ở chế độ xe thật.
7. Sau END hoặc reset giữa tuyến, không tự resume. Đưa xe về START, kiểm tra và xác nhận lại.
8. Lịch Pi mặc định tắt. Có thể khởi chạy một chuyến đã được xác nhận START; chưa có cơ chế tự về START để chạy lại hàng ngày.
9. ACK/OK HOLD chỉ nghĩa nhận lệnh; QUIET theo đúng ticket mới được dùng để xác nhận dừng theo encoder. Encoder yên chưa chứng minh camera hết rung.
10. DONE của Uno là hoàn tất lệnh theo firmware, không phải cảm biến đo lại chính xác tư thế Z/Pan/Tilt.
11. Lỗi chụp/cơ cấu giữ xe dừng. Lỗi AI vẫn lưu ảnh; mặc định không cho đi tiếp (`cho_di_tiep_khi_loi_ai=false`).
12. Web/server không điều khiển PWM trực tiếp; mọi yêu cầu phải qua điều phối và adapter xe.

## 5. TV1 cần đọc/sửa những file nào?

| File | Vai trò / lưu ý |
|---|---|
| `esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino` | Code xe gốc; giữ PD, encoder, siêu âm. Thêm cửa chặn ở `applyMotorPWM()`, hook `control()`, ghép parser nhận Pi |
| `esp32_line_3sensor_ultrasonic_avoid/RobotTypes.h` | Giữ kiểu/trạng thái xe gốc |
| `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi.h` | Cờ tích hợp, biến trạng thái giữ/lỗi, watchdog, trần PWM |
| `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h` | HELLO/HB/RUN/CAP/HOLD/STATUS; encoder quiet; chặn chạy khi lỗi |
| `tests/esp32_avoid/` | Các bài host xe gốc và bài giao thức Pi mới |
| `giao_uoc_chung/GIAO_THUC_PI_ESP32.md` | Hợp đồng trao đổi giữa hai người |

`PI_CONTROL_ENABLED=1` mặc định: bánh bị giữ khi bật nguồn, lệnh chạy tay cũ bị chặn; D/E vẫn phục vụ chẩn đoán. Muốn thử xe gốc độc lập, đặt 0 và nạp lại. Trước tích hợp phải đặt lại 1, không dùng chế độ standalone cho luồng camera.

TV1 cần đo: PPR từng bánh, đường kính bánh, chiều quay, tốc độ theo tải, quãng dừng và khả năng qua cua. Giá trị 20 PPR và 6.5 cm hiện chưa được xác nhận là số thực của xe.

## 6. TV2 phụ trách những file nào?

| Nhóm / file | Nhiệm vụ |
|---|---|
| `raspberry_pi/main.py` | Khởi tạo/nối module; không nhét thuật toán xe vào đây |
| `raspberry_pi/phan_xe/ket_noi_esp32.py` | Một owner Serial ESP32, gửi lệnh, đọc STATE, heartbeat |
| `raspberry_pi/phan_xe/camera_tram.py` | Một thread đọc camera trạm, giữ quan sát mới nhất |
| `raspberry_pi/phan_xe/nhan_vach_do.py` | Màu/hình dạng/ROI, chỉ trả quan sát, không gọi motor |
| `raspberry_pi/phan_xe/xe_esp32.py` | Tiếp cận, đợi dừng, kiểm tra mốc, rời mốc, thứ tự trạm và END |
| `raspberry_pi/phan_xe/hieu_chinh_tram.py` | Xem và hiệu chỉnh mốc, không mở Serial |
| `raspberry_pi/dieu_phoi/` | Trình tự toàn chuyến, lệnh ưu tiên, lỗi, tạm dừng/tiếp tục |
| `raspberry_pi/phan_camera/` | Cơ cấu camera, chụp hai bên, YOLO, preview |
| `raspberry_pi/dung_chung/quan_ly_uno.py` | Một owner Serial Uno, riêng với ESP32 |
| `raspberry_pi/ket_noi_server/` | Gửi trạng thái, lấy lệnh, hàng đợi ảnh và gửi lại |
| `may_chu/`, `web/` | API, SQLite, lưu ảnh và giao diện |
| `arduino/dieu_khien_he_thong/` | Firmware Uno cho cơ cấu camera |

Luồng chính: `DEN_TRAM` đúng mã → điều phối gọi tác vụ `quet` → hoàn tất hai ảnh và tư thế về → `CAMERA_XONG` → điều phối gọi trạm tiếp. Sau trạm cuối chuyển sang `DANG_DI_END`, không kết thúc ngay tại trạm 6.

## 7. Giao thức Pi–ESP32 cần thống nhất

USB Serial, baud **115200**, mỗi thông điệp một dòng kết thúc bằng newline. Không cho hai parser đọc tranh Serial. ESP32 giữ log cũ; Pi chỉ xử lý dòng bắt đầu `PI `.

| Pi gửi — ví dụ | Ý nghĩa |
|---|---|
| `PI 100 HELLO` | Bắt tay một phiên sau reset, luôn giữ dừng |
| `PI 0 HB` | Heartbeat |
| `PI 0 STATUS` | Yêu cầu trạng thái |
| `PI 101 RUN 65` | Chạy line với trần PWM 65 nếu đủ điều kiện |
| `PI 102 CAP 45` | Giảm trần PWM để tiếp cận |
| `PI 103 HOLD` | Dừng và giữ quyền chạy |

ID trên chỉ minh họa; chương trình Pi sinh ID. PWM không phải vận tốc m/s.

Ví dụ phản hồi:
```text
PI 103 OK HOLD
PI 0 STATE 103 1 1 0 0 250 252
```

Thứ tự trường STATE: `ticket held quiet fault mode left_count right_count`.
Ví dụ trên: ticket 103, giữ dừng, encoder yên, không lỗi, mode 0; số xung hai bánh là 250 và 252.

- Pi đối chiếu ticket HOLD đang chờ, không dùng phản hồi cũ để kích hoạt chụp.
- Encoder không đổi >=200 ms mới quiet; còn xung quá 1500 ms khi giữ dừng thì lỗi.
- HB gửi khoảng 200 ms khi main Pi còn hoạt động. ESP32 mất HB quá 800 ms sau phiên thì giữ dừng/chốt lỗi.
- Pi yêu cầu telemetry không quá cũ (mẫu 0.6 s), frame không quá cũ (mẫu 0.5 s).
- RUN/CAP cũ bị từ chối; HOLD luôn có thể làm dừng nhưng không hạ ticket.
- Reconnect không tự xóa lỗi hoặc chạy lại. Đọc tài liệu giao thức trước khi thay timeout.
- Các giá trị là ngưỡng phần mềm ban đầu, không bảo đảm thời gian dừng vật lý.

## 8. Cấu hình: sửa ở một nơi

| File | Chứa gì? | Ai chốt? |
|---|---|---|
| `cau_hinh/xe.json` | Serial ESP32, camera trạm, HSV/ROI, vùng tiếp cận/dừng, trần PWM, timeout | TV2 cấu hình; TV1 đo tốc độ/phanh |
| `cau_hinh/camera.json` | Serial Uno, camera lá, ONNX, góc/Z và tư thế về | TV2 |
| `cau_hinh/tuyen.json` | START, danh sách sáu trạm và END | Cả hai |
| `cau_hinh/lich_chay.json` | Giờ chạy và danh sách trạm; mặc định tắt | TV2 |
| `arduino/.../chan_va_gioi_han.h` | Chân Uno, bước/mm, limit và giới hạn cơ cấu | TV2 |
| `.ino` ESP32 | Chân xe và thông số encoder/hình học | TV1 |

`y_tiep_can`, `y_dung` là tọa độ tỷ lệ trên toàn ảnh, không phải mét/cm. Cần gá camera rồi đo thật. Không chỉ đổi `da_hieu_chinh`/`phan_cung_da_xac_nhan` thành true mà bỏ bước thử.

## 9. Chạy thử laptop trước — không có xe thật

Từ thư mục gốc sau giải nén, Python >=3.10, tạo/activate venv rồi:
```powershell
pip install Pillow tzdata
```
Hai terminal đặt cùng token ví dụ; không dùng token ví dụ cho triển khai thật:
```powershell
$env:XE_TOKEN="token-demo-chi-de-thu-nghiem-123456"
```
Terminal 1:
```powershell
python -m may_chu.chay_server
```
Terminal 2:
```powershell
python -m raspberry_pi.main --che-do mo-phong
```
Mở `http://127.0.0.1:8080`, nhập token, Kết nối rồi Bắt đầu chuyến.
Kỳ vọng: sáu trạm, mỗi trạm hai ảnh giả phải/trái, sau đó kết thúc END. Mô phỏng không cần model thật và không điều khiển GPIO/Serial thật.

Kiểm thử phần mềm đầy đủ cần OpenCV/numpy và g++ cho các bài tương ứng:
```powershell
python kiem_tra/chay_tat_ca.py
```
Thiếu dependency hoặc bài bị skip không được hiểu là phần đó đã đạt.

## 10. Thứ tự hai người triển khai phần cứng

| Chặng | TV1 | TV2 | Đầu ra nghiệm thu |
|---|---|---|---|
| 1. Xe nhận quyền từ Pi | Kê bánh, thử HOLD/QUIET, RUN/CAP, timeout, khóa legacy | Kết nối Serial và kiểm tra phản hồi | Pi yêu cầu dừng → bánh dừng → đúng xác nhận; không tự chạy lại |
| 2. Chụp khi giữ dừng | Giữ bánh xuyên suốt tác vụ | Thử Uno/camera hai bên, tư thế về và lỗi | Camera xong mới nhả giữ |
| 3. Nhìn mốc | Chuẩn bị line/mốc, chưa cho chạy toàn tuyến | Hiệu chỉnh camera/HSV/ROI với công cụ riêng | Nhận đỏ/END ổn định bằng ảnh thật |
| 4. Một trạm | Đo tốc độ/phanh và sai số dừng | Tiếp cận, kiểm tra mốc sau dừng, chống đếm trùng | Một chu kỳ trạm hoàn chỉnh lặp lại được |
| 5. Sáu trạm/END | Qua cua và giữ hành lang | Đúng tiến độ, đủ 12 ảnh và kết thúc END | Log/video/số đo của cả chuyến |

Không cần học hết code trước bước 1. TV1 bắt đầu ở giao_tiep_pi; TV2 bắt đầu ở ket_noi_esp32. Đọc `BAT_DAU_TRIEN_KHAI.md` để có chi tiết lệnh thử và điều kiện chạy thật.

## 11. Những tình huống phải cùng kiểm tra

- Mất frame/ảnh cũ khi đang chạy; mất mốc khi tiếp cận.
- Rút USB Pi–ESP32, Pi treo, phản hồi sai ticket, reconnect.
- Còn xung encoder sau dừng; motor bị kẹt; dừng không đúng vùng mốc.
- Vạch cũ còn trong ảnh, END tới sớm, thiếu END, mất line.
- Dừng/hủy khi camera đang quét; model lỗi; Uno timeout/limit lỗi.
- Mất Wi-Fi/server khi có ảnh chờ gửi; gửi lại không mất dữ liệu.
- E-stop thật, reset và khởi động lại không làm bánh tự chạy.

Chốt sai số vị trí/hướng dừng, vùng đi an toàn, tỷ lệ nhận mốc và thời gian phản ứng bằng số đo trước khi nghiệm thu; tài liệu chưa tự đặt số cm đảm bảo.

## 12. Phạm vi đã kiểm chứng và chưa kiểm chứng

**Đã kiểm tra:** 24 unittest Python và bốn lượt C++ host đạt; HTTP mô phỏng nhận đủ 12 ảnh sáu trạm và kết thúc END; kiểm tra một số lỗi/timeout và detector bằng ảnh tổng hợp.

**Chưa kiểm chứng:** ESP32 core build thật, upload/run ESP32/Uno, camera/motor/nguồn thật; sai số dừng/cua; model ONNX thật; nhiệt/RAM/latency của pipeline Pi. Benchmark inference riêng không đại diện toàn chu kỳ dừng–chụp–AI.

Xem `KIEM_CHUNG_TICH_HOP.md` và `kiem_tra/KET_QUA_HOST.txt`. E-stop phần mềm không thay nút ngắt động lực phần cứng.

## 13. Giữ code gốc và phối hợp sửa

- `THAY_DOI_SO_VOI_ZIP.md`: đối chiếu 50 file giữ nguyên byte, 19 file gốc chỉnh sửa ở bản tích hợp ban đầu.
- `patches/thay_doi_so_voi_hai_zip.patch`: xem các thay đổi mã nguồn so với hai ZIP đầu vào.
- Không ghi đè toàn bộ firmware để sửa một chức năng. TV1 sửa phần xe; TV2 sửa phần camera/Pi; thay hợp đồng phải báo bên còn lại.
- `SUA_CHUC_NANG_O_DAU.md` và `CAY_THU_MUC.txt`: tra file khi cần sửa.
- ZIP mới bổ sung tài liệu bàn giao này, không thay thuật toán điều khiển so với bản ghép đã thử.

## 14. Gửi cho TV1 những gì?

1. **Toàn bộ ZIP tích hợp mới nhất**, để có đủ ino, header, client Pi, tests và cấu hình cùng phiên bản. Không chỉ gửi riêng ino.
2. **File này** để đọc trước; đã có ngay ở thư mục gốc ZIP.
3. **Thông số/ảnh đấu dây thực tế** của xe: chân motor/cảm biến, encoder/PPR, kích thước bánh và nguồn. Chỗ nào chưa đo thì ghi chưa đo.
4. Video/log lỗi và điều kiện tái hiện khi cùng thử. Gửi rõ tên bản ZIP đang dùng.

Model ONNX thật không nằm trong ZIP. TV2 thêm model tại đường dẫn cấu hình khi thử AI thật. Không gửi `.venv`, token thật, mật khẩu, `.env` hoặc toàn bộ dữ liệu ảnh cá nhân vào repo public.
