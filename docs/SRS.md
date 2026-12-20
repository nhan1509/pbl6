# SRS 1.1 — PBL6-v2

**Hệ thống robot tự hành giám sát và nhận diện bệnh trên cây cà chua**  
Ngày: 29/11/2026 | Trạng thái: baseline yêu cầu đã chốt; thông số hiệu chuẩn còn mở.

## 1. Mục tiêu và phạm vi
Robot bám line, tránh vật cản, định vị trạm bằng encoder kết hợp cụm vạch ngang, chụp nhiều ảnh theo preset PTZ, nhận diện bệnh tại biên, lưu cục bộ và đồng bộ VPS. Hỗ trợ nhiều tuyến đường, điều khiển tự động và thủ công. Web Dashboard triển khai trước Android. Không bao gồm SLAM, phun thuốc, tự sạc hay điều phối nhiều robot trong bản đầu.

## 2. Quyết định và kiến trúc ngữ cảnh
- ESP32: điều khiển hai bánh DC, L298N, cảm biến line, ba cảm biến siêu âm, encoder; bảo vệ chuyển động cục bộ.
- Arduino Uno: điều khiển Pan/Tilt/Z, giới hạn hành trình và tư thế an toàn.
- Raspberry Pi 4: điều phối chuyến, camera, AI, lưu trữ, đồng bộ. Hai MCU kết nối USB Serial độc lập.
- VPS: xác thực, quản lý tuyến/chuyến, dữ liệu và lệnh; Web/Android truy cập qua backend.
- Webcam USB UVC gắn PTZ; ESP32 nhận diện trạm bằng bốn mắt line và encoder. Không dùng camera định vị.

## 3. Tác nhân và quyền
Người vận hành: bắt đầu, tạm dừng, tiếp tục, hủy chuyến, xem kết quả, điều khiển thủ công. Quản trị viên: quản lý tài khoản, tuyến, robot và cấu hình. ESP32 sở hữu động cơ bánh; Uno sở hữu cơ cấu PTZ; Pi điều phối; AI chỉ trả kết quả; backend và ứng dụng không ghi GPIO trực tiếp. Quyền an toàn cục bộ luôn cao hơn lệnh từ xa.

## 4. Yêu cầu chức năng
P0: bắt buộc; P1: hoàn thiện sau lõi; P2: mở rộng. Mỗi mục có ID ổn định để truy vết kiểm thử.

### 4.1. Tự hành ESP32

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| NAV-01 | Điều khiển độc lập hai bánh DC | P0 |
| NAV-02 | Đọc và hiệu chuẩn cảm biến line | P0 |
| NAV-03 | Bám line tự động | P0 |
| NAV-04 | Điều chỉnh tốc độ khi vào cua | P0 |
| NAV-05 | Đo tốc độ và quãng đường encoder | P0 |
| NAV-06 | Phát hiện vật cản trước và hai bên | P0 |
| NAV-07 | Tránh vật cản nếu khả thi, nếu không dừng | P0 |
| NAV-08 | Tìm lại line sau tránh vật cản | P0 |
| NAV-09 | Giảm tốc và phục hồi line có giới hạn | P0 |
| NAV-10 | Dừng theo yêu cầu Pi và xác nhận đã dừng | P0 |
| NAV-11 | Tiếp tục khi được cấp phép và an toàn | P0 |
| NAV-12 | Điều khiển xe thủ công | P0 |
| NAV-13 | Gửi telemetry định kỳ | P1 |
| NAV-14 | Hiệu chuẩn thông số điều khiển | P1 |
| NAV-15 | Phát hiện kẹt bánh dựa trên tốc độ mục tiêu | P0 |

