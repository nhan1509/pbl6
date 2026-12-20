# Vision Phase 1 · Nghiệm thu camera CSI

**Trạng thái Phase 1: `HARDWARE_TEST_PENDING`.** Đã nhận IMX708, hoàn tất bốn benchmark 30 giây trên Pi và xác nhận truy cập preview qua LAN trực tiếp với IPv4 tĩnh. Lượt 640×480 bật web đo được 29,30 FPS so với mục tiêu 30. Gá 200 mm là cấu hình thử. Độ ổn định cần đối chiếu thời lượng phát liên tục và kết quả hai lần chụp.

## Rà soát repository

| Thành phần | Kết quả rà soát |
| --- | --- |
| `firmware/esp32_navigation` và `firmware/arduino_ptz` | Baseline WROOM-32 và Uno trong `docs/hardware_pinout.md`. Mã khởi tạo đưa đầu ra về trạng thái an toàn. Các entry point firmware này có vòng lặp trống. |
| `firmware/esp32s3` | Có profile N8R2 và profile bench riêng, pinout riêng trong `include/config/BoardPins.h`. HAL motor qua arbiter, encoder và cấu hình hiệu chuẩn có thể dùng lại khi tích hợp. Profile N8R2 dành USB CDC cho giao thức máy và UART0 cho debug. |
| `contracts`, `firmware/common`, `edge/communication` và `tests/contract` | Codec dùng chung và vector kiểm tra Serial V1 ở 115200 8N1. ACK tiếp nhận và DONE hoàn tất là hai phản hồi riêng. Watchdog heartbeat và STOP/E_STOP là yêu cầu tại cổng tích hợp chuyển động. Test host hiện tại kiểm tra codec và các đường khởi tạo an toàn. |
| Edge, simulation, backend, web và deployment | Dùng lại ranh giới module camera và quy ước log `----`. Interface camera cũ trả ảnh dạng bytes và mock phục vụ luồng nghiệp vụ cũ. Camera CSI cung cấp frame BGR kèm metadata cho công cụ riêng. Preflight edge cũ mở hai cổng USB Serial và một thiết bị V4L2. |

Hai baseline ESP32 dùng mapping khác nhau. Phase 1 sử dụng Pi và CSI, qua entry point độc lập. IR, HC-SR04, phát hiện và né vật cản, PTZ, YOLO, Web Dashboard, mission và truyền thông MCU đều ở ngoài tiến trình thử camera.

## Chuẩn bị hệ thống

Chỉ cấp nguồn lại cho mạch robot sau khi xử lý sự cố điện trở thấp giữa nguồn và GND. Với lượt thử camera, dùng Pi với nguồn riêng khi Pi đã được tách khỏi MCU, L298N và các mạch robot. Tắt Pi trước khi lắp cáp CSI. Giữ camera khoảng 150 mm trên bạt, hướng vuông góc mặt đường, khoảng 150 mm phía trước trục bánh. Ghi lại chiều cao và vị trí đo thực tế.

Dùng Raspberry Pi OS hoặc Debian có driver IMX708 và gói Picamera2/libcamera tương thích với nhau từ APT. Trên Debian phổ thông, bộ cài sẽ báo thiếu gói nếu nguồn APT hiện tại thiếu camera stack. Dùng Python hệ thống để virtual environment truy cập đúng phiên bản binding. Các lệnh dưới đây chạy từ thư mục gốc repo trên Pi.

```bash
bash scripts/install_camera_phase1.sh
.venv-vision/bin/python scripts/camera_test.py --list-cameras
```