### 4.2. Định vị

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| LOC-01 | START một vạch ngang | P0 |
| LOC-02 | STATION hai vạch ngang và encoder | P0 |
| LOC-03 | Đánh số trạm theo thứ tự trong chuyến, không phải ID vật lý | P0 |
| LOC-04 | END ba vạch ngang | P0 |
| LOC-05 | Chống ghi nhận trùng trạm | P0 |
| LOC-06 | Dừng khi cụm vạch sai hoặc sai ngữ cảnh; không thể biết trạm bị bỏ sót hoàn toàn | P0 |
| LOC-07 | Số trạm động, không khai báo trước | P0 |
| LOC-08 | Theo dõi vị trí liên tục (mở rộng) | P2 |
| LOC-09 | Bốn mắt line số | P0 |
| LOC-10 | Lọc tín hiệu, đo bề rộng và khoảng cách vạch | P0 |
| LOC-11 | Giảm tốc khi đọc cụm | P0 |
| LOC-12 | Đo encoder theo mốc cạnh vạch | P0 |
| LOC-13 | Dừng khi mất định vị hoặc vượt giới hạn chuyến | P0 |
| LOC-14 | Kiểm tra cụm vạch lỗi, không suy đoán số vạch | P0 |
| LOC-15 | Hiệu chuẩn vị trí dừng và độ lệch camera | P0 |

### 4.3. Điều khiển camera

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| PTZ-01 | Điều khiển Pan | P0 |
| PTZ-02 | Điều khiển Tilt | P0 |
| PTZ-03 | Điều khiển trục Z | P0 |
| PTZ-04 | Homing hoặc xác lập mốc an toàn | P0 |
| PTZ-05 | Giới hạn hành trình | P0 |
| PTZ-06 | Báo hoàn thành chuyển động, phân biệt ACK | P0 |
| PTZ-07 | Dừng an toàn khi lỗi | P0 |
| PTZ-08 | Lưu preset góc chụp | P0 |
| PTZ-09 | Thực hiện nhiều preset mỗi trạm | P0 |
| PTZ-10 | Điều khiển PTZ thủ công | P0 |

### 4.4. Thu ảnh

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| CAM-01 | Kết nối camera chụp lá | P0 |
| CAM-02 | Chụp theo yêu cầu | P0 |
| CAM-03 | Lưu ảnh theo chuyến, trạm, preset | P0 |
| CAM-04 | Phát hiện lỗi camera | P0 |
| CAM-05 | Chụp lại có giới hạn | P0 |
| CAM-06 | Kiểm tra độ mờ và ánh sáng | P1 |
| CAM-07 | Xem trước hình ảnh | P1 |
| CAM-08 | Cấu hình độ phân giải | P1 |
| CAM-09 | Webcam USB UVC, định danh thiết bị ổn định | P0 |

### 4.5. Nhận diện bệnh

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| AI-01 | Nạp mô hình đã huấn luyện | P0 |
| AI-02 | Tiền xử lý đúng metadata mô hình | P0 |
| AI-03 | Suy luận trên Pi | P0 |
| AI-04 | Trả nhãn và độ tin cậy | P0 |
| AI-05 | Nhận diện khỏe mạnh nếu mô hình hỗ trợ | P0 |
| AI-06 | Đánh dấu UNCERTAIN dưới ngưỡng | P0 |
| AI-07 | Gắn kết quả với ảnh gốc | P0 |
| AI-08 | Ghi thời gian suy luận | P1 |
| AI-09 | Thay thế mô hình qua interface | P1 |
| AI-10 | So sánh nhiều mô hình | P2 |

### 4.6. Điều phối chuyến

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| MIS-01 | Khởi tạo chuyến | P0 |
| MIS-02 | Kiểm tra thiết bị và cấu hình trước khi chạy | P0 |
| MIS-03 | Tạo danh sách trạm khi phát hiện, snapshot cấu hình | P0 |
| MIS-04 | Điều phối di chuyển | P0 |
| MIS-05 | Xác nhận xe dừng tại trạm | P0 |
| MIS-06 | Điều phối từng preset và AI | P0 |
| MIS-07 | Lưu kết quả từng trạm | P0 |
| MIS-08 | Chuyển trạm sau khi PTZ về tư thế an toàn | P0 |
| MIS-09 | Tạm dừng | P0 |
| MIS-10 | Tiếp tục có kiểm tra an toàn | P0 |
| MIS-11 | Hủy chuyến | P0 |
| MIS-12 | Kết thúc tại END | P0 |
| MIS-13 | Thử lại và bỏ qua lỗi không liên quan an toàn theo chính sách | P0 |
| MIS-14 | Khôi phục tiến độ có xác nhận người vận hành | P1 |
| MIS-15 | Lập lịch tự động | P2 |
| MIS-16 | Tiếp tục ngoại tuyến nếu an toàn | P0 |
| MIS-17 | Ghi nhận chuyến hoàn thành có lỗi hoặc trạm bị bỏ qua | P0 |

### 4.7. Backend

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| BE-01 | Xác thực người dùng | P0 |
| BE-02 | Quản lý robot | P0 |
| BE-03 | Quản lý nhiều tuyến và trạm | P0 |
| BE-04 | Quản lý chuyến | P0 |
| BE-05 | Nhận ảnh | P0 |
| BE-06 | Lưu kết quả AI | P0 |
| BE-07 | Chuyển tiếp lệnh có ID và hạn hiệu lực | P0 |
| BE-08 | Theo dõi kết nối | P0 |
| BE-09 | Truy xuất lịch sử | P0 |
| BE-10 | Quản lý cảnh báo | P1 |
| BE-11 | Thống kê bệnh | P1 |
| BE-12 | Phân quyền điều khiển | P0 |
| BE-13 | Xuất báo cáo | P2 |
| BE-14 | Đồng bộ idempotent và xác nhận lưu thành công | P0 |

### 4.8. Web và Android

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| APP-01 | Đăng nhập | P0 |
| APP-02 | Hiển thị trạng thái robot và độ mới dữ liệu | P0 |
| APP-03 | Bắt đầu chuyến | P0 |
| APP-04 | Tạm dừng, tiếp tục, hủy | P0 |
| APP-05 | Gửi yêu cầu dừng khẩn cấp | P0 |
| APP-06 | Hiển thị tiến độ từng trạm | P0 |
| APP-07 | Xem ảnh và kết quả AI | P0 |
| APP-08 | Xem lịch sử | P0 |
| APP-09 | Xem camera trực tiếp | P1 |
| APP-10 | Điều khiển xe thủ công | P0 |
| APP-11 | Điều khiển PTZ thủ công | P0 |
| APP-12 | Biểu đồ thống kê | P1 |
| APP-13 | Thông báo bệnh | P1 |
| APP-14 | Lịch hoạt động | P2 |
| APP-15 | Tùy chọn tên tuyến và preset, không bắt buộc khai báo tuyến | P0 |

### 4.9. An toàn

| ID | Yêu cầu | Ưu tiên |
|---|---|---|
| SAF-01 | Dừng khẩn cấp cục bộ ưu tiên cao nhất | P0 |
| SAF-02 | Watchdog MCU và dừng khi mất Pi | P0 |
| SAF-03 | Không tự chạy lại sau reset hoặc emergency stop | P0 |
| SAF-04 | Khóa xung đột AUTO/MANUAL | P0 |
| SAF-05 | Chỉ chụp ảnh khi xe dừng và PTZ ổn định | P0 |
| SAF-06 | Chỉ di chuyển khi PTZ ở tư thế an toàn | P0 |
| SAF-07 | Lệnh thủ công hết hạn phải dừng | P0 |
| SAF-08 | Ghi lỗi và chặn lệnh khi chưa đủ điều kiện an toàn | P0 |

## 5. Nhận diện cụm vạch
ESP32 đọc bốn mắt theo thứ tự L2,L1,R1,R2; 0110 là tâm lý tưởng, 1111 là ứng viên vạch ngang. Lọc cạnh 15 ms, đo bề rộng 25–60 mm, khoảng trống 40–80 mm, xác nhận hết cụm sau 100 mm kể từ cạnh cuối. Đếm cạnh hoàn chỉnh, không đếm mẫu. START=1, STATION=2, END=3. Cụm sai, quá ba vạch, START lặp hoặc END trước START phải dừng báo lỗi. Không phân loại khi đang tránh vật cản hoặc lùi; nếu gián đoạn giữa cụm thì dừng xác minh. Dừng tại trạm sau khi đọc hết cụm và xác nhận bánh đứng yên. Không tự chạy lại sau reset.