Bộ cài kiểm tra các thư viện có sẵn trước. Nếu Python hệ thống import được Picamera2, libcamera và OpenCV, bộ cài tạo virtual environment ngay và có thể chạy offline. Khi cần APT, bộ cài yêu cầu cập nhật chỉ mục thành công và dừng trước giao dịch nếu APT đề xuất gỡ gói. Nếu thấy `Temporary failure resolving`, kiểm tra `ip route` và thử `getent hosts deb.debian.org archive.raspberrypi.com` trên Pi. Kiểm tra ngày giờ bằng `date -Is` trước khi cập nhật gói. [Tài liệu apt-get trên Debian](https://manpages.debian.org/trixie/apt/apt-get.8.en.html).

`--list-cameras` in model và trả mã thoát 0 khi phát hiện IMX708. Để kiểm tra độc lập với Python, chạy `rpicam-hello --list-cameras` nếu máy có rpicam-apps hoặc `libcamera-hello --list-cameras` trên ảnh OS dùng tên lệnh cũ. Nếu thiếu IMX708, kiểm tra cáp, đúng cổng CSI, camera stack và khả năng tự nhận camera của OS. Nếu báo camera đang bận, đóng tiến trình đang dùng camera rồi thử lại. Tham khảo [hướng dẫn camera Raspberry Pi](https://www.raspberrypi.com/documentation/accessories/camera-software.html).

## Preview LAN và lấy mẫu

```bash
.venv-vision/bin/python scripts/camera_test.py --host 0.0.0.0 --resolution 640x480 \
  --save-sample data/vision/straight-640.png
hostname -I
```

Chạy `hostname -I` ở terminal khác để lấy IP của Pi. Trên laptop cùng LAN, mở `http://<IP-của-Pi>:8081/`. Trang hiển thị hình MJPEG, model, trạng thái, FPS, độ phân giải, tâm ảnh và focus đọc từ metadata. Tâm ở (320, 240) hoặc (160, 120) theo chỉ số pixel từ góc trên trái. Kiểm tra laptop và Pi ở cùng mạng cho phép liên lạc qua TCP 8081 nếu trình duyệt không kết nối được. HTTP debug dành cho mạng LAN tin cậy. Mặc định công cụ bind loopback.

Nếu trình duyệt báo timeout, giữ tiến trình camera chạy và gọi `curl --noproxy '*' --max-time 3 http://127.0.0.1:8081/status.json` từ một terminal thứ hai trên Pi. Nếu endpoint trả JSON cục bộ và SSH từ laptop vào được Pi, thử preview qua SSH tunnel. Trên laptop chạy `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:8081 pi@tomato` với cùng đích dùng để đăng nhập Pi, giữ phiên mở rồi xem `http://127.0.0.1:18081/`. Ghi riêng kết quả preview qua tunnel và kết quả truy cập trực tiếp qua LAN.

Dùng `Ctrl+C` để đóng camera và cổng HTTP. Chạy lại với `--resolution 320x240` và đường dẫn PNG mới. Công cụ lưu một ảnh BGR đã chuyển thành PNG, không có dấu tâm, sau khi đợi ảnh ổn định khoảng hai giây. Đổi tên file cho từng góc cua, điều kiện sáng hoặc cấu hình focus.

## Focus, FPS và thời gian thu ảnh

Mặc định chạy một chu kỳ autofocus rồi khóa tại `LensPosition` đọc từ camera. Đặt một đoạn line hoặc cạnh tương phản vào vùng trung tâm khi khởi động. Ghi lại `locked_lens_dioptres` trong log. Chạy lại với `--lens-position <D-đã-đo>` để đặt focus thủ công. Ở 150 mm, 6,67 D là điểm thử hình học gần đúng. Dùng độ nét thực tế trên bạt để chốt vị trí, đồng thời đối chiếu vị trí khai báo và vị trí quan sát. Dải giá trị hợp lệ do chính camera cung cấp. Xem [tài liệu Picamera2 về autofocus và LensPosition](https://pip-assets.raspberrypi.com/categories/786-raspberry-pi-camera-module-3/documents/RP-008156-DS-7-picamera2-manual.pdf#page=30).

```bash
for size in 640x480 320x240; do
  .venv-vision/bin/python scripts/camera_test.py --resolution "$size" --no-web --benchmark 30
  .venv-vision/bin/python scripts/camera_test.py --resolution "$size" --host 0.0.0.0 --benchmark 30
done
```

Mở trang preview từ laptop ở mỗi lượt có web. Lặp các lượt với cùng giá trị `--lens-position` sau khi chốt focus. Lưu dòng `event=benchmark` cho mỗi lượt. FPS là số frame vòng lặp xử lý trên thời gian đo. Lượt có web tính cả tạo JPEG, còn tốc độ hiển thị thực trên laptop cần quan sát riêng. `capture_mean_ms` và `capture_p95_ms` tính từ lúc gửi yêu cầu frame đến khi lấy xong mảng ảnh, metadata và trả buffer. Giá trị này đo thời gian thu ảnh phía ứng dụng, còn độ trễ LAN và trình duyệt cần phép đo riêng. Báo sai lệch thực đo so với mục tiêu 30 FPS.

### Kết quả thực đo trên Pi

Hai lượt bật web dùng một máy khách `curl` qua loopback trên Pi. LensPosition đặt và quan sát ở cả bốn lượt đều là 7,547 D.

| Độ phân giải | Web | Frame / thời gian (s) | FPS | Thu ảnh trung bình (ms) | p95 (ms) | Byte MJPEG nhận |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 640×480 | Tắt | 901 / 30,028 | 30,01 | 33,21 | 34,87 | — |
| 320×240 | Tắt | 901 / 30,021 | 30,01 | 33,23 | 34,74 | — |
| 640×480 | Bật | 879 / 30,001 | 29,30 | 25,63 | 28,69 | 135 379 885 |
| 320×240 | Bật | 901 / 30,028 | 30,01 | 30,52 | 31,99 | 28 972 642 |

`curl` báo từ chối kết nối trong thời gian khởi động trước khi log `preview_started` xuất hiện. Cả hai tiến trình `curl` sau đó kết nối và kết thúc khi camera đóng. FPS của lượt bật web bao gồm thời gian mã hóa JPEG. Thời gian thu ảnh thấp hơn trong lượt đó phản ánh thời gian từ lúc gửi yêu cầu frame, có thể thay đổi theo thời điểm yêu cầu trong chu kỳ camera.

## Kiểm tra bạt quảng cáo

Chụp từng cảnh ở hai độ phân giải, gồm line thẳng 30 mm, cua đường kính 500 mm và các cụm vạch 1, 2, 3. Vạch ngang dài 80 mm, rộng 30 mm, khoảng cách giữa hai mép liên tiếp 35 mm. Dùng thước trong một ảnh mẫu để ghi lại chiều rộng và chiều dài vùng quan sát trên bạt. Kiểm tra line và mép marker ở tâm, gần đáy và hai bên vùng quan sát. Lặp lại với ánh sáng khuếch tán và góc có khả năng gây phản sáng. Cố định xe khi chụp.

```bash
.venv-vision/bin/python scripts/camera_test.py --analyze data/vision/straight-640.png \
  --line-roi 310 200 8 24 --background-roi 340 200 8 24
```

Các tọa độ trên là ví dụ theo thứ tự `x y width height`. Hiệu chỉnh ROI theo ảnh thực tế để một vùng nằm hoàn toàn trên line và vùng kia nằm hoàn toàn trên nền cạnh line, tránh mép và bóng đổ không đại diện. Chạy ở nhiều vị trí và mức sáng. Ghi median của hai ROI, chênh lệch phân vị `p10(nền) - p90(line)`, tỷ lệ pixel gần trắng trên line và quan sát vệt phản sáng. Chênh lệch phân vị dương cho thấy hai vùng được lấy mẫu tách mức xám theo thước đo này. Xem mép thật ở tỷ lệ 100% và dùng phương sai Laplacian để so sánh tương đối giữa các ảnh cùng cảnh, ánh sáng và độ phân giải. Chỉ số gần trắng và Laplacian hỗ trợ so sánh, cùng với đánh giá hình ảnh thực tế.

### Kết quả từ cặp PNG line thẳng có thước

Nguồn là hai ảnh `line-den-thang-dothuoc2-320x240.png` và `line-den-thang-dothuoc2-640x480.png` do người vận hành gửi, với bề rộng line danh định 30 mm.

| Độ phân giải | Bề rộng line (px) | Line theo tỷ lệ vạch thước (mm) | Vùng nhìn ngang tại vị trí thước (mm, xấp xỉ) | Median line / nền trái / nền phải | p10(nền) − p90(line), trái / phải / vùng bóng |
| --- | ---: | ---: | ---: | ---: | ---: |
| 320×240 | 134–136 | 29,7–30,1 | 71 | 50 / 196 / 204 | 83 / 92 / 60 |
| 640×480 | 268–272 | 29,7–30,2 | 71 | 49 / 196 / 204 | 84 / 93 / 57 |

Thang xám 8-bit. Với ảnh 640×480, ROI line, nền trái và nền phải lần lượt là `(270,100,144,140)`, `(90,100,84,140)` và `(506,100,84,140)`. So sánh bóng đổ dùng ROI nền `(56,416,112,48)` và ROI line `(270,416,144,48)`. Ảnh 320×240 dùng một nửa các tọa độ và kích thước trên. Bề rộng pixel tính từ hai mép qua mức xám 120 trên bốn dải hàng, từ gần mép thước đến giữa ảnh. Ước lượng vùng nhìn ngang dùng khoảng cách trung bình giữa các vạch mm. Chiều sâu vùng nhìn và góc đặt camera thực tế chưa được đo.

Hai mép line còn thấy rõ trong cặp ảnh. Có vệt phản sáng dọc phía phải trên line và bóng đổ ở nền phía dưới trái. Trong ROI phản sáng, p99 là 195 ở 320×240 và 232 ở 640×480. Tỷ lệ pixel từ mức 250 trở lên lần lượt là 0% và 0,24%. Các ROI đã đo vẫn tách được line và nền ở cảnh này. Vùng nhìn ngang khoảng 71 mm hẹp hơn chiều dài marker 80 mm, nên cần đo lại ở vị trí gá thực tế và chụp thử vạch ngang nếu yêu cầu thấy cả hai đầu marker trong cùng khung.

Đối chiếu hai PNG `line-den-thang-320x240.png` và `line-den-thang-640x480.png` chụp không có thước, dùng lại các ROI tương ứng. Ở 320×240, chênh lệch `p10(nền) - p90(line)` lần lượt là 105, 110 và 60 cho nền trái, nền phải và vùng bóng. Ở 640×480, các giá trị là 106, 110 và 58. Trong ROI phản sáng của line, tỷ lệ pixel sáng bằng hoặc hơn p10 của nền bên trái là 0,37% (320×240) và 2,10% (640×480). Một phần nhỏ pixel phản sáng trên line vì vậy có mức xám nằm trong dải của nền, dù tương phản vùng vẫn rõ.

### Đo vùng nhìn tại gá thực tế

1. Cố định xe, đo khoảng cách từ mặt trước ống kính tới bạt và ghi lại độ nghiêng của camera. Mục tiêu thử ban đầu là khoảng 150 mm và hướng vuông góc bạt.
2. Đặt marker ngang 80×30 mm cắt line chính. Đặt một thước ngang song song với marker và một thước dọc theo line, cùng mặt phẳng bạt, ở vị trí các vạch thước còn đọc được. Ghi nhận cả hai đầu marker và khoảng bạt còn thấy ở mỗi bên. Dùng hai trục để ước lượng vùng nhìn theo chiều ngang và chiều dọc.
3. Giữ nguyên gá và cảnh cho cặp ảnh 640×480, 320×240. Chụp thêm ảnh thước ở vùng gần tâm và gần đáy nếu tỷ lệ thay đổi rõ. Sau đó lặp với đoạn cua và các cụm 1, 2, 3 vạch, dưới ánh sáng khuếch tán và ánh sáng tạo lóe. Ghi rõ vị trí vạch hoặc mép bị cắt. Cụm ba vạch chiếm 160 mm theo phương dọc tuyến, tính từ mép đầu tới mép cuối.

### Kết quả marker đơn ở chiều cao 150 mm

Người vận hành xác nhận camera cao 150 mm khi chụp `vung-nhin-marker2-320x240.png` và `vung-nhin-marker2-640x480.png`. Tính tỷ lệ ngang từ vạch mm trên thước trong từng ảnh. Đo bề ngang marker theo hai mép đi qua mức xám 120 trên bốn dải hàng giữa vạch. Biên là khoảng cách nhỏ nhất tới mép trái/phải tương ứng trong các dải đã đo.

| Độ phân giải | Bề ngang marker (px / mm xấp xỉ) | Vùng nhìn ngang tại thước (mm xấp xỉ) | Biên trái / phải tối thiểu (px) | p90 ROI lóe / % pixel ≥250 |
| --- | --- | ---: | ---: | ---: |
| 320×240 | 282–283 / 79,8–80,3 | 90,7 | 13 / 18 | 214 / 2,48% |
| 640×480 | 565–568 / 79,8–80,1 | 90,3 | 26 / 35 | 237 / 6,68% |

Hai đầu marker ngang đều nằm trong khung hình ở cả hai độ phân giải tại vị trí chụp. Vùng lóe giữa marker có pixel sáng ngang hoặc cao hơn nền trắng lân cận. ROI lóe ở 640×480 là `(360,220,58,64)`, dùng một nửa các tọa độ và kích thước cho 320×240. Cặp ảnh này dùng thước ngang. Số đo theo chiều dọc ở lượt tiếp theo được ghi bên dưới.

### Kết quả đo chiều dọc và cụm marker

Dùng bốn PNG `vung-nhin-doc-*.png` và `vung-nhin-cum-marker-*.png`. Ước lượng tỷ lệ dọc tại thước riêng cho từng ảnh. Đo mép vạch tại mức xám 165 trên ba dải cột phía phải của line chính.

| Độ phân giải | Vùng nhìn dọc, ảnh vạch đơn | Bề dày vạch đơn | Vùng nhìn dọc, ảnh cụm | Hở giữa hai mép nhìn thấy |
| --- | ---: | ---: | ---: | ---: |
| 320×240 | ≈65,8 mm | 29,6–30,0 mm | ≈61,6 mm | 30,8–31,2 mm |
| 640×480 | ≈65,7 mm | 29,5–29,9 mm | ≈61,7 mm | 30,9–31,2 mm |

Ở cặp ảnh cụm, vạch trên bị cắt bởi mép trên và vạch dưới bị cắt bởi mép dưới. Hai mép hướng vào khoảng hở nhìn thấy rõ trong cả hai ảnh. Người vận hành xác nhận đo trực tiếp trên bạt được **35 mm** giữa hai mép vạch. Dùng 35 mm làm kích thước thực tế. Ước lượng khoảng 31 mm qua ảnh dùng tỷ lệ tại thước bên trái và có sai lệch so với số đo trực tiếp. Ở bố cục hiện tại, vùng nhìn dọc khoảng 62–66 mm. Hai và ba vạch theo kích thước thực tế trải dài lần lượt 95 mm và 160 mm, nên một khung hình tại bố cục đã đo không chứa hết hai đầu cụm.

Đối chiếu trên ba dải cột mỗi bên của line chính, dùng ngưỡng riêng cho từng mép ở giữa mức xám mặt vạch và nền lân cận. Ảnh 320×240 cho 31,68–31,74 mm bên trái và 30,94–31,22 mm bên phải. Ảnh 640×480 cho 31,66–31,75 mm bên trái và 31,02–31,20 mm bên phải. Hai độ phân giải cho kết quả nhất quán trên cùng một phía. Phép đo qua ảnh vẫn dùng tỷ lệ tại thước bên trái.

### Thử nâng camera lên 200 mm

Ảnh chụp màn hình preview do người vận hành gửi cho thấy vạch trên chạm biên trên và bị cắt. Mép ngoài vạch dưới còn thấy ở phía phải, gần biên dưới. Đọc tám khoảng 10 mm liên tiếp trên thước và đối chiếu với chiều cao vùng hiển thị ảnh cho vùng nhìn dọc xấp xỉ **92 mm tại vị trí thước**. Đây là ước lượng từ ảnh chụp màn hình.

Ở bố cục thử này, ảnh cho thấy khoảng hở và các mép hướng vào khoảng hở của hai vạch liền kề. Để kiểm tra toàn bộ cụm hai vạch kích thước 95 mm trong một khung, cần đo lại bằng PNG gốc, đặt tâm khung vào giữa cụm và kiểm tra biên dư. Mốc 200 mm là cấu hình thử. Cần ảnh tương ứng của cua và vạch ngang 80 mm để đánh giá trước khi chốt gá.

Bốn ảnh preview 640×480 tiếp theo ở gá 200 mm ghi focus 4,587 D và FPS tức thời 29,98–30,01. Từ ảnh thước ngang, 14 khoảng mm chiếm 98 pixel trên màn hình, tương ứng vùng nhìn ngang xấp xỉ **129 mm tại thước**. Từ ảnh thước dọc, độ dốc hồi quy qua các vạch mm là 7,34 pixel màn hình/mm, tương ứng vùng nhìn dọc xấp xỉ **92 mm**. Các giá trị này là ước lượng từ kích thước hiển thị của cùng preview, chưa phải hiệu chuẩn hình học bằng PNG gốc. Cả hai đầu marker ngang lọt ảnh ở dải kiểm tra phía trên. Ảnh cua thấy được hai mép ở năm dải đã kiểm tra, có lóe trên line. Ảnh cụm cho thấy khoảng hở và hai mép hướng vào khoảng hở. Mép ngoài vạch dưới nằm ngoài phần preview hiển thị trong ảnh chụp màn hình, nên chưa xác nhận biên ở đáy khung camera.

### Kết quả đoạn cua dưới ánh sáng đều

Nguồn là hai PNG `cua-bat-sang-deu-320x240.png` và `cua-bat-sang-deu-640x480.png` do người vận hành xác nhận chụp đoạn cua. Đo theo năm dải ngang tương ứng từ gần đầu đến gần đáy ảnh. Tại mỗi dải, tìm hai mép rồi tính độ tách mức xám của vùng giữa line và hai vùng nền ở bên ngoài mép. Chỉ số là `p10(nền) - p90(line)`.

| Độ phân giải | Dải hàng kiểm tra, tâm (px) | Chênh lệch mức xám, nhỏ nhất–lớn nhất | Pixel sát mép ngoài sáng ít nhất bằng p10 của nền kế bên, tại vùng lóe rõ nhất |
| --- | --- | --- | --- |
| 320×240 | 20, 60, 120, 180, 220 | 109–144 | 6,82% tại hàng 180 |
| 640×480 | 40, 120, 240, 360, 440 | 107,7–143,7 | 9,65% tại hàng 360 |

Cả hai mép cua đều nằm trong ảnh ở năm dải kiểm tra. Không có pixel từ mức xám 250 trở lên trong các ROI sát mép ngoài đã đo. Vùng mép ngoài phía dưới có phản xạ cục bộ đạt mức xám của nền, còn vùng giữa line tách rõ khỏi hai phía ở cả năm dải. Cặp ảnh này xác nhận khả năng quan sát cục bộ của đoạn cua dưới điều kiện chụp, chưa có số đo kiểm chứng bán kính cua hoặc lượt tạo phản sáng có kiểm soát.

## Checklist nghiệm thu

| Hạng mục | Bằng chứng cần ghi | Trạng thái |
| --- | --- | --- |
| Cô lập phần cứng | Kiểm tra xử lý sự cố nguồn trước khi cấp lại mạch robot. Buổi thử CSI dùng Pi riêng. | `HARDWARE_TEST_PENDING` |
| Khởi tạo môi trường trên Pi | Tạo venv dùng thư viện hệ thống sau khi xác nhận import OpenCV, libcamera và Picamera2. | Đạt từ log người vận hành |
| Nhận IMX708 | `--list-cameras` ghi `models=["imx708"] imx708_detected=True`. libcamera `v0.7.2+rpt20261009` đăng ký camera qua pipeline `rpi/vc4`. | Đạt từ log người vận hành |
| Thu ảnh 640×480 và lưu PNG | Log ghi khóa focus 7.547 D, đã lưu `data/vision/straight-640.png`, và một mẫu trạng thái 29.99 FPS, 27.46 ms thu frame. | Đạt từ log người vận hành |
| Preview 640×480 qua tunnel SSH | Trang hiển thị tâm (320, 240). Phép đo HTTP từ laptop nhận 902 frame JPEG trong 30,016 giây, tương đương 30,05 FPS. Khoảng cách giữa frame trung vị 31 ms, lớn nhất 47 ms. Các frame lấy mẫu giải mã thành công ở kích thước 640×480. | Đạt |
| Preview 320×240 qua tunnel SSH | Trang hiển thị tâm (160, 120), focus 7.547 D. Lượt đầu nhận 901 frame trong 30 giây (30,03 FPS), trung vị khoảng cách frame 31 ms, lớn nhất 2,11 giây. Các JPEG lấy mẫu giải mã thành công ở 320×240. Lượt lặp bị timeout khi đọc stream và yêu cầu status kế tiếp qua tunnel cũng timeout. | Đã xác nhận hình. Độ ổn định `HARDWARE_TEST_PENDING` |
| Kết nối LAN trực tiếp trên profile IPv4 tĩnh | Người vận hành báo đã mở stream thành công hai lần. Windows xác nhận `/status.json` trả `streaming` ở 640×480, tâm (320, 240), 30,02 FPS tức thời, focus 4,549 D. Đọc trực tiếp 680 JPEG trong 22,625 giây (30,06 FPS), khoảng cách frame p95 47 ms và lớn nhất 63 ms, tới khi server đóng stream. Ping IPv4 3/3. | Đạt truy cập preview trực tiếp |
| Mất kết nối khi chạy camera | Người vận hành báo mất kết nối sau khoảng 30 giây preview hoặc hai lượt chụp. Tại thời điểm kiểm tra từ Windows, adapter Ethernet Realtek báo `Disconnected`. Chờ log đồng thời từ Pi và Windows khi lỗi tái hiện. | `HARDWARE_TEST_PENDING` |
| Benchmark trên Pi ở hai độ phân giải | Hoàn tất bốn lượt 30 giây. Ba lượt đo 30,01 FPS. Lượt 640×480 bật web đo 29,30 FPS, thấp hơn mục tiêu 0,70 FPS. | Đã đo đủ bốn lượt |
| Hiệu chuẩn và khóa focus | Ở gá 200 mm, autofocus từng khóa ở 4,587 D và 4,549 D. Preview LAN trực tiếp chạy với focus thủ công 4,549 D và trạng thái trả về đúng vị trí này. Ảnh cua và marker ở gá 200 mm cho thấy các mép trong vùng nhìn đã thử. Một lượt autofocus thất bại và được chạy lại bằng focus cố định. | Đạt chức năng ở gá đã thử |
| Mẫu ảnh và tương phản bạt | Hai PNG line thẳng có thước cho thấy line đen tách khỏi nền ở cả hai kích thước và tại vùng bóng đã lấy mẫu. | Đạt cho cảnh line thẳng đã đo |
| Vùng nhìn ngang với marker 80 mm | Ở chiều cao 150 mm, hai đầu marker đơn đều lọt khung tại vị trí chụp. Vùng nhìn ngang đo xấp xỉ 90–91 mm. | Đạt cho marker đơn ở vị trí đã đo |
| Vùng nhìn dọc và mép trong cụm marker | Đã đo vùng nhìn dọc khoảng 62–66 mm và bề dày vạch đơn khoảng 30 mm. Cặp ảnh cụm thấy hai mép hướng vào khoảng hở, vạch ở hai đầu khung bị cắt. Người vận hành xác nhận khoảng hở thực tế 35 mm. | Đã đo vùng nhìn và xác nhận khoảng hở thực tế |
| Đoạn cua dưới ánh sáng đều | Hai mép nằm trong khung ở năm dải đo tại cả hai độ phân giải. Chênh lệch mức xám giữa vùng giữa line và nền dương ở các dải đã đo. | Đạt cho đoạn cua đã chụp |
| Độ nét và phản sáng | Đã ghi nhận mép line, vùng lóe và bóng đổ. Còn thiếu phép thử tạo phản sáng có kiểm soát trên đoạn cua. | `HARDWARE_TEST_PENDING` |

Một JPEG 640×480 nhận qua tunnel có vạch trắng trên nền tối. ROI nền tối `(385, 222, 15, 14)` có median mức xám 98. ROI vạch trắng `(347, 222, 6, 14)` có median 254, với 79,8% pixel từ mức 250 trở lên. Chênh lệch `p10(vạch trắng) - p90(nền tối)` là 118,9. Đây là số đo một khung preview JPEG. Bài nghiệm thu tương phản cần ảnh PNG của line đen trên nền trắng dưới các điều kiện sáng quy định.

Trên Windows, `python scripts/check.py` chạy 20 kiểm thử Python, codec C++ với 14 vector Serial và kiểm tra boot/interlock trên host. Sáu kiểm thử Phase 1 trong số đó dùng mock cho camera và HTTP cục bộ để kiểm tra status và multipart MJPEG. Một lượt thử với OpenCV và frame tổng hợp đã lưu PNG ở cả hai kích thước, giải mã JPEG từ HTTP cục bộ, kiểm tra định dạng kết quả benchmark, phân tích hai ROI và xác nhận báo lỗi khi ROI ngoài ảnh hoặc file đã tồn tại. `python firmware/esp32s3/test/run_host.py` cũng chạy qua kiểm tra layout, boot và interlock N8R2. Bash syntax check của bộ cài đạt. Lượt cài qua APT trên Pi gặp lỗi DNS. Người vận hành đã tạo được venv offline bằng các gói hệ thống sẵn có.

Kết thúc tại Phase 1. Chỉ chuyển sang điều khiển, bám line hay nhận diện marker sau khi người dùng xác nhận nghiệm thu Phase 1. Các lượt thử chuyển động sau này cần tuyến trống, tốc độ thấp, và xác minh interlock, watchdog, STOP khẩn cấp trước khi chạy.

## Chẩn đoán mất kết nối khi chạy camera

Dùng Pi với nguồn riêng trong thử nghiệm. Ghi adapter ở laptop bằng `Get-NetAdapter -Name Ethernet | Select-Object Status,MediaConnectionState,LinkSpeed`. Cột trạng thái Ethernet và trạng thái của tunnel SSH là hai số đo riêng. Thực hiện một lượt camera khi cổng báo `Up` và ghi lại thời điểm lỗi.

Windows đã ghi nhận adapter Realtek ở trạng thái `Disconnected` rồi chuyển sang `Up/Connected` ở 1 Gbps. Sau khi link lên, địa chỉ IPv6 link-local đã dùng của Pi vẫn báo `Unreachable` và cổng tunnel cục bộ chưa lắng nghe. Chưa có log Pi đồng thời với lỗi camera để xác định nguyên nhân.

Đoạn log Pi thu được sau đó bao phủ khoảng 59 giây. Boot ID giữ nguyên, uptime tăng từ 294 đến 353 giây, `carrier=1`, `drops=1` không tăng và `throttled=0x0` suốt đoạn. Người vận hành báo đèn cổng LAN vẫn sáng khi mất kết nối. Đoạn này chưa xác nhận thời điểm camera thực sự chạy vì lệnh chụp được ngắt từ thư mục home. Ở lượt kiểm tra kế tiếp, Windows báo link 1 Gbps và SSH tới địa chỉ IPv6 link-local của Pi đi tới bước xác thực. Có thể dùng địa chỉ này để loại việc phân giải tên `tomato` ra khỏi lượt lặp. Kiểm tra lại địa chỉ Pi và chỉ số adapter Windows nếu đổi cổng hoặc mạng.

Trong lượt theo dõi tiếp theo, Windows giữ Ethernet ở trạng thái `Up`, nhận 17/18 phản hồi ICMP từ Pi. Ba lượt ping ngay sau đó đều có phản hồi. Cổng tunnel 18081 chưa mở trong lúc lấy mẫu này, nên kết quả là đường cơ sở của kết nối, chưa phải phép đo dưới tải preview.

Khi người vận hành báo tunnel SSH trả `Connection reset`, console Pi vẫn ghi khoảng 30 FPS. Windows báo Ethernet `Up/Connected` ở 1 Gbps, có một phiên SSH đã mở, và cổng 18081 không lắng nghe. Một lần mở kết nối SSH IPv6 mới bị timeout. Ping IPv6 nhận 2/4 phản hồi ở lượt đầu, sau đó 3/3 ở lượt lặp. NIC Windows được đặt IPv4 `192.168.2.1/24`. Chưa xác nhận IPv4 trên `eth0` của Pi. Địa chỉ `192.168.2.2` từng có trong bộ nhớ láng giềng Windows và không phản hồi trong lượt thử. Kết quả xác nhận sự gián đoạn trên đường tới Pi, chưa xác định nguyên nhân gốc hoặc thời điểm lỗi liên quan tới tải MJPEG.

Người vận hành sau đó xác nhận `/status.json` qua loopback trên Pi vẫn trả `streaming` khi tunnel reset. Bằng chứng này xác nhận web debug cục bộ đang phản hồi tại thời điểm lỗi. Phép thử tiếp theo là đọc HTTP/MJPEG trực tiếp qua IPv4, bỏ qua SSH. Với dây nối trực tiếp Pi–laptop, dùng IPv4 cùng subnet trên hai đầu (Windows hiện là `192.168.2.1/24`) và bind preview riêng vào địa chỉ Ethernet của Pi. So sánh `/status.json` cục bộ, yêu cầu HTTP trực tiếp từ Windows và lưu lượng MJPEG qua mốc lỗi đã thấy. Lượt kiểm tra ban đầu từ Windows chưa tới được `192.168.2.2` và mục láng giềng ở trạng thái `Incomplete`.

Pi báo `Errno 99` khi ứng dụng bind vào `192.168.2.2`. NetworkManager hiển thị `eth0` đang lấy cấu hình IP trên profile `Wired connection 1`. Sau khi thử `nmcli device modify`, lệnh báo reapplied nhưng IPv4 chưa xuất hiện. Lượt cô lập tiếp theo dùng một profile tạm riêng có IPv4 tĩnh trên dây nối trực tiếp và checkpoint cho `eth0` nếu kích hoạt qua SSH. Chỉ thử HTTP khi Pi báo địa chỉ `192.168.2.2/24` và Windows tới được địa chỉ đó.

### Profile IPv4 cố định cho dây nối trực tiếp

Windows đã được xác minh dùng IPv4 tĩnh `192.168.2.1/24` trên Ethernet. Tuyến tới `192.168.2.0/24` đi qua Ethernet và Wi-Fi dùng subnet khác. Dùng địa chỉ Pi `192.168.2.2/24` trên `eth0`, với profile riêng ưu tiên tự kết nối. Ethernet dành cho liên kết trực tiếp và không cài tuyến mặc định. Kích hoạt từ console tại Pi.

```bash
if ! nmcli -g NAME connection show | grep -Fxq pbl6-lan; then
  sudo nmcli connection add type ethernet ifname eth0 con-name pbl6-lan \
    connection.autoconnect no
fi

sudo nmcli connection modify id pbl6-lan \
  connection.interface-name eth0 connection.autoconnect yes \
  connection.autoconnect-priority 100 \
  ipv4.method manual ipv4.addresses 192.168.2.2/24 \
  ipv4.gateway "" ipv4.dns "" ipv4.never-default yes ipv4.may-fail no \
  ipv6.method link-local &&
sudo nmcli --wait 20 connection up id pbl6-lan ifname eth0 &&
ip -4 -br address show dev eth0
```

Kiểm tra lại địa chỉ sau khi rút/cắm lại dây hoặc sau khi khởi động lại Pi qua console. Bật preview bind `192.168.2.2` và kiểm tra trực tiếp trên Windows. Nếu phép thử trực tiếp vẫn gián đoạn, chạy ping tới `192.168.2.2` đồng thời với phép thử camera. Khi Pi vẫn phản hồi cục bộ và ping/HTTP trực tiếp cùng gián đoạn, thử dây LAN hoặc cổng khác để đối chứng. Chỉ ghi đạt khi lượt kiểm thử thực tế vượt được điều kiện tái hiện lỗi. [Tài liệu profile NetworkManager](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nm-settings-nmcli.html).

Người vận hành đã kích hoạt `pbl6-lan`. `eth0` có `192.168.2.2/24` cả trước và sau khi phiên SSH đang dùng bị reset. Windows ping IPv4 nhận 32/32 phản hồi, dưới hoặc bằng 1 ms. Lượt preview đầu đã bind `192.168.2.2:8081` nhưng dừng vì autofocus báo lỗi, nên cổng đóng và trình duyệt không thể xem ảnh. Hai lượt lưu PNG theo sau chưa chạy. Lặp lại với focus thủ công 4,549 D đã quan sát ở gá 200 mm và đo luồng HTTP trực tiếp.

Sau khi dùng focus thủ công 4,549 D, người vận hành báo stream trực tiếp thành công hai lần. Windows kiểm tra thành công trạng thái 640×480 qua `http://192.168.2.2:8081/status.json` với 30,02 FPS tức thời và nhận 3/3 phản hồi ping. Máy khách đo trực tiếp bắt vào luồng đang chạy, nhận 680 frame trong 22,625 giây, rồi nhận EOF. Chờ đối chiếu dòng benchmark trên Pi để xác định thời lượng toàn lượt và lý do kết thúc.

Trên Pi, đầu tiên xác nhận cổng dùng cho dây LAN bằng `ip -br link`. Ví dụ bên dưới dùng tên `eth0`. Bộ thu log chạy trong nền khoảng ba phút và tiếp tục ghi cục bộ nếu phiên SSH ngắt trong khi Pi vẫn chạy.

```bash
log=$(mktemp "$HOME/pbl6-link-XXXXXX.log")
nohup bash -c '
for ((i=0; i<90; i++)); do
  printf "%s boot=%s uptime=%s carrier=%s drops=%s %s\n" \
    "$(date -Is)" "$(cat /proc/sys/kernel/random/boot_id)" \
    "$(cut -d " " -f1 /proc/uptime)" \
    "$(cat /sys/class/net/eth0/carrier 2>/dev/null || echo NA)" \
    "$(cat /sys/class/net/eth0/carrier_down_count 2>/dev/null || echo NA)" \
    "$(timeout 1 vcgencmd get_throttled 2>/dev/null || echo throttled=NA)"
  sleep 2
done
' > "$log" 2>&1 </dev/null &
printf '%s\n' "$log"
```

Để khoảng 15 giây ở trạng thái chờ, sau đó chạy preview 640×480 như khi gặp lỗi. Nếu tái hiện lỗi khi chụp, dùng hai đường dẫn ảnh mới và dừng lần chạy cũ trước khi bắt đầu lần tiếp theo. Sau khi kết nối lại, lấy 30 dòng cuối của file log và đối chiếu với `journalctl -k -b --no-pager` hoặc `journalctl -k -b -1 --no-pager` khi có bản ghi boot trước. Ở cùng boot, `carrier=0` hoặc `drops` tăng cho thấy Ethernet mất link. Boot ID đổi xác nhận Pi đã khởi động lại. Nếu link giữ ổn định, kiểm tra `curl --noproxy '*' --max-time 3 http://127.0.0.1:8081/status.json` ngay trên Pi để phân biệt lỗi preview, SSH và đường mạng. Với `get_throttled`, bit `0x1` là undervoltage hiện tại và `0x10000` là đã từng undervoltage trong boot hiện tại. [Tài liệu kernel về carrier](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/sysfs-class-net) · [Tài liệu Raspberry Pi về get_throttled](https://www.raspberrypi.com/documentation/computers/os.html#get_throttled).