Thông số khởi tạo: pitch 15 mm, cao 5 mm, line 30 mm, vạch ngang 150×40 mm, gap 60 mm, giữa cụm tối thiểu 250 mm; tốc độ 150/80 mm/s. Cần đoạn thẳng đủ dài trước/sau cụm, đặc biệt END phải có 100 mm xác nhận cộng quãng phanh và dự phòng. Các giá trị chưa được đo thực tế. Encoder một kênh chỉ dùng đo tiến ổn định; hiệu chuẩn mm/xung từng bánh.

## 6. Tuyến động
Đặt xe trước START trên line liên tục, không giao lộ mơ hồ. Không nhập tọa độ, số trạm hoặc khoảng cách trước. Tên tuyến tùy chọn để nhóm lịch sử; mỗi chuyến giữ snapshot preset và cấu hình. Tạo S01, S02... khi phát hiện trạm, ID dữ liệu riêng theo chuyến. Không khẳng định cùng S01 ở hai chuyến là cùng cây. Không biết tổng số trạm trước END, không hiển thị phần trăm giả. Giới hạn thời gian/quãng đường tìm START và END phải được cấu hình trước khi chạy. Tuyến sáu trạm chỉ là mẫu kiểm thử.

## 7. Use cases
| ID | Luồng chính | Điều kiện kết thúc |
|---|---|---|
| UC01 | Tùy chọn tên tuyến, kiểm tra thiết bị, xác nhận START, lần lượt đến trạm, xử lý, đến END | Xe dừng, chuyến có kết quả tổng hợp |
| UC02 | Xác nhận marker, dừng xe, lặp preset: PTZ → ổn định → chụp → AI → lưu | Tất cả preset có kết quả hoặc lỗi được ghi nhận, PTZ an toàn |
| UC03 | Tạm dừng, xác nhận dừng, tiếp tục từ checkpoint hợp lệ | Không lặp trạm đã ghi nhận; dừng xác minh nếu checkpoint không chắc chắn |
| UC04 | Chuyển MANUAL sau khi dừng; cấp quyền điều khiển có hạn; điều khiển xe/PTZ | Hết quyền hoặc mất liên lạc thì dừng |
| UC05 | Dừng khẩn cấp, khóa chuyển động, xóa lệnh chờ | Chỉ mở khóa sau kiểm tra và xác nhận |
| UC06 | Mất Internet, lưu ảnh và dữ liệu cục bộ, đồng bộ khi phục hồi | Không mất hoặc trùng dữ liệu |
| UC07 | Quản trị lưu tên tuyến và preset tùy chọn | Cấu hình hợp lệ |

## 8. Trạng thái và bất biến
- Robot: BOOTING, READY, RUNNING, PAUSED, FAULT, EMERGENCY_STOP.
- Mode: AUTO, MANUAL; loại trừ lẫn nhau.
- Mission: CREATED, PREPARING, IN_PROGRESS, PAUSED, COMPLETED, COMPLETED_WITH_ERRORS, FAILED, CANCELLED.
- Navigation: IDLE, FOLLOW_LINE, COUNT_MARKERS, CLASSIFY, DEPARTING, AVOID_OBSTACLE, RECOVER_LINE, AT_STATION, STOPPED, FAULT.
- PTZ: IDLE, HOMING, POSITIONING, READY, FAULT; camera: IDLE, CAPTURING, FAULT.
- Station: PENDING, IN_PROGRESS, COMPLETED, PARTIAL, SKIPPED, FAILED.
- Sync: PENDING, UPLOADING, SYNCED, RETRY.

Mission Manager sở hữu trạng thái nghiệp vụ; MCU sở hữu trạng thái vật lý. ACK không đồng nghĩa hoàn thành. Không chụp khi xe chưa dừng hoặc PTZ chưa ổn định; không chạy khi PTZ chưa an toàn. END chỉ thành công khi các trạm đã phát hiện được xử lý theo chính sách; không thể xác nhận trạm bị bỏ sót hoàn toàn. Dừng khẩn cấp > bảo vệ cục bộ > lỗi kết nối > pause/stop > lệnh theo mode > tác vụ nền.

## 9. Chính sách lỗi
| Lỗi | Hành vi |
|---|---|
| Mất Internet/backend | AUTO tiếp tục nếu an toàn; MANUAL mất lease thì dừng; đồng bộ sau |
| Mất Serial ESP32 | Watchdog ESP32 dừng; Pi khóa chuyến |
| Mất Serial Uno | Dừng chuyến nếu không xác nhận tư thế an toàn |
| Mất line | Giảm tốc, phục hồi có giới hạn, nếu thất bại dừng |
| Vật cản | Tránh khi xác nhận đủ khoảng trống; nếu không dừng |
| NO_ECHO | Phân biệt ngoài tầm và lỗi kéo dài khi có đủ bằng chứng; không mặc định an toàn |
| Encoder | Đánh giá theo tốc độ mục tiêu từng bánh, kẹt thật thì dừng |
| Sai/mất marker | Cụm sai hoặc gián đoạn thì dừng xác minh; giới hạn tìm START/END |
| Lỗi chụp/AI | Retry hữu hạn; có thể bỏ preset/trạm nếu an toàn, ghi nguyên nhân |
| AI confidence thấp | UNCERTAIN, không kết luận bệnh chắc chắn |
| PTZ lỗi/không homing | Không tiếp tục di chuyển khi chưa xác nhận tư thế an toàn |
| Bộ nhớ đầy | Dừng thu mới, bảo toàn dữ liệu đã lưu, báo lỗi |
| Reset/mất nguồn | Không tự chạy lại; kiểm tra vị trí và checkpoint |

Đề xuất retry tối đa 2 lần sau lần đầu, cấu hình được. Không bỏ qua lỗi an toàn hay lỗi định vị. Nếu bỏ qua lỗi nghiệp vụ, chuyến kết thúc COMPLETED_WITH_ERRORS khi đến END. Lỗi ghi mã, nguồn, thời gian, mission/station/preset và trạng thái xử lý.

## 10. Yêu cầu phi chức năng
| ID | Yêu cầu / mục tiêu đề xuất |
|---|---|
| NFR-01 | Vòng điều khiển 10–20 ms; đo jitter |
| NFR-02 | Heartbeat 500 ms |
| NFR-03 | Watchdog tối đa dự kiến 1500 ms, giảm theo quãng phanh thực tế |
| NFR-04 | Telemetry 1 Hz |
| NFR-05 | AI bệnh ≤2 giây/ảnh, đo p95 trên Pi |
| NFR-06 | API thông thường p95 ≤500 ms trong môi trường kiểm thử xác định |
| NFR-07 | Tỷ lệ xác nhận đúng trạm mục tiêu ≥99%, ghi riêng nhầm loại và bỏ sót |
| NFR-08 | Tỷ lệ chuyến hoàn thành đầy đủ mục tiêu ≥95% |
| NFR-09 | Vận hành AUTO ngoại tuyến nếu an toàn |
| NFR-10 | Đồng bộ không trùng dữ liệu |
| NFR-11 | Tách module và interface |
| NFR-12 | Thông số hiệu chuẩn nằm trong config có phiên bản |
| NFR-13 | Kiểm thử độc lập và giả lập |
| NFR-14 | Xác thực, phân quyền, TLS, không hard-code secret |
| NFR-15 | Log có cấu trúc, giới hạn tần suất và dung lượng |
| NFR-16 | Đo độ trễ nhận diện cụm vạch và quãng dừng |
| NFR-17 | Lệnh từ xa có ID, TTL, chống thực thi trùng và lệnh cũ |

Các số trên là mục tiêu, chưa phải kết quả. Cần chốt kích thước mẫu thử, điều kiện ánh sáng, tốc độ, sai số dừng và tiêu chí an toàn trước nghiệm thu định lượng. Không coi mục tiêu 99% là cho phép bỏ qua lỗi an toàn.

## 11. Dữ liệu và giao diện
Thực thể: User, Robot, Route, RouteVersion, Station, CapturePreset, Mission, MissionStation, Capture, Prediction, Telemetry, Command, Event, Alert, SyncOutbox. RouteVersion tùy chọn lưu cấu hình; Mission giữ snapshot cấu hình và không cần RouteVersion; Mission 1:N MissionStation; MissionStation 1:N Capture; Capture 1:N Prediction (phiên bản mô hình). Capture lưu ID, preset, timestamp, đường dẫn, checksum; Prediction lưu model_version, label, confidence, latency. Localization event lưu loại cụm, số vạch, encoder, chất lượng đọc và quyết định. Dữ liệu dùng ID ổn định, UTC timestamp và thời gian monotonic cho timeout. Ảnh và metadata lưu bền vững trước đồng bộ; chỉ đánh dấu SYNCED khi backend xác nhận. Chính sách dung lượng/retention cần chốt.

Giao diện dự kiến: USB Serial Pi–ESP32/Uno; webcam USB UVC; HTTPS API Pi–VPS–Web, kênh cập nhật trạng thái realtime sẽ chốt ở bước 2. Lệnh có ACK và kết quả hoàn thành, timeout, correlation ID, session ID; reconnect không phát lại lệnh chuyển động cũ. Backend không thay thế watchdog MCU.

## 12. Nghiệm thu và truy vết
| TC | Yêu cầu | Kịch bản và điều kiện đạt |
|---|---|---|
| 01 | MIS-02, SAF-03 | Boot thiếu thiết bị: không tự chạy, báo lỗi |
| 02 | NAV-03, LOC-01–07 | Tuyến 6 trạm đúng thứ tự và END |
| 03 | NAV-06–09 | Tránh vật cản khả thi và phục hồi line; không khả thi thì dừng |
| 04 | NAV-04,15 | Vào cua một bánh chậm không báo kẹt sai; kẹt thật phải dừng |
| 05 | NAV-06, SAF-02 | NO_ECHO ngoài tầm và lỗi kéo dài được phân biệt theo chính sách |
| 06 | LOC-09–15 | Cụm 1/2/3/4 vạch, sai gap, nhiễu, gián đoạn; không gán sai loại |
| 07 | PTZ-05–09, SAF-05–06 | Nhiều preset, chờ chuyển động và ổn định; không chạy khi PTZ chưa an toàn |
| 08 | MIS-16, NFR-09 | Mất mạng giữa AUTO, dữ liệu vẫn lưu |
| 09 | BE-14, NFR-10 | Kết nối lại và gửi lặp, không trùng bản ghi |
| 10 | SAF-02 | Rút Serial khi chạy, dừng trong giới hạn phanh đã xác lập |
| 11 | SAF-01,03 | Emergency stop và reset không tự chạy |
| 12 | MIS-09–11 | Pause/resume/cancel không mất tiến độ |
| 13 | AI-06 | Confidence thấp trả UNCERTAIN |
| 14 | BE-03, APP-15 | Chạy hai tuyến chưa khai báo, số trạm khác nhau |
| 15 | MIS-13,17 | Lỗi ảnh retry rồi bỏ qua có log; lỗi an toàn không được bỏ qua |
| 16 | SAF-04,07 | MANUAL/AUTO loại trừ; mất mạng hoặc hết lease dừng |
| 17 | LOC-14, NFR-16 | Đo sai số dừng, kiểm tra cụm vạch ở nhiều tốc độ |
| 18 | NFR-01–08 | Đo timing, latency, tỷ lệ đúng trạm, tỷ lệ hoàn thành theo điều kiện công bố |
| 19 | NFR-14,17 | Lệnh trái quyền, hết hạn, trùng hoặc thuộc session cũ bị từ chối |
| 20 | CAM-03, AI-07 | Nhiều chuyến/preset không ghi đè ảnh hoặc kết quả |

## 13. Các điểm còn mở
- Đo pitch, mức logic, mm/xung, độ phản xạ IR, quãng phanh; xác nhận driver Z, limit switch và mạch dừng khẩn cấp.
- Kiểm tra webcam UVC, nguồn USB và metadata artifact AI bệnh (YOLOv26 b02 là ứng viên hiện có, chưa xác minh file).
- Chưa đối chiếu repo thực tế; đây là baseline thiết kế, không phải kết quả nghiệm thu.
